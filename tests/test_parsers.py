from datetime import datetime
from pathlib import Path

from admission_bot.collect.parsers import (
    FoundLink,
    page_watch_diff,
    parse_html_links,
    parse_rss,
    rss_has_entries,
)

FIX = Path(__file__).parent / "fixtures"


def read(name: str) -> str:
    return (FIX / name).read_text(encoding="utf-8")


def test_nu_fixture_yields_absolute_notice_links():
    links = parse_html_links(
        read("nu_notices.html"),
        "https://www.nu.ac.bd/admission-notice.php",
        {"link_contains": "uploads/notices/"},
    )
    assert len(links) >= 10
    assert all("uploads/notices/" in link.url for link in links)
    assert all(link.url.startswith("https://www.nu.ac.bd/uploads/notices/") for link in links)
    assert len({link.url for link in links}) == len(links)  # icon + text anchors merged
    assert all(link.title.strip() for link in links)  # text anchor title wins over the image anchor


def test_nu_published_date_from_filename():
    links = parse_html_links(
        read("nu_notices.html"),
        "https://www.nu.ac.bd/admission-notice.php",
        {"link_contains": "uploads/notices/"},
    )
    first = links[0]
    assert first.url.endswith("notice_7963_pub_date_17122026.pdf")
    assert isinstance(first.published_at, datetime)
    assert (first.published_at.year, first.published_at.month, first.published_at.day) == (2026, 12, 17)


def test_dghs_fixture_only_admission_links():
    cfg = {
        "include_keywords": ["মেডিকেল", "ডেন্টাল", "এমবিবিএস", "বিডিএস", "MBBS", "BDS"],
        "require_keywords": ["ভর্তি", "admission"],
        "exclude_keywords": ["নিয়োগ", "HRIS", "টেন্ডার"],
    }
    links = parse_html_links(read("dghs_home.html"), "https://dghs.gov.bd/", cfg)
    titles = [link.title for link in links]
    assert titles and all("ভর্তি" in t for t in titles)
    assert not any("নিয়োগ" in t or "HRIS" in t or "টেন্ডার" in t for t in titles)
    assert all(link.url.startswith("https://dghs.gov.bd/pages/") for link in links)


def test_exclude_keywords_beat_require_keywords():
    html = '<a href="/a">ভর্তি নিয়োগ বিজ্ঞপ্তি</a><a href="/b">ভর্তি বিজ্ঞপ্তি</a>'
    links = parse_html_links(
        html, "https://x.test/", {"require_keywords": ["ভর্তি"], "exclude_keywords": ["নিয়োগ"]}
    )
    assert [link.url for link in links] == ["https://x.test/b"]


def test_html_without_config_keeps_only_admission_related():
    html = '<a href="/a">Admission circular</a><a href="/b">Contact us</a><a href="#top">ভর্তি</a>'
    links = parse_html_links(html, "https://x.test/", {})
    assert [link.url for link in links] == ["https://x.test/a"]


def test_rss_require_keywords_only():
    cfg = {"require_keywords": ["ভর্তি", "গুচ্ছ", "এমবিবিএস", "admission"]}
    links = parse_rss((FIX / "prothomalo.rss").read_bytes(), cfg)
    assert len(links) >= 3
    assert all(any(k in link.title for k in cfg["require_keywords"]) for link in links)
    assert all(link.url.startswith("https://www.prothomalo.com/") for link in links)
    assert all(link.published_at is not None for link in links)


def test_rss_has_entries():
    assert rss_has_entries((FIX / "prothomalo.rss").read_bytes())
    assert not rss_has_entries(b"<html>not a feed</html>")


def test_page_watch_diff_returns_only_new_admission_lines():
    html = read("du_portal.html")
    new1, all1 = page_watch_diff(html, [])
    assert all1 and new1
    assert set(new1) <= set(all1)
    new2, all2 = page_watch_diff(html, all1)
    assert new2 == [] and all2 == all1
    changed = html.replace("</body>", "<p>ভর্তি পরীক্ষার আবেদন শুরু ২০ জানুয়ারি</p><p>Footer misc</p></body>")
    new3, _ = page_watch_diff(changed, all1)
    assert new3 == ["ভর্তি পরীক্ষার আবেদন শুরু ২০ জানুয়ারি"]


def test_found_link_dataclass():
    link = FoundLink(url="u", title="t", published_at=None)
    assert link.url == "u"


def test_link_contains_matches_path_only():
    html = (
        '<a href="https://x.test/news?next=/uploads/notices/a.pdf">ভর্তি এক</a>'
        '<a href="https://uploads-notices.test/uploads/notices.php">ভর্তি দুই</a>'
        '<a href="https://x.test/uploads/notices/c.pdf?dl=1">ভর্তি তিন</a>'
    )
    links = parse_html_links(html, "https://x.test/", {"link_contains": "uploads/notices/"})
    assert [link.url for link in links] == ["https://x.test/uploads/notices/c.pdf?dl=1"]


def test_canonical_url_strips_tracking_params():
    from admission_bot.text import canonical_url

    assert (
        canonical_url(
            "https://www.du.ac.bd/notice?id=42&utm_source=fb&utm_medium=social&fbclid=abc&gclid=xyz"
        )
        == "https://www.du.ac.bd/notice?id=42"
    )
    assert canonical_url("https://www.du.ac.bd/notice/?UTM_CAMPAIGN=test") == "https://www.du.ac.bd/notice"
