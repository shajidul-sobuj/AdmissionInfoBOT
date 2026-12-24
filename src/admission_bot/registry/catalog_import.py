"""One-time import of the hand-verified 2026-27 admission catalog.

`build_plan` is pure: it compares the catalog with a `Snapshot` of the database and returns a `Plan`
(creates, fills, conflicts, skips) without touching anything. `apply_plan` re-plans against the live
session and executes the result through the ORM, so the TimelineEvent hook sets unit_key/key_date.

Rules: a cycle field is filled only when the database value is empty; a different non-empty value is a
conflict and is left alone. Free text that cannot be read as a date is skipped, never guessed.
Institutions missing from the database are never inserted here (they belong in seed.yaml).
"""

import json
import re
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from admission_bot.db.models import AdmissionCycle, Institution, TimelineEvent, Unit
from admission_bot.edit.editor import SINGLE_INSTANCE_EVENT_TYPES
from admission_bot.text import BN_MONTH_VARIANTS, EN_MONTHS
from admission_bot.text import normalize as _text_normalize

_COMPOSED = {"\u09df": "\u09af\u09bc", "\u09dc": "\u09a1\u09bc", "\u09dd": "\u09a2\u09bc"}


def normalize(s: str) -> str:
    """text.normalize plus one spelling of য়/ড়/ঢ় (precomposed and two-code-point forms both occur)."""
    out = _text_normalize(s)
    for composed, split in _COMPOSED.items():
        out = out.replace(composed, split)
    return out


DEFAULT_CATALOG = Path(__file__).with_name("catalog_2026_27.json")
SESSION = "2026-27"
# Noon, not midnight: the same calendar date in Dhaka and in UTC.
VERIFIED_AT = datetime(2026, 12, 24, 12, 0, tzinfo=ZoneInfo("Asia/Dhaka"))
MIN_ALIAS_OVERLAP = 2
QUIET_SKIPS = ("exists", "covered_by_unit_exams", "duplicate_of_core")  # counted, not listed

# catalog key -> AdmissionCycle column. calculator_bn has no column and is not imported.
CYCLE_FIELDS = {
    "apply_url": "apply_url",
    "admit_url": "admit_url",
    "result_url": "result_url",
    "application_fee": "application_fee_bn",
    "eligibility_bn": "eligibility_bn",
    "eligibility_rules": "eligibility_rules",
    "exam_pattern_bn": "exam_pattern_bn",
    "negative_marking_bn": "negative_marking_bn",
    "second_time_default": "second_time_bn",
    "exam_centers_bn": "exam_centers_bn",
}

# ---------------------------------------------------------------- catalog


@dataclass(frozen=True)
class CatalogInstitution:
    slug: str
    short: str
    name_bn: str
    aliases: tuple[str, ...]
    session: str
    raw: dict[str, Any]

    @property
    def tokens(self) -> set[str]:
        """Normalized strings that identify this institution in timetable names."""
        found = [self.slug, self.short, self.name_bn, *self.aliases]
        return {normalize(t) for t in found if t}


@dataclass(frozen=True)
class TimetableEntry:
    id: str
    slug: str
    name: str
    display: str
    dt_iso: str


@dataclass(frozen=True)
class Highlight:
    slug: str
    name: str
    period: str


@dataclass(frozen=True)
class PublishedResult:
    slug: str
    name: str
    status: str


@dataclass(frozen=True)
class Catalog:
    institutions: tuple[CatalogInstitution, ...]
    timetable: tuple[TimetableEntry, ...]
    highlights: tuple[Highlight, ...]
    results: tuple[PublishedResult, ...]

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Catalog":
        institutions = tuple(
            CatalogInstitution(
                slug=c["slug"],
                short=c.get("short") or "",
                name_bn=c.get("name_bn") or "",
                aliases=tuple(c.get("aliases") or ()),
                session=normalize(c["session"]).replace("–", "-"),
                raw=c,
            )
            for c in data["CORE_INSTITUTIONS"]
        )
        return cls(
            institutions=institutions,
            timetable=tuple(
                TimetableEntry(t["id"], t["slug"], t["name"], t.get("display", ""), t["dt_iso"])
                for t in data.get("TIMETABLE_SEED", ())
            ),
            highlights=tuple(
                Highlight(h["slug"], h["name"], h["period"]) for h in data.get("ADMIT_HIGHLIGHTS", ())
            ),
            results=tuple(
                PublishedResult(r["slug"], r["name"], r.get("status", ""))
                for r in data.get("PUBLISHED_RESULTS_SEED", ())
            ),
        )


def load_catalog(path: Path | str = DEFAULT_CATALOG) -> Catalog:
    return Catalog.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


# ---------------------------------------------------------------- free-text dates

_MONTHS: dict[str, int] = {}
for _m, _names in BN_MONTH_VARIANTS.items():
    for _n in _names:
        _MONTHS[normalize(_n)] = _m
for _i, _n in enumerate(EN_MONTHS, 1):
    _MONTHS[_n] = _i
    _MONTHS[_n[:3]] = _i
_PART = re.compile(r"^(\d{1,2})\s*([^\s\d]+)?\s*(\d{4})?$")
_OPEN_END = normalize("পরীক্ষার দিন")  # "until exam day": a start date with no end date
_TIME = re.compile(r"\b(\d{1,2}:\d{2}\s*[ap]m)\b", re.IGNORECASE)


def _parse_part(part: str) -> tuple[int, int | None, int | None] | None:
    m = _PART.match(part.strip())
    if not m:
        return None
    month = None
    if m.group(2):
        month = _MONTHS.get(m.group(2))
        if month is None:
            return None
    year = int(m.group(3)) if m.group(3) else None
    return int(m.group(1)), month, year


def _make_date(year: int | None, month: int | None, day: int) -> date | None:
    if year is None or month is None:
        return None
    try:
        return date(year, month, day)
    except ValueError:
        return None


def parse_date_range(text: str | None) -> tuple[date, date | None] | None:
    """Read a Bangla/English date, or a range of two, from free text; None when it is not exactly that.

    A first part may omit month and year (taken from the second part). A range ending in
    "পরীক্ষার দিন" yields only its start. A year is never guessed: no year, no date.
    """
    if not text:
        return None
    parts = [p.strip() for p in re.split(r"\s*[-–—]\s*", normalize(text))]
    if len(parts) > 2 or not parts[0]:
        return None
    first = _parse_part(parts[0])
    if first is None:
        return None
    day1, month1, year1 = first
    if len(parts) == 1:
        d = _make_date(year1, month1, day1)
        return (d, None) if d else None
    if parts[1] == _OPEN_END:
        d = _make_date(year1, month1, day1)
        return (d, None) if d else None
    second = _parse_part(parts[1])
    if second is None:
        return None
    day2, month2, year2 = second
    start = _make_date(year1 or year2, month1 or month2, day1)
    end = _make_date(year2, month2, day2)
    if start is None or end is None or start > end:
        return None
    return (start, None) if start == end else (start, end)


def _time_text(text: str | None) -> str | None:
    """The one clock time in `text` ("10:00 am"); None when there is none or several."""
    found = {_norm_time(t): t for t in _TIME.findall(text or "")}
    return next(iter(found.values())) if len(found) == 1 else None


def _no_year(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"\b\d{4}\b", "", normalize(text))).strip()


def _norm_time(t: str) -> str:
    return re.sub(r"^0", "", re.sub(r"\s+", " ", t.lower()).strip())


# ---------------------------------------------------------------- timetable names -> units


@dataclass(frozen=True)
class UnitRef:
    code: str
    name_bn: str | None


_PAREN_UNIT = re.compile(
    r"^(?P<pre>[^\s()]+)\s*\(\s*(?P<code>[A-Za-z][A-Za-z0-9]{0,5})\s*\)\s*(?:[-–—]\s*(?P<name>\S.*))?$"
)
_SPACED_UNIT = re.compile(r"^(?P<pre>\S+)\s+(?P<code>[A-Z][A-Z0-9]?)(?:\s+Unit)?$")


def derive_unit(name: str, tokens: set[str]) -> UnitRef | None:
    """Unit code (and Bangla name) from a timetable name, or None unless the pattern is unambiguous.

    Accepts "ঢাবি(C)- বাণিজ্য", "চবি (B1)", "BUP (FBS) - BBA", "SUST A", "MIST C Unit" where the
    one-word prefix names this institution (`tokens`).
    """
    text = name.strip()
    m = _PAREN_UNIT.match(text) or _SPACED_UNIT.match(text)
    if m is None or normalize(m.group("pre")) not in tokens:
        return None
    unit_name = m.groupdict().get("name")
    return UnitRef(m.group("code"), unit_name.strip() if unit_name else None)


# ---------------------------------------------------------------- snapshot of the database


@dataclass
class SnapInstitution:
    slug: str
    name_bn: str
    name_en: str
    short: str | None
    aliases: list[str]


@dataclass
class SnapCycle:
    id: int
    institution: str
    active: bool
    values: dict[str, Any]  # AdmissionCycle columns in CYCLE_FIELDS plus verified_at


@dataclass
class SnapEvent:
    cycle_id: int
    unit_id: int | None
    event_type: str
    date: date | None
    end_date: date | None
    verification: str


@dataclass
class Snapshot:
    institutions: dict[str, SnapInstitution] = field(default_factory=dict)
    cycles: dict[str, SnapCycle] = field(default_factory=dict)  # by institution slug, session SESSION
    units: dict[int, dict[str, int]] = field(default_factory=dict)  # cycle id -> code -> unit id
    events: dict[int, list[SnapEvent]] = field(default_factory=dict)  # cycle id -> events


def load_snapshot(session: Session) -> Snapshot:
    snap = Snapshot()
    by_id: dict[int, str] = {}
    for i in session.scalars(select(Institution)):
        by_id[i.id] = i.slug
        snap.institutions[i.slug] = SnapInstitution(
            i.slug, i.name_bn, i.name_en, i.short, list(i.aliases or [])
        )
    columns = [*CYCLE_FIELDS.values(), "verified_at"]
    for c in session.scalars(select(AdmissionCycle).where(AdmissionCycle.session == SESSION)):
        snap.cycles[by_id[c.institution_id]] = SnapCycle(
            c.id, by_id[c.institution_id], bool(c.active), {col: getattr(c, col) for col in columns}
        )
    cycle_ids = {c.id for c in snap.cycles.values()}
    for u in session.scalars(select(Unit)):
        if u.cycle_id in cycle_ids:
            snap.units.setdefault(u.cycle_id, {})[u.code] = u.id
    for e in session.scalars(select(TimelineEvent)):
        if e.cycle_id in cycle_ids:
            snap.events.setdefault(e.cycle_id, []).append(
                SnapEvent(e.cycle_id, e.unit_id, e.event_type, e.date, e.end_date, e.verification)
            )
    return snap


# ---------------------------------------------------------------- the plan


@dataclass
class SlugMapping:
    catalog_slug: str
    db_slug: str | None
    method: str  # exact | alias(n=..) | none


@dataclass
class CycleCreate:
    institution: str
    session: str
    active: bool
    fields: dict[str, Any]
    deferred: bool = False  # institution is not in the database yet (needs seed)


@dataclass
class CycleFill:
    institution: str
    session: str
    field: str
    value: Any


@dataclass
class UnitCreate:
    institution: str
    session: str
    code: str
    name_bn: str
    deferred: bool = False


@dataclass
class EventCreate:
    institution: str
    session: str
    unit_code: str | None
    event_type: str
    date: date
    end_date: date | None
    time_text: str | None
    deferred: bool = False
    verification: str = "admin_approved"


@dataclass
class Conflict:
    institution: str
    session: str
    scope: str  # cycle_field | event | cycle
    field: str
    db_value: Any
    catalog_value: Any
    unit_code: str | None = None
    note: str = ""


@dataclass
class Skip:
    institution: str
    scope: str
    item: str
    reason: str  # text | no_year | exists | no_unit_code | covered_by_unit_exams | duplicate | no_date | ...
    text: str = ""


@dataclass
class Plan:
    mappings: list[SlugMapping] = field(default_factory=list)
    needs_seed: list[str] = field(default_factory=list)
    cycle_creates: list[CycleCreate] = field(default_factory=list)
    cycle_fills: list[CycleFill] = field(default_factory=list)
    unit_creates: list[UnitCreate] = field(default_factory=list)
    event_creates: list[EventCreate] = field(default_factory=list)
    conflicts: list[Conflict] = field(default_factory=list)
    skips: list[Skip] = field(default_factory=list)

    def counts(self) -> dict[str, int]:

        def live(ops: list[Any]) -> int:
            return sum(1 for o in ops if not o.deferred)

        def deferred(ops: list[Any]) -> int:
            return sum(1 for o in ops if o.deferred)

        return {
            "cycles_to_create": live(self.cycle_creates),
            "cycle_fields_to_fill": len(self.cycle_fills),
            "units_to_create": live(self.unit_creates),
            "events_to_create": live(self.event_creates),
            "operations": live(self.cycle_creates)
            + len(self.cycle_fills)
            + live(self.unit_creates)
            + live(self.event_creates),
            "conflicts": len(self.conflicts),
            "skips": len(self.skips),
            "needs_seed": len(self.needs_seed),
            "deferred_cycles": deferred(self.cycle_creates),
            "deferred_units": deferred(self.unit_creates),
            "deferred_events": deferred(self.event_creates),
        }

    def to_dict(self) -> dict[str, Any]:
        return json.loads(json.dumps({"counts": self.counts(), **asdict(self)}, default=str))


# ---------------------------------------------------------------- institution matching


def match_institutions(catalog: Catalog, institutions: dict[str, SnapInstitution]) -> list[SlugMapping]:
    """Exact slug first; then the unique DB institution sharing at least two normalized aliases/names."""
    result: dict[str, SlugMapping] = {}
    claimed: set[str] = set()
    for ci in catalog.institutions:
        if ci.slug in institutions:
            result[ci.slug] = SlugMapping(ci.slug, ci.slug, "exact")
            claimed.add(ci.slug)
    for ci in catalog.institutions:
        if ci.slug in result:
            continue
        scores = []
        for db in institutions.values():
            if db.slug in claimed:
                continue
            db_tokens = {normalize(t) for t in [db.slug, db.short, db.name_bn, db.name_en, *db.aliases] if t}
            shared = ci.tokens & db_tokens
            if len(shared) >= MIN_ALIAS_OVERLAP:
                scores.append((len(shared), db.slug))
        scores.sort(reverse=True)
        if scores and (len(scores) == 1 or scores[0][0] > scores[1][0]):
            result[ci.slug] = SlugMapping(ci.slug, scores[0][1], f"alias(n={scores[0][0]})")
            claimed.add(scores[0][1])
        else:
            result[ci.slug] = SlugMapping(ci.slug, None, "none")
    return [result[ci.slug] for ci in catalog.institutions]


# ---------------------------------------------------------------- per-institution planning


@dataclass
class _Cand:
    unit: UnitRef | None
    event_type: str
    date: date
    end_date: date | None = None
    time_text: str | None = None
    origin: str = ""


def _empty(v: Any) -> bool:
    return v is None or (isinstance(v, str) and not v.strip()) or v == {}


def _same(a: Any, b: Any) -> bool:
    return (a.strip() == b.strip()) if isinstance(a, str) and isinstance(b, str) else a == b


def _iso(value: Any) -> date | None:
    try:
        return date.fromisoformat(value) if value else None
    except ValueError:
        return None


def _merge_times(a: str | None, b: str | None) -> str | None:
    if not a or not b or _norm_time(a) == _norm_time(b):
        return a or b
    return f"{a} / {b}"


class _Planner:
    def __init__(self, catalog: Catalog, snapshot: Snapshot) -> None:
        self.catalog = catalog
        self.snap = snapshot
        self.plan = Plan()

    # -- whole plan

    def run(self) -> Plan:
        plan = self.plan
        plan.mappings = match_institutions(self.catalog, self.snap.institutions)
        plan.needs_seed = [m.catalog_slug for m in plan.mappings if m.db_slug is None]
        by_slug = {m.catalog_slug: m for m in plan.mappings}
        for ci in self.catalog.institutions:
            target = by_slug[ci.slug].db_slug or ci.slug  # a deferred institution is planned under its slug
            self._institution(ci, target, deferred=by_slug[ci.slug].db_slug is None)
        known = {ci.slug for ci in self.catalog.institutions}
        for r in self.catalog.results:
            plan.skips.append(
                Skip(r.slug, "published_result", r.name, "no_date", f"{r.status} (status text, no date)")
            )
        for t in self.catalog.timetable:
            if t.slug not in known:
                plan.skips.append(Skip(t.slug, "timetable", t.name, "unknown_institution", t.name))
        return plan

    # -- one institution

    def _institution(self, ci: CatalogInstitution, slug: str, *, deferred: bool) -> None:
        plan = self.plan
        cycle = None if deferred else self.snap.cycles.get(slug)
        raw = ci.raw
        wanted = {
            col: raw[key] for key, col in CYCLE_FIELDS.items() if not _empty(raw.get(key))
        }  # fmt: skip
        verified = VERIFIED_AT.isoformat()
        if cycle is None:
            plan.cycle_creates.append(
                CycleCreate(slug, SESSION, True, {**wanted, "verified_at": verified}, deferred=deferred)
            )
        else:
            filled = False
            for col, value in wanted.items():
                current = cycle.values.get(col)
                if _empty(current):
                    plan.cycle_fills.append(CycleFill(slug, SESSION, col, value))
                    filled = True
                elif not _same(current, value):
                    plan.conflicts.append(Conflict(slug, SESSION, "cycle_field", col, current, value))
            if filled and _empty(cycle.values.get("verified_at")):
                plan.cycle_fills.append(CycleFill(slug, SESSION, "verified_at", verified))
            if not cycle.active:
                plan.conflicts.append(
                    Conflict(
                        slug, SESSION, "cycle", "active", False, True, note="cycle exists but is inactive"
                    )
                )
        self._events(ci, slug, cycle, deferred=deferred)

    def _candidates(self, ci: CatalogInstitution, slug: str) -> list[_Cand]:
        plan, raw = self.plan, ci.raw
        cands: list[_Cand] = []

        def add(unit, etype, d, end=None, time=None, origin=""):
            cands.append(_Cand(unit, etype, d, end, time, origin))

        for key, etype in (
            ("apply_start_iso", "application_start"),
            ("apply_deadline_iso", "application_deadline"),
        ):
            if raw.get(key):
                d = _iso(raw[key])
                if d:
                    add(None, etype, d, origin=key)
                else:
                    plan.skips.append(Skip(slug, etype, key, "text", str(raw[key])))

        exam_iso = _iso(raw.get("exam_date_iso"))
        if raw.get("exam_date_iso") and exam_iso is None:
            plan.skips.append(Skip(slug, "exam", "exam_date_iso", "text", str(raw["exam_date_iso"])))
        if exam_iso:
            span = parse_date_range(raw.get("exam_date"))
            end = span[1] if span and span[0] == exam_iso else None
            add(None, "exam", exam_iso, end, _time_text(raw.get("exam_date")), "exam_date")

        admit_text = raw.get("admit_card_date")
        self._dated(ci, slug, "admit_card", admit_text, "admit_card_date", cands)
        self._dated(ci, slug, "result", raw.get("result_date"), "result_date", cands)

        for t in (t for t in self.catalog.timetable if t.slug == ci.slug):
            when = datetime.fromisoformat(t.dt_iso)
            ref = derive_unit(t.name, ci.tokens)
            if ref is None and when.date() != exam_iso:
                # No derivable unit: writing it as an institution-wide locked exam would misstate
                # which units sit that day and block a later official institution-level date.
                plan.skips.append(
                    Skip(slug, "exam", t.name, "no_unit_code", f"{t.name}: not imported (no unit code)")
                )
                continue
            add(ref, "exam", when.date(), None, _time_text(t.display), f"timetable:{t.id}")

        for h in (h for h in self.catalog.highlights if h.slug == ci.slug):
            ref = derive_unit(h.name, ci.tokens)
            if admit_text and ref is None and _no_year(h.period) == _no_year(admit_text):
                # Same dates as the core field (which carries the year), already handled above.
                plan.skips.append(
                    Skip(slug, "admit_card", f"highlight:{h.name}", "duplicate_of_core", h.period)
                )
                continue
            self._dated(ci, slug, "admit_card", h.period, f"highlight:{h.name}", cands, unit=ref)
        return cands

    def _dated(self, ci, slug, etype, text, origin, cands, unit=None) -> None:
        if _empty(text):
            return
        span = parse_date_range(text)
        if span is None:
            self.plan.skips.append(Skip(slug, etype, origin, "text", str(text)))
            return
        cands.append(_Cand(unit, etype, span[0], span[1], None, origin))

    def _events(self, ci: CatalogInstitution, slug: str, cycle: SnapCycle | None, *, deferred: bool) -> None:
        plan = self.plan
        cands = self._candidates(ci, slug)
        db_units = self.snap.units.get(cycle.id, {}) if cycle else {}
        db_events = self.snap.events.get(cycle.id, []) if cycle else []

        # Merge candidates that describe the same (unit, type, date).
        merged: dict[tuple[str | None, str, date], _Cand] = {}
        for c in cands:
            key = (c.unit.code if c.unit else None, c.event_type, c.date)
            cur = merged.get(key)
            if cur is None:
                merged[key] = c
                continue
            cur.origin = f"{cur.origin}+{c.origin}"
            cur.end_date = cur.end_date or c.end_date
            cur.time_text = _merge_times(cur.time_text, c.time_text)
            if cur.unit and c.unit and cur.unit.name_bn != c.unit.name_bn:
                cur.unit = UnitRef(cur.unit.code, None)
            if cur.unit is None and c.unit is not None:
                cur.unit = c.unit

        # Institution-level exams duplicating a unit-level exam on the same date are not created.
        unit_exam_dates = {c.date for k, c in merged.items() if k[0] and k[1] == "exam"}
        unit_exam_dates |= {e.date for e in db_events if e.event_type == "exam" and e.unit_id and e.date}

        covered = {
            k
            for k, c in merged.items()
            if k[0] is None and k[1] == "exam" and k[2] in unit_exam_dates and c.origin == "exam_date"
        }  # core exam_date only; a timetable entry without a unit code is kept (and reported)
        # Single-instance types: two different catalog dates for one unit cannot both be right.
        dates_by_slot: dict[tuple[str | None, str], set[date]] = defaultdict(set)
        for key in merged:
            if key not in covered:
                dates_by_slot[(key[0], key[1])].add(key[2])

        created_units: set[str] = set()
        for (unit_code, etype, d), c in sorted(
            merged.items(), key=lambda kv: (kv[0][1], kv[0][2], kv[0][0] or "")
        ):
            label = f"{etype} {d.isoformat()}" + (f" unit {unit_code}" if unit_code else "")
            if (unit_code, etype, d) in covered:
                plan.skips.append(Skip(slug, etype, label, "covered_by_unit_exams", c.origin))
                continue
            if etype in SINGLE_INSTANCE_EVENT_TYPES and len(dates_by_slot[(unit_code, etype)]) > 1:
                others = sorted(x.isoformat() for x in dates_by_slot[(unit_code, etype)] if x != d)
                note = "catalog gives different dates for this single-instance event"
                plan.conflicts.append(
                    Conflict(
                        slug,
                        SESSION,
                        "event",
                        f"{etype}.date",
                        ", ".join(others),
                        d.isoformat(),
                        unit_code,
                        note,
                    )
                )
                continue
            unit_id = db_units.get(unit_code) if unit_code else None
            existing = [
                e for e in db_events if e.event_type == etype and e.unit_id == unit_id
            ] if (unit_code is None or unit_id is not None) else []  # fmt: skip
            same = [e for e in existing if e.date == d]
            if same:
                plan.skips.append(Skip(slug, etype, label, "exists", c.origin))
                prev = same[0].end_date
                if prev and c.end_date and prev != c.end_date:
                    plan.conflicts.append(
                        Conflict(slug, SESSION, "event", f"{etype}.end_date", prev.isoformat(),
                                 c.end_date.isoformat(), unit_code))  # fmt: skip
                continue
            if existing and etype in SINGLE_INSTANCE_EVENT_TYPES:
                db_dates = ", ".join(sorted(e.date.isoformat() if e.date else "none" for e in existing))
                plan.conflicts.append(
                    Conflict(slug, SESSION, "event", f"{etype}.date", db_dates, d.isoformat(), unit_code)
                )
                continue
            if unit_code and unit_id is None and unit_code not in created_units:
                created_units.add(unit_code)
                plan.unit_creates.append(
                    UnitCreate(slug, SESSION, unit_code, (c.unit.name_bn if c.unit else None) or unit_code,
                               deferred=deferred))  # fmt: skip
            plan.event_creates.append(
                EventCreate(slug, SESSION, unit_code, etype, d, c.end_date, c.time_text, deferred=deferred)
            )


def build_plan(catalog: Catalog, snapshot: Snapshot) -> Plan:
    return _Planner(catalog, snapshot).run()


# ---------------------------------------------------------------- apply


def apply_plan(session: Session, catalog: Catalog) -> Plan:
    """Re-plan against `session` and write the plan through the ORM. The caller commits or rolls back.

    Refuses (writes nothing) while any catalog institution is missing from the database.
    """
    plan = build_plan(catalog, load_snapshot(session))
    if plan.needs_seed:
        raise ValueError(f"needs seed: {', '.join(plan.needs_seed)}; run `admission-bot seed` first")
    institutions = {i.slug: i for i in session.scalars(select(Institution))}
    cycles: dict[str, AdmissionCycle] = {}

    def cycle_of(slug: str) -> AdmissionCycle:
        if slug not in cycles:
            cycles[slug] = session.scalars(
                select(AdmissionCycle).where(
                    AdmissionCycle.institution_id == institutions[slug].id, AdmissionCycle.session == SESSION
                )
            ).one()
        return cycles[slug]

    def column_value(col: str, value: Any) -> Any:
        return datetime.fromisoformat(value) if col == "verified_at" else value

    for cc in plan.cycle_creates:
        cyc = AdmissionCycle(
            institution_id=institutions[cc.institution].id, session=cc.session, active=cc.active
        )
        for col, value in cc.fields.items():
            setattr(cyc, col, column_value(col, value))
        session.add(cyc)
        cycles[cc.institution] = cyc
    for cf in plan.cycle_fills:
        setattr(cycle_of(cf.institution), cf.field, column_value(cf.field, cf.value))
    session.flush()

    units: dict[tuple[str, str], Unit] = {}
    for uc in plan.unit_creates:
        unit = Unit(cycle_id=cycle_of(uc.institution).id, code=uc.code, name_bn=uc.name_bn)
        session.add(unit)
        units[(uc.institution, uc.code)] = unit
    session.flush()

    for ec in plan.event_creates:
        cyc = cycle_of(ec.institution)
        unit = units.get((ec.institution, ec.unit_code)) if ec.unit_code else None
        if ec.unit_code and unit is None:
            unit = session.scalars(
                select(Unit).where(Unit.cycle_id == cyc.id, Unit.code == ec.unit_code)
            ).one()
        session.add(
            TimelineEvent(
                cycle_id=cyc.id,
                unit_id=unit.id if unit else None,
                event_type=ec.event_type,
                date=ec.date,
                end_date=ec.end_date,
                time_text=ec.time_text,
                verification=ec.verification,
            )
        )  # before_insert hook sets unit_key / key_date
    session.flush()
    return plan


# ---------------------------------------------------------------- report


def format_plan(plan: Plan) -> str:
    """Readable dry-run summary: counts, slug mappings, every conflict, every skip."""
    c = plan.counts()
    lines = [
        "Catalog import plan (session 2026-27)",
        f"  cycles to create:     {c['cycles_to_create']}",
        f"  cycle fields to fill: {c['cycle_fields_to_fill']}",
        f"  units to create:      {c['units_to_create']}",
        f"  events to create:     {c['events_to_create']}",
        f"  conflicts (not changed): {c['conflicts']}",
        f"  skips:                {c['skips']}",
        f"  needs seed:           {c['needs_seed']}"
        + (f"  ({', '.join(plan.needs_seed)}) -> run `admission-bot seed` first" if plan.needs_seed else ""),
    ]
    if plan.needs_seed:
        lines.append(
            f"  deferred until seeded: {c['deferred_cycles']} cycles, {c['deferred_units']} units, "
            f"{c['deferred_events']} events"
        )
    lines += ["", "Institution mapping (catalog slug -> database slug, method):"]
    lines += [
        f"  {m.catalog_slug:<14} -> {m.db_slug or '(needs seed)':<14} {m.method}" for m in plan.mappings
    ]
    lines += ["", f"Conflicts ({len(plan.conflicts)}):"] if plan.conflicts else ["", "Conflicts: none"]
    for x in plan.conflicts:
        where = f"{x.institution} {x.field}" + (f" [unit {x.unit_code}]" if x.unit_code else "")
        lines.append(
            f"  {where}: db={x.db_value!r} catalog={x.catalog_value!r}" + (f" ({x.note})" if x.note else "")
        )
    quiet = [s for s in plan.skips if s.reason in QUIET_SKIPS]
    loud = [s for s in plan.skips if s not in quiet]
    lines += ["", f"Skips ({len(plan.skips)}):"]
    for s in loud:
        lines.append(f"  {s.institution} {s.scope} {s.item}: {s.reason}" + (f" - {s.text}" if s.text else ""))
    for reason in QUIET_SKIPS:
        n = sum(1 for s in quiet if s.reason == reason)
        if n:
            lines.append(f"  ({n} more skipped: {reason})")
    return "\n".join(lines)
