"""Machine-readable admission minimums, restating each cycle's official `eligibility_bn` text.

The rules live in `eligibility_2026_27.json` and are written to `admission_cycles.eligibility_rules` only
when the live official text is still the text they were drafted from. The public site makes the same check,
so a changed notice switches the automatic answer off until the rules are redone.
"""

import json
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from admission_bot.db.models import AdmissionCycle, Institution, Unit

DEFAULT_RULES = Path(__file__).with_name("eligibility_2026_27.json")

Gpa = Annotated[float, Field(ge=1, le=5)]
Total = Annotated[float, Field(ge=2, le=10)]
Group = Literal["science", "humanities", "business"]
GROUP_BN = {"science": "বিজ্ঞান", "humanities": "মানবিক", "business": "ব্যবসায়"}
STATUS_BN = {
    "write": "লেখা হবে",
    "same": "আগেই আছে",
    "text_differs": "অফিসিয়াল লেখা বদলেছে, লেখা হবে না",
    "merit_text_differs": "মানবণ্টনের লেখা বদলেছে, লেখা হবে না",
    "unknown_slug": "ভার্সিটি বা সেশন পাওয়া যায়নি",
    "unknown_unit_code": "ইউনিট কোড মেলে না, লেখা হবে না",
}


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class UnitRule(_Strict):
    label: str
    unit_codes: list[str] = []
    groups: list[Group] = []
    other_groups: Literal["no", "maybe"] = "no"
    total: Total | None = None
    total_hi: Total | None = None
    each: Gpa | None = None
    ssc: Gpa | None = None
    hsc: Gpa | None = None
    condition: str | None = None

    @model_validator(mode="after")
    def _range_needs_a_start(self) -> Self:
        if self.total_hi is not None and self.total is None:
            raise ValueError("total_hi needs total")
        return self


class Merit(_Strict):
    ssc: float
    hsc: float
    exam_max: float
    source_text: str


class RuleSet(_Strict):
    version: Literal[1]
    source_text: str
    units: list[UnitRule]
    merit: Merit | None = None


@dataclass
class RuleRow:
    slug: str
    name: str
    status: str
    official: str
    rules: RuleSet
    cycle: AdmissionCycle | None = None


def load_rules(path: Path | str = DEFAULT_RULES) -> dict[str, RuleSet]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return {slug: RuleSet.model_validate(raw) for slug, raw in data.items()}


def _same_text(a: str | None, b: str | None) -> bool:
    def norm(s: str | None) -> str:
        return unicodedata.normalize("NFC", s or "").strip()

    return norm(a) == norm(b)


def plan_rules(session: Session, rules: dict[str, RuleSet]) -> list[RuleRow]:
    rows = []
    for slug, rs in rules.items():
        found = session.execute(
            select(Institution, AdmissionCycle)
            .join(AdmissionCycle, AdmissionCycle.institution_id == Institution.id)
            .where(Institution.slug == slug, AdmissionCycle.active)
            .order_by(AdmissionCycle.session.desc())
            .limit(1)
        ).first()
        if found is None:
            rows.append(RuleRow(slug, slug, "unknown_slug", "", rs))
            continue
        inst, cycle = found
        codes = set(session.scalars(select(Unit.code).where(Unit.cycle_id == cycle.id)))
        if not _same_text(cycle.eligibility_bn, rs.source_text):
            status = "text_differs"
        elif rs.merit and not _same_text(cycle.exam_pattern_bn, rs.merit.source_text):
            status = "merit_text_differs"
        elif {c for u in rs.units for c in u.unit_codes} - codes:
            status = "unknown_unit_code"
        elif cycle.eligibility_rules == rs.model_dump():
            status = "same"
        else:
            status = "write"
        rows.append(RuleRow(slug, inst.name_bn, status, cycle.eligibility_bn or "", rs, cycle))
    return rows


def apply_rules(session: Session, rules: dict[str, RuleSet]) -> list[RuleRow]:
    rows = plan_rules(session, rules)
    for row in rows:
        if row.status == "write" and row.cycle is not None:
            row.cycle.eligibility_rules = row.rules.model_dump()
    session.flush()
    return rows


def describe(u: UnitRule) -> str:
    who = "সব বিভাগ" if len(u.groups) == 3 else ", ".join(GROUP_BN[g] for g in u.groups)
    parts = [who or "বিভাগ লেখা নেই"]
    if u.total is not None:
        high = f" থেকে {u.total_hi:.2f}" if u.total_hi else ""
        parts.append(f"মোট {u.total:.2f}{high}")
    parts += [f"{name} {v:.2f}" for name, v in (("আলাদা", u.each), ("SSC", u.ssc), ("HSC", u.hsc)) if v]
    if u.condition:
        parts.append(f"শর্ত: {u.condition}")
    return f"{u.label}: " + "; ".join(parts)


def _assumptions(u: UnitRule) -> str | None:
    notes = []
    if u.other_groups == "maybe":
        notes.append("অন্য বিভাগ পারবে কি না লেখা নেই, তাই 'শর্ত আছে' দেখাবে")
    if len(u.unit_codes) > 1:
        notes.append("একই নিয়ম ধরা হয়েছে: " + ", ".join(u.unit_codes))
    return f"{u.label}: " + "; ".join(notes) if notes else None


def review_table(rows: list[RuleRow]) -> str:
    def cell(parts: list[str]) -> str:
        return "<br>".join(p.replace("|", "\\|").replace("\n", " ") for p in parts) or "নেই"

    out = [
        "| ভার্সিটি | অফিসিয়াল লেখা | সাজানো নিয়ম | যা ধরে নেওয়া হয়েছে | অবস্থা |",
        "|---|---|---|---|---|",
    ]
    for r in rows:
        rules = [describe(u) for u in r.rules.units]
        if m := r.rules.merit:
            rules.append(f"মেরিট: SSC×{m.ssc:g} + HSC×{m.hsc:g} + পরীক্ষা {m.exam_max:g}")
        assumed = [a for u in r.rules.units if (a := _assumptions(u))]
        cells = [cell([f"{r.name} ({r.slug})"]), cell([r.official]), cell(rules), cell(assumed)]
        out.append("| " + " | ".join([*cells, STATUS_BN[r.status]]) + " |")
    return "\n".join(out) + "\n"
