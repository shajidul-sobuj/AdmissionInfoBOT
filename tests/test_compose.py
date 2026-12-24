from datetime import date

import pytest

from admission_bot.analyze.schema import ExtractedFact
from admission_bot.db.models import Institution, TimelineEvent
from admission_bot.edit.compose import (
    PostLinks,
    bn_time,
    genitive,
    nickname,
    render_digest,
    render_post,
    render_reminder,
)

TODAY = date(2026, 12, 25)
FOOTER = '🎓 <a href="https://t.me/Admission_Info_Lagbe">Admission Info Lagbe</a>'


def make_inst(**kw) -> Institution:
    base = dict(
        slug="du",
        name_bn="ঢাকা বিশ্ববিদ্যালয়",
        name_en="University of Dhaka",
        category="public",
        aliases=["ঢাকা বিশ্ববিদ্যালয়", "ঢাবি", "Dhaka University", "DU"],
        official_url="https://www.du.ac.bd",
    )
    base.update(kw)
    return Institution(**base)


def make_fact(**kw) -> ExtractedFact:
    base = dict(
        event_type="application_deadline",
        unit="",
        date=date(2027, 1, 24),
        evidence="Last date 24 January 2027",
        display_bn="আবেদনের শেষ তারিখ",
    )
    base.update(kw)
    return ExtractedFact(**base)


def post(facts, **kw) -> str:
    args = dict(
        institution=make_inst(),
        unit="",
        title_bn="ভর্তি বিজ্ঞপ্তি",
        facts=facts,
        link=None,
        tier_label="official",
        priority="normal",
        today=TODAY,
        session="2026-27",
        footer=FOOTER,
    )
    args.update(kw)
    kind = args.pop("kind", "new_notice")
    return render_post(kind, **args)


# --- helpers -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("word", "expected"),
    [
        ("ঢাকা বিশ্ববিদ্যালয়", "ঢাকা বিশ্ববিদ্যালয়ের"),
        ("সরকারি টেক্সটাইল ইঞ্জিনিয়ারিং কলেজ", "সরকারি টেক্সটাইল ইঞ্জিনিয়ারিং কলেজের"),
        ("কৃষি গুচ্ছ", "কৃষি গুচ্ছের"),
        ("মেডিকেল ভর্তি", "মেডিকেল ভর্তির"),
        ("ঢাকা", "ঢাকার"),
        ("M. Pharm.", "M. Pharm.-এর"),
        ("A ইউনিট", "A ইউনিটের"),
    ],
)
def test_genitive(word, expected):
    assert genitive(word) == expected


def test_nickname_only_when_one_short_bangla_alias():
    assert nickname(make_inst()) == "ঢাবি"
    ckruet = make_inst(name_bn="প্রকৌশল গুচ্ছ", aliases=["চুয়েট", "কুয়েট", "রুয়েট", "CKRUET"])
    assert nickname(ckruet) is None
    assert nickname(make_inst(aliases=["DU"])) is None


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("11:00 am", "সকাল ১১:০০টা"),
        ("2:30 PM", "দুপুর ২:৩০টা"),
        ("5:00 pm", "বিকাল ৫:০০টা"),
        ("সকাল ১০টা", "সকাল ১০টা"),
        ("10:00-11:20", "১০:০০-১১:২০"),
    ],
)
def test_bn_time(raw, expected):
    assert bn_time(raw) == expected


# --- post shapes ---------------------------------------------------------------------------------


def test_application_post_headline_window_link_and_footer():
    out = post(
        [
            make_fact(event_type="application_start", date=date(2026, 12, 23), display_bn="আবেদন শুরু"),
            make_fact(event_type="application_deadline", date=date(2027, 1, 15)),
        ],
        links=PostLinks(apply="https://admission.du.ac.bd/apply", notice="https://du.ac.bd/n.pdf"),
    )
    assert out.startswith("📌 <b>ঢাকা বিশ্ববিদ্যালয়ের (ঢাবি) ২০২৬-২৭ শিক্ষাবর্ষের ভর্তি আবেদন শুরু হয়েছে।</b>")
    assert "<blockquote>⏰ আবেদনের সময়সীমা: ২৩ ডিসেম্বর ২০২৬ থেকে ১৫ জানুয়ারি ২০২৭ পর্যন্ত।</blockquote>" in out
    assert (
        '🖇 আবেদন লিংক: <a href="https://admission.du.ac.bd/apply">https://admission.du.ac.bd/apply</a>' in out
    )
    assert '• বিস্তারিত: <a href="https://du.ac.bd/n.pdf">ভর্তি বিজ্ঞপ্তি</a>' in out
    assert out.endswith(FOOTER)
    assert "#" not in out.replace("&#", "") and "সূত্র" not in out and "জরুরি" not in out


def test_application_starting_later_says_when():
    out = post([make_fact(event_type="application_start", date=date(2027, 1, 6), display_bn="আবেদন শুরু")])
    assert "ভর্তি আবেদন শুরু হবে ৬ জানুয়ারি ২০২৭।" in out


def test_admit_card_post_is_short():
    out = post(
        [make_fact(event_type="admit_card", date=date(2026, 12, 25), display_bn="প্রবেশপত্র ডাউনলোড")],
        links=PostLinks(admit="https://juadmission.org"),
        institution=make_inst(name_bn="জাহাঙ্গীরনগর বিশ্ববিদ্যালয়", aliases=["জাবি", "JU"]),
        summary_bn=None,
    )
    assert out == (
        "📌 <b>জাহাঙ্গীরনগর বিশ্ববিদ্যালয়ের (জাবি) ২০২৬-২৭ শিক্ষাবর্ষের প্রবেশপত্র ডাউনলোড শুরু হয়েছে।</b>"
        '\n\n🪪 প্রবেশপত্র ডাউনলোড: <a href="https://juadmission.org">https://juadmission.org</a>'
        f"\n\n{FOOTER}"
    )


def test_admit_card_starting_later():
    out = post([make_fact(event_type="admit_card", date=date(2026, 12, 28), display_bn="প্রবেশপত্র")])
    assert "প্রবেশপত্র ডাউনলোড শুরু হবে ২৮ ডিসেম্বর ২০২৬ থেকে।" in out


def test_result_post():
    out = post(
        [make_fact(event_type="result", date=date(2026, 12, 24), display_bn="ফলাফল প্রকাশ", unit="IBA")],
        unit="IBA",
        links=PostLinks(result="https://admission.eis.du.ac.bd/"),
    )
    assert "ঢাকা বিশ্ববিদ্যালয়ের (ঢাবি) ২০২৬-২৭ শিক্ষাবর্ষের IBA ইউনিটের ভর্তি পরীক্ষার ফলাফল প্রকাশিত!" in out
    assert "🔗 ফলাফল দেখুন: " in out


def test_exam_schedule_lists_each_unit():
    out = post(
        [
            make_fact(
                event_type="exam",
                unit="A",
                date=date(2027, 1, 2),
                display_bn="ভর্তি পরীক্ষা",
                time_text="11:00 am",
            ),
            make_fact(event_type="exam", unit="B", date=date(2027, 1, 7), display_bn="ভর্তি পরীক্ষা"),
        ]
    )  # fmt: skip
    assert "ভর্তি পরীক্ষার সময়সূচি প্রকাশিত!" in out
    assert "• A ইউনিট: ২ জানুয়ারি ২০২৭, সকাল ১১:০০টা" in out
    assert "• B ইউনিট: ৭ জানুয়ারি ২০২৭" in out


def test_single_exam_with_time():
    out = post(
        [
            make_fact(
                event_type="exam", date=date(2027, 3, 20), display_bn="ভর্তি পরীক্ষা", time_text="সকাল ১০:০০টা"
            )
        ]
    )
    assert "ভর্তি পরীক্ষা অনুষ্ঠিত হবে ২০ মার্চ ২০২৭।" in out
    assert "<blockquote>📝 ভর্তি পরীক্ষা: ২০ মার্চ ২০২৭, সকাল ১০:০০টা</blockquote>" in out


def test_circular_with_rules_and_expandable_summary():
    out = post(
        [
            make_fact(
                event_type="application_start",
                date=date(2027, 1, 6),
                end_date=date(2027, 2, 5),
                display_bn="আবেদন",
            ),
            make_fact(event_type="exam", date=date(2027, 3, 20), display_bn="ভর্তি পরীক্ষা"),
        ],
        institution=make_inst(name_bn="সরকারি টেক্সটাইল ইঞ্জিনিয়ারিং কলেজ", aliases=[]),
        details=[("🔎 <u>ভর্তি পরীক্ষার নিয়ম ও মানবণ্টন</u>", "২০০ নম্বর, ১০০টি MCQ"), ("💳 আবেদন ফি", "৮০০ টাকা")],
        summary_bn="বিস্তারিত সারাংশ।",
    )  # fmt: skip
    assert "সরকারি টেক্সটাইল ইঞ্জিনিয়ারিং কলেজের ২০২৬-২৭ শিক্ষাবর্ষের ভর্তি বিজ্ঞপ্তি প্রকাশিত।" in out
    assert "⏰ আবেদনের সময়সীমা: ৬ জানুয়ারি ২০২৭ থেকে ৫ ফেব্রুয়ারি ২০২৭ পর্যন্ত।" in out
    assert "📝 ভর্তি পরীক্ষা: ২০ মার্চ ২০২৭" in out
    assert "🔎 <u>ভর্তি পরীক্ষার নিয়ম ও মানবণ্টন</u>:\n২০০ নম্বর, ১০০টি MCQ" in out
    assert "💳 আবেদন ফি: ৮০০ টাকা" in out
    assert "<blockquote expandable>📄 বিস্তারিত\nবিস্তারিত সারাংশ।</blockquote>" in out


def test_unclassified_notice_uses_ai_title():
    out = post([], title_bn="ভর্তি বাতিল সংক্রান্ত বিজ্ঞপ্তি", summary_bn="সারাংশ")
    assert out.startswith("📌 <b>ঢাকা বিশ্ববিদ্যালয় (ঢাবি): ভর্তি বাতিল সংক্রান্ত বিজ্ঞপ্তি</b>")


def test_date_change_shows_before_and_after():
    out = post(
        [make_fact(event_type="exam", date=date(2027, 1, 10), display_bn="ভর্তি পরীক্ষা")],
        kind="date_change",
        old_new=("৫ জানুয়ারি ২০২৭", "১০ জানুয়ারি ২০২৭"),
    )
    assert "ভর্তি পরীক্ষার তারিখ পরিবর্তন করা হয়েছে।" in out
    assert "<blockquote>আগে: ৫ জানুয়ারি ২০২৭\nএখন: ১০ জানুয়ারি ২০২৭</blockquote>" in out


def test_deadline_today_is_flagged():
    out = post([make_fact(event_type="application_deadline", date=TODAY)])
    assert out.startswith("⚠️ <b>")
    assert "আজই আবেদনের শেষ দিন!" in out


def test_same_url_for_apply_and_admit_is_shown_once():
    url = "https://admission.du.ac.bd/"
    out = post(
        [make_fact(event_type="admit_card", date=date(2026, 12, 20), display_bn="প্রবেশপত্র")],
        links=PostLinks(apply=url, admit=url, notice=url),
    )
    assert out.count(f'href="{url}"') == 1
    assert "🪪 প্রবেশপত্র ডাউনলোড" in out


def test_escapes_model_text():
    out = post(
        [make_fact(display_bn="<b>আবেদন</b> & শেষ", time_text="<img src=x>")],
        institution=make_inst(name_bn="ঢাকা <script>alert(1)</script>", aliases=[]),
        unit="<script>u</script>",
        title_bn="<script>evil()</script>",
        summary_bn="সারাংশ <script>bad</script> & তথ্য",
        links=PostLinks(notice="https://www.du.ac.bd/notice?a=1&b=2"),
    )
    assert "<script>" not in out and "<img" not in out
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in out
    assert "&lt;script&gt;bad&lt;/script&gt; &amp; তথ্য" in out
    assert 'href="https://www.du.ac.bd/notice?a=1&amp;b=2"' in out


def test_unsafe_detail_text_is_dropped():
    out = post([], details=[("💳 আবেদন ফি", "বিকাশ ০১৭১২৩৪৫৬৭৮ নম্বরে")])
    assert "০১৭১২" not in out and "আবেদন ফি" not in out


def test_non_http_links_are_ignored():
    out = post([make_fact()], links=PostLinks(apply="javascript:alert(1)"), link="ftp://x")
    assert "javascript" not in out and "ftp" not in out


def test_max_length_truncates_summary_only():
    out = post([make_fact()], summary_bn="ক" * 9000, links=PostLinks(apply="https://du.ac.bd/a"))
    assert len(out) <= 4096
    assert "আবেদনের শেষ তারিখ" in out and "https://du.ac.bd/a" in out and out.endswith(FOOTER)
    assert out.count("<blockquote expandable>") == out.count("</blockquote>") - out.count("<blockquote>")


def test_without_session_or_footer():
    out = post([make_fact(event_type="result", date=TODAY, display_bn="ফলাফল")], session=None, footer="")
    # a date of today is implied by "প্রকাশিত", so no date box
    assert out == "📌 <b>ঢাকা বিশ্ববিদ্যালয়ের (ঢাবি) ভর্তি পরীক্ষার ফলাফল প্রকাশিত!</b>"


# --- reminders and digest ------------------------------------------------------------------------


def make_event(**kw) -> TimelineEvent:
    base = dict(
        cycle_id=1,
        event_type="exam",
        date=date(2026, 12, 26),
        display_bn="ভর্তি পরীক্ষা",
        verification="admin_approved",
    )
    base.update(kw)
    return TimelineEvent(**base)  # fmt: skip


def test_reminder_deadline_today_links_to_apply_page():
    inst = make_inst(
        name_bn="শাহজালাল বিজ্ঞান ও প্রযুক্তি বিশ্ববিদ্যালয়", aliases=["শাবিপ্রবি"], official_url="https://www.sust.edu"
    )
    ev = make_event(event_type="application_deadline", date=TODAY, display_bn="আবেদনের শেষ তারিখ")
    out = render_reminder(
        ev, inst, today=TODAY, links=PostLinks(apply="https://admission.sust.edu.bd"), footer=FOOTER
    )
    assert out.startswith("⚠️ <b>আজই শাহজালাল বিজ্ঞান ও প্রযুক্তি বিশ্ববিদ্যালয়ের (শাবিপ্রবি) আবেদনের শেষ দিন!</b>")
    assert '🖇 আবেদন লিংক: <a href="https://admission.sust.edu.bd">' in out
    assert out.endswith(FOOTER)


def test_reminder_exam_tomorrow_with_time():
    ev = make_event(time_text="11:00 am")
    out = render_reminder(ev, make_inst(), today=TODAY, links=PostLinks(), footer="")
    assert out.startswith("⏰ <b>মনে করিয়ে দিচ্ছি: আগামীকাল ঢাকা বিশ্ববিদ্যালয়ের (ঢাবি) ভর্তি পরীক্ষা।</b>")
    assert "<blockquote>📝 ভর্তি পরীক্ষা: ২৬ ডিসেম্বর ২০২৬, সকাল ১১:০০টা</blockquote>" in out
    assert '🌐 অফিসিয়াল ওয়েবসাইট: <a href="https://www.du.ac.bd">' in out


def test_reminder_sanitizes_unsafe_display_and_time():
    ev = make_event(time_text="কল করুন ০১৭১২-৩৪৫৬৭৮", display_bn="ভর্তি পরীক্ষা evil.com এ দেখুন <script>")
    out = render_reminder(ev, make_inst(), today=TODAY, footer="")
    assert "evil.com" not in out and "০১৭১২" not in out and "<script>" not in out
    assert "ভর্তি পরীক্ষা" in out and "২৬ ডিসেম্বর ২০২৬" in out


def test_digest_lists_items_and_caps_length():
    du = make_inst()
    out = render_digest([(du, "আসন বিন্যাস প্রকাশ <b>"), (du, "")], TODAY, footer=FOOTER)
    assert out.startswith("🗞 <b>আজকের ভর্তি আপডেট — ২৫ ডিসেম্বর ২০২৬</b>")
    assert "📌 <b>ঢাকা বিশ্ববিদ্যালয়</b> — আসন বিন্যাস প্রকাশ &lt;b&gt;" in out
    assert out.endswith(FOOTER)
    big = render_digest([(du, "তথ্য " + "ক" * 200) for _ in range(40)], TODAY, footer=FOOTER)
    assert len(big) <= 4096 and "আরও" in big


def test_title_starting_with_institution_name_is_folded_into_headline():
    out = post([], title_bn="ঢাকা বিশ্ববিদ্যালয়ের আইবিএ ইউনিটের ভর্তি পরীক্ষার চূড়ান্ত ফলাফল প্রকাশ")
    assert out.startswith("📌 <b>ঢাকা বিশ্ববিদ্যালয়ের (ঢাবি) আইবিএ ইউনিটের ভর্তি পরীক্ষার চূড়ান্ত ফলাফল প্রকাশ</b>")
    out2 = post([], title_bn="ঢাকা বিশ্ববিদ্যালয়: আসনবিন্যাস প্রকাশ")
    assert out2.startswith("📌 <b>ঢাকা বিশ্ববিদ্যালয় (ঢাবি): আসনবিন্যাস প্রকাশ</b>")


def test_long_detail_is_capped():
    out = post([], details=[("💳 আবেদন ফি", "ক" * 1000)])
    assert "ক" * 300 not in out and "…" in out


def test_title_folding_ignores_unicode_form_of_ya():
    title = "ঢাকা বিশ্ববিদ্যাল\u09dfের আইবিএ ইউনিটের ফলাফল"  # precomposed য়, as models often write it
    out = post([], institution=make_inst(name_bn="ঢাকা বিশ্ববিদ্যাল\u09af\u09bc"), title_bn=title)
    assert "(ঢাবি) আইবিএ ইউনিটের ফলাফল</b>" in out


def test_application_that_already_closed():
    out = post(
        [
            make_fact(event_type="application_start", date=date(2026, 11, 1), display_bn="আবেদন শুরু"),
            make_fact(event_type="application_deadline", date=date(2026, 12, 1)),
        ]
    )
    assert "আবেদনের সময় শেষ হয়েছে।" in out and "শুরু হয়েছে" not in out


def test_undated_application_start_does_not_claim_it_started():
    out = post([make_fact(event_type="application_start", date=None, display_bn="আবেদন শুরু")])
    assert "ভর্তি আবেদনের সময়সূচি প্রকাশিত।" in out


def test_past_date_missing_from_headline_goes_in_the_box():
    out = post([make_fact(event_type="seat_plan", date=date(2026, 12, 20), display_bn="আসনবিন্যাস প্রকাশ")])
    assert "আসনবিন্যাস প্রকাশিত হয়েছে।" in out
    assert "<blockquote>🪑 আসনবিন্যাস প্রকাশ: ২০ ডিসেম্বর ২০২৬</blockquote>" in out


def test_oversized_unit_and_link_stay_within_limit():
    out = post([make_fact()], unit="&" * 2000, links=PostLinks(apply="https://du.ac.bd/" + "a" * 5000))
    assert len(out) <= 4096
    assert "a" * 600 not in out


def test_unresolved_institution_uses_title_only():
    other = make_inst(slug="other", name_bn="অন্যান্য", aliases=[], category="other")
    out = post(
        [make_fact(event_type="application_start", date=TODAY, display_bn="আবেদন")],
        institution=other,
        title_bn="নতুন ভর্তি বিজ্ঞপ্তি",
    )
    assert out.startswith("📌 <b>নতুন ভর্তি বিজ্ঞপ্তি</b>") and "অন্যান্য" not in out


def test_private_university_has_no_nickname():
    assert nickname(make_inst(category="private", aliases=["ড্যাফোডিল"])) is None


def test_reminder_names_the_unit():
    ev = make_event()
    out = render_reminder(ev, make_inst(), today=TODAY, unit="A", footer="")
    assert "আগামীকাল ঢাকা বিশ্ববিদ্যালয়ের (ঢাবি) A ইউনিটের ভর্তি পরীক্ষা।" in out


def test_unsafe_unit_text_is_dropped_from_reminder_and_post():
    for bad in ("join t.me/spam", "@spamchannel", "01712345678", "evil.com"):
        rem = render_reminder(make_event(), make_inst(), today=TODAY, unit=bad, footer="")
        assert "spam" not in rem and "01712345678" not in rem and "evil.com" not in rem
        assert "আগামীকাল ঢাকা বিশ্ববিদ্যালয়ের (ঢাবি) ভর্তি পরীক্ষা।" in rem
        out = post([make_fact()], unit=bad)
        assert "spam" not in out and "01712345678" not in out and "evil.com" not in out


def test_unsafe_fact_unit_is_dropped_from_schedule_box():
    out = post(
        [
            make_fact(event_type="exam", unit="@spamchannel", date=date(2027, 1, 2)),
            make_fact(event_type="exam", unit="B", date=date(2027, 1, 7)),
        ]
    )
    assert "spamchannel" not in out and "• B ইউনিট: ৭ জানুয়ারি ২০২৭" in out


def test_enrolment_window_is_not_called_an_application_window():
    out = post(
        [
            make_fact(
                event_type="registration",
                date=date(2027, 1, 1),
                end_date=date(2027, 1, 4),
                display_bn="এম.ফার্ম ভর্তি গ্রহণ",
            )
        ]
    )
    assert "ভর্তি ও রেজিস্ট্রেশন শুরু হবে ১ জানুয়ারি ২০২৭।" in out
    assert "🗓 এম.ফার্ম ভর্তি গ্রহণ: ১ জানুয়ারি ২০২৭ থেকে ৪ জানুয়ারি ২০২৭" in out
    assert "আবেদনের" not in out


def test_enrolment_next_to_a_result_keeps_its_own_label():
    out = post(
        [
            make_fact(event_type="result", date=TODAY, display_bn="ফলাফল প্রকাশ"),
            make_fact(
                event_type="registration",
                date=date(2027, 1, 3),
                end_date=date(2027, 1, 17),
                display_bn="ফি জমা দিয়ে ভর্তি",
            ),
        ]
    )
    assert "🗓 ফি জমা দিয়ে ভর্তি: ৩ জানুয়ারি ২০২৭ থেকে ১৭ জানুয়ারি ২০২৭" in out
    assert "আবেদনের সময়সীমা" not in out


def test_each_unit_keeps_its_own_application_deadline():
    out = post(
        [
            make_fact(
                event_type="application_deadline",
                unit="A",
                date=date(2026, 12, 20),
                display_bn="আবেদনের শেষ তারিখ",
            ),
            make_fact(
                event_type="application_deadline",
                unit="B",
                date=date(2027, 1, 9),
                display_bn="আবেদনের শেষ তারিখ",
            ),
        ]
    )
    assert "২০ ডিসেম্বর ২০২৬" in out and "৯ জানুয়ারি ২০২৭" in out
    assert "সময় শেষ হয়েছে" not in out  # B is still open


def test_application_deadline_time_is_kept():
    out = post(
        [
            make_fact(event_type="application_start", date=date(2027, 1, 1), display_bn="আবেদন শুরু"),
            make_fact(event_type="application_deadline", date=date(2027, 1, 9), time_text="5:00 pm"),
        ]
    )
    assert "১ জানুয়ারি ২০২৭ থেকে ৯ জানুয়ারি ২০২৭ (বিকাল ৫:০০টা) পর্যন্ত।" in out


def test_enrolment_reminder_does_not_offer_the_application_link():
    ev = make_event(event_type="registration", display_bn="ভর্তি গ্রহণ")
    links = PostLinks(apply="https://admission.du.ac.bd/apply")
    out = render_reminder(ev, make_inst(), today=TODAY, links=links, footer="")
    assert "আবেদন লিংক" not in out and "অফিসিয়াল ওয়েবসাইট" in out


def test_headline_never_hides_the_programme_named_in_the_title():
    fact = make_fact(event_type="application_start", date=date(2027, 1, 6), display_bn="আবেদন শুরু")
    for title in ("এমফিল ও পিএইচডি প্রোগ্রামে ভর্তি", "স্কিল-বেইজড পিজিডি ভর্তি", "মাস্টার্স (প্রফেশনাল) ভর্তি"):
        head = post([fact], title_bn=title).split("</b>")[0]
        assert title in head and "শুরু হবে" not in head
    # ordinary undergraduate title, or a programme already given as the unit: the standard headline
    assert "ভর্তি আবেদন শুরু হবে" in post([fact], title_bn="১ম বর্ষ স্নাতক (সম্মান) ভর্তি")
    assert "ভর্তি আবেদন শুরু হবে" in post([fact], unit="M. Pharm.", title_bn="এম.ফার্ম ভর্তি")


def test_programme_headline_still_shows_the_date():
    fact = make_fact(event_type="application_start", date=date(2027, 1, 6), display_bn="আবেদন শুরু")
    out = post([fact], title_bn="এমফিল প্রোগ্রামে ভর্তি")
    assert "<blockquote>⏰ আবেদন শুরু: ৬ জানুয়ারি ২০২৭</blockquote>" in out


def test_title_folding_handles_locative_and_never_splits_a_word():
    out = post([], title_bn="ঢাকা বিশ্ববিদ্যালয়ে পিজিডি প্রোগ্রামে ভর্তি")
    assert out.startswith("📌 <b>ঢাকা বিশ্ববিদ্যালয়ে (ঢাবি) পিজিডি প্রোগ্রামে ভর্তি</b>")
    out = post([], title_bn="ঢাকা বিশ্ববিদ্যালয়গুলোর ভর্তি")
    assert ": ঢাকা বিশ্ববিদ্যালয়গুলোর ভর্তি</b>" in out
