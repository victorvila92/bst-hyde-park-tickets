from __future__ import annotations

import hashlib
import logging
from typing import Any

from playwright.async_api import Page

from ..browser import (
    close_browser,
    create_stealth_context,
    dismiss_cookie_banners,
    parse_price,
    parse_quantity,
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

PRICE_KEYS = ("price", "total", "amount", "listprice", "list_price", "facevalue", "face_value")
TITLE_KEYS = ("name", "title", "description", "tickettype", "ticket_type", "type", "section")
QUANTITY_KEYS = ("quantity", "qty", "available", "count", "remaining", "max")


def _looks_like_gold(title: str) -> bool:
    lowered = title.lower()
    return any(keyword in lowered for keyword in GOLD_KEYWORDS)


def _make_listing_id(platform: str, title: str, price: float, quantity: int) -> str:
    digest = hashlib.sha1(f"{platform}|{title}|{price}|{quantity}".encode("utf-8")).hexdigest()
    return f"{platform}-{digest[:12]}"


def _extract_from_mapping(
    platform: str,
    payload: dict[str, Any],
    url: str,
) -> TicketListing | None:
    title = ""
    for key in TITLE_KEYS:
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            title = value.strip()
            break

    if not title or not _looks_like_gold(title):
        return None

    price = None
    for key in PRICE_KEYS:
        if key in payload:
            price = parse_price(payload[key])
            if price is not None:
                break

    if price is None:
        totals = payload.get("totals")
        if isinstance(totals, dict):
            for key in ("grand", "total", "merchandise", "price"):
                price = parse_price(totals.get(key))
                if price is not None:
                    break

    if price is None or price >= MAX_PRICE:
        return None

    quantity = MIN_QUANTITY
    for key in QUANTITY_KEYS:
        if key in payload:
            quantity = parse_quantity(payload[key], default=MIN_QUANTITY)
            break

    listing_id = payload.get("id") or payload.get("listingId") or payload.get("listing_id")
    if not isinstance(listing_id, str) or not listing_id:
        listing_id = _make_listing_id(platform, title, price, quantity)

    return TicketListing(
        platform=platform,
        listing_id=str(listing_id),
        title=title,
        price=price,
        quantity=quantity,
        url=url,
    )


def _walk_json(platform: str, node: Any, url: str, found: dict[str, TicketListing]) -> None:
    if isinstance(node, dict):
        listing = _extract_from_mapping(platform, node, url)
        if listing and listing.matches_criteria(MAX_PRICE, MIN_QUANTITY):
            found[listing.listing_id] = listing
        for value in node.values():
            _walk_json(platform, value, url, found)
    elif isinstance(node, list):
        for item in node:
            _walk_json(platform, item, url, found)


async def _extract_from_network(platform: str, payloads: list[Any], url: str) -> list[TicketListing]:
    found: dict[str, TicketListing] = {}
    for payload in payloads:
        _walk_json(platform, payload, url, found)
    return list(found.values())


async def _extract_from_dom(page: Page, url: str) -> list[TicketListing]:
    listings: dict[str, TicketListing] = {}

    script = """
    () => {
      const results = [];
      const nodes = Array.from(document.querySelectorAll(
        '[data-testid], [class*="offer"], [class*="Offer"], [class*="listing"], [class*="Listing"], li, article, section div'
      ));

      for (const node of nodes) {
        const text = (node.innerText || '').replace(/\\s+/g, ' ').trim();
        if (!text || text.length > 500) continue;
        const lower = text.toLowerCase();
        if (!lower.includes('gold')) continue;

        const priceMatch = text.match(/£\\s?([\\d,.]+)/);
        if (!priceMatch) continue;

        const qtyMatch = text.match(/(\\d+)\\s+(ticket|tickets|available)/i);
        results.push({
          text,
          price: priceMatch[1],
          quantity: qtyMatch ? qtyMatch[1] : '2'
        });
      }
      return results;
    }
    """

    try:
        rows = await page.evaluate(script)
    except Exception as exc:
        logger.warning("Ticketmaster DOM extraction failed: %s", exc)
        return []

    for row in rows:
        title = row.get("text", "")
        if not _looks_like_gold(title):
            continue

        price = parse_price(row.get("price"))
        if price is None or price >= MAX_PRICE:
            continue

        quantity = parse_quantity(row.get("quantity"), default=MIN_QUANTITY)
        if quantity < MIN_QUANTITY:
            continue

        listing_id = _make_listing_id("ticketmaster", title[:120], price, quantity)
        if listing_id in listings:
            continue
        listings[listing_id] = TicketListing(
            platform="Ticketmaster",
            listing_id=listing_id,
            title=title[:180],
            price=price,
            quantity=quantity,
            url=url,
        )

    return list(listings.values())


async def _open_resale_tab(page: Page) -> None:
    selectors = [
        "button:has-text('Resale')",
        "a:has-text('Resale')",
        "[role='tab']:has-text('Resale')",
        "button:has-text('Verified Resale')",
    ]
    for selector in selectors:
        try:
            tab = page.locator(selector).first
            if await tab.is_visible(timeout=2_000):
                await tab.click(timeout=3_000)
                await page.wait_for_timeout(PAGE_LOAD_WAIT_MS)
                return
        except Exception:
            continue


async def scrape_ticketmaster(headless: bool = True) -> list[TicketListing]:
    playwright, context = await create_stealth_context(headless=headless)
    page = await context.new_page()
    payloads: list[Any] = []

    async def capture_response(response) -> None:
        url = response.url.lower()
        if not any(token in url for token in ("resale", "offer", "facet", "availability", "top-picks", "quickpicks")):
            return
        if response.status != 200:
            return
        try:
            payloads.append(await response.json())
        except Exception:
            return

    page.on("response", capture_response)

    try:
        await page.goto(TICKETMASTER_URL, wait_until="domcontentloaded", timeout=BROWSER_TIMEOUT_MS)
        await dismiss_cookie_banners(page)
        await page.wait_for_timeout(PAGE_LOAD_WAIT_MS)
        await _open_resale_tab(page)

        try:
            await page.wait_for_load_state("networkidle", timeout=15_000)
        except Exception:
            pass

        network_listings = await _extract_from_network("Ticketmaster", payloads, TICKETMASTER_URL)
        dom_listings = await _extract_from_dom(page, TICKETMASTER_URL)

        merged: dict[str, TicketListing] = {}
        for listing in network_listings + dom_listings:
            if listing.matches_criteria(MAX_PRICE, MIN_QUANTITY):
                merged[listing.listing_id] = listing

        logger.info("Ticketmaster: found %d matching listing(s)", len(merged))
        return list(merged.values())
    finally:
        await close_browser(playwright, context)
