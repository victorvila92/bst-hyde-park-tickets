from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from datetime import datetime, timezone

from .config import EVENT_END_DATE, MAX_PRICE, MIN_QUANTITY
from .notifier import send_alert
from .scrapers import scrape_axs, scrape_ticketmaster
from .state import filter_new_listing_ids, load_state, mark_notified, prune_stale_notifications, save_state

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("monitor")


def _event_has_passed() -> bool:
    today = datetime.now(timezone.utc).date()
    event_end = datetime.fromisoformat(EVENT_END_DATE).date()
    return today > event_end


async def run_monitor(headless: bool = True, dry_run: bool = False) -> int:
    if _event_has_passed():
        logger.info("Event date has passed (%s). Skipping monitor run.", EVENT_END_DATE)
        return 0

    state = prune_stale_notifications(load_state())

    all_listings = []
    scraper_errors = 0

    for scraper_name, scraper in (
        ("Ticketmaster", scrape_ticketmaster),
        ("AXS", scrape_axs),
    ):
        try:
            listings = await scraper(headless=headless)
            all_listings.extend(listings)
            logger.info("%s scraper returned %d candidate listing(s)", scraper_name, len(listings))
        except Exception as exc:
            scraper_errors += 1
            logger.exception("%s scraper failed: %s", scraper_name, exc)

    matching = [
        listing
        for listing in all_listings
        if listing.matches_criteria(MAX_PRICE, MIN_QUANTITY)
    ]

    if not matching:
        logger.info(
            "No listings under £%.2f with quantity >= %d.",
            MAX_PRICE,
            MIN_QUANTITY,
        )
        state["last_run"] = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        if not dry_run:
            save_state(state)
        return 1 if scraper_errors == 2 else 0

    new_ids = filter_new_listing_ids(state, [listing.listing_id for listing in matching])
    new_listings = [listing for listing in matching if listing.listing_id in new_ids]

    if not new_listings:
        logger.info("Matching listings found, but all were already notified.")
        state["last_run"] = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        if not dry_run:
            save_state(state)
        return 0

    logger.info("Sending alert for %d new listing(s).", len(new_listings))
    for listing in new_listings:
        logger.info(
            "[%s] %s | £%.2f | qty=%d | %s",
            listing.platform,
            listing.title,
            listing.price,
            listing.quantity,
            listing.url,
        )

    if dry_run:
        logger.info("Dry run enabled; Telegram alert not sent.")
    else:
        send_alert(new_listings)
        mark_notified(state, [listing.listing_id for listing in new_listings])
        save_state(state)

    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Monitor BST Hyde Park resale ticket prices.")
    parser.add_argument("--headed", action="store_true", help="Run browser in headed mode.")
    parser.add_argument("--dry-run", action="store_true", help="Scrape without sending Telegram alert.")
    args = parser.parse_args()

    try:
        return asyncio.run(run_monitor(headless=not args.headed, dry_run=args.dry_run))
    except KeyboardInterrupt:
        logger.info("Monitor interrupted.")
        return 130


if __name__ == "__main__":
    sys.exit(main())
