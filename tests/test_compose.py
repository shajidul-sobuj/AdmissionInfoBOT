from datetime import date

from admission_bot.analyze.schema import ExtractedFact
from admission_bot.db.models import Institution, TimelineEvent
from admission_bot.edit.compose import render_digest, render_post, render_reminder


def make_inst(**kw) -> Institution:
    base = dict(
        slug="du",
        name_bn="ঢাকা বিশ্ববিদ্যালয়",
        name_en="University of Dhaka",
        short="DU",
        category="public",
        aliases=[],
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


def test_render_post_escapes_html_script():
    inst = make_inst(name_bn="ঢাকা <script>alert(1)</script>")
    fact = make_fact(display_bn="<b>আবেদন</b> & শেষ", time_text="<img src=x>")
    out = render_post(
        "new_notice",
        institution=inst,
        unit="<script>u</script>",
        title_bn="<script>evil()</script> ভর্তি বিজ্ঞপ্তি",
        facts=[fact],
        link="https://www.du.ac.bd/notice?a=1&b=2",
        tier_label="official",
        priority="normal",
        summary_bn="সারাংশ <script>bad</script> & তথ্য",
    )
    assert "<script>" not in out
    assert "&lt;script&gt;evil()&lt;/script&gt;" in out
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in out
    assert "&lt;script&gt;u&lt;/script&gt;" in out
    assert "&lt;b&gt;আবেদন&lt;/b&gt; &amp; শেষ" in out
    assert "&lt;img src=x&gt;" in out
    assert 'href="https://www.du.ac.bd/notice?a=1&amp;b=2"' in out


def test_render_post_bangla_date_markers_sources_and_hashtags():
    inst = make_inst()
    urgent = render_post(
        "new_notice",
        institution=inst,
        unit="ক ইউনিট",
        title_bn="ভর্তি বিজ্ঞপ্তি ২০২৬-২৭",
        facts=[make_fact()],
        link="https://www.du.ac.bd/notice/42",
        tier_label="official",
        priority="urgent",
    )
    assert "🔴 জরুরি" in urgent
    assert "২৪ জানুয়ারি ২০২৭" in urgent
    assert "✅ সূত্র: অফিসিয়াল ওয়েবসাইট" in urgent
    assert "#DU" in urgent
    assert "#শেষ_তারিখ" in urgent
    assert 'href="https://www.du.ac.bd/notice/42"' in urgent

    normal = render_post(
        "new_notice",
        institution=inst,
        unit="",
        title_bn="সংবাদ",
        facts=[make_fact(event_type="exam", display_bn="ভর্তি পরীক্ষা")],
        link=None,
        tier_label="news",
        priority="normal",
    )
    assert "🟡" in normal
    assert "📰 সূত্র: সংবাদমাধ্যম" in normal
    assert "#DU" in normal
    assert "#ভর্তি_পরীক্ষা" in normal

    low = render_post(
        "new_notice",
        institution=inst,
        unit="",
        title_bn="তথ্য",
        facts=[],
        link=None,
        tier_label="official",
        priority="low",
    )
    assert "🟢" in low


def test_render_post_date_change_shows_both_dates():
    inst = make_inst()
    out = render_post(
        "date_change",
        institution=inst,
        unit="বিজ্ঞান ইউনিট",
        title_bn="পরীক্ষার তারিখ পরিবর্তন",
        facts=[make_fact(event_type="exam", display_bn="ভর্তি পরীক্ষা")],
        link="https://www.du.ac.bd/notice/99",
        tier_label="official",
        priority="urgent",
        old_new=("২০ জানুয়ারি ২০২৭", "২৪ জানুয়ারি ২০২৭"),
    )
    assert "পুরনো → নতুন" in out
    assert "২০ জানুয়ারি ২০২৭" in out
    assert "২৪ জানুয়ারি ২০২৭" in out


def test_render_post_max_4096_chars_truncates_summary():
    inst = make_inst()
    huge_summary = ("ভর্তি তথ্য & নির্দেশনা <বিশেষ> " * 300).strip()
    out = render_post(
        "new_notice",
        institution=inst,
        unit="",
        title_bn="ভর্তি বিজ্ঞপ্তি",
        facts=[make_fact()],
        link="https://www.du.ac.bd/notice/1",
        tier_label="official",
        priority="normal",
        summary_bn=huge_summary,
    )
    assert len(out) <= 4096
    assert "…" in out
    assert "✅ সূত্র: অফিসিয়াল ওয়েবসাইট" in out
    assert "#DU" in out

    # Also safe when facts/title themselves exceed 4096 chars without summary_bn.
    many_facts = [make_fact(display_bn=f"তথ্য {i} " + "ক" * 80) for i in range(60)]
    out2 = render_post(
        "new_notice",
        institution=inst,
        unit="",
        title_bn="ভর্তি " + "খ" * 500,
        facts=many_facts,
        link="https://www.du.ac.bd/notice/2",
        tier_label="official",
        priority="normal",
    )
    assert len(out2) <= 4096
    assert "#DU" in out2


def test_render_post_ignores_non_http_link():
    out = render_post(
        "new_notice",
        institution=make_inst(),
        unit="",
        title_bn="বিজ্ঞপ্তি",
        facts=[make_fact()],
        link="javascript:alert(1)",
        tier_label="official",
        priority="normal",
    )
    assert "javascript:" not in out
    assert "<a " not in out


def test_render_digest_formats_items_escapes_and_caps_length():
    du = make_inst()
    nsu = make_inst(slug="nsu", name_bn="নর্থ সাউথ <script>x</script>", category="private")
    out = render_digest(
        [(du, "আবেদন সংক্রান্ত <b>আপডেট</b>"), (nsu, "স্প্রিং সেশন ভর্তি")],
        date(2027, 1, 24),
    )
    assert "২৪ জানুয়ারি ২০২৭" in out
    assert "<script>" not in out
    assert "&lt;b&gt;আপডেট&lt;/b&gt;" in out
    assert "ঢাকা বিশ্ববিদ্যালয়" in out
    assert len(out) <= 4096

    big = render_digest([(du, "তথ্য " + "ক" * 200) for _ in range(40)], date(2027, 1, 24))
    assert len(big) <= 4096


def test_render_reminder_formats_event_and_escapes():
    inst = make_inst()
    ev = TimelineEvent(
        cycle_id=1,
        event_type="exam",
        date=date(2027, 1, 24),
        time_text="সকাল ১০টা",
        display_bn="ভর্তি পরীক্ষা <script>x</script>",
        verification="official",
    )
    out = render_reminder(ev, inst)
    assert "২৪ জানুয়ারি ২০২৭" in out
    assert "সকাল ১০টা" in out
    assert "<script>" not in out
    assert "&lt;script&gt;x&lt;/script&gt;" in out
    assert "ঢাকা বিশ্ববিদ্যালয়" in out
    assert "#DU" in out
    assert len(out) <= 4096


def test_render_reminder_sanitizes_unsafe_display_and_time():
    inst = make_inst()
    ev = TimelineEvent(
        cycle_id=1,
        event_type="exam",
        date=date(2027, 1, 24),
        time_text="কল করুন ০১৭১২-৩৪৫৬৭৮",
        display_bn="ভর্তি পরীক্ষা evil.com এ দেখুন",
        verification="official",
    )
    out = render_reminder(ev, inst)
    assert "evil.com" not in out
    assert "০১৭১২" not in out
    assert "ভর্তি পরীক্ষা" in out
    assert "২৪ জানুয়ারি ২০২৭" in out
