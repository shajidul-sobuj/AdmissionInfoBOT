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
    APPLICATION_TYPES,
    MAX_TELEGRAM_LEN,
    _fit_escaped,
    _join,
    _safe_http_href,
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
REMINDER_HEADER = "🔔 <b>রিমাইন্ডার</b> ⚠️\n" + "﹏" * 12
APPLY_LINK = "⿻ আবেদন লিংকঃ"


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

    def apply_row(self) -> str:
        """The line with the address written out below it, for the application lists."""
        link = _safe_http_href(self.official_url)
        return f"{self.line()}\n{APPLY_LINK} {link}" if link else self.line()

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


def _render_deadline(entry: Entry, today: date, footer: str) -> str:
    """The only news of the day: one sentence, then the address."""
    days = (entry.day - today).days
    at = _safe_time(entry.event.time_text)
    at = f" {html_escape(at)}" + ("য়" if at.endswith("টা") else "") if at else ""
    if days == DEADLINE_WARNING_DAYS:
        when = f"{day_bn(entry.day)}{at}, আর {to_bn_digits(days)} দিন বাকি"
    else:
        when = ("আজ" if days == 0 else "আগামীকাল") + at
    subject = genitive(plain_name(entry.institution))
    if entry.unit_text:
        subject = f"{subject} {genitive(entry.unit_text)}"
    link = _safe_http_href(entry.official_url)
    return _join(
        [
            REMINDER_HEADER,
            f"<b>{html_escape(subject)} আবেদন\nশেষ হচ্ছে {when}।</b>",
            f"{APPLY_LINK}\n{link}" if link else "",
            footer,
        ]
    )


def render_daily(entries: list[Entry], today: date, footer: str = "") -> str:
    if len(entries) == 1 and entries[0].closes:
        return _render_deadline(entries[0], today, footer)
    several = len({e.institution.id for e in entries}) > 1  # one institution: its links are below the list
    blocks = []
    for offset, when in ((0, "আজ"), (1, "আগামীকাল"), (DEADLINE_WARNING_DAYS, "")):
        for kind, (_, heading) in SECTIONS.items():
            day = today + timedelta(days=offset)
            found = [e for e in entries if e.day == day and e.event.event_type == kind]
            if not found:
                continue
            if several and kind in APPLICATION_TYPES:
                rows = [f"• {e.apply_row()}" for e in found]
                rows = [f"{row}\n" for row in rows[:-1]] + rows[-1:]  # an empty line between two addresses
            else:
                rows = [f"• {e.line(linked=several)}" for e in found]
            if when:
                title = heading.format(when=when)
            else:
                title = f"⏳ আর {to_bn_digits(offset)} দিন: আবেদনের শেষ দিন {day_bn(day)}"
            blocks.append((title, rows))
    return _fit(blocks, header=REMINDER_HEADER, footer=footer)


NO_NEGATIVE = re.compile(r"(নেই|প্রযোজ্য নয়)(\s|\(|।|$)")


MAX_PATTERN_LEN = 300
UNIT_RULE = re.compile(r"^([A-Z]\d?(?:\s*(?:,|ও)\s*[A-Z]\d?)*) ইউনিট:\s*", re.ASCII)
SUBJECT = re.compile(r"\S.*\s[০-৯]+$")  # "গণিত ২০"


def _pattern_lines(pattern: str, units: list[str]) -> str:
    """The exam rules, one per line, without those of units that do not sit this exam."""
    lines: list[str] = []
    for sentence in filter(None, (part.strip() for part in _fit_raw(pattern).split("।"))):
        if (rule := UNIT_RULE.match(sentence)) and units:
            if not set(re.findall(r"[A-Z]\d?", rule[1])) & set(units):
                continue
            sentence = sentence[rule.end() :]
        head, _, tail = sentence.partition(": ")
        subjects = tail.split(", ")
        if len(subjects) > 2 and all(SUBJECT.match(s) for s in subjects):
            lines += [f"• {html_escape(head)}", *(f"   ◦ {html_escape(s)}" for s in subjects)]
        else:
            lines.append(f"• {html_escape(sentence)}")
    return "\n".join(lines)


def _fit_raw(text: str) -> str:
    return text if len(text) <= MAX_PATTERN_LEN else text[: MAX_PATTERN_LEN - 1].rstrip() + "…"


def render_exam_eve(entry: Entry, footer: str = "") -> str:
    cycle, inst = entry.cycle, entry.institution
    subject = genitive(plain_name(inst))
    if entry.unit_text:
        subject = f"{subject} {genitive(entry.unit_text)}"
    at = _safe_time(entry.event.time_text)
    day = [f"🗓 {WEEKDAYS_BN[entry.day.weekday()]}, {day_bn(entry.day)}"]
    if at:
        day.append(f"⏰ {html_escape(at)}")
    if entry.event.end_date and entry.event.end_date != entry.day:
        day.append(f"📆 চলবে {day_bn(entry.event.end_date)} পর্যন্ত")
    # The merit formula after the bullet does not help the night before.
    # The date may come from a notice while these rules were typed in and never checked.
    checked = cycle.facts_url is not None
    rules = negative = ""
    pattern = (cycle.exam_pattern_bn or "").split("•")[0].strip()
    if checked and (lines := _pattern_lines(pattern, entry.units)):
        rules = f"✍️ <b>মানবণ্টন</b>\n{lines}"
    if checked and (raw := (cycle.negative_marking_bn or "").strip()):
        none = NO_NEGATIVE.match(raw)
        negative = "➖ নেগেটিভ মার্কিং" + (" নেই" if none else f": {_fit_escaped(raw, 200)}")
    return _join(
        [
            REMINDER_HEADER,
            f"📝 <b>আগামীকাল {html_escape(subject)} ভর্তি পরীক্ষা</b>",
            "\n".join(day),
            rules,
            negative,
            "🎒 সাথে নাও প্রবেশপত্র আর কলম। কেন্দ্রে একটু আগেই পৌঁছে যেও।",
            footer,
        ]
    )


def _calendar_links(entries: list[Entry], site: str | None) -> str:
    """One institution: its own next step. Several: the full routine."""
    if len({e.institution.id for e in entries}) != 1:
        return site_line(f"{site.rstrip('/')}/timeline" if site else None, "পুরো রুটিন দেখো")
    kinds = {e.event.event_type for e in entries}
    if len(entries) == 1 and entries[0].closes:  # its address is written out in the post itself
        return site_line(f"{site.rstrip('/')}/u/{entries[0].institution.slug}" if site else None)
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
