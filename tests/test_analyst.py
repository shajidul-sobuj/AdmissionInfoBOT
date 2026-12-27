from datetime import UTC, date, datetime

import httpx
import pytest
import respx
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from admission_bot.analyze.analyst import analyze, has_non_date_words, is_official_host
from admission_bot.analyze.llm import (
    AllProvidersFailed,
    FakeProvider,
    LLMRouter,
    QuotaExhausted,
    UnsupportedInput,
)
from admission_bot.analyze.prompts import EXTRACTION_PROMPT
from admission_bot.analyze.schema import ExtractedFact, ExtractionResult, Links
from admission_bot.collect.http import make_http_client
from admission_bot.config import Settings
from admission_bot.db.models import (
    AdmissionCycle,
    Change,
    Document,
    EventDocument,
    Extraction,
    Institution,
    Source,
    TimelineEvent,
    Unit,
)
from admission_bot.storage import Storage
from admission_bot.text import is_postgraduate_only
from tests.test_collector import fake_resolver

TODAY = date(2026, 12, 22)
EVIDENCE = "Last date of application is 24 January 2027"
BODY = f"University of Dhaka admission notice 2026-27. {EVIDENCE}. Apply online."
OFFICIAL_URL = "https://www.du.ac.bd/notice/42"


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None)


@pytest.fixture
def storage(tmp_path) -> Storage:
    return Storage(local_dir=tmp_path / "store")


@pytest.fixture
def client(settings):
    with make_http_client(settings, resolver=fake_resolver) as c:
        yield c


@pytest.fixture
def world(db: Session):
    du = Institution(
        slug="du", name_bn="ঢাকা বিশ্ববিদ্যালয়", name_en="University of Dhaka", short="DU",
        category="public", aliases=["University of Dhaka", "Dhaka University"],
        official_url="https://www.du.ac.bd",
    )  # fmt: skip
    other = Institution(slug="other", name_bn="অন্যান্য", name_en="Other", category="other", aliases=[])
    db.add_all([du, other])
    db.flush()
    db.add(AdmissionCycle(institution_id=du.id, session="2026-27", active=True))
    db.add(Source(name="DU", url="https://www.du.ac.bd/n", kind="html", tier=1, institution_id=du.id))
    db.add(Source(name="News", url="https://news.example.com/", kind="rss", tier=2))
    db.commit()
    return db


def result(**kw) -> ExtractionResult:
    base = dict(
        is_admission_notice=True, audience="undergraduate",
        institution_name="University of Dhaka", session="2026-27",
        title_bn="ভর্তি", summary_bn="সারসংক্ষেপ",
        facts=[
            ExtractedFact(
                event_type="application_deadline", date=date(2027, 1, 24), evidence=EVIDENCE,
                display_bn="আবেদনের শেষ তারিখ",
            )
        ],
        confidence=0.95,
    )  # fmt: skip
    base.update(kw)
    return ExtractionResult(**base)


def add_doc(
    db: Session, source_name="DU", title="Admission notice", text=BODY, status="fetched", **kw
) -> Document:
    src = db.scalar(select(Source).where(Source.name == source_name))
    last_id = db.scalar(select(Document.id).order_by(Document.id.desc())) or 0
    kw.setdefault("url", f"{src.url}{title.replace(' ', '-')}-{last_id}")
    doc = Document(
        source_id=src.id, institution_id=src.institution_id, title=title, text=text,
        content_hash=kw["url"][-60:].ljust(64, "x"), tier=src.tier, status=status, **{
            k: v for k, v in kw.items() if k != "url"
        }, url=kw["url"],
    )  # fmt: skip
    db.add(doc)
    db.commit()
    return doc


def run(db, results, settings, storage, client, max_calls=15):
    provider = FakeProvider(results)
    router = LLMRouter([provider], max_calls)
    stats = analyze(db, router, storage, client, settings, TODAY)
    return stats, provider


def extraction_of(db, doc) -> Extraction:
    return db.scalars(select(Extraction).where(Extraction.document_id == doc.id)).one()


def test_irrelevant_skips_llm(world, settings, storage, client):
    doc = add_doc(world, title="Annual picnic", text="Staff picnic at the lake")
    stats, provider = run(world, [], settings, storage, client)
    assert provider.calls == 0
    world.refresh(doc)
    assert doc.status == "irrelevant"
    assert stats["irrelevant"] == 1


def test_not_admission_notice_marks_irrelevant(world, settings, storage, client):
    doc = add_doc(world)
    run(world, [result(is_admission_notice=False, facts=[])], settings, storage, client)
    world.refresh(doc)
    assert doc.status == "irrelevant"
    assert not extraction_of(world, doc).publishable


def test_t1_valid_is_publishable(world, settings, storage, client):
    doc = add_doc(world)
    stats, _ = run(world, [result()], settings, storage, client)
    world.refresh(doc)
    ex = extraction_of(world, doc)
    assert doc.status == "analyzed"
    assert ex.publishable and ex.evidence_problems == [] and ex.validation_problems == []
    assert (ex.provider, float(ex.confidence)) == ("fake", 0.95)
    assert world.scalars(select(TimelineEvent)).all() == [] and world.scalars(select(Unit)).all() == []
    assert stats["publishable"] == 1 and stats["analyzed"] == 1


def test_low_confidence_not_publishable(world, settings, storage, client):
    doc = add_doc(world)
    run(world, [result(confidence=0.5)], settings, storage, client)
    assert not extraction_of(world, doc).publishable


def test_bad_evidence_not_publishable_and_no_event(world, settings, storage, client):
    doc = add_doc(world, text="Admission notice 2026-27. Apply online.")
    run(world, [result()], settings, storage, client)
    ex = extraction_of(world, doc)
    assert "evidence_not_in_document" in ex.evidence_problems and not ex.publishable
    assert world.scalars(select(TimelineEvent)).all() == []


def test_t2_not_publishable(world, settings, storage, client):
    doc = add_doc(world, source_name="News")
    run(world, [result()], settings, storage, client)
    ex = extraction_of(world, doc)
    assert not ex.publishable and not ex.confirmed_official


def test_t2_confirmed_by_official_link(world, settings, storage, client):
    doc = add_doc(world, source_name="News")
    with respx.mock:
        route = respx.get(OFFICIAL_URL).mock(
            return_value=httpx.Response(
                200,
                headers={"content-type": "text/html"},
                content=f"<html><body><p>{BODY}</p></body></html>".encode(),
            )
        )
        run(world, [result(official_notice_url=OFFICIAL_URL)], settings, storage, client)
    assert route.called
    ex = extraction_of(world, doc)
    assert ex.confirmed_official and ex.publishable


def test_t2_official_page_missing_evidence_not_confirmed(world, settings, storage, client):
    doc = add_doc(world, source_name="News")
    with respx.mock:
        respx.get(OFFICIAL_URL).mock(
            return_value=httpx.Response(200, content=b"<html><body>Nothing here</body></html>")
        )
        run(world, [result(official_notice_url=OFFICIAL_URL)], settings, storage, client)
    ex = extraction_of(world, doc)
    assert not ex.confirmed_official and not ex.publishable


def test_t2_official_fetch_failure_is_not_an_error(world, settings, storage, client):
    doc = add_doc(world, source_name="News")
    with respx.mock:
        respx.get(OFFICIAL_URL).mock(return_value=httpx.Response(404))
        run(world, [result(official_notice_url=OFFICIAL_URL)], settings, storage, client)
    world.refresh(doc)
    assert doc.status == "analyzed" and not extraction_of(world, doc).publishable


def test_t2_non_official_domain_never_fetched(world, settings, storage, client):
    doc = add_doc(world, source_name="News")
    with respx.mock(assert_all_called=False) as m:
        route = m.get("https://evil.example.com/notice").mock(return_value=httpx.Response(200, text=BODY))
        run(world, [result(official_notice_url="https://evil.example.com/notice")], settings, storage, client)
    assert not route.called
    assert not extraction_of(world, doc).confirmed_official


def test_t2_official_url_on_institution_host_counts(world, settings, storage, client):
    inst = world.scalar(select(Institution).where(Institution.slug == "du"))
    inst.official_url = "https://admissions.dhaka-uni.example.org"
    world.commit()
    doc = add_doc(world, source_name="News")
    url = "https://admissions.dhaka-uni.example.org/n/1"
    with respx.mock:
        respx.get(url).mock(
            return_value=httpx.Response(200, content=f"<html><body>{BODY}</body></html>".encode())
        )
        run(world, [result(official_notice_url=url)], settings, storage, client)
    assert extraction_of(world, doc).confirmed_official


def test_scanned_pdf_never_publishable(world, settings, storage, client):
    key = storage.put("1/scan.pdf", b"%PDF-1.4 fake", "application/pdf")
    doc = add_doc(world, text="", storage_path=key, title="ভর্তি বিজ্ঞপ্তি")
    run(world, [result(transcript=BODY)], settings, storage, client)
    ex = extraction_of(world, doc)
    assert ex.scanned and not ex.publishable and ex.evidence_problems == []


def test_baseline_document_never_publishable(world, settings, storage, client):
    doc = add_doc(world, baseline=True)
    run(world, [result()], settings, storage, client)
    ex = extraction_of(world, doc)
    assert not ex.publishable and "baseline" in ex.validation_problems
    world.refresh(doc)
    assert doc.status == "analyzed"
    assert world.scalars(select(TimelineEvent)).all() == []  # the Analyst never writes events


def test_quota_exhausted_leaves_documents_fetched(world, settings, storage, client):
    docs = [add_doc(world, title=f"Admission notice {i}") for i in range(3)]
    stats, provider = run(world, [result(), QuotaExhausted("x")], settings, storage, client)
    for d in docs:
        world.refresh(d)
    assert [d.status for d in docs] == ["analyzed", "fetched", "fetched"]
    assert provider.calls == 2  # loop stopped at the first quota error
    assert stats["quota_exhausted"] is True


def test_second_source_adds_corroboration_only(world, settings, storage, client):
    d1 = add_doc(world, status="analyzed")
    cycle = world.scalar(select(AdmissionCycle))
    ev = TimelineEvent(
        cycle_id=cycle.id, event_type="application_deadline", date=date(2027, 1, 24), document_id=d1.id
    )  # as the Editor would have written it
    world.add(ev)
    world.commit()
    d2 = add_doc(world, source_name="News", title="DU admission news")
    run(world, [result()], settings, storage, client)
    assert len(world.scalars(select(TimelineEvent)).all()) == 1
    links = world.scalars(select(EventDocument)).all()
    assert [(link.timeline_event_id, link.document_id) for link in links] == [(ev.id, d2.id)]


def test_analyst_creates_no_events_or_units(world, settings, storage, client):
    add_doc(world)
    facts = [
        ExtractedFact(
            event_type="exam", unit="Ka", date=date(2027, 2, 1), evidence="Exam on 1 February 2027",
            display_bn="পরীক্ষা",
        )
    ]  # fmt: skip
    run(world, [result(facts=facts)], settings, storage, client)
    assert world.scalars(select(TimelineEvent)).all() == [] and world.scalars(select(Unit)).all() == []


def test_new_session_creates_inactive_cycle_and_pending_change(world, settings, storage, client):
    doc = add_doc(world)
    run(world, [result(session="2027-28")], settings, storage, client)
    cycle = world.scalar(select(AdmissionCycle).where(AdmissionCycle.session == "2027-28"))
    assert cycle is not None and cycle.active is False
    ch = world.scalars(select(Change).where(Change.cycle_id == cycle.id)).one()
    assert (ch.field, ch.status, ch.new_value, ch.document_id) == ("cycle", "pending", "2027-28", doc.id)
    ex = extraction_of(world, doc)
    assert "session_not_active" in ex.validation_problems and not ex.publishable
    # A second notice for the same new session does not propose it again.
    add_doc(world, title="Another admission notice")
    run(world, [result(session="2027-28")], settings, storage, client)
    assert len(world.scalars(select(Change).where(Change.cycle_id == cycle.id)).all()) == 1


def test_unknown_institution_falls_back_to_other(world, settings, storage, client):
    src = world.scalar(select(Source).where(Source.name == "News"))
    doc = add_doc(world, source_name="News")
    run(world, [result(institution_name="Nowhere College")], settings, storage, client)
    world.refresh(doc)
    other = world.scalar(select(Institution).where(Institution.slug == "other"))
    assert doc.institution_id == other.id and src.institution_id is None
    assert "unknown_institution" in extraction_of(world, doc).validation_problems
    assert world.scalars(select(TimelineEvent)).all() == []


def test_provider_failure_marks_needs_review_and_continues(world, settings, storage, client):
    bad = add_doc(world, title="Admission notice bad")
    good = add_doc(world, title="Admission notice good")
    stats, _ = run(world, [AllProvidersFailed("gemini: boom"), result()], settings, storage, client)
    world.refresh(bad), world.refresh(good)
    assert (bad.status, good.status) == ("needs_review", "analyzed")
    assert "boom" in bad.error and stats["needs_review"] == 1
    # never retried
    stats2, provider2 = run(world, [], settings, storage, client)
    assert provider2.calls == 0


def test_schema_validation_error_marks_needs_review(world, settings, storage, client):
    try:
        ExtractionResult.model_validate({})
    except ValidationError as e:
        err = e
    doc = add_doc(world)
    run(world, [err], settings, storage, client)
    world.refresh(doc)
    assert doc.status == "needs_review"


def test_unreadable_pdf_storage_marks_needs_review(world, settings, storage, client):
    doc = add_doc(world, text="", storage_path="1/missing.pdf", title="ভর্তি")
    _, provider = run(world, [], settings, storage, client)
    world.refresh(doc)
    assert doc.status == "needs_review" and provider.calls == 0


def test_institution_mismatch_blocks_publishing(world, settings, storage, client):
    other_inst = Institution(
        slug="bd", name_bn="বুয়েট", name_en="BUET", category="engineering", aliases=["BUET"]
    )
    world.add(other_inst)
    world.commit()
    doc = add_doc(world)
    run(world, [result(institution_name="BUET")], settings, storage, client)
    assert "institution_mismatch" in extraction_of(world, doc).validation_problems


def test_prompt_session_digits_and_day_month_year():
    assert "2025-26" in EXTRACTION_PROMPT and "Western digits" in EXTRACTION_PROMPT
    assert "24-01-27" in EXTRACTION_PROMPT and "day-month-year" in EXTRACTION_PROMPT


def test_t2_new_session_creates_no_cycle(world, settings, storage, client):
    doc = add_doc(world, source_name="News")
    run(world, [result(session="2027-28")], settings, storage, client)
    assert world.scalar(select(AdmissionCycle).where(AdmissionCycle.session == "2027-28")) is None
    assert "cycle_unknown" in extraction_of(world, doc).validation_problems


def test_baseline_or_bad_label_or_bad_evidence_creates_no_cycle(world, settings, storage, client):
    add_doc(world, baseline=True, title="Admission notice a")
    add_doc(world, title="Admission notice b")
    add_doc(world, title="Admission notice c", text="University of Dhaka admission notice")
    run(
        world,
        # processed b, c, then the baseline a
        [result(session="2027-29"), result(session="2027-28"), result(session="2027-28")],
        settings, storage, client,
    )  # fmt: skip
    assert world.scalars(select(AdmissionCycle).where(AdmissionCycle.active.is_(False))).all() == []
    assert world.scalars(select(Change)).all() == []


def _news_confirm(world, settings, storage, client, url, page, res=None, **doc_kw):
    doc = add_doc(world, source_name="News", **doc_kw)
    with respx.mock:
        route = respx.get(url).mock(return_value=httpx.Response(200, content=page.encode()))
        run(world, [res or result(official_notice_url=url)], settings, storage, client)
    return doc, route


def test_confirmation_rejected_for_other_universitys_official_domain(world, settings, storage, client):
    url = "https://www.ru.ac.bd/notice/1"
    doc, route = _news_confirm(world, settings, storage, client, url, f"<html><body>{BODY}</body></html>")
    assert not route.called
    assert not extraction_of(world, doc).confirmed_official


def test_confirmation_needs_a_secure_page(world, settings, storage, client):
    url = OFFICIAL_URL.replace("https://", "http://")
    page = f"<html><body>{BODY}</body></html>"
    doc, route = _news_confirm(world, settings, storage, client, url, page)
    assert not route.called and not extraction_of(world, doc).confirmed_official


def test_confirmation_rejected_when_page_does_not_name_institution(world, settings, storage, client):
    body = f"<html><body>Admission notice 2026-27. {EVIDENCE}.</body></html>"
    doc, route = _news_confirm(world, settings, storage, client, OFFICIAL_URL, body)
    assert route.called
    ex = extraction_of(world, doc)
    assert not ex.confirmed_official and not ex.publishable


def test_confirmation_rejected_for_bare_date_evidence(world, settings, storage, client):
    fact = ExtractedFact(
        event_type="application_deadline", date=date(2027, 1, 24), evidence="24 January 2027",
        display_bn="শেষ তারিখ",
    )  # fmt: skip
    res = result(facts=[fact], official_notice_url=OFFICIAL_URL)
    doc, route = _news_confirm(
        world, settings, storage, client, OFFICIAL_URL, f"<html><body>{BODY}</body></html>", res
    )
    assert not route.called
    assert not extraction_of(world, doc).confirmed_official


def test_confirmation_accepted_for_confirm_hosts_portal(world, settings, storage, client):
    du = world.scalar(select(Institution).where(Institution.slug == "du"))
    du.confirm_hosts = ["admission-portal.example.net"]
    world.commit()
    url = "https://apply.admission-portal.example.net/n/1"
    doc, route = _news_confirm(world, settings, storage, client, url, f"<html><body>{BODY}</body></html>")
    assert route.called and extraction_of(world, doc).confirmed_official


def test_confirmation_never_for_other_institution(world, settings, storage, client):
    doc, route = _news_confirm(
        world, settings, storage, client, OFFICIAL_URL, f"<html><body>{BODY}</body></html>",
        result(institution_name="Nowhere College", official_notice_url=OFFICIAL_URL),
    )  # fmt: skip
    assert not route.called and not extraction_of(world, doc).confirmed_official


def test_confirmation_skipped_for_baseline_and_low_confidence(world, settings, storage, client):
    d1 = add_doc(world, source_name="News", baseline=True, title="Admission notice a")
    d2 = add_doc(world, source_name="News", title="Admission notice b")
    with respx.mock(assert_all_called=False) as m:
        route = m.get(OFFICIAL_URL).mock(return_value=httpx.Response(200, text=BODY))
        run(
            world,
            # non-baseline d2 is analyzed first, then the baseline d1
            [result(official_notice_url=OFFICIAL_URL, confidence=0.3),
                result(official_notice_url=OFFICIAL_URL)],
            settings, storage, client,
        )  # fmt: skip
    assert not route.called
    assert not extraction_of(world, d1).confirmed_official and not extraction_of(world, d2).confirmed_official


def test_offsite_apply_link_is_unverified(world, settings, storage, client):
    doc = add_doc(world)
    run(world, [result(links=Links(apply="https://evil.example.com/apply"))], settings, storage, client)
    ex = extraction_of(world, doc)
    assert "link_unverified" in ex.validation_problems and not ex.publishable


def test_non_http_link_is_unverified(world, settings, storage, client):
    doc = add_doc(world)
    run(world, [result(links=Links(apply="javascript:alert(1)"))], settings, storage, client)
    assert "link_unverified" in extraction_of(world, doc).validation_problems


def test_link_verbatim_in_source_or_on_official_host_passes(world, settings, storage, client):
    link = "https://apply.example.org/form"
    d1 = add_doc(world, text=f"{BODY} Apply at {link}", title="Admission notice a")
    d2 = add_doc(world, title="Admission notice b")
    run(
        world,
        [result(links=Links(apply=link)), result(links=Links(apply="https://admission.du.ac.bd/x"))],
        settings, storage, client,
    )  # fmt: skip
    assert extraction_of(world, d1).publishable and extraction_of(world, d2).publishable


def test_router_quota_plus_unsupported_pdf_waits_for_next_run(world, settings, storage, client):
    key = storage.put("1/scan.pdf", b"%PDF-1.4 fake", "application/pdf")
    doc = add_doc(world, text="", storage_path=key, title="ভর্তি বিজ্ঞপ্তি")
    gemini = FakeProvider([QuotaExhausted("429")], name="gemini")
    groq = FakeProvider([UnsupportedInput("text only")], name="groq")
    stats = analyze(world, LLMRouter([gemini, groq], 15), storage, client, settings, TODAY)
    world.refresh(doc)
    assert doc.status == "fetched" and stats["quota_exhausted"] is True


def test_t2_link_verbatim_in_news_only_is_unverified(world, settings, storage, client):
    link = "https://apply.example.org/form"
    doc = add_doc(world, source_name="News", text=f"{BODY} Apply at {link}")
    res = result(official_notice_url=OFFICIAL_URL, links=Links(apply=link))
    with respx.mock:
        respx.get(OFFICIAL_URL).mock(
            return_value=httpx.Response(200, content=f"<html><body>{BODY}</body></html>".encode())
        )
        run(world, [res], settings, storage, client)
    ex = extraction_of(world, doc)
    assert ex.confirmed_official
    assert "link_unverified" in ex.validation_problems and not ex.publishable


def test_t2_link_in_fetched_official_page_is_verified(world, settings, storage, client):
    link = "https://apply.example.org/form"
    doc = add_doc(world, source_name="News", text=BODY)
    res = result(official_notice_url=OFFICIAL_URL, links=Links(apply=link))
    with respx.mock:
        respx.get(OFFICIAL_URL).mock(
            return_value=httpx.Response(
                200, content=f"<html><body>{BODY} Apply at {link}.</body></html>".encode()
            )
        )
        run(world, [res], settings, storage, client)
    ex = extraction_of(world, doc)
    assert ex.confirmed_official and ex.validation_problems == [] and ex.publishable


def test_link_token_match_rejects_substring(world, settings, storage, client):
    d1 = add_doc(
        world,
        text=f"{BODY} See http://a.com.evil and http://a.com/other",
        title="Admission notice a",
    )
    d2 = add_doc(
        world,
        text=f"{BODY} Apply at (https://apply.example.org/form).",
        title="Admission notice b",
    )
    run(
        world,
        [result(links=Links(apply="http://a.com")), result(links=Links(apply="https://apply.example.org/form"))],
        settings, storage, client,
    )  # fmt: skip
    ex1, ex2 = extraction_of(world, d1), extraction_of(world, d2)
    assert "link_unverified" in ex1.validation_problems and not ex1.publishable
    assert ex2.validation_problems == [] and ex2.publishable


@pytest.mark.parametrize(
    "bad_url",
    [
        "https://www.du.ac.bd\\@evil.com/notice",
        "https://www.du.ac.bd\\notice",
        "https://www.du.ac.bd/no tice",
        " https://www.du.ac.bd/notice",
        "https://www.du.ac.bd/\tnotice",
        "https://www.du.ac.bd/\nnotice",
        "https://www.du.ac.bd/\x00notice",
        "https://www.du.ac.bd/\x1fnotice",
        "https://www.du.ac.bd/\x7fnotice",
        "https://www.du.ac.bd@evil.com/notice",
        "https://user:pass@www.du.ac.bd/notice",
    ],
)
def test_malformed_urls_rejected_before_host_check(world, settings, storage, client, bad_url):
    du = world.scalar(select(Institution).where(Institution.slug == "du"))
    assert not is_official_host(bad_url, du)
    doc = add_doc(world, text=f"{BODY} {bad_url}")
    run(world, [result(links=Links(apply=bad_url))], settings, storage, client)
    ex = extraction_of(world, doc)
    assert "link_unverified" in ex.validation_problems and not ex.publishable


def test_verified_url_rebuilt_from_parsed_parts(world, settings, storage, client):
    d1 = add_doc(world, title="Admission notice a")
    d2 = add_doc(world, source_name="News", title="Admission notice b")
    with respx.mock:
        route = respx.get("https://www.du.ac.bd/notice/42").mock(
            return_value=httpx.Response(200, content=f"<html><body>{BODY}</body></html>".encode())
        )
        run(
            world,
            [
                result(links=Links(apply="HTTPS://WWW.DU.AC.BD./apply")),
                result(official_notice_url="HTTPS://WWW.DU.AC.BD./notice/42"),
            ],
            settings, storage, client,
        )  # fmt: skip
    assert route.called
    ex1, ex2 = extraction_of(world, d1), extraction_of(world, d2)
    assert ex1.publishable and ex1.raw["links"]["apply"] == "https://www.du.ac.bd/apply"
    assert ex2.publishable and ex2.raw["official_notice_url"] == "https://www.du.ac.bd/notice/42"


def test_official_notice_url_checked_like_other_links(world, settings, storage, client):
    d1 = add_doc(world, title="Admission notice a")
    d2 = add_doc(world, title="Admission notice b")
    d3 = add_doc(world, source_name="News", title="Admission notice c")
    run(
        world,
        [
            result(official_notice_url="https://evil.example.com/notice"),
            result(official_notice_url="javascript:alert(1)"),
            result(official_notice_url="https://evil.example.com/notice"),
        ],
        settings, storage, client,
    )  # fmt: skip
    for doc in (d1, d2, d3):
        ex = extraction_of(world, doc)
        assert "link_unverified" in ex.validation_problems and not ex.publishable


def test_bare_date_includes_weekdays_and_time_words(world, settings, storage, client):
    for bare in [
        "রবিবার ২৪ জানুয়ারি ২০২৭ সকাল ১০টা",
        "শুক্রবার ২৪শে জানুয়ারি ২০২৭ বিকাল ৪:৩০ ঘটিকা",
        "Sunday, 24 January 2027 at 10:00 a.m.",
        "Monday 24 Jan 2027 5:30 pm",
    ]:
        assert not has_non_date_words(bare), f"expected bare date: {bare}"
    for descriptive in [
        "আবেদনের শেষ তারিখ রবিবার ২৪ জানুয়ারি ২০২৭ সকাল ১০টা",
        "Exam on Sunday 24 January 2027 at 10:00 am",
    ]:
        assert has_non_date_words(descriptive), f"expected non-date words: {descriptive}"

    bn_bare = "রবিবার ২৪ জানুয়ারি ২০২৭ সকাল ১০টা"
    bn_body = f"University of Dhaka admission notice 2026-27. {bn_bare}."
    fact = ExtractedFact(event_type="exam", date=date(2027, 1, 24), evidence=bn_bare, display_bn="পরীক্ষা")
    res = result(facts=[fact], official_notice_url=OFFICIAL_URL)
    doc, route = _news_confirm(
        world, settings, storage, client, OFFICIAL_URL, f"<html><body>{bn_body}</body></html>",
        res, text=bn_body,
    )  # fmt: skip
    assert not route.called
    assert not extraction_of(world, doc).confirmed_official


def test_deferred_leaves_doc_fetched_and_continues_to_next_doc(world, settings, storage, client):
    key = storage.put("1/scan.pdf", b"%PDF-1.4 fake", "application/pdf")
    pdf_doc = add_doc(world, text="", storage_path=key, title="ভর্তি বিজ্ঞপ্তি")
    text_doc = add_doc(world, title="Admission notice text")
    gemini = FakeProvider([QuotaExhausted("429")], name="gemini")
    groq = FakeProvider([UnsupportedInput("text only"), result()], name="groq")
    stats = analyze(world, LLMRouter([gemini, groq], 15), storage, client, settings, TODAY)
    world.refresh(pdf_doc), world.refresh(text_doc)
    assert pdf_doc.status == "fetched"
    assert text_doc.status == "analyzed" and extraction_of(world, text_doc).publishable
    assert stats["analyzed"] == 1 and stats["processed"] == 1 and stats["quota_exhausted"] is True


def test_transient_5xx_and_storage_errors_retry_until_the_attempt_limit(
    world, settings, storage, client, monkeypatch
):
    monkeypatch.setattr("admission_bot.analyze.analyst.MAX_ANALYZE_ATTEMPTS", 3)
    from google.genai import errors as genai_errors

    doc = add_doc(world, title="Admission notice flaky")
    err503 = genai_errors.ServerError(503, {"error": {"code": 503, "status": "UNAVAILABLE", "message": "x"}})

    # Attempts 1 & 2: stays fetched, attempts incremented.
    for expected_attempts in (1, 2):
        run(world, [err503], settings, storage, client)
        world.refresh(doc)
        assert doc.status == "fetched" and doc.attempts == expected_attempts

    # Attempt 3: parked as needs_review.
    run(world, [err503], settings, storage, client)
    world.refresh(doc)
    assert doc.status == "needs_review" and doc.attempts == 3

    # Storage httpx.HTTPError also retries before parking on attempt 3.
    pdf_doc = add_doc(world, text="", storage_path="1/remote.pdf", title="ভর্তি বিজ্ঞপ্তি")

    class FlakyStorage(Storage):
        def get(self, key: str) -> bytes:
            raise httpx.ReadTimeout("storage timed out")

    flaky_storage = FlakyStorage(local_dir=storage.local_dir)
    for expected_attempts in (1, 2):
        analyze(world, LLMRouter([FakeProvider([])], 15), flaky_storage, client, settings, TODAY)
        world.refresh(pdf_doc)
        assert pdf_doc.status == "fetched" and pdf_doc.attempts == expected_attempts
    analyze(world, LLMRouter([FakeProvider([])], 15), flaky_storage, client, settings, TODAY)
    world.refresh(pdf_doc)
    assert pdf_doc.status == "needs_review" and pdf_doc.attempts == 3


def test_pdf_text_unreadable_detects_watermark_and_bijoy():
    from admission_bot.analyze.analyst import pdf_text_unreadable

    assert pdf_text_unreadable("")
    assert pdf_text_unreadable("CamScanner")
    assert pdf_text_unreadable("Scanned with CamScanner\n" * 3)
    bijoy = "RvZxq wek¦we`¨vjq ‡_‡K Abvm© cÖ_g e‡l© fwZ©i Av‡e`b MÖnY Kiv n‡e| " * 4
    assert pdf_text_unreadable(bijoy)
    unicode_bn = "জাতীয় বিশ্ববিদ্যালয় অনার্স প্রথম বর্ষে ভর্তির আবেদন গ্রহণ করা হবে। " * 4
    assert not pdf_text_unreadable(unicode_bn)
    english = "University of Dhaka undergraduate admission application starts on 10 January 2027. " * 3
    assert not pdf_text_unreadable(english)


def test_per_run_call_cap_is_not_reported_as_quota(world, settings, storage, client):
    add_doc(world, title="Admission notice one")
    add_doc(world, title="Admission notice two")
    stats = analyze(
        world, LLMRouter([FakeProvider([result(), result()])], 1), storage, client, settings, TODAY
    )
    assert stats["processed"] == 1
    assert stats.get("call_cap_reached") is True and not stats["quota_exhausted"]


def test_new_notices_are_analyzed_before_baseline_backlog(world, settings, storage, client):
    old = add_doc(world, title="Admission notice backlog")
    old.baseline = True
    new = add_doc(world, title="Admission notice fresh")
    world.commit()
    analyze(world, LLMRouter([FakeProvider([result()])], 1), storage, client, settings, TODAY)
    world.refresh(old), world.refresh(new)
    assert new.status == "analyzed" and old.status == "fetched"


def test_real_quota_marks_provider_degraded(world, settings, storage, client):
    from admission_bot.db.models import ServiceHealth

    add_doc(world, title="Admission notice one")
    analyze(
        world,
        LLMRouter([FakeProvider([QuotaExhausted("429")], name="gemini")], 5),
        storage, client, settings, TODAY,
    )  # fmt: skip
    row = world.get(ServiceHealth, "gemini")
    assert row is not None and row.status == "degraded" and "কোটা" in row.detail


def test_call_cap_does_not_touch_health(world, settings, storage, client):
    from admission_bot.db.models import ServiceHealth

    add_doc(world, title="Admission notice one")
    add_doc(world, title="Admission notice two")
    analyze(world, LLMRouter([FakeProvider([result(), result()])], 1), storage, client, settings, TODAY)
    assert world.query(ServiceHealth).all() == []


def test_baseline_backlog_only_gets_a_few_calls_per_run(world, settings, storage, client):
    old = [add_doc(world, baseline=True, title=f"Admission notice {i}") for i in range(4)]
    new = add_doc(world, title="Admission notice new")
    capped = settings.model_copy(update={"llm_baseline_calls_per_run": 2})
    stats, provider = run(world, [result() for _ in range(5)], capped, storage, client)
    for d in [*old, new]:
        world.refresh(d)
    assert new.status == "analyzed" and [d.status for d in old].count("analyzed") == 2
    assert provider.calls == 3 and not stats["quota_exhausted"]


def test_overloaded_provider_does_not_park_a_notice_after_three_runs(world, settings, storage, client):
    doc = add_doc(world, attempts=2)
    run(world, [httpx.ReadTimeout("busy")], settings, storage, client)
    world.refresh(doc)
    assert doc.status == "fetched" and doc.attempts == 3


def test_repeatedly_failing_notice_does_not_block_newer_ones(world, settings, storage, client):
    flaky = add_doc(world, title="Admission notice flaky", attempts=2)
    fresh = add_doc(world, title="Admission notice fresh")
    run(world, [result()], settings, storage, client, max_calls=1)
    world.refresh(flaky), world.refresh(fresh)
    assert fresh.status == "analyzed" and flaky.status == "fetched"


def test_bad_model_output_mentioning_500_is_not_retried(world, settings, storage, client):
    doc = add_doc(world)
    run(world, [ValueError("fee 500 taka")], settings, storage, client)
    world.refresh(doc)
    assert doc.status == "needs_review"


def test_pdf_text_unreadable_detects_broken_unicode_bangla():
    from admission_bot.analyze.analyst import pdf_text_unreadable

    broken = "যেশারযেশার িব ািনব ান ও ুযিু িবিবদ্যালয় তািরখ ৫ পৗষ ১৪৩৩ িডেসর ২০২৬ িশাবেষ াতক ১ম বেষ ভিত " * 3
    assert pdf_text_unreadable(broken)
    assert not pdf_text_unreadable("খুলনা বিশ্ববিদ্যালয়ে ভর্তি পরীক্ষা ১০ জানুয়ারি ২০২৭ তারিখে অনুষ্ঠিত হবে। " * 4)


def test_mixed_letters_never_publishable(world, settings, storage, client):
    doc = add_doc(world)
    run(world, [result(summary_bn="স্নাতক শ্রেণifying ভর্তি")], settings, storage, client)
    ex = extraction_of(world, doc)
    assert "mixed_letters" in ex.validation_problems and not ex.publishable


def test_old_backlog_without_news_value_costs_no_ai_call(world, settings, storage, client):
    old = add_doc(world, baseline=True, title="২০২৫-২০২৬ শিক্ষাবর্ষে ভর্তি বিজ্ঞপ্তি")
    menu = add_doc(world, baseline=True, title="Undergraduate Admission")
    new = add_doc(world, baseline=True, title="২০২৫-২৬ এর পর ২০২৬-২৭ শিক্ষাবর্ষে ভর্তি")
    fresh = add_doc(world, title="২০২৫-২৬ শিক্ষাবর্ষে ভর্তির মেধাতালিকা")
    stats, _ = run(world, [result(), result()], settings, storage, client)
    assert (old.status, menu.status) == ("irrelevant", "irrelevant")
    assert "irrelevant" not in (new.status, fresh.status) and stats["processed"] == 4


def test_newest_backlog_first(world, settings, storage, client):
    first = add_doc(world, baseline=True, title="ভর্তি notice a")
    last = add_doc(world, baseline=True, title="ভর্তি notice b")
    run(world, [result()], settings, storage, client, max_calls=1)
    assert (first.status, last.status) == ("fetched", "analyzed")


def test_prompt_leaves_out_notices_for_current_students():
    for word in ("semester", "course registration", "convocation", "M.Phil", "school"):
        assert word in EXTRACTION_PROMPT, word


@pytest.mark.parametrize("audience", ["postgraduate", "current_students", "other"])
def test_only_undergraduate_notices_go_on(world, settings, storage, client, audience):
    doc = add_doc(world, title="ভর্তি পরীক্ষার ফলাফল")
    run(world, [result(audience=audience)], settings, storage, client)
    assert doc.status == "irrelevant" and doc.error == f"audience: {audience}"
    assert not extraction_of(world, doc).publishable


def test_masters_notice_is_dropped_without_an_ai_call(world, settings, storage, client):
    doc = add_doc(world, title="ফার্মেসী ডিসিপ্লিনে M.Pharm. ভর্তি পরীক্ষার ফলাফল")
    both = add_doc(world, title="Admission Notice: Bachelor's and Master's Programmes")
    _, provider = run(world, [result()], settings, storage, client)
    assert doc.status == "irrelevant" and both.status == "analyzed"


def test_unverified_connection_needs_approval(world, settings, storage, client):
    """A site read without checking its certificate could be someone else: a person looks first."""
    source = world.scalar(select(Source).where(Source.tier == 1))
    source.parser_config = {"insecure_tls": True}
    doc = add_doc(world)
    run(world, [result()], settings, storage, client)
    ex = extraction_of(world, doc)
    assert doc.status == "analyzed" and not ex.publishable
    assert "unverified_site" in ex.validation_problems  # keeps it out of the profile too


@pytest.mark.parametrize(
    ("written", "stored"),
    [("2026-2027", "2026-27"), ("২০২৬–২৭", "2026-27"), ("2026-27", "2026-27"), ("2027-29", "2027-29")],
)
def test_session_is_stored_one_way(written, stored):
    assert result(session=written).session == stored


def test_dated_backlog_goes_newest_first(world, settings, storage, client):
    old = add_doc(world, baseline=True, title="ভর্তি notice old")
    new = add_doc(world, baseline=True, title="ভর্তি notice new")
    undated = add_doc(world, baseline=True, title="ভর্তি notice undated")
    old.published_at, new.published_at = datetime(2026, 10, 1, tzinfo=UTC), datetime(2026, 12, 1, tzinfo=UTC)
    world.commit()
    run(world, [result()], settings, storage, client, max_calls=1)
    assert (old.status, new.status, undated.status) == ("fetched", "analyzed", "fetched")


def test_unknown_audience_waits_for_the_admin(world, settings, storage, client):
    doc = add_doc(world)
    run(world, [result(audience=None)], settings, storage, client)
    assert doc.status == "analyzed"
    ex = extraction_of(world, doc)
    assert not ex.publishable and "audience_unknown" in ex.validation_problems


@pytest.mark.parametrize(
    ("title", "skipped"),
    [
        ("BBA & MBA Admission Spring 2027", False),
        ("B.Pharm and M.Pharm admission", False),
        ("LL.B (Hons) & LL.M Admission", False),
        ("বিবিএ ও এমবিএ ভর্তি বিজ্ঞপ্তি", False),
        ("MBA Admission Spring 2027", True),
        ("এমবিএ ভর্তি বিজ্ঞপ্তি", True),
        ("LL.M Admission", True),
    ],
)
def test_combined_bachelor_and_master_notices_are_read(title, skipped):
    assert is_postgraduate_only(title) is skipped


def test_a_notice_the_admin_asked_for_is_read_whatever_its_title(world, settings, storage, client):
    doc = add_doc(
        world, title="Annual picnic", text="Staff picnic at the lake", requested_at=datetime.now(UTC)
    )
    old = Extraction(document_id=doc.id, provider="x", model="x", raw={}, publishable=False)
    world.add(old)
    world.commit()
    said_no = result(is_admission_notice=False, audience="other", facts=[])
    stats, provider = run(world, [said_no], settings, storage, client)
    world.refresh(doc), world.refresh(old)
    assert provider.calls == 1 and stats["analyzed"] == 1 and doc.status == "analyzed"
    assert old.edited_at is not None  # the earlier reading must not become a second post
    new = world.scalars(select(Extraction).where(Extraction.id != old.id)).one()
    assert "admin_requested" in new.validation_problems and new.publishable is False


def test_a_requested_good_notice_still_waits_for_approval(world, settings, storage, client):
    doc = add_doc(world, requested_at=datetime.now(UTC))
    run(world, [result()], settings, storage, client)
    assert extraction_of(world, doc).publishable is False


def test_the_prompt_asks_for_a_summary_that_speaks_to_the_candidate():
    prompt = " ".join(EXTRACTION_PROMPT.split())
    assert "speak to the candidate" in prompt and "never describe the text itself" in prompt
