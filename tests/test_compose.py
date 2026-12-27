from datetime import date, timedelta

import pytest

from admission_bot.analyze.schema import ExtractedFact
from admission_bot.db.models import AdmissionCycle, Institution
from admission_bot.edit.compose import (
    PostLinks,
    bn_time,
    cycle_details,
    genitive,
    nickname,
    post_link_lines,
    render_digest,
    render_post,
    unit_code,
    unit_details,
)
from admission_bot.text import bn_date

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
        today=TODAY,
        session="2026-27",
        footer=FOOTER,
    )
    args.update(kw)
    kind = args.pop("kind", "new_notice")
    return render_post(kind, **args)


SITE = "https://site.test"


PAGE = '🌐 ওয়েবসাইট: <a href="https://site.test/u/du">বিস্তারিত দেখো</a>'


def link_text(facts, inst=None, **links) -> str:
    return post_link_lines(facts, PostLinks(**links), inst or make_inst(), SITE, TODAY)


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
        ("11:00 am", "সকাল ১১টা"),
        ("2:30 PM", "দুপুর ২:৩০টা"),
        ("5:00 pm", "বিকাল ৫টা"),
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
    )
    assert out.startswith("📌 <b>ঢাকা বিশ্ববিদ্যালয়ের (ঢাবি) ২০২৬-২৭ শিক্ষাবর্ষের ভর্তি আবেদন শুরু হয়েছে।</b>")
    assert "<blockquote>⏰ আবেদনের সময়সীমা: ২৩ ডিসেম্বর ২০২৬ থেকে ১৫ জানুয়ারি ২০২৭ পর্যন্ত।</blockquote>" in out
    assert "http" not in out.removesuffix(FOOTER)  # links come only with the footer
    assert out.endswith(FOOTER)
    assert "#" not in out.replace("&#", "") and "সূত্র" not in out and "জরুরি" not in out


def test_application_starting_later_says_when():
    out = post([make_fact(event_type="application_start", date=date(2027, 1, 6), display_bn="আবেদন শুরু")])
    assert "ভর্তি আবেদন শুরু হবে ৬ জানুয়ারি ২০২৭।" in out


def test_admit_card_post_is_short():
    out = post(
        [make_fact(event_type="admit_card", date=date(2026, 12, 25), display_bn="প্রবেশপত্র ডাউনলোড")],
        institution=make_inst(name_bn="জাহাঙ্গীরনগর বিশ্ববিদ্যালয়", aliases=["জাবি", "JU"]),
        summary_bn=None,
    )
    assert out == (
        f"📌 <b>জাহাঙ্গীরনগর বিশ্ববিদ্যালয়ের (জাবি) ২০২৬-২৭ শিক্ষাবর্ষের প্রবেশপত্র ডাউনলোড শুরু হয়েছে।</b>\n\n{FOOTER}"
    )


def test_admit_card_starting_later():
    out = post([make_fact(event_type="admit_card", date=date(2026, 12, 28), display_bn="প্রবেশপত্র")])
    assert "প্রবেশপত্র ডাউনলোড শুরু হবে ২৮ ডিসেম্বর ২০২৬ থেকে।" in out


def test_result_post():
    out = post(
        [make_fact(event_type="result", date=date(2026, 12, 24), display_bn="ফলাফল প্রকাশ", unit="IBA")],
        unit="IBA",
    )
    assert "ঢাকা বিশ্ববিদ্যালয়ের (ঢাবি) ২০২৬-২৭ শিক্ষাবর্ষের IBA ইউনিটের ভর্তি পরীক্ষার ফলাফল প্রকাশিত!" in out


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
    assert "• A ইউনিট: ২ জানুয়ারি ২০২৭, সকাল ১১টা" in out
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


def test_circular_with_rules_leaves_the_summary_out():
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
    assert "সারাংশ" not in out  # the facts are already there


def test_unclassified_notice_uses_ai_title():
    out = post([], title_bn="ভর্তি বাতিল সংক্রান্ত বিজ্ঞপ্তি", summary_bn="সারাংশ")
    assert out.startswith("📌 <b>ঢাকা বিশ্ববিদ্যালয় (ঢাবি): ভর্তি বাতিল সংক্রান্ত বিজ্ঞপ্তি</b>")
    assert "\n\nসারাংশ\n\n" in out  # nothing else to say, so the summary stays


def test_date_change_shows_before_and_after():
    out = post(
        [make_fact(event_type="exam", date=date(2027, 1, 10), display_bn="ভর্তি পরীক্ষা")],
        kind="date_change",
        old_new=("৫ জানুয়ারি ২০২৭", "১০ জানুয়ারি ২০২৭"),
    )
    assert "ভর্তি পরীক্ষার তারিখ পরিবর্তন করা হয়েছে।" in out
    assert "<blockquote>আগে: ৫ জানুয়ারি ২০২৭\nএখন: ১০ জানুয়ারি ২০২৭</blockquote>" in out


def test_a_moved_deadline_does_not_say_date_twice():
    out = post([make_fact()], kind="date_change", old_new=("৫ জানুয়ারি ২০২৭", "১০ জানুয়ারি ২০২৭"))
    assert "শিক্ষাবর্ষের আবেদনের শেষ তারিখ পরিবর্তন করা হয়েছে।" in out


def test_deadline_today_is_flagged():
    out = post([make_fact(event_type="application_deadline", date=TODAY)])
    assert out.startswith("⚠️ <b>")
    assert "আজই আবেদনের শেষ দিন!" in out


def test_a_deadline_range_closes_on_its_last_day():
    last = TODAY + timedelta(days=15)
    out = post([make_fact(event_type="application_deadline", date=TODAY, end_date=last)])
    assert "আজই" not in out and f"আবেদনের শেষ তারিখ {bn_date(last)}" in out
    out = post([make_fact(event_type="application_deadline", date=TODAY - timedelta(days=9), end_date=TODAY)])
    assert "আজই আবেদনের শেষ দিন!" in out


def test_first_link_is_what_the_reader_does_next():
    links = {"apply": "https://a.test/", "admit": "https://b.test/", "result": "https://c.test/"}
    for event_type, first in (
        ("application_start", '<a href="https://a.test/">আবেদন করো</a>'),
        ("admit_card", '<a href="https://b.test/">প্রবেশপত্র নামাও</a>'),
        ("result", '<a href="https://c.test/">ফলাফল দেখো</a>'),
    ):
        assert link_text([make_fact(event_type=event_type)], **links) == f"🔗 অফিসিয়াল: {first}\n{PAGE}"


def test_without_a_better_link_the_official_site_is_given():
    exam = make_fact(event_type="exam")
    assert link_text([exam]) == f'🔗 অফিসিয়াল: <a href="https://www.du.ac.bd">মূল সাইট</a>\n{PAGE}'
    portal = f'🔗 অফিসিয়াল: <a href="https://a.test/">ভর্তির সাইট</a>\n{PAGE}'
    assert link_text([exam], apply="https://a.test/") == portal
    past = make_fact(event_type="application_deadline", date=date(2026, 12, 24))
    assert link_text([past], apply="https://a.test/") == portal  # nobody can apply any more


def test_each_address_is_linked_once_and_bad_links_are_left_out():
    url = "https://admission.du.ac.bd/"
    out = link_text([make_fact()], apply=url, notice=url)
    assert out == f'🔗 অফিসিয়াল: <a href="{url}">আবেদন করো</a>\n{PAGE}'
    out = link_text([make_fact()], apply=url, notice="https://a.test/n?a=1&b=2")
    assert '</a> | <a href="https://a.test/n?a=1&amp;b=2">মূল বিজ্ঞপ্তি</a>' in out
    other = make_inst(slug="other", official_url=None)
    assert link_text([make_fact()], other, apply="javascript:alert(1)", notice="ftp://x") == ""
    # The collector's own "#hash" for one block of a watched page is not part of the address.
    out = link_text([], other, notice="https://a.test/p#0123456789ab")
    assert out == '🔗 অফিসিয়াল: <a href="https://a.test/p">মূল বিজ্ঞপ্তি</a>'


def test_checked_facts_are_added_only_where_they_help():
    cycle = AdmissionCycle(application_fee_bn="৮০০ টাকা", exam_pattern_bn="MCQ ১০০", eligibility_bn=" ")
    labels = [label for label, _ in cycle_details(cycle, [make_fact()])]
    assert labels == ["💳 ফি", "📝 পরীক্ষা"]
    assert cycle_details(cycle, [make_fact(event_type="exam")]) == [("📝 পরীক্ষা", "MCQ ১০০")]
    assert cycle_details(cycle, [make_fact(event_type="result")]) == []
    assert cycle_details(None, [make_fact()]) == []


def test_escapes_model_text():
    out = post(
        [],
        institution=make_inst(name_bn="ঢাকা <script>alert(1)</script>", aliases=[]),
        unit="<script>u</script>",
        title_bn="<script>evil()</script>",
        summary_bn="সারাংশ <script>bad</script> & তথ্য",
    )
    assert "<script>" not in out and "<img" not in out
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in out
    assert "&lt;script&gt;bad&lt;/script&gt; &amp; তথ্য" in out
    out = post([make_fact(display_bn="<b>আবেদন</b> & শেষ", time_text="<img src=x>")])
    assert "<b>আবেদন" not in out and "<img" not in out


def test_unsafe_detail_text_is_dropped():
    out = post([], details=[("💳 আবেদন ফি", "বিকাশ ০১৭১২৩৪৫৬৭৮ নম্বরে")])
    assert "০১৭১২" not in out and "আবেদন ফি" not in out


def test_without_session_or_footer():
    out = post([make_fact(event_type="result", date=TODAY, display_bn="ফলাফল")], session=None, footer="")
    # a date of today is implied by "প্রকাশিত", so no date box
    assert out == "📌 <b>ঢাকা বিশ্ববিদ্যালয়ের (ঢাবি) ভর্তি পরীক্ষার ফলাফল প্রকাশিত!</b>"


# --- evening digest -------------------------------------------------------------------------------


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


def test_oversized_text_stays_within_limit():
    out = post([make_fact()], unit="&" * 2000, details=[("💳 ফি", "&" * 5000)] * 30)
    assert len(out) <= 4096 and out.endswith(FOOTER)
    assert len(post([], summary_bn="ক" * 9000)) < 1000


def test_unresolved_institution_uses_title_only():
    other = make_inst(slug="other", name_bn="অন্যান্য", aliases=[], category="other")
    out = post(
        [make_fact(event_type="application_start", date=TODAY, display_bn="আবেদন")],
        institution=other,
        title_bn="নতুন ভর্তি বিজ্ঞপ্তি",
    )
    assert out.startswith("📌 <b>নতুন ভর্তি বিজ্ঞপ্তি</b>") and "অন্যান্য" not in out


def test_a_name_ending_in_admission_is_not_said_twice():
    for name, expected in (
        ("মেডিকেল ও ডেন্টাল ভর্তি", "মেডিকেল ও ডেন্টালের ২০২৬-২৭"),
        ("নার্সিং ভর্তি (বিএনএমসি)", "নার্সিং (বিএনএমসি)-এর ২০২৬-২৭"),
    ):
        assert expected in post([make_fact()], institution=make_inst(name_bn=name, aliases=[]))


def test_private_university_has_no_nickname():
    assert nickname(make_inst(category="private", aliases=["ড্যাফোডিল"])) is None


def test_unsafe_unit_text_is_dropped():
    for bad in ("join t.me/spam", "@spamchannel", "01712345678", "evil.com"):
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
    assert "১ জানুয়ারি ২০২৭ থেকে ৯ জানুয়ারি ২০২৭ (বিকাল ৫টা) পর্যন্ত।" in out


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


def test_a_date_is_not_written_twice_on_one_line():
    exam = make_fact(
        event_type="exam",
        date=date(2027, 3, 29),
        display_bn="ভর্তি পরীক্ষা: ২৯ মার্চ ২০২৭",
        time_text="বেলা ১১টা থেকে দুপুর ১২টা পর্যন্ত",
    )
    out = post([make_fact(), exam])
    assert out.count("২৯ মার্চ ২০২৭") == 1
    assert "ভর্তি পরীক্ষা: ২৯ মার্চ ২০২৭, বেলা ১১টা" in out


# --- information split by unit --------------------------------------------------------------------


def rule(label, codes, total, **kw) -> dict:
    return {"label": label, "unit_codes": codes, "groups": [], "total": total, **kw}


def unit_cycle(rules, **kw) -> AdmissionCycle:
    base = dict(
        eligibility_bn="ইউনিটভেদে আলাদা",
        eligibility_rules={"version": 1, "source_text": "ইউনিটভেদে আলাদা", "units": rules},
        exam_pattern_bn="MCQ ১০০",
    )
    base.update(kw)
    return AdmissionCycle(**base)


UNITS = {"A": "বিজ্ঞান", "B": "মানবিক", "C": "C"}
RULES = [rule("বিজ্ঞান (A)", ["A"], 8.0, each=3.5), rule("B ও C ইউনিট", ["B", "C"], 6.5, total_hi=7.0)]


def test_each_unit_gets_its_own_block():
    exams = {"A": ["১ জানুয়ারি ২০২৭, সকাল ১০টা"]}
    cycle = unit_cycle(RULES, application_fee_bn="A,B - ১০০০ টাকা; C - ১২০০ টাকা")
    blocks, shared = unit_details(cycle, [make_fact()], UNITS, exams)
    assert blocks == [
        "🔹 <b>A ইউনিট (বিজ্ঞান)</b>\n✅ যোগ্যতা: মোট GPA ৮.০০, SSC ও HSC আলাদাভাবে ৩.৫০\n"
        "💳 ফি: ১০০০ টাকা\n🗓 পরীক্ষা: ১ জানুয়ারি ২০২৭, সকাল ১০টা",
        "🔹 <b>B ইউনিট (মানবিক)</b>\n✅ যোগ্যতা: মোট GPA ৬.৫০ থেকে ৭.০০\n💳 ফি: ১০০০ টাকা",
        "🔹 <b>C ইউনিট</b>\n✅ যোগ্যতা: মোট GPA ৬.৫০ থেকে ৭.০০\n💳 ফি: ১২০০ টাকা",
    ]
    assert shared == [("📝 পরীক্ষা", "MCQ ১০০")]
    out = post([make_fact()], unit_blocks=blocks, details=shared)
    assert "</b>\n✅" in out and "<b>সব ইউনিটের জন্য</b>\n📝 পরীক্ষা: MCQ ১০০" in out


def test_a_post_about_one_unit_shows_only_that_unit():
    for unit in ("B", "Unit B", "বি ইউনিট"):
        blocks, _ = unit_details(unit_cycle(RULES), [make_fact(unit=unit)], UNITS, {})
        assert len(blocks) == 1 and "B ইউনিট" in blocks[0]
    blocks, shared = unit_details(unit_cycle(RULES), [make_fact(unit="FBS")], UNITS, {})
    assert blocks == [] and ("✅ যোগ্যতা", "ইউনিটভেদে আলাদা") in shared  # unknown unit: the checked text


def test_a_fee_that_does_not_split_cleanly_stays_whole():
    fee = "A,B - ১০০০ টাকা; অন্য সব - ১২০০ টাকা"
    blocks, shared = unit_details(unit_cycle(RULES, application_fee_bn=fee), [make_fact()], UNITS, {})
    assert "ফি" not in "".join(blocks) and ("💳 ফি", fee) in shared
    fee = "A - ১০০০ টাকা"  # B and C are missing: hiding that would mislead
    blocks, shared = unit_details(unit_cycle(RULES, application_fee_bn=fee), [make_fact()], UNITS, {})
    assert "ফি" not in "".join(blocks) and ("💳 ফি", fee) in shared


def test_rules_by_group_are_split_by_group():
    abc = ["A", "B", "C"]
    rules = [rule("মানবিক শাখা", abc, 6.5), rule("বিজ্ঞান শাখা", abc, 7.5)]
    blocks, _ = unit_details(unit_cycle(rules), [make_fact()], UNITS, {"A": ["x"]})
    assert blocks == [
        "🔹 <b>মানবিক শাখা</b>\n✅ যোগ্যতা: মোট GPA ৬.৫০",
        "🔹 <b>বিজ্ঞান শাখা</b>\n✅ যোগ্যতা: মোট GPA ৭.৫০",
    ]


def test_no_split_without_current_rules_for_several_units():
    facts = [make_fact()]
    whole = ("✅ যোগ্যতা", "ইউনিটভেদে আলাদা")
    changed = unit_cycle(RULES)
    changed.eligibility_rules["source_text"] = "পুরোনো লেখা"
    for cycle in (changed, unit_cycle(RULES[:1]), unit_cycle([]), unit_cycle(RULES, eligibility_rules=None)):
        blocks, shared = unit_details(cycle, facts, UNITS, {})
        assert blocks == [] and whole in shared
    assert unit_details(unit_cycle(RULES), [make_fact(event_type="result")], UNITS, {}) == ([], [])
    assert unit_details(None, facts, {}, {}) == ([], [])


def test_exam_dates_in_the_notice_itself_are_not_repeated():
    facts = [make_fact(), make_fact(event_type="exam", date=date(2027, 2, 1))]
    blocks, _ = unit_details(unit_cycle(RULES), facts, UNITS, {"A": ["x"]})
    assert blocks and "পরীক্ষা" not in "".join(blocks)


def test_headline_names_the_units():
    def head(units, title="ফলাফল", event_type="result"):
        facts = [make_fact(event_type=event_type, unit=u, date=TODAY) for u in units]
        return post(facts, unit=units[0] if len(units) == 1 else "", title_bn=title).split("\n")[0]

    assert "শিক্ষাবর্ষের C ইউনিটের ভর্তি পরীক্ষার ফলাফল" in head(["C"])
    assert "শিক্ষাবর্ষের A ও C ইউনিটের ভর্তি পরীক্ষার ফলাফল" in head(["A", "C"])
    assert "শিক্ষাবর্ষের A, B ও C ইউনিটের" in head(["A", "B", "C"])
    assert "শিক্ষাবর্ষের সি ইউনিটের ভর্তি" in head([""], "জাবির সি ইউনিটের ফলাফল প্রকাশ")
    assert "ইউনিট" not in head([""], "এই ইউনিটের ফলাফল প্রকাশ")
    assert "ইউনিট" not in head(["A", ""])  # one part is for everybody
    assert "ইউনিট" not in head(["A", "B"], event_type="exam")  # the schedule lists them below


def test_undated_units_named_in_the_headline_are_not_listed_again():
    facts = [make_fact(event_type="result", unit=u, date=None) for u in ("A", "C")]
    assert "blockquote" not in post(facts)
    facts[1].date = TODAY
    assert "blockquote" in post(facts)


@pytest.mark.parametrize(
    "title",
    [
        "C ইউনিট ছাড়া সব ইউনিটের ফলাফল",
        "A, B, C ইউনিট ব্যতীত অন্য ফলাফল",
        "A থেকে D ইউনিটের ফল",
        "A & C ইউনিটের ফল",
        "A + C ইউনিটের ফল",
        "A আর C ইউনিটের ফল",
        "A – D ইউনিটের ফল",
        "ক ও C ইউনিটের ফল",
        "A, B ইউনিট এবং C",
        "A ইউনিটের ফল, B ইউনিটের আসনবিন্যাস",
    ],
)
def test_a_title_that_is_not_plainly_about_its_units_names_none(title):
    out = post([make_fact(event_type="result", date=TODAY)], title_bn=title)
    assert "ইউনিট" not in out.split("\n")[0]


def test_headline_names_several_units_only_when_the_news_is_the_same_for_all():
    def head(*facts):
        return post(list(facts)).split("\n")[0]

    a = make_fact(event_type="result", unit="A", date=TODAY)
    c = make_fact(event_type="result", unit="C", date=date(2027, 3, 5))
    assert "ইউনিট" not in head(a, c)
    a = make_fact(event_type="application_start", unit="A", date=TODAY)
    assert "ইউনিট" not in head(a, make_fact(unit="C"))


def test_a_fact_for_everybody_keeps_every_unit():
    facts = [make_fact(), make_fact(event_type="exam", unit="A", date=date(2027, 2, 1))]
    blocks, _ = unit_details(unit_cycle(RULES), facts, UNITS, {})
    assert len(blocks) == 3


def test_blocks_follow_the_unit_in_the_title():
    title = "সি ইউনিটের আবেদন শুরু"
    blocks, _ = unit_details(unit_cycle(RULES), [make_fact()], UNITS, {}, title)
    assert len(blocks) == 1 and "C ইউনিট" in blocks[0]


@pytest.mark.parametrize(
    "fee",
    [
        "A,B,C - ১০০০ টাকা; D - ১২০০ টাকা",
        "A - ১০০০ টাকা; A - ৫০০ টাকা; B,C - ১২০০ টাকা",
    ],
)
def test_no_fee_is_lost_or_overwritten(fee):
    blocks, shared = unit_details(unit_cycle(RULES, application_fee_bn=fee), [make_fact()], UNITS, {})
    assert "ফি" not in "".join(blocks) and ("💳 ফি", fee) in shared


def test_shared_rows_are_not_called_for_all_units_when_there_are_none():
    rules = [rule("BSc নার্সিং", [], 7.0), rule("ডিপ্লোমা নার্সিং", [], 6.0)]
    blocks, shared = unit_details(unit_cycle(rules), [make_fact()], {}, {})
    out = post([make_fact()], unit_blocks=blocks, details=shared)
    assert "সব ইউনিটের জন্য" not in out and "<b>অন্যান্য তথ্য</b>\n📝" in out


def test_broken_rules_fall_back_to_the_checked_text():
    for bad in ([rule("A", ["A"], "x"), RULES[1]], [None, RULES[0]], [{"total": 7.0}, RULES[0]]):
        blocks, shared = unit_details(unit_cycle(bad), [make_fact()], UNITS, {})
        assert blocks == [] and ("✅ যোগ্যতা", "ইউনিটভেদে আলাদা") in shared


def test_units_are_in_order_even_when_rules_group_them():
    rules = [rule("A, C", ["A", "C"], 8.0), rule("B", ["B"], 7.0)]
    blocks, _ = unit_details(unit_cycle(rules), [make_fact()], UNITS, {})
    assert [b.split("<b>")[1][0] for b in blocks] == ["A", "B", "C"]


STREAMS = [
    rule("A ইউনিট", ["A"], 7.5),
    {**rule("B ইউনিট (বিজ্ঞান শাখা)", ["B"], 7.5), "groups": ["science"]},
    {
        **rule("B ইউনিট (মানবিক, ব্যবসায় ও অন্যান্য শাখা)", ["B"], 6.5),
        "groups": ["humanities", "business"],
        "other_groups": "maybe",
    },
]


def test_a_unit_whose_rule_depends_on_the_stream_stays_one_block():
    cycle = unit_cycle(STREAMS, application_fee_bn="A - ৮০০ টাকা; B - ৭০০ টাকা")
    blocks, _ = unit_details(cycle, [make_fact()], UNITS, {"B": ["১ ফেব্রুয়ারি ২০২৭"]})
    assert len(blocks) == 2
    assert blocks[1].split("\n")[1:] == [
        "✅ যোগ্যতা (বিজ্ঞান): মোট GPA ৭.৫০",
        "✅ যোগ্যতা (মানবিক, বাণিজ্য ও অন্যান্য): মোট GPA ৬.৫০",
        "💳 ফি: ৭০০ টাকা",
        "🗓 পরীক্ষা: ১ ফেব্রুয়ারি ২০২৭",
    ]


def test_stream_rules_are_kept_when_the_post_is_about_one_unit():
    blocks, _ = unit_details(unit_cycle(STREAMS), [make_fact(unit="B")], UNITS, {})
    assert len(blocks) == 1 and "৭.৫০" in blocks[0] and "৬.৫০" in blocks[0]


def test_rules_that_repeat_every_unit_are_still_shown_by_stream():
    rules = [
        {**rule("মানবিক শাখা", ["A", "B"], 6.5), "groups": ["humanities"]},
        {**rule("বিজ্ঞান শাখা", ["A", "B"], 7.5), "groups": ["science"]},
    ]
    blocks, _ = unit_details(unit_cycle(rules), [make_fact()], UNITS, {})
    assert [b.split("</b>")[0] for b in blocks] == ["🔹 <b>মানবিক শাখা", "🔹 <b>বিজ্ঞান শাখা"]


def test_two_rules_for_one_unit_that_no_stream_tells_apart_are_not_split():
    rules = [rule("A", ["A"], 7.5), rule("A", ["A"], 6.5), rule("B", ["B"], 7.0)]
    blocks, shared = unit_details(unit_cycle(rules), [make_fact()], UNITS, {})
    assert blocks == [] and any(label == "✅ যোগ্যতা" for label, _ in shared)


def test_engineering_groups_are_called_groups():
    rules = [rule("ক গ্রুপ", ["ক"], 8.0), rule("খ গ্রুপ", ["খ"], 8.0)]
    blocks, _ = unit_details(unit_cycle(rules), [make_fact()], {}, {})
    assert "<b>ক গ্রুপ</b>" in blocks[0] and "<b>খ গ্রুপ</b>" in blocks[1]


def test_two_minimums_for_the_other_streams_fall_back_to_the_full_text():
    rules = [{**r, "other_groups": "maybe"} if r["groups"] else r for r in STREAMS]
    blocks, shared = unit_details(unit_cycle(rules), [make_fact()], UNITS, {})
    assert blocks == [] and any(label == "✅ যোগ্যতা" for label, _ in shared)


def test_a_rule_that_says_nothing_falls_back_to_the_full_text():
    rules = [*STREAMS[:2], {**STREAMS[2], "total": None}]
    blocks, shared = unit_details(unit_cycle(rules), [make_fact()], UNITS, {})
    assert blocks == [] and any(label == "✅ যোগ্যতা" for label, _ in shared)


def test_stream_blocks_never_take_a_units_exam_date():
    rules = [rule("মানবিক শাখা", ["1", "2"], 6.5), rule("বিজ্ঞান শাখা", ["1", "2"], 7.5)]
    blocks, _ = unit_details(unit_cycle(rules), [make_fact()], {}, {"1": ["১ জানুয়ারি ২০২৭"]})
    assert len(blocks) == 2 and not any("পরীক্ষা" in b for b in blocks)


@pytest.mark.parametrize(
    ("written", "code"),
    [("Unit: A", "A"), ("unit b", "B"), ("ক গ্রুপ", "ক"), ("Science Group", "Science Group"), ("Unit", "")],
)
def test_unit_code_is_the_plain_code(written, code):
    assert unit_code(written) == code
