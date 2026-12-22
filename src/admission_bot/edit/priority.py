"""Priority classification for admission events (spec §10)."""

from datetime import date, datetime, timedelta
from typing import Literal

Priority = Literal["urgent", "normal", "low"]

URGENT_EVENT_TYPES = frozenset({"result", "admit_card"})
NORMAL_EVENT_TYPES = frozenset(
    {
        "application_start",
        "application_deadline",
        "exam",
        "merit_list",
        "waiting_list",
        "seat_plan",
        "registration",
    }
)


def _deadline_within_48h(event_date: date | None, today: date) -> bool:
    if event_date is None:
        return False
    if isinstance(event_date, datetime) and isinstance(today, datetime):
        delta = event_date - today
        return timedelta(0) <= delta <= timedelta(hours=48)
    ev_d = event_date.date() if isinstance(event_date, datetime) else event_date
    today_d = today.date() if isinstance(today, datetime) else today
    return 0 <= (ev_d - today_d).days <= 2


def priority_for(
    event_type: str,
    event_date: date | None,
    popularity_tier: int,
    category: str,
    today: date,
) -> Priority:
    """Return 'urgent', 'normal', or 'low' per spec §10."""
    del popularity_tier  # reserved in interface for future tier-based weighting
    if category == "private":
        return "low"
    if event_type in URGENT_EVENT_TYPES:
        return "urgent"
    if event_type == "application_deadline" and _deadline_within_48h(event_date, today):
        return "urgent"
    if event_type in NORMAL_EVENT_TYPES:
        return "normal"
    return "low"
