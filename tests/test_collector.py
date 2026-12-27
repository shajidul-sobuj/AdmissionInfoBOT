import hashlib
import ipaddress
from datetime import UTC, datetime, timedelta
from io import BytesIO
from pathlib import Path

import httpx
import pytest
import respx
import yaml
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from admission_bot.collect.collector import MAX_TEXT_CHARS, collect, extract_pdf_text
from admission_bot.collect.http import make_http_client
from admission_bot.collect.parsers import _passes_keywords, parse_html_links, parse_rss, rss_has_entries
from admission_bot.config import Settings
from admission_bot.db.models import AppSetting, Document, Institution, Post, Source
from admission_bot.registry.loader import DEFAULT_SEED
from admission_bot.storage import Storage
from admission_bot.text import content_hash, strip_nul

FIX = Path(__file__).parent / "fixtures"
NU_URL = "https://www.nu.ac.bd/admission-notice.php"
NOW = datetime(2026, 12, 22, 10, 0, tzinfo=UTC)


def make_pdf(text: str) -> bytes:
    """Minimal one-page PDF with a text line (hand-built so no binary fixture is committed)."""
    stream = f"BT /F1 18 Tf 50 700 Td ({text}) Tj ET".encode()
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    buf = BytesIO()
    buf.write(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objs, 1):
        offsets.append(buf.tell())
        buf.write(f"{i} 0 obj\n".encode() + body + b"\nendobj\n")
    xref = buf.tell()
    buf.write(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode())
    for off in offsets:
        buf.write(f"{off:010d} 00000 n \n".encode())
    buf.write(f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return buf.getvalue()


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None, max_items_per_source=5)


@pytest.fixture
def storage(tmp_path) -> Storage:
    return Storage(local_dir=tmp_path / "store")


PUBLIC_IP = "93.184.216.34"
FAKE_DNS = {"internal.nu.ac.bd": "10.0.0.5", "metadata.nu.ac.bd": "169.254.169.254"}


def fake_resolver(host: str) -> list[str]:
    """No real DNS in tests: IP literals map to themselves, known names to fake IPs, others are public."""
    try:
        ipaddress.ip_address(host)
        return [host]
    except ValueError:
        return [FAKE_DNS.get(host, PUBLIC_IP)]


@pytest.fixture
def client(settings):
    with make_http_client(settings, resolver=fake_resolver) as c:
        yield c


def add_source(db: Session, **kw) -> Source:
    inst = db.scalar(select(Institution).where(Institution.slug == "nu"))
    if inst is None:
        inst = Institution(slug="nu", name_bn="জাবি", name_en="NU", category="public")
        db.add(inst)
        db.flush()
    defaults = dict(
        name="NU", url=NU_URL, kind="html", tier=1, institution_id=inst.id,
        parser_config={"link_contains": "uploads/notices/"},
    )  # fmt: skip
    defaults.update(kw)
    src = Source(**defaults)
    db.add(src)
    db.commit()
    return src


def mock_nu(router: respx.MockRouter, html: str | None = None):
    router.get(NU_URL).respond(200, text=html or (FIX / "nu_notices.html").read_text(encoding="utf-8"))
    router.get(url__regex=r"https://www\.nu\.ac\.bd/uploads/notices/.*\.pdf").respond(
        200, content=make_pdf("Admission notice 2026"), headers={"content-type": "application/pdf"}
    )


def doc_count(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(Document))


def test_new_links_become_documents(db, client, storage, settings):
    src = add_source(db)
    with respx.mock(assert_all_called=False) as router:
        mock_nu(router)
        stats = collect(db, client, storage, settings, NOW)
    assert stats == {"sources_ok": 1, "sources_failed": 0, "new_documents": 5, "alerts": 0}
    docs = db.scalars(select(Document)).all()
    assert len(docs) == 5  # capped at max_items_per_source
    d = docs[0]
    assert d.url.startswith("https://www.nu.ac.bd/uploads/notices/")
    assert d.status == "fetched" and d.tier == 1 and d.institution_id == src.institution_id
    assert d.baseline is False  # dated this week, so it is news although the source is new
    assert docs[-1].baseline is True
    assert d.fetched_at is not None and d.title
    db.refresh(src)
    assert src.baseline_done is True and src.fail_count == 0 and src.last_success_at is not None


def test_seen_link_not_duplicated(db, client, storage, settings):
    add_source(db)
    with respx.mock(assert_all_called=False) as router:
        mock_nu(router)
        collect(db, client, storage, settings, NOW)
        first = doc_count(db)
        stats = collect(db, client, storage, settings, NOW + timedelta(minutes=30))
    assert first == 5 and doc_count(db) == 5
    assert stats["new_documents"] == 0


def test_documents_after_baseline_are_not_baseline(db, client, storage, settings):
    add_source(db)
    html = (FIX / "nu_notices.html").read_text(encoding="utf-8")
    new_row = (
        '<tr><td><a href="uploads/notices/notice_9999_pub_date_22122026.pdf">নতুন ভর্তি বিজ্ঞপ্তি</a></td></tr>'
    )
    with respx.mock(assert_all_called=False) as router:
        mock_nu(router)
        collect(db, client, storage, settings, NOW)
        mock_nu(router, html.replace("<tbody>", "<tbody>" + new_row, 1))
        stats = collect(db, client, storage, settings, NOW + timedelta(minutes=30))
    assert stats["new_documents"] == 1
    newest = db.scalar(select(Document).where(Document.title == "নতুন ভর্তি বিজ্ঞপ্তি"))
    assert newest.baseline is False


def test_failing_source_counts_and_alerts_at_3(db, client, storage, settings):
    bad = add_source(db, name="Bad", url="https://down.test/notices", parser_config={"link_contains": "x"})
    good = add_source(db)
    with respx.mock(assert_all_called=False) as router:
        mock_nu(router)
        router.get("https://down.test/notices").respond(500)
        for i in range(3):
            stats = collect(db, client, storage, settings, NOW + timedelta(minutes=30 * i))
            assert stats["sources_failed"] == 1 and stats["sources_ok"] == 1
        db.refresh(bad)
        assert bad.fail_count == 3 and "500" in bad.last_error
        alerts = db.scalars(select(Post).where(Post.kind == "alert")).all()
        assert len(alerts) == 1 and stats["alerts"] == 1
        assert alerts[0].status == "scheduled" and alerts[0].scheduled_for is not None
        assert "Bad" in alerts[0].text and "500" in alerts[0].text
        stats = collect(db, client, storage, settings, NOW + timedelta(hours=3))
        assert stats["alerts"] == 0
        assert db.scalar(select(func.count()).select_from(Post).where(Post.kind == "alert")) == 1
    db.refresh(good)
    assert good.fail_count == 0 and doc_count(db) == 5  # other source still collected


def test_success_resets_fail_count(db, client, storage, settings):
    src = add_source(db, fail_count=2, last_error="old")
    with respx.mock(assert_all_called=False) as router:
        mock_nu(router)
        collect(db, client, storage, settings, NOW)
    db.refresh(src)
    assert src.fail_count == 0 and src.last_error is None


def test_zero_links_counts_as_failure(db, client, storage, settings):
    """Page with no anchors at all (layout changed / empty) is a failure."""
    src = add_source(db)
    with respx.mock(assert_all_called=False) as router:
        router.get(NU_URL).respond(200, text="<html><body><p>Maintenance</p></body></html>")
        stats = collect(db, client, storage, settings, NOW)
    assert stats["sources_failed"] == 1 and stats["new_documents"] == 0
    db.refresh(src)
    assert src.fail_count == 1 and "no links" in src.last_error.lower()
    assert src.baseline_done is False


def test_filtered_to_zero_is_healthy(db, client, storage, settings):
    src = add_source(
        db, name="DGHS", url="https://dghs.test/", parser_config={"require_keywords": ["ভর্তি"]}, fail_count=2
    )
    with respx.mock(assert_all_called=False) as router:
        router.get("https://dghs.test/").respond(
            200, text='<a href="/hris">HRIS2</a><a href="/tender">ই-টেন্ডারিং</a>'
        )
        stats = collect(db, client, storage, settings, NOW)
    assert stats["sources_ok"] == 1 and stats["sources_failed"] == 0 and stats["alerts"] == 0
    db.refresh(src)
    assert src.fail_count == 0 and src.last_success_at is not None and src.baseline_done is True
    assert db.scalar(select(func.count()).select_from(Post)) == 0


def test_error_document_retried_next_run(db, client, storage, settings):
    add_source(db)
    with respx.mock(assert_all_called=False) as router:
        router.get(NU_URL).respond(200, text=(FIX / "nu_notices.html").read_text(encoding="utf-8"))
        pdf = router.get(url__regex=r".*\.pdf")
        pdf.side_effect = [httpx.Response(503)] * 5 + [
            httpx.Response(200, content=make_pdf("Retry ok"), headers={"content-type": "application/pdf"})
        ] * 5
        collect(db, client, storage, settings, NOW)
        assert {d.status for d in db.scalars(select(Document))} == {"error"}
        assert {d.attempts for d in db.scalars(select(Document))} == {1}
        stats = collect(db, client, storage, settings, NOW + timedelta(minutes=30))
    assert stats["new_documents"] == 0
    docs = db.scalars(select(Document)).all()
    assert all(d.status == "fetched" and d.attempts == 2 and d.error is None for d in docs)
    assert all("Retry ok" in d.text and d.fetched_at is not None for d in docs)


def test_error_document_gives_up_after_3(db, client, storage, settings):
    add_source(db)
    with respx.mock(assert_all_called=False) as router:
        router.get(NU_URL).respond(200, text=(FIX / "nu_notices.html").read_text(encoding="utf-8"))
        pdf = router.get(url__regex=r".*\.pdf").respond(500)
        for i in range(5):
            collect(db, client, storage, settings, NOW + timedelta(minutes=30 * i))
        assert pdf.call_count == 5 * 3  # 5 docs x 3 attempts, then no more
    docs = db.scalars(select(Document)).all()
    assert all(d.status == "error" and d.attempts == 3 for d in docs)


def test_pdf_stored_and_text_extracted(db, client, storage, settings, tmp_path):
    add_source(db)
    with respx.mock(assert_all_called=False) as router:
        mock_nu(router)
        collect(db, client, storage, settings, NOW)
    d = db.scalars(select(Document)).first()
    assert "Admission notice 2026" in d.text
    assert d.storage_path
    assert (tmp_path / "store" / d.storage_path).read_bytes().startswith(b"%PDF")


def test_scanned_pdf_has_empty_text(db, client, storage, settings):
    add_source(db)
    blank = make_pdf("")
    with respx.mock(assert_all_called=False) as router:
        router.get(NU_URL).respond(200, text=(FIX / "nu_notices.html").read_text(encoding="utf-8"))
        router.get(url__regex=r".*\.pdf").respond(
            200, content=blank, headers={"content-type": "application/pdf"}
        )
        collect(db, client, storage, settings, NOW)
    d = db.scalars(select(Document)).first()
    assert d.text == "" and d.status == "fetched" and d.storage_path


def test_body_fetch_failure_marks_document_error_not_source(db, client, storage, settings):
    src = add_source(db)
    with respx.mock(assert_all_called=False) as router:
        router.get(NU_URL).respond(200, text=(FIX / "nu_notices.html").read_text(encoding="utf-8"))
        router.get(url__regex=r".*\.pdf").respond(404)
        stats = collect(db, client, storage, settings, NOW)
    assert stats["sources_ok"] == 1 and stats["new_documents"] == 5
    docs = db.scalars(select(Document)).all()
    assert all(d.status == "error" and "404" in d.error for d in docs)
    db.refresh(src)
    assert src.fail_count == 0


def test_rss_source_collects_matching_items_and_html_text(db, client, storage, settings):
    add_source(
        db, name="PA", url="https://www.prothomalo.com/stories.rss", kind="rss", tier=2,
        parser_config={"require_keywords": ["ভর্তি", "গুচ্ছ", "admission"]},
    )  # fmt: skip
    with respx.mock(assert_all_called=False) as router:
        router.get("https://www.prothomalo.com/stories.rss").respond(
            200, content=(FIX / "prothomalo.rss").read_bytes()
        )
        router.get(url__regex=r"https://www\.prothomalo\.com/(?!stories\.rss).*").respond(
            200, text="<html><head><style>.a{}</style><script>var x=1</script></head>"
            "<body><article><p>ভর্তি পরীক্ষা সংবাদ</p></article></body></html>",
        )  # fmt: skip
        stats = collect(db, client, storage, settings, NOW)
    assert stats["new_documents"] >= 3
    d = db.scalars(select(Document)).first()
    assert d.tier == 2 and "ভর্তি পরীক্ষা সংবাদ" in d.text and "var x" not in d.text and ".a{}" not in d.text


def test_empty_rss_feed_is_failure_but_no_admission_items_is_not(db, client, storage, settings):
    src = add_source(
        db, name="PA", url="https://news.test/feed.rss", kind="rss", tier=2,
        parser_config={"require_keywords": ["zzzz-nomatch"]},
    )  # fmt: skip
    with respx.mock(assert_all_called=False) as router:
        router.get("https://news.test/feed.rss").respond(200, content=(FIX / "prothomalo.rss").read_bytes())
        stats = collect(db, client, storage, settings, NOW)
        assert stats["sources_ok"] == 1 and stats["new_documents"] == 0
        router.get("https://news.test/feed.rss").respond(200, content=b"<html>maintenance</html>")
        stats = collect(db, client, storage, settings, NOW)
        assert stats["sources_failed"] == 1
    db.refresh(src)
    assert src.fail_count == 1


def test_page_watch_creates_documents_for_new_lines_only(db, client, storage, settings):
    src = add_source(db, name="DU", url="https://admission.du.test/", kind="page_watch", parser_config={})
    html = (FIX / "du_portal.html").read_text(encoding="utf-8")
    with respx.mock(assert_all_called=False) as router:
        router.get("https://admission.du.test/").respond(200, text=html)
        collect(db, client, storage, settings, NOW)
        first = db.scalars(select(Document)).all()
        assert first and all(d.url.startswith("https://admission.du.test/#") for d in first)
        assert [d.title for d in first] == ["DU"]
        assert db.get(AppSetting, f"page_watch:{src.id}") is not None
        stats = collect(db, client, storage, settings, NOW + timedelta(minutes=30))
        assert stats["new_documents"] == 0 and stats["sources_ok"] == 1
        router.get("https://admission.du.test/").respond(
            200, text=html.replace("</body>", "<p>ভর্তি পরীক্ষার ফলাফল প্রকাশিত</p></body>")
        )
        stats = collect(db, client, storage, settings, NOW + timedelta(hours=1))
    assert stats["new_documents"] == 1
    newest = db.scalar(select(Document).where(Document.title == "ভর্তি পরীক্ষার ফলাফল প্রকাশিত"))
    assert newest.baseline is False and newest.status == "fetched"


def test_insecure_tls_source_uses_verify_false_client(db, client, storage, settings, monkeypatch):
    add_source(db, parser_config={"link_contains": "uploads/notices/", "insecure_tls": True})
    seen: list[bool] = []
    import admission_bot.collect.collector as mod

    real = mod.make_http_client

    def spy(s, verify=True, **kw):
        seen.append(verify)
        return real(s, verify=verify, **kw)

    monkeypatch.setattr(mod, "make_http_client", spy)
    with respx.mock(assert_all_called=False) as router:
        mock_nu(router)
        collect(db, client, storage, settings, NOW)
    assert seen == [False]


def test_disabled_source_skipped(db, client, storage, settings):
    add_source(db, enabled=False)
    stats = collect(db, client, storage, settings, NOW)
    assert stats == {"sources_ok": 0, "sources_failed": 0, "new_documents": 0, "alerts": 0}


def test_storage_local_and_supabase(tmp_path):
    local = Storage(local_dir=tmp_path / "s")
    key = local.put("a/b.pdf", b"%PDF-x", "application/pdf")
    assert (tmp_path / "s" / key).read_bytes() == b"%PDF-x"
    with pytest.raises(ValueError):
        local.put("../evil.pdf", b"x", "application/pdf")

    s = Settings(_env_file=None, supabase_url="https://abc.supabase.co", supabase_service_key="secret-key")
    remote = Storage.from_settings(s)
    with respx.mock() as router:
        route = router.post("https://abc.supabase.co/storage/v1/object/documents/a/b.pdf").respond(
            200, json={}
        )
        assert remote.put("a/b.pdf", b"%PDF-x", "application/pdf") == "a/b.pdf"
        req = route.calls.last.request
        assert req.headers["authorization"] == "Bearer secret-key"
        assert req.headers["x-upsert"] == "true" and req.headers["content-type"] == "application/pdf"
        router.post("https://abc.supabase.co/storage/v1/object/documents/c.pdf").respond(
            400, json={"m": "bad"}
        )
        with pytest.raises(httpx.HTTPStatusError) as ei:
            remote.put("c.pdf", b"x", "application/pdf")
        assert "secret-key" not in str(ei.value)


def test_http_client_defaults(settings):
    with make_http_client(settings) as c:
        assert "Mozilla" in c.headers["user-agent"] and c.timeout.read == settings.http_timeout_seconds


def html_with_links(*hrefs: str) -> str:
    return (
        "<html><body>"
        + "".join(f'<a href="{h}">ভর্তি বিজ্ঞপ্তি {i}</a>' for i, h in enumerate(hrefs))
        + "</body></html>"
    )


@pytest.mark.parametrize("host", ["169.254.169.254", "127.0.0.1", "internal.nu.ac.bd", "metadata.nu.ac.bd"])
def test_rejects_private_ip_link(db, client, storage, settings, host):
    """Even when the host is explicitly allowed, private/loopback/link-local targets are never requested."""
    add_source(db, parser_config={"link_contains": "uploads/notices/", "allowed_hosts": [host]})
    url = f"http://{host}/uploads/notices/a.pdf"
    with respx.mock(assert_all_called=False) as router:
        router.get(NU_URL).respond(200, text=html_with_links(url))
        trap = router.get(url__regex=r"http://.*/uploads/notices/a\.pdf").respond(200, content=make_pdf("x"))
        stats = collect(db, client, storage, settings, NOW)
    assert trap.call_count == 0
    d = db.scalars(select(Document)).one()
    assert d.status == "error" and "non-public" in d.error and stats["sources_ok"] == 1


def test_non_http_scheme_skipped(db, client, storage, settings):
    add_source(db, parser_config={"link_contains": "a.pdf"})
    with respx.mock(assert_all_called=False) as router:
        router.get(NU_URL).respond(200, text=html_with_links("ftp://www.nu.ac.bd/a.pdf", "file:///etc/a.pdf"))
        stats = collect(db, client, storage, settings, NOW)
    assert doc_count(db) == 0 and stats["new_documents"] == 0


def test_redirect_to_private_ip_blocked(db, client, storage, settings):
    # allow-listed so host_allowed passes and the SSRF hook itself is what blocks the hop
    add_source(db, parser_config={"link_contains": "uploads/notices/", "allowed_hosts": ["169.254.169.254"]})
    url = "https://www.nu.ac.bd/uploads/notices/a.pdf"
    with respx.mock(assert_all_called=False) as router:
        router.get(NU_URL).respond(200, text=html_with_links(url))
        router.get(url).respond(302, headers={"location": "https://169.254.169.254/latest/meta-data/"})
        trap = router.get("https://169.254.169.254/latest/meta-data/").respond(200, text="secret")
        collect(db, client, storage, settings, NOW)
    assert trap.call_count == 0
    d = db.scalars(select(Document)).one()
    assert d.status == "error" and "non-public" in d.error


def test_offsite_link_skipped_unless_allowed(db, client, storage, settings):
    src = add_source(db)
    offsite = "https://evil.example.com/uploads/notices/a.pdf"
    same_reg = "https://admission.nu.ac.bd/uploads/notices/b.pdf"
    with respx.mock(assert_all_called=False) as router:
        router.get(NU_URL).respond(200, text=html_with_links(offsite, same_reg))
        evil = router.get(offsite).respond(200, content=make_pdf("evil"))
        router.get(same_reg).respond(200, content=make_pdf("ok"))
        collect(db, client, storage, settings, NOW)
        assert evil.call_count == 0
        assert [d.url for d in db.scalars(select(Document))] == [same_reg]  # subdomain of nu.ac.bd allowed
        src.parser_config = {**src.parser_config, "allowed_hosts": ["evil.example.com"]}
        db.commit()
        collect(db, client, storage, settings, NOW + timedelta(minutes=30))
    assert evil.call_count == 1
    assert db.scalar(select(Document).where(Document.url == offsite)).status == "fetched"


def test_oversize_download_aborts(db, client, storage, settings):
    settings.max_download_bytes = 100_000
    add_source(db)
    big = make_pdf("x") + b"0" * 300_000
    with respx.mock(assert_all_called=False) as router:
        router.get(NU_URL).respond(200, text=(FIX / "nu_notices.html").read_text(encoding="utf-8"))
        router.get(url__regex=r".*\.pdf").respond(
            200, content=big, headers={"content-type": "application/pdf"}
        )
        stats = collect(db, client, storage, settings, NOW)
    assert stats["sources_ok"] == 1
    docs = db.scalars(select(Document)).all()
    assert docs and all(d.status == "error" and "exceeds" in d.error and d.storage_path is None for d in docs)


def test_text_capped(db, client, storage, settings):
    assert MAX_TEXT_CHARS == 50_000
    pdf_text = extract_pdf_text(make_pdf("A" * 80_000))
    assert len(pdf_text) == MAX_TEXT_CHARS
    add_source(db)
    with respx.mock(assert_all_called=False) as router:
        router.get(NU_URL).respond(200, text=html_with_links("https://www.nu.ac.bd/uploads/notices/a.html"))
        router.get("https://www.nu.ac.bd/uploads/notices/a.html").respond(
            200, text="<html><body><article>" + "ভ" * 120_000 + "</article></body></html>"
        )
        collect(db, client, storage, settings, NOW)
    assert len(db.scalars(select(Document)).one().text) == MAX_TEXT_CHARS


def test_nul_bytes_stripped(db, client, storage, settings):
    add_source(db)
    url = "https://www.nu.ac.bd/uploads/notices/a.html"
    with respx.mock(assert_all_called=False) as router:
        router.get(NU_URL).respond(
            200, text=f'<a href="{url}">ভর্তি\x00 বিজ্ঞপ্তি</a>'.replace("\\\x00", "\x00")
        )
        router.get(url).respond(
            200, text="<html><body><article>ভর্তি\x00 পরীক্ষা \x00ফল</article></body></html>"
        )
        collect(db, client, storage, settings, NOW)
    d = db.scalars(select(Document)).one()
    assert "\x00" not in d.text and "\x00" not in d.title
    assert "ভর্তি পরীক্ষা ফল" in d.text


def test_nul_in_pdf_text_stripped_end_to_end(db, client, storage, settings, monkeypatch):
    import admission_bot.collect.collector as mod

    monkeypatch.setattr(mod, "extract_pdf_text", lambda data: "ভর্তি\x00 নোটিশ\x00")
    add_source(db)
    with respx.mock(assert_all_called=False) as router:
        mock_nu(router)
        collect(db, client, storage, settings, NOW)
    docs = db.scalars(select(Document)).all()
    assert docs and all(d.text == "ভর্তি নোটিশ" and d.status == "fetched" for d in docs)


def test_nul_in_rss_title_and_page_watch_line_stripped():
    from admission_bot.collect.parsers import page_lines, parse_rss

    assert strip_nul("a\x00b\x00") == "ab"
    rss = (
        '<rss version="2.0"><channel><item><title>ভর্তি\x00 খবর</title>'
        "<link>https://n.test/a</link></item></channel></rss>"
    ).encode()
    assert [x.title for x in parse_rss(rss, {})] == ["ভর্তি খবর"]
    assert all("\x00" not in line for line in page_lines("<body><p>ভর্তি বিজ্ঞপ্তি \x00প্রকাশিত</p></body>"))


def test_redirect_to_offsite_host_blocked(db, client, storage, settings):
    add_source(db)
    url = "https://www.nu.ac.bd/uploads/notices/a.pdf"
    with respx.mock(assert_all_called=False) as router:
        router.get(NU_URL).respond(200, text=html_with_links(url))
        router.get(url).respond(302, headers={"location": "https://evil.example.com/x.pdf"})
        evil = router.get("https://evil.example.com/x.pdf").respond(200, content=make_pdf("evil"))
        collect(db, client, storage, settings, NOW)
    assert evil.call_count == 0
    d = db.scalars(select(Document)).one()
    assert d.status == "error" and "redirect to disallowed host" in d.error and d.storage_path is None


def test_redirect_down_to_http_blocked(db, client, storage, settings):
    add_source(db)
    url = "https://www.nu.ac.bd/uploads/notices/a.pdf"
    plain = url.replace("https://", "http://")
    with respx.mock(assert_all_called=False) as router:
        router.get(NU_URL).respond(200, text=html_with_links(url))
        router.get(url).respond(302, headers={"location": plain})
        route = router.get(plain).respond(200, content=make_pdf("anyone"))
        collect(db, client, storage, settings, NOW)
    d = db.scalars(select(Document)).one()
    assert route.call_count == 0 and d.status == "error" and "https to http" in d.error


def test_redirect_within_allowed_host_followed_and_capped(db, client, storage, settings):
    add_source(db)
    url = "https://www.nu.ac.bd/uploads/notices/a.pdf"
    with respx.mock(assert_all_called=False) as router:
        router.get(NU_URL).respond(200, text=html_with_links(url))
        router.get(url).respond(301, headers={"location": "/uploads/notices/b.pdf"})
        router.get("https://www.nu.ac.bd/uploads/notices/b.pdf").respond(200, content=make_pdf("Moved ok"))
        collect(db, client, storage, settings, NOW)
        d = db.scalars(select(Document)).one()
        assert d.status == "fetched" and "Moved ok" in d.text
        router.get("https://www.nu.ac.bd/loop").respond(302, headers={"location": "/loop"})
        router.get(NU_URL).respond(200, text=html_with_links("https://www.nu.ac.bd/uploads/notices/c.pdf"))
        router.get("https://www.nu.ac.bd/uploads/notices/c.pdf").respond(302, headers={"location": "/loop"})
        collect(db, client, storage, settings, NOW + timedelta(minutes=30))
    c = db.scalar(select(Document).where(Document.url.endswith("c.pdf")))
    assert c.status == "error" and "too many redirects" in c.error


def test_accept_encoding_identity_sent(db, client, storage, settings):
    add_source(db)
    with respx.mock(assert_all_called=False) as router:
        route = router.get(NU_URL).respond(
            200, text=html_with_links("https://www.nu.ac.bd/uploads/notices/a.pdf")
        )
        router.get(url__regex=r".*\.pdf").respond(200, content=make_pdf("x"))
        collect(db, client, storage, settings, NOW)
    assert route.calls.last.request.headers["accept-encoding"] == "identity"


def test_db_error_on_one_document_isolated(db, client, storage, settings, monkeypatch):
    import admission_bot.collect.collector as mod

    add_source(db)
    real = mod._fetch_body
    calls = {"n": 0}

    def flaky(doc, *a, **kw):
        real(doc, *a, **kw)
        calls["n"] += 1
        if calls["n"] == 2:
            doc.tier = None  # NOT NULL violation -> raised at the savepoint's flush

    monkeypatch.setattr(mod, "_fetch_body", flaky)
    with respx.mock(assert_all_called=False) as router:
        mock_nu(router)
        stats = collect(db, client, storage, settings, NOW)
    docs = db.scalars(select(Document).order_by(Document.id)).all()
    assert stats["sources_ok"] == 1 and len(docs) == 5
    bad = docs[1]
    assert bad.status == "error" and bad.attempts == 1 and bad.error and bad.tier == 1
    assert [d.status for i, d in enumerate(docs) if i != 1] == ["fetched"] * 4


def test_collector_deadline_stops_starting_new_sources(db, client, storage, settings):
    add_source(db, name="S1", url="https://s1.example.ac.bd/n", kind="html", parser_config={})
    add_source(db, name="S2", url="https://s2.example.ac.bd/n", kind="html", parser_config={})
    ticks = iter([0.0, 0.0, 500.0])  # start=0, before S1=0, before S2=500 > 480s deadline

    with respx.mock(assert_all_called=False) as m:
        r1 = m.get("https://s1.example.ac.bd/n").mock(
            return_value=httpx.Response(
                200, text='<html><body><a href="/a">Admission notice 1</a></body></html>'
            )
        )
        m.get("https://s1.example.ac.bd/a").mock(return_value=httpx.Response(200, text="body 1"))
        r2 = m.get("https://s2.example.ac.bd/n").mock(return_value=httpx.Response(200, text="unused"))
        stats = collect(db, client, storage, settings, NOW, clock=lambda: next(ticks))

    assert r1.called and not r2.called
    assert stats["sources_ok"] == 1 and stats["deadline_hit"] is True


def test_page_watch_overflow_lines_stay_unseen_for_next_run(db, client, storage):
    cfg = Settings(_env_file=None, max_items_per_source=2)
    src = add_source(db, name="DU", url="https://admission.du.test/", kind="page_watch", parser_config={})
    src.baseline_done = True
    db.commit()
    html = (
        "<html><body>"
        "<p>Welcome header text</p>"
        "<p>ভর্তি বিজ্ঞপ্তি ১ প্রকাশিত</p>"
        "<p>ভর্তি বিজ্ঞপ্তি ২ প্রকাশিত</p>"
        "<p>ভর্তি বিজ্ঞপ্তি ৩ প্রকাশিত</p>"
        "<p>ভর্তি বিজ্ঞপ্তি ৪ প্রকাশিত</p>"
        "</body></html>"
    )
    with respx.mock:
        respx.get("https://admission.du.test/").mock(return_value=httpx.Response(200, text=html))
        s1 = collect(db, client, storage, cfg, NOW)
        s2 = collect(db, client, storage, cfg, NOW)
        s3 = collect(db, client, storage, cfg, NOW)

    assert (s1["new_documents"], s2["new_documents"], s3["new_documents"]) == (2, 2, 0)
    assert len(db.scalars(select(Document)).all()) == 4


def test_page_watch_burst_over_15_lines_marks_baseline_and_alerts(db, client, storage):
    cfg = Settings(_env_file=None, max_items_per_source=30)
    src = add_source(db, name="DU", url="https://admission.du.test/", kind="page_watch", parser_config={})
    src.baseline_done = True
    db.commit()
    lines = "".join(f"<p>ভর্তি নোটিশ নম্বর {i} প্রকাশিত হয়েছে</p>" for i in range(17))
    with respx.mock:
        respx.get("https://admission.du.test/").mock(
            return_value=httpx.Response(200, text=f"<html><body>{lines}</body></html>")
        )
        stats = collect(db, client, storage, cfg, NOW)

    docs = db.scalars(select(Document)).all()
    assert len(docs) == 17 and all(d.baseline is True for d in docs)
    alerts = db.scalars(select(Post).where(Post.kind == "alert")).all()
    assert len(alerts) == 1 and "সম্ভবত সাইটের পাতা বদলেছে" in alerts[0].text
    assert stats["alerts"] == 1


def test_source_failure_logs_warning_and_strips_nul(db, client, storage, settings, caplog, monkeypatch):
    import logging

    from admission_bot.collect import collector as col_mod

    src = add_source(db, name="Bad", url="https://bad.example.ac.bd/", kind="html", parser_config={})

    def bad_collect(*args, **kwargs):
        raise RuntimeError("boom\x00nul")

    monkeypatch.setattr(col_mod, "_collect_source", bad_collect)
    with caplog.at_level(logging.WARNING, logger="admission_bot.collect.collector"):
        collect(db, client, storage, settings, NOW)
    db.refresh(src)
    assert "\x00" not in (src.last_error or "")
    assert "boom" in (src.last_error or "")
    assert any(r.levelno == logging.WARNING for r in caplog.records)


KU_API = "https://admission.ku.ac.bd/api/public/notices"
KU_JSON_CFG = {"json_items": "notices", "json_title": ["title_bn", "title"], "json_url": "document_url",
               "json_date": "published_on"}  # fmt: skip


def test_json_api_source_collects_notice_pdfs(db, client, storage, settings):
    add_source(db, name="KU", url=KU_API, parser_config=KU_JSON_CFG)
    with respx.mock(assert_all_called=False) as router:
        router.get(KU_API).respond(200, text=(FIX / "ku_notices.json").read_text(encoding="utf-8"))
        router.get(
            url__regex=r"https://admission\.ku\.ac\.bd/api/public/(notices/\d+/document|circulars/\w)"
        ).respond(200, content=make_pdf("KU admission 2026-27"), headers={"content-type": "application/pdf"})
        stats = collect(db, client, storage, settings, NOW)
    assert stats["sources_ok"] == 1 and stats["new_documents"] == 5  # capped at max_items_per_source
    d = db.scalars(select(Document).order_by(Document.id)).first()
    assert d.url == "https://admission.ku.ac.bd/api/public/notices/8/document"
    assert d.status == "fetched" and d.storage_path and "KU admission 2026-27" in d.text
    assert d.published_at is not None


def test_json_api_source_with_empty_list_is_a_failure(db, client, storage, settings):
    src = add_source(db, name="KU", url=KU_API, parser_config=KU_JSON_CFG)
    with respx.mock(assert_all_called=False) as router:
        router.get(KU_API).respond(200, json={"ok": True, "notices": []})
        stats = collect(db, client, storage, settings, NOW)
    assert stats["sources_failed"] == 1
    db.refresh(src)
    assert src.fail_count == 1 and "no items" in (src.last_error or "")


@respx.mock
def test_google_drive_notice_is_downloaded_as_the_file(db, settings, storage, client):
    api = "https://api.just.edu.bd/api/notices"
    view = "https://drive.google.com/file/d/1AbC_d-9/view?usp=sharing"
    cfg = {
        "json_items": "response", "json_title": "notice", "json_url": "file_src",
        "allowed_hosts": ["drive.google.com", "drive.usercontent.google.com"],
    }  # fmt: skip
    db.add(Source(name="JUST", url=api, kind="html", tier=1, enabled=True, parser_config=cfg))
    db.commit()
    respx.get(api).respond(json={"response": [{"notice": "ভর্তি বিজ্ঞপ্তি", "file_src": view}]})
    final = "https://drive.usercontent.google.com/download?id=1AbC_d-9&export=download"
    direct = "https://drive.google.com/uc?export=download&id=1AbC_d-9"
    respx.get(direct).respond(303, headers={"location": final})
    respx.get(final).respond(content=make_pdf("Admission test 2027"), content_type="application/octet-stream")
    collect(db, client, storage, settings, NOW)
    doc = db.scalar(select(Document))
    assert doc.url == view and doc.status == "fetched"
    assert doc.storage_path and "Admission test 2027" in doc.text


@respx.mock
def test_image_notice_is_stored_as_pdf_for_the_ai(db, settings, storage, client):
    from PIL import Image

    page, img = "https://www.x.edu.bd/", "https://www.x.edu.bd/up/scan.png"
    db.add(Source(name="X", url=page, kind="html", tier=1, enabled=True, parser_config={}))
    db.commit()
    respx.get(page).respond(html=f'<a href="{img}">Admission notice</a>')
    buf = BytesIO()
    Image.new("RGBA", (40, 60), "white").save(buf, "PNG")
    respx.get(img).respond(content=buf.getvalue(), content_type="image/png")
    collect(db, client, storage, settings, NOW)
    doc = db.scalar(select(Document))
    assert doc.status == "fetched" and doc.text == "" and storage.get(doc.storage_path)[:5] == b"%PDF-"


@respx.mock
def test_broken_image_is_an_error_not_a_crash(db, settings, storage, client):
    page, img = "https://www.x.edu.bd/", "https://www.x.edu.bd/up/scan.jpg"
    db.add(Source(name="X", url=page, kind="html", tier=1, enabled=True, parser_config={}))
    db.commit()
    respx.get(page).respond(html=f'<a href="{img}">Admission notice</a>')
    respx.get(img).respond(content=b"not an image", content_type="image/jpeg")
    collect(db, client, storage, settings, NOW)
    assert db.scalar(select(Document)).status == "error"


def _api_source(db, url="https://api.x.ac.bd/notices", **cfg) -> Source:
    cfg = {"json_items": "data", "json_date": "date", **cfg}
    src = Source(name="X", url=url, kind="html", tier=1, enabled=True, parser_config=cfg)
    db.add(src)
    db.commit()
    return src


@respx.mock
def test_api_window_is_newest_first_and_old_notices_never_become_news(db, settings, storage, client):
    src = _api_source(db)
    old = [{"title": f"ভর্তি {i}", "url": f"/o{i}.html", "date": f"2026-0{i}-01"} for i in range(1, 8)]
    respx.get(url__regex=r".*\.html").respond(html="<p>notice</p>")
    route = respx.get(src.url).respond(json={"data": old})
    collect(db, client, storage, settings, NOW)
    titles = set(db.scalars(select(Document.title)))
    assert titles == {f"ভর্তি {i}" for i in range(3, 8)}  # newest five of an oldest-first list
    new = {"title": "ভর্তি নতুন", "url": "/new.html", "date": "2026-12-21"}
    route.respond(json={"data": [*old[:6], new]})  # one old notice removed: an older one slides in
    collect(db, client, storage, settings, NOW)
    flags = dict(db.execute(select(Document.title, Document.baseline)).all())
    assert flags["ভর্তি নতুন"] is False
    assert all(v for t, v in flags.items() if t != "ভর্তি নতুন")
    route.respond(json={"data": old[:3]})
    collect(db, client, storage, settings, NOW)
    assert db.scalar(select(Document.baseline).where(Document.title == "ভর্তি 1")) is True


def test_large_scans_are_shrunk_and_huge_ones_refused():
    from PIL import Image
    from pypdf import PdfReader

    from admission_bot.collect.collector import DownloadTooLarge, _image_to_pdf

    def img(size, fmt, **kw):
        buf = BytesIO()
        Image.new("L", size, 255).save(buf, fmt, **kw)
        return buf.getvalue()

    page = PdfReader(BytesIO(_image_to_pdf(img((3300, 4600), "JPEG")))).pages[0]
    assert max(page.mediabox.width, page.mediabox.height) <= 3500
    size = (5000, 7000)
    for huge in (img(size, "PNG"), img(size, "JPEG"), img(size, "JPEG", progressive=True)):
        with pytest.raises(DownloadTooLarge):
            _image_to_pdf(huge)


@respx.mock
def test_image_with_a_generic_content_type_is_still_an_image(db, settings, storage, client):
    from PIL import Image

    src = _api_source(db)
    buf = BytesIO()
    Image.new("RGB", (40, 60), "white").save(buf, "JPEG")
    respx.get(src.url).respond(json={"data": [{"title": "ভর্তি", "url": "/scan"}]})
    respx.get("https://api.x.ac.bd/scan").respond(content=buf.getvalue(), content_type="binary/octet-stream")
    collect(db, client, storage, settings, NOW)
    assert db.scalar(select(Document)).storage_path


@respx.mock
def test_google_drive_error_page_is_not_saved_as_the_notice(db, settings, storage, client):
    src = _api_source(db, allowed_hosts=["drive.google.com"])
    item = {"title": "ভর্তি", "url": "https://drive.google.com/file/d/1AbC/view"}
    respx.get(src.url).respond(json={"data": [item]})
    respx.get("https://drive.google.com/uc?export=download&id=1AbC").respond(html="<p>Quota exceeded</p>")
    collect(db, client, storage, settings, NOW)
    doc = db.scalar(select(Document))
    assert doc.status == "error" and "Drive" in doc.error


@respx.mock
def test_page_watch_links_readers_to_page_url(db, client, storage, settings):
    """BUET's text lives in a bare template file; readers must get the real page instead."""
    raw = "https://www.buet.ac.bd/web/ug.tpl.html"
    page = "https://ugadmission.buet.ac.bd/"
    src = Source(name="BUET", url=raw, kind="page_watch", tier=1, parser_config={"page_url": page})
    db.add(src)
    db.commit()
    respx.get(raw).respond(html="<p>UG Admission is open until 7 January 2027</p>")
    collect(db, client, storage, settings, NOW)
    doc = db.scalars(select(Document)).one()
    assert doc.url.startswith(page + "#") and doc.baseline


@respx.mock
def test_page_watch_applies_keyword_filters(db, client, storage, settings):
    """A portal's FAQ is full of admission words; only dated or result lines are worth an AI call."""
    url = "https://admission.mist.test/"
    cfg = {"include_keywords": ["2027", "result"]}
    src = add_source(db, name="MIST", url=url, kind="page_watch", parser_config=cfg)
    html = "<p>Fill up Application Form</p><p>Application ends on 14 January 2027</p><p>Result published</p>"
    respx.get(url).respond(html=html)
    collect(db, client, storage, settings, NOW)
    texts = db.scalars(select(Document.text).where(Document.source_id == src.id)).all()
    assert texts == ["Application ends on 14 January 2027\nResult published"]


@respx.mock
def test_page_file_reads_the_pdf_shown_inside_the_notice_page(db, client, storage, settings):
    url, cfg = "https://aaub.test/notice", {"link_contains": "/notice-details/", "page_file": "/notice-file/"}
    add_source(db, name="AAUB", url=url, kind="html", parser_config=cfg)
    respx.get(url).respond(
        html='<a href="/notice-details/a">ভর্তি বিজ্ঞপ্তি</a><a href="/notice-details/b">ভর্তি ফি</a>'
    )
    respx.get("https://aaub.test/notice-details/a").respond(
        html='<img src="/logo.png"><iframe src="/storage/notice-file/Final Circular.pdf"></iframe>'
    )
    respx.get("https://aaub.test/notice-details/b").respond(html="<main>ভর্তি ফি ১০০০ টাকা</main>")
    respx.get("https://aaub.test/storage/notice-file/Final%20Circular.pdf").respond(
        content=make_pdf("Apply by 20 January 2027"), headers={"content-type": "application/pdf"}
    )
    collect(db, client, storage, settings, NOW)
    a, b = db.scalars(select(Document).order_by(Document.url)).all()
    assert a.url.endswith("/notice-details/a")  # readers still get the notice page
    assert a.storage_path and "20 January 2027" in a.text
    assert not b.storage_path and "১০০০" in b.text


@respx.mock
def test_page_file_on_another_host_is_ignored(db, client, storage, settings):
    url, cfg = "https://aaub.test/notice", {"link_contains": "/notice-details/", "page_file": "/notice-file/"}
    add_source(db, name="AAUB", url=url, kind="html", parser_config=cfg)
    respx.get(url).respond(html='<a href="/notice-details/a">ভর্তি বিজ্ঞপ্তি</a>')
    respx.get("https://aaub.test/notice-details/a").respond(
        html='<main>ভর্তি চলছে</main><iframe src="https://evil.test/notice-file/x.pdf"></iframe>'
    )
    collect(db, client, storage, settings, NOW)
    doc = db.scalars(select(Document)).one()
    assert doc.status == "fetched" and not doc.storage_path and "ভর্তি চলছে" in doc.text


@respx.mock
def test_accepted_error_status_becomes_the_baseline(db, client, storage, settings):
    """IUT serves "will be published soon" with a 503; the real opening must then count as news."""
    url = "https://admission.iut.test/"
    add_source(db, name="IUT", url=url, kind="page_watch", parser_config={"accept_statuses": [503]})
    respx.get(url).respond(503, html="<p>Information for upcoming Admission will be published soon.</p>")
    assert collect(db, client, storage, settings, NOW)["sources_failed"] == 0
    respx.get(url).respond(html="<p>Admission application is open until 20 January 2027</p>")
    collect(db, client, storage, settings, NOW)
    doc = db.scalars(select(Document).where(Document.title.contains("20 January"))).one()
    assert doc.baseline is False


NEWS_MAP = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"
  xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">
<url><loc>https://news.test/a?x=1&amp;y=2</loc><news:news>
  <news:publication_date>2026-12-22T14:22:48+06:00</news:publication_date>
  <news:title> জবির ভর্তি পরীক্ষা  নির্ধারিত সময়েই </news:title></news:news></url>
<url><loc>https://news.test/b</loc><news:news>
  <news:publication_date>2026-12-22</news:publication_date>
  <news:title>হাসপাতালে ভর্তি আরও ৩০ জন</news:title></news:news></url>
<url><loc>https://news.test/c</loc></url>
</urlset>"""


def test_news_sitemap_is_read_like_a_feed():
    cfg = {"require_keywords": ["ভর্তি"], "exclude_keywords": ["হাসপাতাল"]}
    [link] = parse_rss(NEWS_MAP.encode(), cfg)
    assert (link.url, link.title) == ("https://news.test/a?x=1&y=2", "জবির ভর্তি পরীক্ষা নির্ধারিত সময়েই")
    assert link.published_at == datetime(2026, 12, 22, 8, 22, 48, tzinfo=UTC)
    assert rss_has_entries(NEWS_MAP.encode())
    assert not rss_has_entries(b"<urlset></urlset>") and parse_rss(b"<urlset><url></urlset", {}) == []


def test_seeded_news_filters_keep_admission_news_only():
    seed = yaml.safe_load(DEFAULT_SEED.read_text(encoding="utf-8"))
    [cfg] = [
        s["parser_config"] for s in seed["sources"] if s["url"].endswith("prothomalo.com/news_sitemap.xml")
    ]
    keep = [
        "ইসলামী বিশ্ববিদ্যালয়ে স্বতন্ত্র ডি ইউনিটের ভর্তি বিজ্ঞপ্তি, আবেদন শুরু",
        "জবির ভর্তি পরীক্ষা নির্ধারিত সময়েই হবে: জবি উপাচার্য",
        "ঢাবির ক ইউনিটের ফল প্রকাশ, পাসের হার ১০ শতাংশ",
        "গুচ্ছভুক্ত বিশ্ববিদ্যালয়ে আবেদনের সময় বাড়ল",
    ]
    drop = [
        "‘ক্রিসমাস ট্রি’ নক্ষত্রগুচ্ছের ছবি প্রকাশ করল নাসা",
        "কুষ্টিয়ায় যুবকের কোমরে গোঁজা ছিল গুলিভর্তি বিদেশি পিস্তল",
        "ডেঙ্গুতে হাসপাতালে ভর্তি আরও ৩০ জন",
        "রংপুর মেডিকেলে ভর্তির সুযোগ পেয়েছেন আয়েশা, পড়ার খরচ নিয়ে দুশ্চিন্তা",
        "আইডিয়াল স্কুলের ৫ শ্রেণির ভর্তি পরীক্ষার ফল প্রকাশের তারিখ পরিবর্তন",
    ]
    assert [t for t in keep + drop if _passes_keywords(t, cfg)] == keep


def test_fresh_official_notice_counts_as_news_when_a_source_is_new(db, client, storage, settings):
    """A dated notice from this week is news even on the first visit; older or undated ones are history."""
    src = add_source(
        db, url="https://x.ac.bd/api", name="API",
        parser_config={"json_items": "data", "json_title": "t", "json_url": "u", "json_date": "d"},
    )  # fmt: skip
    items = [
        {"t": "ভর্তি ক", "u": "https://x.ac.bd/1", "d": (NOW - timedelta(days=2)).isoformat()},
        {"t": "ভর্তি খ", "u": "https://x.ac.bd/2", "d": (NOW - timedelta(days=9)).isoformat()},
        {"t": "ভর্তি গ", "u": "https://x.ac.bd/3", "d": None},
    ]
    with respx.mock(assert_all_called=False) as router:
        router.get("https://x.ac.bd/api").mock(return_value=httpx.Response(200, json={"data": items}))
        router.get(url__regex=r"https://x\.ac\.bd/\d").mock(
            return_value=httpx.Response(200, html="<p>ভর্তি</p>")
        )
        collect(db, client, storage, settings, NOW)
    docs = db.scalars(select(Document).where(Document.source_id == src.id))
    assert {d.title: d.baseline for d in docs} == {"ভর্তি ক": False, "ভর্তি খ": True, "ভর্তি গ": True}


@pytest.mark.parametrize(
    "title", ["Undergraduate", "Admissions", "Undergraduate Programs", "Result", "আবেদন ও আপিল ফরম"]
)
def test_menu_links_are_not_notices(title: str):
    assert parse_html_links(f'<a href="/x">{title}</a>', "https://x.ac.bd", {}) == []


@pytest.mark.parametrize(
    "title", ["Admission Test Result", "Undergraduate Admission 2026-27", "ভর্তি বিজ্ঞপ্তি", "Result: B Unit"]
)
def test_short_notices_are_kept(title: str):
    assert len(parse_html_links(f'<a href="/x">{title}</a>', "https://x.ac.bd", {})) == 1


@respx.mock
def test_first_read_of_a_watched_page_is_one_document(db, client, storage, settings):
    """Every heading as its own notice would cost one AI call each, and a heading alone says nothing."""
    src = add_source(db, name="MIST", url="https://mist.test/", kind="page_watch", parser_config={})
    page = (
        "<p>MIST Undergraduate Admission, 2026-27 Session</p><p>Some unrelated words</p><p>More words</p>"
        "<p>Even more words</p><p>Admit Card Download</p><p>Other text</p><p>Text again</p><p>Text</p>"
        "<p>Online application ends on 14 January 2027</p>"
    )
    route = respx.get("https://mist.test/").respond(html=page)
    collect(db, client, storage, settings, NOW)
    first = db.scalars(select(Document)).one()
    assert first.baseline and first.title == src.name
    assert "Admit Card Download" in first.text and "14 January 2027" in first.text

    route.respond(html=page + "<p>Admission test result published</p>")
    collect(db, client, storage, settings, NOW + timedelta(minutes=30))
    newest = db.scalars(select(Document).order_by(Document.id.desc())).first()
    assert newest.title == "Admission test result published" and not newest.baseline


def test_known_notices_keep_their_identity():
    """The hash of a stored notice must not move, or old notices would come back as news."""
    title = "ভর্তি বিজ্ঞপ্তি জানু\u09dfারি"
    old = hashlib.sha256(f"https://x.test/a\n{title}".encode()).hexdigest()
    assert content_hash("https://x.test/a", title) == old


# --- headings left out by their title alone ---

HOME = "https://www.nu.ac.bd/home"


def _home(*titles: str) -> str:
    links = "".join(f'<li><a href="/n/{hashlib.md5(t.encode()).hexdigest()}">{t}</a></li>' for t in titles)
    return f"<ul>{links}</ul>"


def _titles_only(db: Session) -> list[Document]:
    return list(db.scalars(select(Document).where(Document.error == "title only").order_by(Document.id)))


def _collect_pages(db, client, storage, settings, *pages: str) -> None:
    for i, page in enumerate(pages):
        with respx.mock(assert_all_called=False) as router:
            router.get(HOME).respond(200, text=page)
            router.get(url__regex=r".*/n/.*").respond(200, text="<p>body</p>")
            collect(db, client, storage, settings, NOW + timedelta(hours=i))


OLD_TITLE = "Vice Chancellor inaugurates the new library building"
MISSED = "Class start date of first year students has been announced"


def test_a_new_heading_left_out_by_its_title_is_kept_for_the_admin(db, client, storage, settings):
    add_source(db, url=HOME, parser_config={})
    first, second = (
        _home(OLD_TITLE),
        _home(MISSED, OLD_TITLE, "Contact us", "Tender notice for new lab furniture"),
    )
    _collect_pages(db, client, storage, settings, first, second, second)
    [doc] = _titles_only(db)  # what was there on the first look, menus and tenders are not listed; no repeats
    assert doc.title == MISSED and doc.status == "irrelevant" and doc.baseline is True
    assert doc.url.startswith("https://www.nu.ac.bd/n/") and doc.text is None


def test_many_new_headings_at_once_mean_a_new_page_layout(db, client, storage, settings):
    add_source(db, url=HOME, parser_config={})
    many = _home(*[f"Campus news item about the {w} festival programme" for w in "abcdefghijklmnopqrst"])
    _collect_pages(db, client, storage, settings, _home(OLD_TITLE), many)
    assert _titles_only(db) == []


def test_a_paper_only_lists_headlines_that_mention_admission(db, client, storage, settings):
    def feed(*titles):
        items = "".join(
            f"<item><title>{t}</title><link>{HOME}/{i}{len(t)}</link></item>" for i, t in enumerate(titles)
        )
        return f"<rss version='2.0'><channel>{items}</channel></rss>"

    cfg = {"require_keywords": ["ভর্তি"], "exclude_keywords": ["স্কুল"]}
    add_source(db, url=HOME, kind="rss", tier=2, parser_config=cfg)
    near = "স্কুল ও কলেজে ভর্তির নতুন নীতিমালা প্রকাশ করেছে মন্ত্রণালয়"
    _collect_pages(
        db,
        client,
        storage,
        settings,
        feed("পুরোনো একটা খবরের শিরোনাম এখানে"),
        feed(near, "ঢাকায় আজ বৃষ্টি হতে পারে বলে জানা গেছে"),
    )
    assert [d.title for d in _titles_only(db)] == [near]


def test_a_new_line_on_a_watched_page_is_kept_but_a_counter_is_not(db, client, storage, settings):
    add_source(db, url=HOME, kind="page_watch", parser_config={})

    def page(n, *lines):
        rows = "".join(f"<p>{x}</p>" for x in (f"Total number of visitors today: {n}", *lines))
        return f"<body><p>Admission test 2 January 2027</p>{rows}</body>"

    test = "Admission test of the second unit is on 9 January 2027"  # becomes a notice, so it is not left out
    news = "Orientation of new students will be held in the auditorium"
    _collect_pages(
        db, client, storage, settings, page(10), page(11), page(12, news, test), page(13, news, test)
    )
    [doc] = _titles_only(db)
    assert doc.title == news and doc.text == news and doc.url == HOME


def test_a_requested_heading_gets_its_page_read(db, client, storage, settings):
    add_source(db, url=HOME, parser_config={})
    _collect_pages(db, client, storage, settings, _home(OLD_TITLE), _home(MISSED))
    [doc] = _titles_only(db)
    doc.status, doc.error, doc.requested_at, doc.baseline = "error", None, NOW, False  # what the button does
    db.commit()
    _collect_pages(db, client, storage, settings, _home(MISSED))
    db.refresh(doc)
    assert doc.status == "fetched" and doc.text == "body" and doc.requested_at is not None


def _link(title: str, url: str = "/n/1") -> str:
    return f'<a href="{url}">{title}</a>'


def test_a_heading_whose_number_keeps_changing_is_listed_once(db, client, storage, settings):
    add_source(db, url=HOME, parser_config={})
    pages = [_link(f"Vice Chancellor opens the library building {n} hours ago") for n in (1, 2, 3)]
    _collect_pages(db, client, storage, settings, _home(OLD_TITLE), *pages)
    assert len(_titles_only(db)) == 1


def test_a_page_with_very_many_headings_gives_no_false_news(db, client, storage, settings):
    add_source(db, url=HOME, parser_config={})
    page = "".join(_link(f"Campus item {'x' * (n % 50 + 1)} of the archive", f"/n/{n}") for n in range(1510))
    _collect_pages(db, client, storage, settings, page, page)
    assert _titles_only(db) == []


def test_a_heading_left_out_before_is_read_once_a_source_accepts_it(db, client, storage, settings):
    source = add_source(db, url=HOME, parser_config={"require_keywords": ["admission"]})
    _collect_pages(db, client, storage, settings, _home(OLD_TITLE), _home(MISSED))
    [doc] = _titles_only(db)
    source.parser_config = {"require_keywords": ["first year"]}  # the admin widens the filter
    db.commit()
    _collect_pages(db, client, storage, settings, _home(MISSED))
    db.refresh(doc)
    assert (doc.status, doc.error, doc.text, doc.baseline) == ("fetched", None, "body", False)
    assert len(db.scalars(select(Document).where(Document.title == MISSED)).all()) == 1


def test_trouble_with_left_out_headings_never_costs_a_real_notice(db, client, storage, settings):
    cfg = {"json_items": "data", "require_keywords": ["admission"]}
    source = add_source(db, url=HOME, parser_config=cfg)
    broken = '{"title": "Annual picnic of the staff \\ud83d today", "url": "/n/1"}'
    good = '{"title": "admission notice for honours 2026", "url": "/n/2"}'
    _collect_pages(db, client, storage, settings, f'{{"data": [{broken}, {good}]}}')
    db.refresh(source)
    assert source.last_error is None
    assert [d.title for d in db.scalars(select(Document))] == ["admission notice for honours 2026"]


# --- a site that answers with a "are you a robot" page instead of its own ---

ROBOT_CHECK = "<html><body><p>Please wait while your request is being verified...</p></body></html>"


def test_a_robot_check_page_does_not_wipe_what_a_watched_page_showed(db, client, storage, settings):
    source = add_source(db, url=HOME, kind="page_watch", parser_config={})
    lines = "".join(f"<p>Old admission notice number {'x' * n}</p>" for n in range(1, 21))
    page = f"<body>{lines}</body>"
    _collect_pages(db, client, storage, settings, page, ROBOT_CHECK)
    db.refresh(source)
    assert source.fail_count == 1 and source.last_error.startswith("ChallengePage")
    assert len(db.get(AppSetting, f"page_watch:{source.id}").value) == 20
    news = "<p>Admission test of the second unit is on 9 January 2027</p>"
    _collect_pages(
        db, client, storage, settings, page, ROBOT_CHECK, page.replace("</body>", news + "</body>")
    )
    [doc] = db.scalars(select(Document).where(Document.baseline.is_(False)))
    assert "second unit" in doc.title  # still seen as the one new notice, not one of twenty-one
    assert db.scalars(select(Post)).all() == []


def test_a_watched_page_that_suddenly_goes_empty_is_a_failure(db, client, storage, settings):
    source = add_source(db, url=HOME, kind="page_watch", parser_config={})
    page = "".join(f"<p>Old admission notice number {'x' * n}</p>" for n in range(1, 21))
    _collect_pages(db, client, storage, settings, page, "<p>Service is not available</p>")
    db.refresh(source)
    assert source.fail_count == 1 and len(db.get(AppSetting, f"page_watch:{source.id}").value) == 20


def test_a_robot_check_page_is_never_taken_for_the_text_of_a_notice(db, client, storage, settings):
    add_source(db, url=HOME, parser_config={})
    with respx.mock(assert_all_called=False) as router:
        router.get(HOME).respond(200, text=_home("Admission notice for honours 2026-27"))
        router.get(url__regex=r".*/n/.*").respond(200, text=ROBOT_CHECK)
        collect(db, client, storage, settings, NOW)
    [doc] = db.scalars(select(Document))
    assert doc.status == "error" and not doc.text


def test_robot_checks_do_not_flood_the_admin_with_one_alert_per_site(db, client, storage, settings):
    add_source(db, url=HOME, parser_config={})
    _collect_pages(db, client, storage, settings, *[ROBOT_CHECK] * 4)
    assert db.scalars(select(Post)).all() == []


def test_a_real_page_that_mentions_verification_is_read(db, client, storage, settings):
    source = add_source(db, url=HOME, parser_config={})
    page = _home(
        "Admission notice for honours 2026-27", *[f"Notice about the hall {'x' * n}" for n in range(9)]
    )
    _collect_pages(
        db, client, storage, settings, page + "<p>Your request is being verified by the office</p>"
    )
    db.refresh(source)
    assert source.last_error is None
