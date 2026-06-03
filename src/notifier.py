from __future__ import annotations

import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from html import escape

from .config import GMAIL_APP_PASSWORD, GMAIL_USER, RECIPIENT_EMAIL, TicketListing

logger = logging.getLogger(__name__)


def _render_listing_rows(listings: list[TicketListing]) -> str:
    rows = []
    for listing in listings:
        rows.append(
            "<tr>"
            f"<td>{escape(listing.platform)}</td>"
            f"<td>{escape(listing.title)}</td>"
            f"<td>£{listing.price:.2f}</td>"
            f"<td>{listing.quantity}</td>"
            f'<td><a href="{escape(listing.url)}">Buy now</a></td>'
            "</tr>"
        )
    return "\n".join(rows)


def send_alert_email(listings: list[TicketListing]) -> None:
    if not listings:
        return

    if not GMAIL_APP_PASSWORD:
        raise RuntimeError("GMAIL_APP_PASSWORD is not configured")

    subject = (
        f"BST Hyde Park alert: {len(listings)} Gold listing(s) under target price"
    )
    html_body = f"""
    <html>
      <body>
        <p>Found BST Hyde Park Gold Circle listings below your target price.</p>
        <table border="1" cellpadding="8" cellspacing="0">
          <thead>
            <tr>
              <th>Platform</th>
              <th>Ticket</th>
              <th>Price</th>
              <th>Qty</th>
              <th>Link</th>
            </tr>
          </thead>
          <tbody>
            {_render_listing_rows(listings)}
          </tbody>
        </table>
        <p>Act quickly — resale listings sell fast.</p>
      </body>
    </html>
    """

    message = MIMEMultipart("alternative")
    message["Subject"] = subject
    message["From"] = GMAIL_USER
    message["To"] = RECIPIENT_EMAIL
    message.attach(MIMEText(html_body, "html", "utf-8"))

    with smtplib.SMTP("smtp.gmail.com", 587, timeout=30) as smtp:
        smtp.starttls()
        smtp.login(GMAIL_USER, GMAIL_APP_PASSWORD)
        smtp.sendmail(GMAIL_USER, [RECIPIENT_EMAIL], message.as_string())

    logger.info("Alert email sent to %s for %d listing(s)", RECIPIENT_EMAIL, len(listings))
