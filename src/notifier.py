from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request
from html import escape

from .config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, TicketListing

logger = logging.getLogger(__name__)


def _format_listing(listing: TicketListing) -> str:
    short_title = escape(listing.title[:120])
    return (
        f"<b>{escape(listing.platform)}</b>\n"
        f"{short_title}\n"
        f"£{listing.price:.2f} · qty {listing.quantity}\n"
        f'<a href="{escape(listing.url)}">Comprar</a>'
    )


def send_alert(listings: list[TicketListing]) -> None:
    if not listings:
        return

    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        raise RuntimeError("TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID must be configured")

    lines = [
        f"🎟 <b>BST Hyde Park</b> — {len(listings)} entrada(s) bajo el precio objetivo",
        "",
    ]
    lines.extend(_format_listing(listing) for listing in listings)
    lines.append("")
    lines.append("Actúa rápido — las entradas de reventa vuelan.")

    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": "\n".join(lines),
        "parse_mode": "HTML",
        "disable_web_page_preview": False,
    }

    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            body = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        error_body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Telegram API error: {error_body}") from exc

    if not body.get("ok"):
        raise RuntimeError(f"Telegram API rejected message: {body}")

    logger.info(
        "Telegram alert sent to chat %s for %d listing(s)",
        TELEGRAM_CHAT_ID,
        len(listings),
    )
