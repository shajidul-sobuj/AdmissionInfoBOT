from datetime import date, datetime, timedelta

import pytest

from admission_bot.edit.priority import priority_for

TODAY = date(2027, 1, 20)


@pytest.mark.parametrize("event_type", ["result", "admit_card"])
def test_result_and_admit_card_are_urgent(event_type):
    assert priority_for(event_type, TODAY + timedelta(days=10), 1, "public", TODAY) == "urgent"
    assert priority_for(event_type, None, 2, "engineering", TODAY) == "urgent"


def test_deadline_within_48h_is_urgent():
    # Today, 1 day (~24-30h), and 2 days (48h) are urgent.
    assert priority_for("application_deadline", TODAY, 1, "public", TODAY) == "urgent"
    assert priority_for("application_deadline", TODAY + timedelta(days=1), 1, "public", TODAY) == "urgent"
    assert priority_for("application_deadline", TODAY + timedelta(days=2), 1, "public", TODAY) == "urgent"
    # Exact 30 h via datetime is also urgent; 49 h is normal.
    now = datetime(2027, 1, 20, 12, 0)
    assert priority_for("application_deadline", now + timedelta(hours=30), 1, "public", now) == "urgent"
    assert priority_for("application_deadline", now + timedelta(hours=49), 1, "public", now) == "normal"


def test_deadline_beyond_48h_or_missing_is_normal():
    assert priority_for("application_deadline", TODAY + timedelta(days=3), 1, "public", TODAY) == "normal"
    assert priority_for("application_deadline", TODAY + timedelta(days=5), 1, "public", TODAY) == "normal"
    assert priority_for("application_deadline", None, 1, "public", TODAY) == "normal"
    assert priority_for("application_deadline", TODAY - timedelta(days=1), 1, "public", TODAY) == "normal"


@pytest.mark.parametrize(
    "event_type",
    ["application_start", "exam", "merit_list", "waiting_list", "seat_plan", "registration"],
)
def test_normal_event_types(event_type):
    assert priority_for(event_type, TODAY + timedelta(days=1), 1, "public", TODAY) == "normal"


def test_other_event_type_is_low():
    assert priority_for("other", TODAY + timedelta(days=1), 1, "public", TODAY) == "low"


@pytest.mark.parametrize("event_type", ["result", "admit_card", "application_deadline", "application_start"])
def test_private_category_is_low(event_type):
    assert priority_for(event_type, TODAY + timedelta(days=1), 2, "private", TODAY) == "low"
