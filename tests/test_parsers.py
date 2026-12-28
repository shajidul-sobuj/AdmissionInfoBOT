import json
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import pytest

from admission_bot.collect.parsers import (
    FoundLink,
    page_watch_diff,
    parse_html_links,
    parse_json_links,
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
    assert {line for b in new1 for line in b.lines} <= set(all1)
    new2, all2 = page_watch_diff(html, all1)
    assert new2 == [] and all2 == all1
    changed = html.replace("</body>", "<p>ভর্তি পরীক্ষার আবেদন শুরু ২০ জানুয়ারি</p><p>Footer misc</p></body>")
    new3, _ = page_watch_diff(changed, all1)
    assert [b.title for b in new3] == ["ভর্তি পরীক্ষার আবেদন শুরু ২০ জানুয়ারি"]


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


KU_CFG = {
    "json_items": "notices",
    "json_title": ["title_bn", "title"],
    "json_url": "document_url",
    "json_date": "published_on",
}
JU_CFG = {
    "json_items": "data",
    "json_title": ["title_bn", "title_en"],
    "json_url": "url",
    "json_date": "published_at",
}


def test_ku_json_api_yields_notice_pdfs_with_absolute_urls_and_dates():
    links = parse_json_links(read("ku_notices.json"), "https://admission.ku.ac.bd/api/public/notices", KU_CFG)
    assert len(links) == 9
    first = links[0]
    assert first.url == "https://admission.ku.ac.bd/api/public/notices/8/document"
    assert first.title.startswith("A ইউনিটের MCQ অংশের সংশোধিত নম্বর বণ্টন")
    assert first.published_at is not None and first.published_at.date().isoformat() == "2026-12-22"
    assert links[-1].url == "https://admission.ku.ac.bd/api/public/circulars/D"


def test_ju_json_api_yields_notices():
    links = parse_json_links(read("ju_notices.json"), "https://api.juadmission.org/api/v1/notices", JU_CFG)
    assert len(links) == 8
    assert all(x.url.startswith("https://api.juadmission.org/storage/uploads/") for x in links)
    assert all(x.title for x in links) and all(x.published_at for x in links)


def test_json_links_skip_items_without_url_or_title_and_apply_keywords():
    content = (
        '{"data": [{"title": "ভর্তি বিজ্ঞপ্তি", "url": "/a.pdf"}, {"title": "", "url": "/b.pdf"},'
        ' {"title": "নিয়োগ বিজ্ঞপ্তি", "url": "/c.pdf"}, {"title": "ভর্তি ফলাফল"}, "junk"]}'
    )
    cfg = {"json_items": "data", "json_title": "title", "json_url": "url", "exclude_keywords": ["নিয়োগ"]}
    links = parse_json_links(content, "https://x.ac.bd/api/n", cfg)
    assert [x.url for x in links] == ["https://x.ac.bd/a.pdf"]
    assert links[0].published_at is None


def test_json_links_empty_for_wrong_shape():
    assert parse_json_links('{"other": 1}', "https://x.ac.bd/api", {"json_items": "data"}) == []
    assert parse_json_links("not json", "https://x.ac.bd/api", {"json_items": "data"}) == []


WP_CFG = {
    "json_items": "posts",
    "json_title": "title.rendered",
    "json_url": "link",
    "json_file": "content.rendered",
    "json_date": "date",
}


def _wp(content: str, title: str = "MBA Admission &#8211; 2027") -> str:
    post = {
        "date": "2026-12-22T09:00:00",
        "title": {"rendered": title},
        "link": "https://x.edu.bd/n/",
        "content": {"rendered": content},
    }
    return json.dumps([post])


def test_wordpress_api_uses_the_attached_file_and_a_clean_title():
    html = (
        '<a href="https://x.edu.bd/apply">Apply</a><a href="/up/notice.PDF?x=1">file</a><img src="/up/a.jpg">'
    )
    (link,) = parse_json_links(_wp(html), "https://x.edu.bd/wp-json/wp/v2/posts", WP_CFG)
    assert link.url == "https://x.edu.bd/up/notice.PDF?x=1" and link.title == "MBA Admission – 2027"
    assert link.published_at.isoformat() == "2026-12-22T09:00:00+06:00"


def test_wordpress_api_uses_an_image_only_when_the_page_has_no_text():
    url = "https://x.edu.bd/wp-json/wp/v2/posts"
    scan = '<figure><a href="/up/scan.jpg"><img src="/up/scan-300x200.jpg"></a></figure>'
    assert parse_json_links(_wp(scan), url, WP_CFG)[0].url == "https://x.edu.bd/up/scan.jpg"
    text = "<p>" + "ভর্তি পরীক্ষা ১০ জানুয়ারি। " * 20 + '</p><img src="/up/logo.png">'
    assert parse_json_links(_wp(text), url, WP_CFG)[0].url == "https://x.edu.bd/n/"
    assert parse_json_links(_wp(""), url, WP_CFG)[0].url == "https://x.edu.bd/n/"


def test_attachment_resolves_against_the_post_and_offsite_ones_are_ignored():
    api = "https://x.edu.bd/wp-json/wp/v2/posts"

    def allowed(url: str) -> bool:
        return url.startswith("https://x.edu.bd/")

    assert (
        parse_json_links(_wp('<a href="a.pdf">f</a>'), api, WP_CFG, allowed)[0].url
        == "https://x.edu.bd/n/a.pdf"
    )
    offsite = '<a href="https://evil.example/a.pdf">f</a>'
    assert parse_json_links(_wp(offsite), api, WP_CFG, allowed)[0].url == "https://x.edu.bd/n/"
    assert parse_json_links(_wp(offsite + '<img src="/s.jpg">'), api, WP_CFG, allowed)[0].url.endswith(
        "/s.jpg"
    )


def test_one_malformed_url_does_not_fail_the_whole_api():
    items = [{"title": "ভর্তি ১", "url": "http://[bad"}, {"title": "ভর্তি ২", "url": "/ok.pdf"}]
    links = parse_json_links(json.dumps({"data": items}), "https://x.ac.bd/api", {"json_items": "data"})
    assert [x.title for x in links] == ["ভর্তি ২"]
    bad = '<a href="http://[bad/a.pdf">x</a>'
    assert parse_json_links(_wp(bad), "https://x.edu.bd/api", WP_CFG)[0].url == "https://x.edu.bd/n/"


def test_json_base_completes_bare_file_names():
    """The agricultural cluster's API gives only a file name; the file is served from another path."""
    cfg = {
        "json_items": "data",
        "json_title": "title",
        "json_url": "download_link",
        "json_date": "date",
        "json_base": "https://acas.edu.bd/api/file/download/notice/",
    }
    content = '{"data": [{"title": "ভর্তি বিজ্ঞপ্তি", "date": "2026-11-23", "download_link": "c7e7.pdf"}]}'
    links = parse_json_links(content, "https://acas.edu.bd/api/base-data/get-notice-list?limit=50", cfg)
    assert [x.url for x in links] == ["https://acas.edu.bd/api/file/download/notice/c7e7.pdf"]


SCHEDULE = [("Application closing date", "07-January-2027"), ("Admit card download", "20-January-2027")]


def _page(rows, extra=""):
    cells = "".join(f"<tr><td>{a}</td><td>{b}</td></tr>" for a, b in rows)
    return f"<body><p>Undergraduate</p><table>{cells}</table>{extra}</body>"


def test_a_schedule_table_is_one_piece_of_news():
    [block], _ = page_watch_diff(_page(SCHEDULE), [])
    assert block.text.split("\n") == [x for row in SCHEDULE for x in row]


def test_a_changed_date_is_news_with_its_label():
    _, before = page_watch_diff(_page(SCHEDULE), [])
    moved = [SCHEDULE[0], ("Admit card download", "24-January-2027")]
    [block], _ = page_watch_diff(_page(moved), before)
    assert block.title == "Admit card download: 24-January-2027"
    assert block.text == "Admit card download\n24-January-2027"


def test_separate_announcements_stay_separate():
    a, b = "আইবিএ ইউনিটের ভর্তি পরীক্ষার ফলাফল প্রকাশিত হয়েছে", "বিজ্ঞান ইউনিটের ভর্তি পরীক্ষার আসনবিন্যাস প্রকাশিত হয়েছে"
    blocks, _ = page_watch_diff(f"<body><p>{a}</p><p>{b}</p></body>", [])
    assert [x.title for x in blocks] == [a, b]


def test_bare_file_links_take_the_title_and_date_of_their_row():
    html = """<div><span><b>26</b> Dec 26</span><p>ডি-ইউনিটে ১ম বর্ষ ভর্তি বিজ্ঞপ্তি</p>
    <a href="/n/1.pdf">VIEW <i></i></a></div>
    <table><tr><td>4</td><td>Eligible Candidates List</td><td>Published</td><td>Dec 20, 2026</td>
    <td><a href="/n/2.pdf">Download</a></td></tr></table>"""
    found = parse_html_links(html, "https://x.ac.bd", {"link_contains": "/n/"})
    got = [(x.title, x.published_at and x.published_at.date().isoformat()) for x in found]
    assert got == [
        ("ডি-ইউনিটে ১ম বর্ষ ভর্তি বিজ্ঞপ্তি", "2026-12-26"),
        ("Eligible Candidates List", "2026-12-20"),
    ]


@pytest.mark.parametrize("encoding", ["utf-8", "utf-16"])
def test_a_feed_with_entity_definitions_is_refused(encoding):
    bomb = '<!DOCTYPE x [<!ENTITY a "aaaa">]><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"></urlset>'
    with (
        patch("admission_bot.collect.parsers._is_sitemap", return_value=True),
        patch("admission_bot.collect.parsers.ET.fromstring") as parse,
    ):
        assert parse_rss(bomb.encode(encoding), {}) == []
    parse.assert_not_called()


def test_when_only_the_end_of_a_period_is_new_the_start_is_kept():
    page = "<p>Admit Card Download (A-Unit)</p><p>18-12-2026 <span>to</span> {}</p>"
    _, before = page_watch_diff(page.format("28-12-2026"), [])
    [block], _ = page_watch_diff(page.format("31-12-2026"), before)
    assert "18-12-2026" in block.text and "31-12-2026" in block.text
    assert block.title == "Admit Card Download (A-Unit): 31-12-2026"
