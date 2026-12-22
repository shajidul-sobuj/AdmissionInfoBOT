from datetime import date

from admission_bot.analyze.schema import ExtractedFact, ExtractionResult
from admission_bot.analyze.validate import validate_extraction
from admission_bot.db.models import Institution

TODAY = date(2027, 1, 10)


def inst() -> Institution:
    return Institution(
        slug="du", name_bn="ঢাকা বিশ্ববিদ্যালয়", name_en="University of Dhaka", category="public_university"
    )


def result(*facts: ExtractedFact, session: str | None = "2026-27") -> ExtractionResult:
    return ExtractionResult(
        is_admission_notice=True,
        session=session,
        title_bn="শিরোনাম",
        summary_bn="সারাংশ",
        facts=list(facts),
        confidence=0.9,
    )


def f(d: date | None, event_type="exam", end: date | None = None) -> ExtractedFact:
    return ExtractedFact(event_type=event_type, date=d, end_date=end, evidence="x", display_bn="x")


def test_ok():
    assert validate_extraction(result(f(date(2027, 2, 1))), inst(), ["2026-27"], TODAY) == []


def test_unknown_institution():
    assert validate_extraction(result(f(date(2027, 2, 1))), None, ["2026-27"], TODAY) == [
        "unknown_institution"
    ]


def test_stale_boundary():
    ok = f(date(2027, 1, 7))  # today - 3 days
    stale = f(date(2027, 1, 6))
    assert validate_extraction(result(ok), inst(), ["2026-27"], TODAY) == []
    assert validate_extraction(result(stale), inst(), ["2026-27"], TODAY) == ["stale_date"]


def test_past_result_is_not_stale():
    r = result(f(date(2026, 12, 1), "result"))
    assert validate_extraction(r, inst(), ["2026-27"], TODAY) == []


def test_too_far_boundary():
    assert validate_extraction(result(f(date(2028, 2, 14))), inst(), ["2026-27"], TODAY) == []  # +400
    assert validate_extraction(result(f(date(2028, 2, 15))), inst(), ["2026-27"], TODAY) == ["date_too_far"]


def test_far_applies_to_result_too():
    r = result(f(date(2030, 1, 1), "result"))
    assert validate_extraction(r, inst(), ["2026-27"], TODAY) == ["date_too_far"]


def test_session_not_active():
    assert validate_extraction(result(f(None), session="2024-25"), inst(), ["2026-27"], TODAY) == [
        "session_not_active"
    ]


def test_no_session_is_fine():
    assert validate_extraction(result(f(None), session=None), inst(), ["2026-27"], TODAY) == []


def test_end_date_checked_and_reasons_deduped():
    r = result(f(date(2027, 1, 1), end=date(2027, 1, 2)), f(date(2027, 1, 3)))
    assert validate_extraction(r, inst(), ["2026-27"], TODAY) == ["stale_date"]


def test_other_fallback_institution_is_unknown():
    other = inst()
    other.slug = "other"
    assert validate_extraction(result(f(date(2027, 2, 1))), other, ["2026-27"], TODAY) == [
        "unknown_institution"
    ]


def test_session_not_active_when_no_active_sessions():
    assert validate_extraction(result(f(None)), inst(), [], TODAY) == ["session_not_active"]
