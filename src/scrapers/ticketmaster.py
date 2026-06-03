from __future__ import annotations

import hashlib
import logging
import re

from playwright.async_api import Page

from ..browser import (
    click_find_tickets,
    close_browser,
    create_stealth_context,
    dismiss_page_overlays,
    page_has_unavailability,
    parse_price,
    set_ticket_quantity,
)
from ..config import (
    BROWSER_TIMEOUT_MS,
    GOLD_KEYWORDS,
    MAX_PRICE,
    MIN_QUANTITY,
    PAGE_LOAD_WAIT_MS,
    TICKETMASTER_URL,
    TicketListing,
)

logger = logging.getLogger(__name__)


def _normalize_title(title: str) -> str:
    cleaned = title.split("Open detailed")[0].strip()
    return cleaned.split("\n")[0].strip()


def _looks_like_gold(title: str) -> bool:
    lowered = _normalize_title(title).lower()
    return any(keyword in lowered for keyword in GOLD_KEYWORDS)


def _make_listing_id(title: str, price: float, quantity: int, suffix: str = "") -> str:
    digest = hashlib.sha1(f"ticketmaster|{title}|{price}|{quantity}|{suffix}".encode("utf-8")).hexdigest()
    return f"ticketmaster-{digest[:12]}"


async def _discover_ticket_types(page: Page) -> list[dict[str, str | float]]:
    rows = await page.evaluate(
        """
        () => {
          const results = [];
          const seen = new Set();
          for (const li of document.querySelectorAll('li')) {
            const info = li.querySelector('[data-testid="ticketTypeInfo"]');
            if (!info) continue;
            const titleNode = info.querySelector('span');
            const title = (titleNode?.innerText || '').trim();
            if (!title) continue;
            const text = (li.innerText || '').replace(/\\s+/g, ' ');
            const priceMatch = text.match(/£\\s?([\\d,.]+)/);
            if (!priceMatch) continue;
            const key = `${title}|${priceMatch[1]}`;
            if (seen.has(key)) continue;
            seen.add(key);
            results.push({ title, price: priceMatch[1] });
          }
          return results;
        }
        """
    )

    candidates: list[dict[str, str | float]] = []
    for row in rows:
        title = _normalize_title(str(row.get("title", "")).strip())
        price = parse_price(row.get("price"))
        if not title or price is None:
            continue
        candidates.append({"title": title, "price": price})
    return candidates


async def _row_selection_applied(page: Page, title: str) -> bool:
    title = _normalize_title(title)
    item = page.locator("li").filter(has_text=title).first
    if not await item.count():
        return False

    select_button = item.locator("button:has-text('Select')")
    if await select_button.count() and await select_button.first.is_visible():
        return False

    text = await item.inner_text()
    return bool(re.search(rf"(?<!\d){MIN_QUANTITY}(?!\d)", text))


async def _verify_primary_ticket_type(page: Page, title: str, price: float) -> bool:
    title = _normalize_title(title)
    await page.goto(TICKETMASTER_URL, wait_until="domcontentloaded", timeout=BROWSER_TIMEOUT_MS)
    await page.wait_for_timeout(PAGE_LOAD_WAIT_MS)
    await dismiss_page_overlays(page)
    await set_ticket_quantity(page, MIN_QUANTITY)

    item = page.locator("li").filter(has_text=title).first
    if not await item.count():
        logger.info("Ticketmaster: '%s' not found on page", title)
        return False

    select_button = item.locator("button[aria-label*='Select'], button:has-text('Select')").first
    if not await select_button.count():
        logger.info("Ticketmaster: '%s' has no Select button", title)
        return False

    await select_button.click(force=True)
    await page.wait_for_timeout(1_500)

    if not await _row_selection_applied(page, title):
        logger.info("Ticketmaster: '%s' could not be selected for qty %d", title, MIN_QUANTITY)
        return False

    await click_find_tickets(page)

    if await page_has_unavailability(page):
        logger.info("Ticketmaster: '%s' blocked after Find Tickets (not enough stock)", title)
        return False

    search_again = page.locator("button:has-text('Search Again')")
    if await search_again.count() and await page_has_unavailability(page):
        logger.info("Ticketmaster: '%s' shows Search Again due to missing stock", title)
        return False

    logger.info("Ticketmaster: verified '%s' at £%.2f for qty %d", title, price, MIN_QUANTITY)
    return True


async def _discover_verified_resale(page: Page) -> list[dict[str, str | float]]:
    rows = await page.evaluate(
        """
        () => {
          const results = [];
          const seen = new Set();
          for (const el of document.querySelectorAll('button, [role="button"], li, a, div')) {
            const text = (el.innerText || '').replace(/\\s+/g, ' ').trim();
            if (!text || text.length > 400) continue;
            if (!/verified resale/i.test(text)) continue;
            if (!/gold/i.test(text)) continue;
            const priceMatch = text.match(/£\\s?([\\d,.]+)/);
            if (!priceMatch) continue;
            const key = `${text.slice(0, 120)}|${priceMatch[1]}`;
            if (seen.has(key)) continue;
            seen.add(key);
            results.push({ text: text.slice(0, 180), price: priceMatch[1] });
          }
          return results;
        }
        """
    )

    candidates: list[dict[str, str | float]] = []
    for row in rows:
        title = str(row.get("text", "")).strip()
        price = parse_price(row.get("price"))
        if not title or price is None or price >= MAX_PRICE:
            continue
        if not _looks_like_gold(title):
            continue
        candidates.append({"title": title, "price": price})
    return candidates


async def _verify_resale_listing(page: Page, title: str, price: float) -> bool:
    await page.goto(TICKETMASTER_URL, wait_until="domcontentloaded", timeout=BROWSER_TIMEOUT_MS)
    await page.wait_for_timeout(PAGE_LOAD_WAIT_MS)
    await dismiss_page_overlays(page)
    await set_ticket_quantity(page, MIN_QUANTITY)

    gold_candidate = page.locator("li").filter(has_text="Gold Circle").first
    if await gold_candidate.count():
        select_button = gold_candidate.locator("button:has-text('Select')").first
        if await select_button.count():
            await select_button.click(force=True)
            await page.wait_for_timeout(1_500)
            await click_find_tickets(page)

    resale_row = page.locator("button, [role='button'], li, a").filter(has_text=re.compile(re.escape(title[:60]), re.I)).first
    if not await resale_row.count():
        resale_row = page.locator("button, [role='button'], li, a").filter(has_text="Verified Resale").filter(has_text="Gold").first

    if not await resale_row.count():
        logger.info("Ticketmaster resale: row not found for '%s'", title[:80])
        return False

    await resale_row.click(force=True)
    await page.wait_for_timeout(2_000)
    await set_ticket_quantity(page, MIN_QUANTITY)

    for action in ("Continue", "Next", "Find Tickets", "Add"):
        action_button = page.get_by_role("button", name=action)
        if await action_button.count() and await action_button.first.is_visible():
            try:
                await action_button.first.click(force=True, timeout=3_000)
                await page.wait_for_timeout(2_000)
            except Exception:
                pass

    if await page_has_unavailability(page):
        logger.info("Ticketmaster resale: '%s' not purchasable for qty %d", title[:80], MIN_QUANTITY)
        return False

    logger.info("Ticketmaster resale: verified '%s' at £%.2f", title[:80], price)
    return True


async def scrape_ticketmaster(headless: bool = True) -> list[TicketListing]:
    playwright, context = await create_stealth_context(headless=headless)
    page = await context.new_page()

    try:
        await page.goto(TICKETMASTER_URL, wait_until="domcontentloaded", timeout=BROWSER_TIMEOUT_MS)
        await page.wait_for_timeout(PAGE_LOAD_WAIT_MS)
        await dismiss_page_overlays(page)

        candidates = await _discover_ticket_types(page)
        verified: dict[str, TicketListing] = {}

        for candidate in candidates:
            title = str(candidate["title"])
            price = float(candidate["price"])
            if not _looks_like_gold(title) or price >= MAX_PRICE:
                continue

            if await _verify_primary_ticket_type(page, title, price):
                listing_id = _make_listing_id(title, price, MIN_QUANTITY, "primary")
                verified[listing_id] = TicketListing(
                    platform="Ticketmaster",
                    listing_id=listing_id,
                    title=title,
                    price=price,
                    quantity=MIN_QUANTITY,
                    url=TICKETMASTER_URL,
                )

        await page.goto(TICKETMASTER_URL, wait_until="domcontentloaded", timeout=BROWSER_TIMEOUT_MS)
        await page.wait_for_timeout(PAGE_LOAD_WAIT_MS)
        await dismiss_page_overlays(page)
        await set_ticket_quantity(page, MIN_QUANTITY)

        gold_item = page.locator("li").filter(has_text="Gold Circle").first
        if await gold_item.count():
            select_button = gold_item.locator("button:has-text('Select')").first
            if await select_button.count():
                await select_button.click(force=True)
                await page.wait_for_timeout(1_500)
                await click_find_tickets(page)

        for candidate in await _discover_verified_resale(page):
            title = str(candidate["title"])
            price = float(candidate["price"])
            if await _verify_resale_listing(page, title, price):
                listing_id = _make_listing_id(title[:120], price, MIN_QUANTITY, "resale")
                verified[listing_id] = TicketListing(
                    platform="Ticketmaster",
                    listing_id=listing_id,
                    title=title[:180],
                    price=price,
                    quantity=MIN_QUANTITY,
                    url=TICKETMASTER_URL,
                )

        logger.info("Ticketmaster: %d verified listing(s)", len(verified))
        return list(verified.values())
    finally:
        await close_browser(playwright, context)
