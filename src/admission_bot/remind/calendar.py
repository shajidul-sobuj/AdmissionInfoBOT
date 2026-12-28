"""Posts made from the checked dates in the database, without AI.

- weekly: Saturday morning, every exam and deadline of the coming week;
- daily: each morning, what happens today and tomorrow, and deadlines three days away;
- exam eve: the evening before each exam, with its time and rules.
"""

import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from sqlalchemy import case, exists, func, or_, select
from sqlalchemy.orm import Session

from admission_bot.config import QUIET_FROM, Settings
from admission_bot.db.models import AdmissionCycle, AppSetting, Change, Institution, Post, TimelineEvent, Unit
from admission_bot.edit.compose import (
    MAX_TELEGRAM_LEN,
    _fit_escaped,
    _join,
    _safe_time,
    _safe_unit,
    _unit_phrase,
    anchors,
    channel_footer,
    genitive,
    link_lines,
    plain_name,
    site_line,
)
from admission_bot.edit.editor import _trusted_url
from admission_bot.text import BN_MONTHS, html_escape, to_bn_digits

VERIFIED_STATES = ("official", "admin_approved")
WEEKLY_WEEKDAY, WEEKLY_HOUR = 5, 9  # Saturday
DAILY_HOUR, EVE_HOUR = 8, 19
MORNING_ENDS = 18  # a morning post that could not go out by then is skipped
DEADLINE_WARNING_DAYS = 3
WEEKDAYS_BN = ["সোমবার", "মঙ্গলবার", "বুধবার", "বৃহস্পতিবার", "শুক্রবার", "শনিবার", "রবিবার"]

# Event type -> (weekly heading, daily heading). The order is the order in a post.
SECTIONS = {
    "application_deadline": ("⏰ আবেদনের শেষ দিন", "⏰ {when} আবেদনের শেষ দিন"),
    "exam": ("📝 পরীক্ষা", "📝 {when} পরীক্ষা"),
    "admit_card": ("🪪 প্রবেশপত্র দেওয়া শুরু", "🪪 {when} থেকে প্রবেশপত্র"),
    "result": ("📊 ফলাফল", "📊 {when} ফল প্রকাশের কথা"),
    "application_start": ("🖇 আবেদন শুরু", "🖇 {when} থেকে আবেদন শুরু"),
}


@dataclass
class Entry:
    """One line of a calendar: an institution's event on one day, its units together."""

    event: TimelineEvent
    cycle: AdmissionCycle
    institution: Institution
    units: list[str] = field(default_factory=list)
    event_ids: list[int] = field(default_factory=list)

    @property
    def closes(self) -> bool:
        return self.event.event_type == "application_deadline"

    @property
    def day(self) -> date:
        """The day to announce: a deadline written as a range closes at its end."""
        return (self.event.end_date if self.closes else None) or self.event.date

    @property
    def unit_text(self) -> str:
        codes = [u for u in self.units if _unit_phrase(u) != u]  # "A" -> "A ইউনিট"
        names = [u for u in self.units if u not in codes]
        return ", ".join([*names, *([f"{', '.join(codes)} ইউনিট"] if codes else [])])

    def line(self, *, linked: bool = False) -> str:
        """`linked`: the name opens the official page for this event."""
        parts = [self.unit_text, _safe_time(self.event.time_text)]
        if self.event.end_date and self.event.end_date != self.day:  # never true for a deadline
            parts.append(f"চলবে {day_bn(self.event.end_date)} পর্যন্ত")
        name = plain_name(self.institution)
        first = anchors([(name, self.official_url)]) if linked else ""
        return ", ".join([first or html_escape(name), *(html_escape(p) for p in parts if p)])

    @property
    def official_url(self) -> str | None:
        column = {"exam": "admit_url", "admit_card": "admit_url", "result": "result_url"}
        url = getattr(self.cycle, column.get(self.event.event_type, "apply_url"))
        return _trusted_url(url, self.institution) or self.institution.official_url


def day_bn(d: date) -> str:
    return f"{to_bn_digits(d.day)} {BN_MONTHS[d.month - 1]}"


def upcoming(session: Session, first: date, last: date, skip: set[int] = frozenset()) -> list[Entry]:
    """Checked events between the two days. One with a date change waiting is left out, as are `skip` ids."""
    day = case(
        (
            TimelineEvent.event_type == "application_deadline",
            func.coalesce(TimelineEvent.end_date, TimelineEvent.date),
        ),
        else_=TimelineEvent.date,
    )
    waiting = exists().where(
        Change.entity == "timeline_event",
        Change.entity_id == TimelineEvent.id,
        Change.field.in_(("date", "end_date")),
        Change.status == "pending",
    )
    rows = session.execute(
        select(TimelineEvent, AdmissionCycle, Institution, Unit)
        .join(AdmissionCycle, AdmissionCycle.id == TimelineEvent.cycle_id)
        .join(Institution, Institution.id == AdmissionCycle.institution_id)
        .outerjoin(Unit, Unit.id == TimelineEvent.unit_id)
        .where(
            TimelineEvent.verification.in_(VERIFIED_STATES),
            TimelineEvent.event_type.in_(SECTIONS),
            day.between(first, last),
            AdmissionCycle.active.is_(True),
            # Typed in from another site and never compared with the official notice: not for the channel.
            or_(TimelineEvent.document_id.is_not(None), AdmissionCycle.facts_url.is_not(None)),
            ~waiting,
        )
        .order_by(day, Institution.popularity_tier, Institution.id, TimelineEvent.id)
    ).all()
    entries: dict[tuple, Entry] = {}
    for ev, cycle, inst, unit in rows:
        if ev.id in skip:
            continue
        key = (cycle.id, ev.event_type, ev.date, ev.end_date, ev.time_text)
        entry = entries.setdefault(key, Entry(ev, cycle, inst))
        entry.event_ids.append(ev.id)
        code = _safe_unit(unit.code) if unit else ""
        if code and code not in entry.units:
            entry.units.append(code)
    return list(entries.values())


def _fit(blocks: list[tuple[str, list[str]]], *, header: str = "", footer: str = "") -> str:
    """Titled lists joined into one message; whole lines that would not fit are counted instead."""
    budget = MAX_TELEGRAM_LEN - len(header) - len(footer) - 40  # room for the "more" line and gaps
    left = sum(len(rows) for _, rows in blocks)
    parts: list[str] = [header]
    for title, rows in blocks:
        lines = [f"<b>{title}</b>"]
        budget -= len(lines[0]) + 2
        for row in rows:
            budget -= len(row) + 1
            if budget < 0:
                break
            lines.append(row)
            left -= 1
        if len(lines) > 1:
            parts.append("\n".join(lines))
        if budget < 0:
            break
    return _join([*parts, f"… আরও {to_bn_digits(left)}টি" if left else "", footer])


def render_weekly(entries: list[Entry], footer: str = "") -> str:
    counts = {t: sum(e.event.event_type == t for e in entries) for t in SECTIONS}
    news = [
        f"{to_bn_digits(n)}টি {label}"
        for n, label in ((counts["exam"], "পরীক্ষা"), (counts["application_deadline"], "আবেদনের শেষ দিন"))
        if n
    ]
    header = f"📅 <b>এই সপ্তাহে {' ও '.join(news)}</b>" if news else "📅 <b>এই সপ্তাহের ভর্তি ক্যালেন্ডার</b>"
    blocks = []
    for kind in sorted(SECTIONS, key=lambda k: k != "exam"):  # exams first: they are what the week is about
        rows = [f"{day_bn(e.day)}: {e.line()}" for e in entries if e.event.event_type == kind]
        if rows:
            blocks.append((SECTIONS[kind][0], rows))
    return _fit(blocks, header=header, footer=footer)


def render_daily(entries: list[Entry], today: date, footer: str = "") -> str:
    several = len({e.institution.id for e in entries}) > 1  # one institution: its links are below the list
    blocks = []
    for offset, when in ((0, "আজ"), (1, "আগামীকাল"), (DEADLINE_WARNING_DAYS, "")):
        for kind, (_, heading) in SECTIONS.items():
            day = today + timedelta(days=offset)
            rows = [
                f"• {e.line(linked=several)}" for e in entries if e.day == day and e.event.event_type == kind
            ]
            if not rows:
                continue
            if when:
                title = heading.format(when=when)
            else:
                title = f"⏳ আর {to_bn_digits(offset)} দিন: আবেদনের শেষ দিন {day_bn(day)}"
            blocks.append((title, rows))
    return _fit(blocks, footer=footer)


NO_NEGATIVE = re.compile(r"(নেই|প্রযোজ্য নয়)(\s|\(|।|$)")


def render_exam_eve(entry: Entry, footer: str = "") -> str:
    cycle, inst = entry.cycle, entry.institution
    subject = genitive(plain_name(inst))
    if entry.unit_text:
        subject = f"{subject} {genitive(entry.unit_text)}"
    when = [WEEKDAYS_BN[entry.day.weekday()], day_bn(entry.day), _safe_time(entry.event.time_text)]
    facts = [f"🗓 {html_escape(', '.join(w for w in when if w))}"]
    if entry.event.end_date and entry.event.end_date != entry.day:
        facts.append(f"📆 চলবে {day_bn(entry.event.end_date)} পর্যন্ত")
    # The merit formula after the bullet does not help the night before.
    # The date may come from a notice while these rules were typed in and never checked.
    checked = cycle.facts_url is not None
    if checked and (pattern := (cycle.exam_pattern_bn or "").split("•")[0].strip()):
        facts.append(f"✍️ {_fit_escaped(pattern, 300)}")
    if checked and (negative := (cycle.negative_marking_bn or "").strip()):
        none = NO_NEGATIVE.match(negative)
        facts.append("➖ নেগেটিভ মার্কিং" + (" নেই" if none else f": {_fit_escaped(negative, 200)}"))
    return _join(
        [
            f"📝 <b>আগামীকাল {html_escape(subject)} ভর্তি পরীক্ষা</b>",
            "\n".join(facts),
            "🎒 সাথে নাও প্রবেশপত্র আর কলম। কেন্দ্রে একটু আগেই পৌঁছে যেও।",
            footer,
        ]
    )


def _calendar_links(entries: list[Entry], site: str | None) -> str:
    """One institution: its own next step. Several: the full routine."""
    if len({e.institution.id for e in entries}) != 1:
        return site_line(f"{site.rstrip('/')}/timeline" if site else None, "পুরো রুটিন দেখো")
    kinds = {e.event.event_type for e in entries}
    cycle, inst = entries[0].cycle, entries[0].institution
    items: list[tuple[str, str | None]] = []
    if kinds & {"application_deadline", "application_start"}:
        items.append(("আবেদন করো", _trusted_url(cycle.apply_url, inst)))
    if kinds & {"exam", "admit_card"}:
        items.append(("প্রবেশপত্র নামাও", _trusted_url(cycle.admit_url, inst)))
    if "result" in kinds:
        items.append(("ফলাফল দেখো", _trusted_url(cycle.result_url, inst)))
    return link_lines(items, inst, site, portal=_trusted_url(cycle.apply_url, inst))


def create_calendar(session: Session, settings: Settings, now_utc: datetime) -> int:
    """Schedule the calendar posts that are due and not made yet. Returns how many."""
    now = now_utc.astimezone(settings.tz)
    today = now.date()
    channel = channel_footer(settings.channel_name, settings.channel_link)
    made = 0

    def footer(entries: list[Entry]) -> str:
        return _join([_calendar_links(entries, settings.public_site_url), channel])

    def add(keys: list[str], text: str, entries: list[Entry], priority: str) -> None:
        nonlocal made
        session.add(
            Post(
                kind="reminder",
                text=text,
                status="scheduled",
                priority_level=priority,
                timeline_event_id=entries[0].event.id if len(entries) == 1 else None,
                scheduled_for=now_utc,
                decided_by="auto",
            )
        )
        session.add_all(AppSetting(key=key, value=now_utc.isoformat()) for key in keys)
        made += 1

    def due(key: str, start: int, end: int) -> bool:
        return time(start) <= now.time() < time(end) and session.get(AppSetting, key) is None

    key = f"calendar:daily:{today.isoformat()}"
    if due(key, DAILY_HOUR, MORNING_ENDS):
        warned = today + timedelta(days=DEADLINE_WARNING_DAYS)
        entries = upcoming(session, today, today + timedelta(days=1))
        entries += [e for e in upcoming(session, warned, warned) if e.closes]
        if entries:
            add([key], render_daily(entries, today, footer(entries)), entries, "urgent")

    key = f"calendar:weekly:{today.isoformat()}"
    if today.weekday() == WEEKLY_WEEKDAY and due(key, WEEKLY_HOUR, MORNING_ENDS):
        entries = upcoming(session, today, today + timedelta(days=6))
        if entries:
            add([key], render_weekly(entries, footer(entries)), entries, "normal")

    tomorrow = today + timedelta(days=1)
    if EVE_HOUR <= now.hour < QUIET_FROM:
        # One key per event, not per post: the units in a post can change between two runs.
        prefix, suffix = "calendar:eve:", f":{tomorrow.isoformat()}"
        done = session.scalars(select(AppSetting.key).where(AppSetting.key.like(f"{prefix}%{suffix}"))).all()
        announced = {int(k.removeprefix(prefix).removesuffix(suffix)) for k in done}
        for entry in upcoming(session, tomorrow, tomorrow, skip=announced):
            if entry.event.event_type != "exam":
                continue
            add(
                [f"{prefix}{i}{suffix}" for i in entry.event_ids],
                render_exam_eve(entry, footer([entry])),
                [entry],
                "urgent",
            )
    return made
