from __future__ import annotations

import json
import logging
import re
from typing import Any

from playwright.async_api import BrowserContext, Page, async_playwright

logger = logging.getLogger(__name__)

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

STEALTH_INIT_SCRIPT = """
Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
window.chrome = { runtime: {} };
Object.defineProperty(navigator, 'languages', { get: () => ['en-GB', 'en'] });
Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
"""


async def create_stealth_context(headless: bool = True) -> tuple[Any, BrowserContext]:
    playwright = await async_playwright().start()
    browser = await playwright.chromium.launch(
        headless=headless,
        args=[
            "--disable-blink-features=AutomationControlled",
            "--no-sandbox",
            "--disable-dev-shm-usage",
        ],
    )
    context = await browser.new_context(
        user_agent=USER_AGENT,
        locale="en-GB",
        timezone_id="Europe/London",
        viewport={"width": 1366, "height": 768},
        extra_http_headers={
            "Accept-Language": "en-GB,en;q=0.9",
        },
    )
    await context.add_init_script(STEALTH_INIT_SCRIPT)
    return playwright, context


async def close_browser(playwright: Any, context: BrowserContext) -> None:
    browser = context.browser
    await context.close()
    if browser is not None:
        await browser.close()
    await playwright.stop()


def parse_price(raw: str | float | int | None) -> float | None:
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        return float(raw)

    cleaned = str(raw).replace("\u00a3", "").replace("£", "").replace(",", "").strip()
    match = re.search(r"(\d+(?:\.\d+)?)", cleaned)
    if not match:
        return None
    return float(match.group(1))


def parse_quantity(raw: str | int | None, default: int = 1) -> int:
    if isinstance(raw, int):
        return raw
    if raw is None:
        return default

    text = str(raw).lower()
    match = re.search(r"(\d+)", text)
    if not match:
        return default
    return int(match.group(1))


async def dismiss_cookie_banners(page: Page) -> None:
    selectors = [
        "button:has-text('Accept')",
        "button:has-text('Accept All')",
        "button:has-text('Allow All')",
        "button:has-text('I Agree')",
        "button:has-text('Agree')",
        "#onetrust-accept-btn-handler",
    ]
    for selector in selectors:
        try:
            button = page.locator(selector).first
            if await button.is_visible(timeout=1_500):
                await button.click(timeout=2_000)
                await page.wait_for_timeout(500)
                return
        except Exception:
            continue


UNAVAILABLE_PHRASES = (
    "there aren't enough tickets",
    "please update the quantity or ticket type",
    "no tickets available",
    "sold out",
)


async def dismiss_page_overlays(page: Page) -> None:
    await dismiss_cookie_banners(page)
    for selector in (
        "button[aria-label='Close']",
        "[data-testid='closeButton']",
        "button:has-text('Close')",
    ):
        try:
            button = page.locator(selector).first
            if await button.is_visible(timeout=800):
                await button.click(force=True)
                await page.wait_for_timeout(300)
        except Exception:
            continue


async def set_ticket_quantity(page: Page, quantity: int) -> None:
    for selector in (
        f"[data-testid*='quantity'] button:has-text('{quantity}')",
        f"button:has-text('{quantity}')",
    ):
        locator = page.locator(selector).first
        if await locator.count():
            await locator.click(force=True)
            await page.wait_for_timeout(400)
            return

    for select in await page.locator("select").all():
        try:
            await select.select_option(str(quantity))
            await page.wait_for_timeout(400)
            return
        except Exception:
            continue


async def page_has_unavailability(page: Page) -> bool:
    body = (await page.inner_text("body")).lower()
    return any(phrase in body for phrase in UNAVAILABLE_PHRASES)


async def click_find_tickets(page: Page) -> None:
    find_btn = page.locator("[data-testid='findTicketsBtn']").first
    if await find_btn.count():
        await find_btn.click(force=True)
        await page.wait_for_timeout(4_000)


async def collect_json_responses(page: Page, url_patterns: tuple[str, ...]) -> list[Any]:
    payloads: list[Any] = []

    async def handle_response(response) -> None:
        url = response.url.lower()
        if not any(pattern in url for pattern in url_patterns):
            return
        if response.status != 200:
            return
        content_type = response.headers.get("content-type", "")
        if "json" not in content_type and "javascript" not in content_type:
            return
        try:
            payloads.append(await response.json())
        except Exception:
            return

    page.on("response", handle_response)
    return payloads
