"""Sanity validation of an extraction against registry knowledge and the calendar."""

from datetime import date, timedelta

from admission_bot.analyze.schema import ExtractionResult
from admission_bot.db.models import Institution
from admission_bot.registry.loader import OTHER_SLUG

STALE_DAYS = 3
MAX_AHEAD_DAYS = 400


def validate_extraction(
    result: ExtractionResult,
    institution: Institution | None,
    active_sessions: list[str],
    today: date,
) -> list[str]:
    """Machine-readable problems (deduplicated, stable order); empty = ok.

    Confidence is deliberately not checked here; the Editor decides on it.
    """
    problems: list[str] = []

    def add(p: str) -> None:
        if p not in problems:
            problems.append(p)

    if institution is None or institution.slug == OTHER_SLUG:
        add("unknown_institution")
    if result.session and result.session not in active_sessions:
        add("session_not_active")
    if result.is_admission_notice and result.has_mixed_letters():
        add("mixed_letters")
    oldest = today - timedelta(days=STALE_DAYS)
    latest = today + timedelta(days=MAX_AHEAD_DAYS)
    for fact in result.facts:
        for d in (fact.date, fact.end_date):
            if d is None:
                continue
            if d < oldest and fact.event_type != "result":
                add("stale_date")
            if d > latest:
                add("date_too_far")
    return problems
