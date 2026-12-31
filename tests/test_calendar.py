"""Weekly, daily and exam-eve posts made from the checked dates in the database."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from admission_bot.config import Settings
from admission_bot.db.models import (
    AdmissionCycle,
    Change,
    Document,
    Institution,
    Post,
    Source,
    TimelineEvent,
    Unit,
)
from admission_bot.remind.calendar import upcoming
from admission_bot.remind.reminder import remind

DHAKA = ZoneInfo("Asia/Dhaka")
SETTINGS = Settings(_env_file=None, channel_name="", public_site_url="https://site.test")
DAY = date(2027, 1, 4)  # a Monday
HEAD = "🔔 <b>রিমাইন্ডার</b> ⚠️\n﹏﹏﹏﹏﹏﹏﹏﹏﹏﹏﹏﹏\n\n"


def at(hour: int, day: date = DAY, minute: int = 10) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=DHAKA)


def uni(db: Session, slug: str, name: str, **cycle) -> AdmissionCycle:
    inst = Institution(
        slug=slug, name_bn=name, name_en=slug, category="public", official_url=f"https://{slug}.ac.bd"
    )
    db.add(inst)
    db.flush()
    row = AdmissionCycle(
        **{
            "institution_id": inst.id,
            "session": "2026-27",
            "active": True,
            "facts_url": "https://x.ac.bd/n.pdf",
            **cycle,
        }
    )
    db.add(row)
    db.flush()
    return row


def event(db: Session, cycle: AdmissionCycle, kind: str, days: int, unit: str = "", **kw) -> TimelineEvent:
    unit_row = None
    if unit:
        unit_row = Unit(cycle_id=cycle.id, code=unit, name_bn=unit)
        db.add(unit_row)
        db.flush()
    ev = TimelineEvent(
        **{
            "cycle_id": cycle.id,
            "event_type": kind,
            "date": DAY + timedelta(days=days),
            "verification": "admin_approved",
            "unit_id": unit_row.id if unit_row else None,
            "unit_key": unit_row.id if unit_row else 0,
            **kw,
        }
    )
    db.add(ev)
    db.commit()
    return ev


def run(db: Session, now: datetime, **kw) -> list[Post]:
    before = set(db.scalars(select(Post.id)))
    remind(db, SETTINGS, now, **kw)
    return [p for p in db.scalars(select(Post).where(Post.kind == "reminder")) if p.id not in before]


def test_one_morning_post_for_today_tomorrow_and_three_days_away(db: Session):
    ru, bup, buet = uni(db, "ru", "রাবি"), uni(db, "bup", "বিইউপি"), uni(db, "buet", "বুয়েট")
    event(db, bup, "admit_card", 0)
    event(db, ru, "application_deadline", 1)
    event(db, bup, "application_deadline", 1, time_text="11:59 pm")
    event(db, buet, "application_deadline", 3)
    event(db, buet, "exam", 3)  # only deadlines are announced three days ahead
    event(db, ru, "exam", 2)
    assert run(db, at(7)) == []
    (post,) = run(db, at(8))
    assert post.text == (
        f"{HEAD}<b>🪪 আজ থেকে প্রবেশপত্র</b>\n"
        '• <a href="https://bup.ac.bd">বিইউপি</a>\n\n'
        "<b>⏰ আগামীকাল আবেদনের শেষ দিন</b>\n• রাবি\n⿻ আবেদন লিংকঃ https://ru.ac.bd\n\n"
        "• বিইউপি, রাত ১১:৫৯টা\n⿻ আবেদন লিংকঃ https://bup.ac.bd\n\n"
        "<b>⏳ আর ৩ দিন: আবেদনের শেষ দিন ৭ জানুয়ারি</b>\n• বুয়েট\n⿻ আবেদন লিংকঃ https://buet.ac.bd\n\n"
        '🌐 ওয়েবসাইট: <a href="https://site.test/timeline">পুরো রুটিন দেখো</a>'
    )
    assert post.status == "scheduled" and post.buttons is None
    assert run(db, at(8, minute=40)) == []  # once a day


def test_nothing_happening_means_no_morning_post(db: Session):
    event(db, uni(db, "ru", "রাবি"), "exam", 2)
    assert run(db, at(8)) == []


def test_a_morning_missed_by_the_bot_is_skipped(db: Session):
    event(db, uni(db, "ru", "রাবি"), "application_deadline", 0)
    assert run(db, at(18)) == []


def test_one_institution_gets_its_own_links(db: Session):
    cycle = uni(db, "ru", "রাবি", apply_url="https://apply.ru.ac.bd/")
    event(db, cycle, "application_deadline", 0)
    (post,) = run(db, at(8))
    assert post.text == (
        f"{HEAD}<b>রাবির আবেদন\nশেষ হচ্ছে আজ।</b>\n\n⿻ আবেদন লিংকঃ\nhttps://apply.ru.ac.bd/\n\n"
        '🌐 ওয়েবসাইট: <a href="https://site.test/u/ru">বিস্তারিত দেখো</a>'
    )


@pytest.mark.parametrize(
    ("days", "time_text", "ending"),
    [
        (0, "11:59 pm", "আজ রাত ১১:৫৯টায়।"),
        (1, "05:00 pm", "আগামীকাল বিকাল ৫টায়।"),
        (3, None, "৭ জানুয়ারি, আর ৩ দিন বাকি।"),
    ],
)
def test_a_single_deadline_is_one_sentence_with_its_closing_time(db: Session, days, time_text, ending):
    event(db, uni(db, "ru", "রাবি"), "application_deadline", days, time_text=time_text)
    (post,) = run(db, at(8))
    assert f"<b>রাবির আবেদন\nশেষ হচ্ছে {ending}</b>" in post.text


def test_units_on_the_same_day_share_a_line(db: Session):
    cycle = uni(db, "jnu", "জবি")
    for unit in ("A", "B", "চারুকলা"):
        event(db, cycle, "exam", 1, unit, time_text="10:00 am")
    (post,) = run(db, at(8))
    assert "• জবি, চারুকলা, A, B ইউনিট, সকাল ১০টা" in post.text


def test_week_calendar_on_saturday_morning(db: Session):
    saturday = DAY + timedelta(days=5)
    ru, bup = uni(db, "ru", "রাবি"), uni(db, "bup", "বিইউপি")
    event(db, bup, "application_deadline", 6)
    event(db, ru, "exam", 5 + 6, end_date=DAY + timedelta(days=14))
    event(db, ru, "exam", 5 + 7)  # next week
    assert run(db, at(9, DAY)) == []
    texts = [p.text for p in run(db, at(9, saturday)) if "সপ্তাহ" in p.text]
    assert texts == [
        "📅 <b>এই সপ্তাহে ১টি পরীক্ষা ও ১টি আবেদনের শেষ দিন</b>\n\n"
        "<b>📝 পরীক্ষা</b>\n১৫ জানুয়ারি: রাবি, চলবে ১৮ জানুয়ারি পর্যন্ত\n\n"
        "<b>⏰ আবেদনের শেষ দিন</b>\n১০ জানুয়ারি: বিইউপি\n\n"
        '🌐 ওয়েবসাইট: <a href="https://site.test/timeline">পুরো রুটিন দেখো</a>'
    ]


def test_exam_eve_has_time_rules_and_admit_link(db: Session):
    cycle = uni(
        db, "agri", "কৃষি গুচ্ছ", admit_url="https://agri.ac.bd/admit",
        exam_pattern_bn="MCQ ১০০ নম্বর (১ ঘণ্টা) • মেধাতালিকা: জিপিএ সহ", negative_marking_bn="নেই",
    )  # fmt: skip
    event(db, cycle, "exam", 1, time_text="11:00 am")
    assert run(db, at(18)) == []
    (post,) = run(db, at(19))
    assert post.text == (
        f"{HEAD}📝 <b>আগামীকাল কৃষি গুচ্ছের ভর্তি পরীক্ষা</b>\n\n"
        "🗓 মঙ্গলবার, ৫ জানুয়ারি\n⏰ সকাল ১১টা\n\n"
        "✍️ <b>মানবণ্টন</b>\n• MCQ ১০০ নম্বর (১ ঘণ্টা)\n\n➖ নেগেটিভ মার্কিং নেই\n\n"
        "🎒 সাথে নাও প্রবেশপত্র আর কলম। কেন্দ্রে একটু আগেই পৌঁছে যেও।\n\n"
        '🔗 অফিসিয়াল: <a href="https://agri.ac.bd/admit">প্রবেশপত্র নামাও</a>\n'
        '🌐 ওয়েবসাইট: <a href="https://site.test/u/agri">বিস্তারিত দেখো</a>'
    )
    assert run(db, at(20)) == []


def test_exam_eve_lists_the_subjects_one_per_line(db: Session):
    pattern = "MCQ ৫০০ নম্বর (৩ ঘণ্টা): গণিত ১৫০, রসায়ন ১৫০, ইংরেজি ৫০। একই প্রশ্ন।"
    event(db, uni(db, "kuet", "কুয়েট", exam_pattern_bn=pattern), "exam", 1)
    (post,) = run(db, at(19))
    subjects = "   ◦ গণিত ১৫০\n   ◦ রসায়ন ১৫০\n   ◦ ইংরেজি ৫০\n"
    assert f"• MCQ ৫০০ নম্বর (৩ ঘণ্টা)\n{subjects}• একই প্রশ্ন" in post.text


@pytest.mark.parametrize(
    ("unit", "shown", "hidden"), [("A", "MCQ ৭২", "ব্যবহারিক"), ("E", "ব্যবহারিক ৪৫", "MCQ ৭২")]
)
def test_exam_eve_leaves_out_the_rules_of_other_units(db: Session, unit, shown, hidden):
    pattern = "A, B, C, D ইউনিট: MCQ ৭২ নম্বর, সময় ১ ঘণ্টা। E ইউনিট: ব্যবহারিক ৪৫ + MCQ ২৭। সাথে SSC ১০ + HSC ১৮।"
    event(db, uni(db, "jnu", "জবি", exam_pattern_bn=pattern), "exam", 1, unit)
    (post,) = run(db, at(19))
    assert shown in post.text and hidden not in post.text and "সাথে SSC ১০" in post.text


def test_exam_eve_wording(db: Session):
    cycle = uni(db, "agri", "কৃষি গুচ্ছ ভর্তি", negative_marking_bn="নেই (লিখিত প্রধান)")
    event(db, cycle, "exam", 1)
    other = uni(db, "kuet", "কুয়েট", negative_marking_bn="প্রতি ভুলে ০.২৫ কর্তন")
    event(db, other, "exam", 1)
    first, second = run(db, at(19))
    assert "আগামীকাল কৃষি গুচ্ছের ভর্তি পরীক্ষা</b>" in first.text
    assert "➖ নেগেটিভ মার্কিং নেই\n" in first.text + "\n"
    assert "➖ নেগেটিভ মার্কিং: প্রতি ভুলে ০.২৫ কর্তন" in second.text


@pytest.mark.parametrize("why", ["unverified", "old cycle", "date change waiting"])
def test_doubtful_dates_are_left_out(db: Session, why):
    cycle = uni(db, "ru", "রাবি", active=why != "old cycle")
    ev = event(db, cycle, "exam", 1, verification="unverified" if why == "unverified" else "official")
    if why == "date change waiting":
        db.add(Change(entity="timeline_event", entity_id=ev.id, cycle_id=cycle.id, field="date",
                      old_value="x", new_value="y", status="pending"))  # fmt: skip
        db.commit()
    assert run(db, at(8)) + run(db, at(19)) == []


def test_unsafe_text_from_a_notice_is_not_repeated(db: Session):
    event(db, uni(db, "ru", "রাবি <b>"), "exam", 1, "@spam", time_text="কল করুন ০১৭১২-৩৪৫৬৭৮")
    text = run(db, at(8))[0].text + run(db, at(19))[0].text
    assert "spam" not in text and "০১৭১২" not in text and "রাবি &lt;b&gt;" in text


def test_a_test_run_uses_nothing_up(db: Session):
    event(db, uni(db, "ru", "রাবি"), "exam", 0)
    assert run(db, at(8), dry_run=True) == []
    assert len(run(db, at(8))) == 1


def test_a_deadline_with_a_range_closes_on_its_last_day(db: Session):
    event(db, uni(db, "du", "ঢাবি"), "application_deadline", 0, end_date=DAY + timedelta(days=15))
    assert run(db, at(8)) == []
    (post,) = run(db, at(8, DAY + timedelta(days=15)))
    assert "ঢাবির আবেদন\nশেষ হচ্ছে আজ।" in post.text and "চলবে" not in post.text


def test_exam_eve_is_not_repeated_when_the_group_changes(db: Session):
    cycle = uni(db, "ju", "জাবি")
    first, _ = event(db, cycle, "exam", 1, unit="A"), event(db, cycle, "exam", 1, unit="B")
    assert len(run(db, at(19))) == 1
    db.add(Change(entity="timeline_event", entity_id=first.id, cycle_id=cycle.id, field="date"))
    db.commit()
    assert run(db, at(19, minute=40)) == []
    event(db, cycle, "exam", 1, unit="C")  # found later the same evening: only this one is new
    (post,) = run(db, at(20))
    assert "C ইউনিট" in post.text and "B" not in post.text


def test_a_very_full_week_still_fits_one_message(db: Session):
    saturday = DAY + timedelta(days=5)
    for i in range(100):
        event(db, uni(db, f"u{i}", "একটি লম্বা নামের বিজ্ঞান ও প্রযুক্তি বিশ্ববিদ্যালয় " + str(i)), "exam", 5)
    daily, weekly = run(db, at(9, saturday))
    for post in (daily, weekly):
        assert len(post.text) <= 4096 and "… আরও " in post.text


def test_dates_nobody_compared_with_an_official_notice_stay_out_of_the_channel(db):
    typed_in = uni(db, "bnmc", "নার্সিং", facts_url=None)
    event(db, typed_in, "exam", 1)
    assert upcoming(db, DAY, DAY + timedelta(days=3)) == []


def test_a_date_read_from_a_notice_needs_no_other_check(db):
    cycle = uni(db, "iu", "ইসলামী বিশ্ববিদ্যালয়", facts_url=None)
    source = Source(
        institution_id=cycle.institution_id, name="s", url="https://iu.ac.bd", kind="html", tier=1
    )
    db.add(source)
    db.flush()
    doc = Document(source_id=source.id, url="https://iu.ac.bd/1", title="t", content_hash="h", tier=1)
    db.add(doc)
    db.flush()
    event(db, cycle, "exam", 1, document_id=doc.id)
    assert len(upcoming(db, DAY, DAY + timedelta(days=3))) == 1


def test_the_eve_post_leaves_out_exam_rules_without_an_official_notice(db):
    from admission_bot.remind.calendar import Entry, render_exam_eve

    cycle = uni(
        db, "iu", "ইসলামী বিশ্ববিদ্যালয়", facts_url=None, exam_pattern_bn="MCQ ৮০", negative_marking_bn="নেই"
    )
    ev = event(db, cycle, "exam", 1)
    text = render_exam_eve(Entry(ev, cycle, db.get(Institution, cycle.institution_id)))
    assert "MCQ ৮০" not in text and "নেগেটিভ" not in text
    cycle.facts_url = "https://iu.ac.bd/n.pdf"
    text = render_exam_eve(Entry(ev, cycle, db.get(Institution, cycle.institution_id)))
    assert "MCQ ৮০" in text and "নেগেটিভ মার্কিং নেই" in text
