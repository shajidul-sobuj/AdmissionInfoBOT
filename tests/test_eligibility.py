import json

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session
from typer.testing import CliRunner

from admission_bot.cli import app
from admission_bot.db.models import AdmissionCycle, Base, Institution, Unit
from admission_bot.db.session import make_engine
from admission_bot.registry.eligibility import RuleSet, apply_rules, load_rules, plan_rules, review_table
from admission_bot.registry.loader import seed_registry

RULE = {"label": "বিজ্ঞান (A)", "unit_codes": ["A"], "groups": ["science"], "other_groups": "no", "total": 8.0}


def ruleset(text="মোট GPA ৮.০০", **kw) -> RuleSet:
    return RuleSet.model_validate({"version": 1, "source_text": text, "units": [RULE], **kw})


def add_cycle(db: Session, slug="xu", text="মোট GPA ৮.০০", pattern=None) -> AdmissionCycle:
    inst = Institution(slug=slug, name_bn="এক্স", name_en="X", category="public")
    db.add(inst)
    db.flush()
    cycle = AdmissionCycle(
        institution_id=inst.id, session="2026-27", active=True, eligibility_bn=text, exam_pattern_bn=pattern
    )
    db.add(cycle)
    db.flush()
    db.add(Unit(cycle_id=cycle.id, code="A", name_bn="বিজ্ঞান"))
    db.commit()
    return cycle


def test_every_shipped_rule_parses(db):
    seed_registry(db)
    known = set(db.scalars(select(Institution.slug)))
    rules = load_rules()
    assert len(rules) == 27
    assert set(rules) <= known
    for slug, rs in rules.items():
        assert rs.source_text.strip(), slug
        assert rs.units, slug
        for u in rs.units:
            assert u.groups or u.other_groups == "maybe", (slug, u.label)
    assert rules["nursing"].merit is None
    assert (rules["medical"].merit.ssc, rules["medical"].merit.hsc) == (8, 12)


@pytest.mark.parametrize("bad", [{"groups": ["arts"]}, {"other_groups": "yes"}, {"total": 11}, {"extra": 1}])
def test_bad_rule_is_rejected(bad):
    with pytest.raises(ValueError):
        RuleSet.model_validate({"version": 1, "source_text": "x", "units": [{**RULE, **bad}]})


def test_apply_writes_then_second_run_is_same(db):
    cycle = add_cycle(db)
    assert [r.status for r in apply_rules(db, {"xu": ruleset()})] == ["write"]
    db.commit()
    db.refresh(cycle)
    assert cycle.eligibility_rules["source_text"] == "মোট GPA ৮.০০"
    assert cycle.eligibility_rules["units"][0]["total_hi"] is None
    assert [r.status for r in plan_rules(db, {"xu": ruleset()})] == ["same"]


def test_nfc_variants_of_ya_match(db):
    add_cycle(db, text="ন\u09df")
    assert plan_rules(db, {"xu": ruleset("ন\u09af\u09bc ")})[0].status == "write"


@pytest.mark.parametrize(
    ("rules", "status"),
    [
        ({"xu": ruleset("অন্য কথা")}, "text_differs"),
        (
            {"xu": ruleset(merit={"ssc": 1, "hsc": 1, "exam_max": 80, "source_text": "অন্য"})},
            "merit_text_differs",
        ),
        ({"nope": ruleset()}, "unknown_slug"),
    ],
)
def test_mismatch_is_reported_and_not_written(db, rules, status):
    cycle = add_cycle(db, pattern="MCQ ৮০")
    assert [r.status for r in apply_rules(db, rules)] == [status]
    assert cycle.eligibility_rules is None


def test_unknown_unit_code_is_reported_and_not_written(db):
    cycle = add_cycle(db)
    rs = ruleset()
    rs.units[0].unit_codes = ["Z"]
    assert plan_rules(db, {"xu": rs})[0].status == "unknown_unit_code"
    apply_rules(db, {"xu": rs})
    assert cycle.eligibility_rules is None


def test_review_table_escapes_pipes_and_names_assumptions(db):
    add_cycle(db, text="ক | খ")
    rs = ruleset("ক | খ")
    rs.units[0].other_groups = "maybe"
    table = review_table(plan_rules(db, {"xu": rs}))
    assert "ক \\| খ" in table
    assert "অন্য বিভাগ" in table


def test_cli_dry_run_writes_nothing_and_apply_writes(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path}/e.db"
    monkeypatch.setenv("DATABASE_URL", url)
    engine = make_engine(url)
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        cycle_id = add_cycle(s).id
    path = tmp_path / "rules.json"
    path.write_text(json.dumps({"xu": ruleset().model_dump()}, ensure_ascii=False), encoding="utf-8")
    args = ["import-eligibility", "--path", str(path)]

    res = CliRunner().invoke(app, [*args, "--table", str(tmp_path / "t.md")])
    assert res.exit_code == 0, res.output
    assert "Dry run" in res.output
    assert "এক্স" in (tmp_path / "t.md").read_text(encoding="utf-8")
    with Session(engine) as s:
        assert s.get(AdmissionCycle, cycle_id).eligibility_rules is None

    assert CliRunner().invoke(app, [*args, "--apply"]).exit_code == 0
    with Session(engine) as s:
        assert s.get(AdmissionCycle, cycle_id).eligibility_rules["version"] == 1
    engine.dispose()


def test_a_total_range_needs_its_lower_end():
    with pytest.raises(ValueError, match="total_hi needs total"):
        ruleset(units=[{**RULE, "total": None, "total_hi": 8.0}])


def test_ru_screening_applies_to_every_unit():
    assert all(u.condition for u in load_rules()["ru"].units)
