from datetime import date
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from admission_bot.db.models import AdmissionCycle, Institution, TimelineEvent, Unit
from admission_bot.registry.catalog_import import (
    DEFAULT_CATALOG,
    Catalog,
    apply_plan,
    build_plan,
    derive_unit,
    load_catalog,
    load_snapshot,
    parse_date_range,
)
from admission_bot.registry.loader import seed_registry

# ---------------------------------------------------------------- date parsing


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("১৪ ডিসেম্বর – ১৭ ডিসেম্বর ২০২৬", (date(2026, 12, 14), date(2026, 12, 17))),
        ("১৪ ডিসেম্বর - ১৭ ডিসেম্বর ২০২৬", (date(2026, 12, 14), date(2026, 12, 17))),  # ASCII hyphen
        ("১০ – ২১ জানুয়ারি ২০২৭", (date(2027, 1, 10), date(2027, 1, 21))),  # day-only first part
        ("২৫ ডিসেম্বর ২০২৬", (date(2026, 12, 25), None)),  # single date
        ("১৮ ডিসেম্বর ২০২৬ – পরীক্ষার দিন", (date(2026, 12, 18), None)),  # open end: no end date
        ("18 Dec 2026", (date(2026, 12, 18), None)),
        ("১২ জানুয়ারি ২০২৭ – পরীক্ষার দিন".replace("য়", "\u09df"), (date(2027, 1, 12), None)),  # precomposed য়
        ("১২ জানুয়ারি ২০২৭ – পরীক্ষার দিন".replace("\u09df", "য\u09bc"), (date(2027, 1, 12), None)),  # split য়
        ("২৮ ডিসেম্বর – ৫ জানুয়ারি ২০২৭", None),  # inferred year would put start after end
    ],
)
def test_parse_date_range_ok(text, expected):
    assert parse_date_range(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "পরীক্ষার ৭২ ঘণ্টা আগে শুরু",
        "নির্বাচিত তালিকা প্রকাশের পর",
        "মার্চ ২০২৭ (পরীক্ষার ১০ দিন পূর্বে)",
        "A/IBA: ২ ডিসেম্বর; B/C/E: ৭ ডিসেম্বর – পরীক্ষার দিন",
        "১৭ জানুয়ারি – ২৪ জানুয়ারি",  # no year anywhere: never guess
        "২ ডিসেম্বর – পরীক্ষার দিন",  # open end and no year
        "৩১ ফেব্রুয়ারি ২০২৭",  # not a calendar date
        "",
        None,
    ],
)
def test_parse_date_range_unparseable(text):
    assert parse_date_range(text) is None


# ---------------------------------------------------------------- unit derivation

DU_TOKENS = {"du", "ঢাবি", "dhaka university"}


@pytest.mark.parametrize(
    ("name", "tokens", "expected"),
    [
        ("ঢাবি(C)- বাণিজ্য", DU_TOKENS, ("C", "বাণিজ্য")),
        ("ঢাবি (IBA)", DU_TOKENS, ("IBA", None)),
        ("চবি (B1)", {"চবি"}, ("B1", None)),
        ("BUP (FBS) - Others BBA", {"bup"}, ("FBS", "Others BBA")),
        ("SUST A", {"sust"}, ("A", None)),
        ("MIST C Unit", {"mist"}, ("C", None)),
    ],
)
def test_derive_unit(name, tokens, expected):
    ref = derive_unit(name, tokens)
    assert ref is not None
    assert (ref.code, ref.name_bn) == expected


@pytest.mark.parametrize(
    ("name", "tokens"),
    [
        ("নার্সিং ও মিডওয়াইফারি (BNMC)", {"nursing", "bnmc"}),  # multi-word prefix
        ("জাবি (১০-২১ জানুয়ারি)", {"জাবি"}),  # a date range, not a unit
        ("MIST A & D (Dual Degree) Unit", {"mist"}),  # two units
        ("AFMC & AMC", {"afmc"}),
        ("KUET", {"kuet"}),
        ("কৃষি গুচ্ছ", {"কৃষি গুচ্ছ"}),
        ("XYZ (C)- বাণিজ্য", DU_TOKENS),  # prefix is not this institution
    ],
)
def test_derive_unit_not_confident(name, tokens):
    assert derive_unit(name, tokens) is None


# ---------------------------------------------------------------- planning


def _inst(slug: str, **kw: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "slug": slug, "short": slug.upper(), "name_bn": slug, "category": "public", "accent": "#000",
        "aliases": [], "session": "২০২৬-২৭", "application_fee": "", "eligibility_bn": "",
        "exam_pattern_bn": "", "negative_marking_bn": "", "calculator_bn": "", "exam_centers_bn": "",
        "second_time_default": "", "apply_url": "", "admit_url": "", "result_url": "",
        "official_url": "",
    }  # fmt: skip
    return base | kw


def _catalog(insts, timetable=(), highlights=(), results=()) -> Catalog:
    return Catalog.from_dict(
        {
            "CORE_INSTITUTIONS": list(insts),
            "TIMETABLE_SEED": list(timetable),
            "ADMIT_HIGHLIGHTS": list(highlights),
            "PUBLISHED_RESULTS_SEED": list(results),
        }
    )


def _tt(slug, name, dt_iso, display=None):
    return {
        "id": f"tt_{slug}_{name}",
        "slug": slug,
        "name": name,
        "display": display or dt_iso,
        "dt_iso": dt_iso,
    }


def _db_inst(db: Session, slug="du", **kw) -> Institution:
    inst = Institution(slug=slug, name_bn=slug, name_en=slug, category="public", aliases=[], **kw)
    db.add(inst)
    db.flush()
    return inst


def _db_cycle(db: Session, inst: Institution, **kw) -> AdmissionCycle:
    c = AdmissionCycle(institution_id=inst.id, session="2026-27", active=True, **kw)
    db.add(c)
    db.flush()
    return c


DU = _inst(
    "du", short="DU", aliases=["ঢাবি"], apply_start_iso="2026-11-04", apply_deadline_iso="2026-11-28",
    exam_date_iso="2026-12-19", exam_date="19 Dec 2026, 11:00 am",
    admit_card_date="১৪ ডিসেম্বর – ১৭ ডিসেম্বর ২০২৬", apply_url="https://apply.example",
    application_fee="৫০০ টাকা",
)  # fmt: skip


def _by_type(plan, **where):
    return [e for e in plan.event_creates if all(getattr(e, k) == v for k, v in where.items())]


def test_new_cycle_gets_fields_and_events(db):
    _db_inst(db)
    plan = build_plan(_catalog([DU]), load_snapshot(db))
    assert [(c.institution, c.session, c.active) for c in plan.cycle_creates] == [("du", "2026-27", True)]
    create = plan.cycle_creates[0]
    assert create.fields["apply_url"] == "https://apply.example"
    assert create.fields["application_fee_bn"] == "৫০০ টাকা"
    assert create.fields["verified_at"].startswith("2026-12-24")
    assert "eligibility_bn" not in create.fields  # empty catalog values are not written
    types = {e.event_type: e for e in plan.event_creates}
    assert set(types) == {"application_start", "application_deadline", "exam", "admit_card"}
    assert types["exam"].date == date(2026, 12, 19) and types["exam"].time_text == "11:00 am"
    assert (types["admit_card"].date, types["admit_card"].end_date) == (
        date(2026, 12, 14),
        date(2026, 12, 17),
    )
    assert all(e.unit_code is None for e in plan.event_creates)


def test_fill_empty_only_and_record_conflicts(db):
    inst = _db_inst(db)
    _db_cycle(db, inst, apply_url="https://other.example", application_fee_bn="  ", eligibility_bn=None)
    cat = _catalog([_inst("du", apply_url="https://apply.example", application_fee="৫০০ টাকা",
                          eligibility_bn="GPA ৫", admit_url="https://admit.example")])  # fmt: skip
    plan = build_plan(cat, load_snapshot(db))
    fills = {f.field: f.value for f in plan.cycle_fills}
    assert fills["application_fee_bn"] == "৫০০ টাকা"  # whitespace-only counts as empty
    assert fills["eligibility_bn"] == "GPA ৫"
    assert fills["admit_url"] == "https://admit.example"
    assert "apply_url" not in fills
    assert fills["verified_at"].startswith("2026-12-24")  # cycle was filled
    [conflict] = [c for c in plan.conflicts if c.field == "apply_url"]
    assert (conflict.db_value, conflict.catalog_value) == ("https://other.example", "https://apply.example")
    assert plan.cycle_creates == []


def test_verified_at_untouched_when_nothing_filled(db):
    inst = _db_inst(db)
    _db_cycle(db, inst, apply_url="https://apply.example")
    plan = build_plan(_catalog([_inst("du", apply_url="https://apply.example")]), load_snapshot(db))
    assert plan.cycle_fills == [] and plan.conflicts == []


def test_existing_identical_event_is_skipped(db):
    inst = _db_inst(db)
    cyc = _db_cycle(db, inst)
    db.add(
        TimelineEvent(cycle_id=cyc.id, event_type="exam", date=date(2026, 12, 19), verification="official")
    )
    db.flush()
    plan = build_plan(_catalog([DU]), load_snapshot(db))
    assert _by_type(plan, event_type="exam") == []
    assert any(s.reason == "exists" and "exam" in s.item for s in plan.skips)
    assert plan.conflicts == [c for c in plan.conflicts if c.field != "exam.date"]


def test_single_instance_different_date_is_conflict_not_event(db):
    inst = _db_inst(db)
    cyc = _db_cycle(db, inst)
    db.add(
        TimelineEvent(cycle_id=cyc.id, event_type="exam", date=date(2026, 12, 20), verification="official")
    )
    db.flush()
    plan = build_plan(_catalog([DU]), load_snapshot(db))
    assert _by_type(plan, event_type="exam") == []
    [c] = [c for c in plan.conflicts if c.field == "exam.date"]
    assert (c.db_value, c.catalog_value) == ("2026-12-20", "2026-12-19")


def test_unit_exams_from_timetable_replace_institution_level_duplicate(db):
    _db_inst(db)
    tt = [
        _tt("du", "ঢাবি(C)- বাণিজ্য", "2026-12-19T11:00", "19 Dec 2026, 11:00 am"),
        _tt("du", "ঢাবি(E)- চারুকলা", "2026-12-22T11:00", "22 Dec 2026, 11:00 am"),
        _tt("du", "ঢাবি মিশ্র পরীক্ষা", "2026-12-23T11:00", "23 Dec 2026, 11:00 am"),
    ]
    plan = build_plan(_catalog([DU], tt), load_snapshot(db))
    exams = {(e.unit_code, e.date): e for e in _by_type(plan, event_type="exam")}
    # A multi-unit entry with no derivable unit code is reported, never written as an
    # institution-wide locked exam.
    assert set(exams) == {("C", date(2026, 12, 19)), ("E", date(2026, 12, 22))}
    assert exams[("C", date(2026, 12, 19))].time_text == "11:00 am"
    assert {(u.code, u.name_bn) for u in plan.unit_creates} == {("C", "বাণিজ্য"), ("E", "চারুকলা")}
    skip = [s for s in plan.skips if s.reason == "no_unit_code"]
    assert len(skip) == 1 and "ঢাবি মিশ্র পরীক্ষা" in skip[0].text


def test_no_code_timetable_entry_is_skipped_not_written_institution_wide(db):
    _db_inst(db, "mist")
    mist = _inst("mist", short="MIST", exam_date_iso="2027-02-05", exam_date="5 Feb 2027, 10:00 am")
    tt = [
        _tt("mist", "MIST C Unit", "2027-02-05T10:00", "5 Feb 2027, 10:00 am"),
        _tt("mist", "MIST B Unit", "2027-02-06T14:00", "6 Feb 2027, 02:00 pm"),
        _tt("mist", "MIST A & D (Dual Degree) Unit", "2027-02-06T10:00", "6 Feb 2027, 10:00 am"),
    ]
    plan = build_plan(_catalog([mist], tt), load_snapshot(db))
    exams = {(e.unit_code, e.date) for e in _by_type(plan, event_type="exam")}
    assert exams == {("C", date(2027, 2, 5)), ("B", date(2027, 2, 6))}
    assert [s.item for s in plan.skips if s.reason == "no_unit_code"] == ["MIST A & D (Dual Degree) Unit"]
    assert [s.reason for s in plan.skips if s.reason == "covered_by_unit_exams"] == ["covered_by_unit_exams"]


def test_highlight_repeating_core_text_without_year_is_a_quiet_duplicate(db):
    _db_inst(db)
    cat = _catalog(
        [_inst("du", admit_card_date="১২ জানুয়ারি ২০২৭ – পরীক্ষার দিন")],
        highlights=[{"slug": "du", "name": "DU", "period": "১২ জানুয়ারি – পরীক্ষার দিন"}],
    )
    plan = build_plan(cat, load_snapshot(db))
    assert [e.date for e in _by_type(plan, event_type="admit_card")] == [date(2027, 1, 12)]
    assert [s.reason for s in plan.skips] == ["duplicate_of_core"]


def test_timetable_same_unit_same_date_merges(db):
    _db_inst(db, "bup")
    bup = _inst("bup", short="BUP")
    tt = [
        _tt("bup", "BUP (FBS) - Others BBA", "2027-01-23T10:30", "23 Jan 2027, 10:30 am"),
        _tt("bup", "BUP (FBS) - BBA", "2027-01-23T15:30", "23 Jan 2027, 03:30 pm"),
    ]
    plan = build_plan(_catalog([bup], tt), load_snapshot(db))
    [exam] = _by_type(plan, event_type="exam")
    assert exam.unit_code == "FBS" and exam.time_text == "10:30 am / 03:30 pm"
    [unit] = plan.unit_creates
    assert unit.name_bn == "FBS"  # conflicting suffixes: fall back to the code (editor convention)


def test_existing_unit_is_reused(db):
    inst = _db_inst(db)
    cyc = _db_cycle(db, inst)
    db.add(Unit(cycle_id=cyc.id, code="C", name_bn="C"))
    db.flush()
    tt = [_tt("du", "ঢাবি(C)- বাণিজ্য", "2026-12-26T11:00", "26 Dec 2026, 11:00 am")]
    plan = build_plan(_catalog([_inst("du", short="DU", aliases=["ঢাবি"])], tt), load_snapshot(db))
    assert plan.unit_creates == []
    assert [e.unit_code for e in _by_type(plan, event_type="exam")] == ["C"]


def test_unparseable_text_is_skipped_not_guessed(db):
    _db_inst(db)
    cat = _catalog(
        [_inst("du", admit_card_date="পরীক্ষার ৭ দিন পূর্বে শুরু", result_date="IBA ফলাফল প্রকাশিত")],
        highlights=[{"slug": "du", "name": "ঢাবি(A)- বিজ্ঞান", "period": "২ ডিসেম্বর – পরীক্ষার দিন"}],
        results=[{"slug": "du", "name": "DU IBA", "status": "ফলাফল প্রকাশিত", "url": "u", "published": "true"}],
    )
    plan = build_plan(cat, load_snapshot(db))
    assert plan.event_creates == []
    texts = {s.text for s in plan.skips if s.reason == "text"}
    assert {"পরীক্ষার ৭ দিন পূর্বে শুরু", "IBA ফলাফল প্রকাশিত", "২ ডিসেম্বর – পরীক্ষার দিন"} <= texts
    assert any(s.scope == "published_result" for s in plan.skips)


def test_highlight_with_full_date_is_a_candidate(db):
    _db_inst(db)
    cat = _catalog(
        [_inst("du")], highlights=[{"slug": "du", "name": "DU", "period": "১৪ ডিসেম্বর – ১৭ ডিসেম্বর ২০২৬"}]
    )
    plan = build_plan(cat, load_snapshot(db))
    [ev] = _by_type(plan, event_type="admit_card")
    assert (ev.date, ev.end_date) == (date(2026, 12, 14), date(2026, 12, 17))


def test_matching_exact_alias_and_needs_seed(db):
    _db_inst(db, "medical")
    db.scalars(select(Institution)).one().aliases = ["এমবিবিএস", "বিডিএস", "MBBS", "DGME"]
    db.flush()
    cat = _catalog(
        [
            _inst(
                "medical_dental",
                short="MBBS",
                aliases=["এমবিবিএস", "বিডিএস", "dgme", "mbbs"],
                exam_date_iso="2026-12-18",
                exam_date="18 Dec 2026, 10:00 am",
            ),
            _inst("mist", aliases=["mist"], exam_date_iso="2027-02-05", exam_date="5 Feb 2027, 10:00 am"),
        ]  # fmt: skip
    )
    plan = build_plan(cat, load_snapshot(db))
    methods = {m.catalog_slug: (m.db_slug, m.method.split("(")[0]) for m in plan.mappings}
    assert methods == {"medical_dental": ("medical", "alias"), "mist": (None, "none")}
    assert plan.needs_seed == ["mist"]
    assert [c.institution for c in plan.cycle_creates if not c.deferred] == ["medical"]
    assert [c.institution for c in plan.cycle_creates if c.deferred] == ["mist"]
    assert all(e.deferred for e in plan.event_creates if e.institution == "mist")
    assert plan.counts()["deferred_events"] == 1


def test_single_alias_overlap_is_not_a_match(db):
    _db_inst(db, "agri")
    db.scalars(select(Institution)).one().aliases = ["কৃষি গুচ্ছ"]
    db.flush()
    plan = build_plan(_catalog([_inst("agri_gst", aliases=["কৃষি গুচ্ছ"])]), load_snapshot(db))
    assert plan.needs_seed == ["agri_gst"]


# ---------------------------------------------------------------- apply


def test_apply_creates_admin_approved_events_with_unit_and_key_columns(db):
    _db_inst(db)
    tt = [_tt("du", "ঢাবি(C)- বাণিজ্য", "2026-12-26T11:00", "26 Dec 2026, 11:00 am")]
    cat = _catalog([DU], tt)
    plan = build_plan(cat, load_snapshot(db))
    assert plan.needs_seed == []
    apply_plan(db, cat)
    db.commit()

    cyc = db.scalars(select(AdmissionCycle)).one()
    assert cyc.session == "2026-27" and cyc.active and cyc.apply_url == "https://apply.example"
    assert cyc.verified_at is not None
    assert cyc.verified_at.date() == date(2026, 12, 24)

    unit = db.scalars(select(Unit)).one()
    assert (unit.code, unit.name_bn) == ("C", "বাণিজ্য")
    events = db.scalars(select(TimelineEvent)).all()
    assert {e.verification for e in events} == {"admin_approved"}
    assert all(e.document_id is None and e.display_bn is None for e in events)
    unit_exam = next(e for e in events if e.unit_id == unit.id)
    assert (unit_exam.event_type, unit_exam.date, unit_exam.time_text) == (
        "exam",
        date(2026, 12, 26),
        "11:00 am",
    )
    assert unit_exam.unit_key == unit.id and unit_exam.key_date == date(2026, 12, 26)
    whole = [e for e in events if e.unit_id is None]
    assert whole and all(e.unit_key == 0 and e.key_date == e.date for e in whole)


def test_apply_is_idempotent(db):
    _db_inst(db)
    tt = [_tt("du", "ঢাবি(C)- বাণিজ্য", "2026-12-26T11:00", "26 Dec 2026, 11:00 am")]
    cat = _catalog([DU], tt)
    apply_plan(db, cat)
    db.commit()
    again = build_plan(cat, load_snapshot(db))
    assert again.counts()["operations"] == 0
    assert again.conflicts == []
    n_events = len(db.scalars(select(TimelineEvent)).all())
    apply_plan(db, cat)
    db.commit()
    assert len(db.scalars(select(TimelineEvent)).all()) == n_events


def test_apply_refuses_while_institutions_need_seed(db):
    cat = _catalog([DU])
    with pytest.raises(ValueError, match="needs seed"):
        apply_plan(db, cat)
    assert db.scalars(select(AdmissionCycle)).all() == []


# ---------------------------------------------------------------- the real catalog


def test_real_catalog_against_seeded_registry(db):
    cat = load_catalog(DEFAULT_CATALOG)
    assert len(cat.institutions) == 27 and {i.session for i in cat.institutions} == {"2026-27"}
    seed_registry(db)
    plan = build_plan(cat, load_snapshot(db))
    assert plan.needs_seed == []  # every catalog institution exists once seed.yaml is loaded
    mapped = {m.catalog_slug: m.db_slug for m in plan.mappings}
    assert mapped["medical_dental"] == "medical" and mapped["agri_gst"] == "agri"
    assert sum(1 for m in plan.mappings if m.method == "exact") == 25
    assert len(plan.cycle_creates) == 27
    apply_plan(db, cat)
    db.commit()
    assert build_plan(cat, load_snapshot(db)).counts()["operations"] == 0
