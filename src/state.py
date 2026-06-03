from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .config import NOTIFICATION_TTL_HOURS, STATE_FILE

logger = logging.getLogger(__name__)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _default_state() -> dict[str, Any]:
    return {"notified_ids": {}, "last_run": None}


def load_state(path: Path = STATE_FILE) -> dict[str, Any]:
    if not path.exists():
        return _default_state()

    try:
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (json.JSONDecodeError, OSError) as exc:
        logger.warning("Could not read state file (%s). Resetting state.", exc)
        return _default_state()

    if "notified_ids" not in data or not isinstance(data["notified_ids"], dict):
        data["notified_ids"] = {}

    return data


def save_state(state: dict[str, Any], path: Path = STATE_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(state, handle, indent=2, sort_keys=True)
        handle.write("\n")


def prune_stale_notifications(state: dict[str, Any]) -> dict[str, Any]:
    cutoff = _utc_now() - timedelta(hours=NOTIFICATION_TTL_HOURS)
    notified_ids: dict[str, str] = state.get("notified_ids", {})
    fresh: dict[str, str] = {}

    for listing_id, notified_at in notified_ids.items():
        try:
            timestamp = datetime.fromisoformat(notified_at.replace("Z", "+00:00"))
        except ValueError:
            continue
        if timestamp >= cutoff:
            fresh[listing_id] = notified_at

    state["notified_ids"] = fresh
    return state


def filter_new_listing_ids(state: dict[str, Any], listing_ids: list[str]) -> list[str]:
    notified_ids = state.get("notified_ids", {})
    return [listing_id for listing_id in listing_ids if listing_id not in notified_ids]


def mark_notified(state: dict[str, Any], listing_ids: list[str]) -> dict[str, Any]:
    notified_ids = state.setdefault("notified_ids", {})
    now = _utc_now().isoformat().replace("+00:00", "Z")

    for listing_id in listing_ids:
        notified_ids[listing_id] = now

    state["last_run"] = now
    return state
