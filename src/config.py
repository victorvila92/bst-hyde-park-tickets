from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

ROOT_DIR = Path(__file__).resolve().parent.parent
STATE_FILE = ROOT_DIR / "state.json"

MAX_PRICE = float(os.getenv("MAX_PRICE", "178.45"))
MIN_QUANTITY = int(os.getenv("MIN_QUANTITY", "2"))
EVENT_END_DATE = "2026-07-04"

GMAIL_USER = os.getenv("GMAIL_USER", "viko.victor88@gmail.com")
GMAIL_APP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD", "")
RECIPIENT_EMAIL = os.getenv("RECIPIENT_EMAIL", "viko.victor88@gmail.com")

TICKETMASTER_URL = "https://www.ticketmaster.co.uk/event/3700636EDDFC7B3D"
AXS_URL = (
    "https://tickets-uk.axs.com/8TyRCgAAAAB24mqvAAAAAAB8%2fv%2f%2f%2fwD%2f%2f%2f%2f%2fA2JzdAD%2f%2f%2f%2f%2f%2f%2f%2f%2f%2fw%3d%3d/"
    "shop/search?skin=bst&tags=&cpch=&cpdate=&cprid=&cpid=&cpcn=&cpdid=&cpdn=&cpsrc=&intoff=&cid=&utm_source=&utm_medium="
    "&utm_campaign=&utm_term=&utm_content=&aff=&clickref=&promocode=&originalReferringURL=https%3A%2F%2Fwww.bst-hydepark.com%2F"
    "&upgrade=&mkt_campaign=&irclickid=&gclid=&fbclid=&axsEventId=1215596&q=00000000-0000-0000-0000-000000000000"
    "&p=1e291f39-979d-4252-9932-da938f95358d&ts=1780439426&c=axseu&e=17729048111496162&rt=AfterEvent"
    "&h=35c649a3ebf670dfa0fd6b5b261960e5"
)

GOLD_KEYWORDS = ("gold circle", "gold pass", "gold standing")
NOTIFICATION_TTL_HOURS = 24

BROWSER_TIMEOUT_MS = 45_000
PAGE_LOAD_WAIT_MS = 3_000


@dataclass(frozen=True)
class TicketListing:
    platform: str
    listing_id: str
    title: str
    price: float
    quantity: int
    url: str

    def matches_criteria(self, max_price: float, min_quantity: int) -> bool:
        title_lower = self.title.lower()
        if not any(keyword in title_lower for keyword in GOLD_KEYWORDS):
            return False
        return self.price < max_price and self.quantity >= min_quantity
