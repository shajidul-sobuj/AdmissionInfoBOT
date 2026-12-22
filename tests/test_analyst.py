from datetime import date

import httpx
import pytest
import respx
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from admission_bot.analyze.analyst import analyze
from admission_bot.analyze.llm import AllProvidersFailed, FakeProvider, LLMRouter, QuotaExhausted
from admission_bot.analyze.prompts import EXTRACTION_PROMPT
from admission_bot.analyze.schema import ExtractedFact, ExtractionResult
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
)
from admission_bot.storage import Storage
from tests.test_collector import fake_resolver

TODAY = date(2026, 12, 22)
EVIDENCE = "Last date of application is 24 January 2027"
BODY = f"Admission notice 2026-27. {EVIDENCE}. Apply online."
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
        is_admission_notice=True, institution_name="University of Dhaka", session="2026-27",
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


def add_doc(db: Session, source_name="DU", title="Admission notice", text=BODY, **kw) -> Document:
    src = db.scalar(select(Source).where(Source.name == source_name))
    kw.setdefault(
        "url",
        f"{src.url}{title.replace(' ', '-')}-{db.scalar(select(Document.id).order_by(Document.id.desc())) or 0}",
    )
    doc = Document(
        source_id=src.id, institution_id=src.institution_id, title=title, text=text,
        content_hash=kw["url"][-60:].ljust(64, "x"), tier=src.tier, status="fetched", **{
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
    ev = world.scalars(select(TimelineEvent)).one()
    assert (ev.date, ev.event_type, ev.document_id, ev.verification) == (
        date(2027, 1, 24), "application_deadline", doc.id, "official",
    )  # fmt: skip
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
    assert world.scalars(select(TimelineEvent)).one().verification == "unverified"


def test_baseline_document_never_publishable(world, settings, storage, client):
    doc = add_doc(world, baseline=True)
    run(world, [result()], settings, storage, client)
    ex = extraction_of(world, doc)
    assert not ex.publishable and "baseline" in ex.validation_problems
    world.refresh(doc)
    assert doc.status == "analyzed"
    assert len(world.scalars(select(TimelineEvent)).all()) == 1  # data still recorded


def test_quota_exhausted_leaves_documents_fetched(world, settings, storage, client):
    docs = [add_doc(world, title=f"Admission notice {i}") for i in range(3)]
    stats, provider = run(world, [result(), QuotaExhausted("x")], settings, storage, client)
    for d in docs:
        world.refresh(d)
    assert [d.status for d in docs] == ["analyzed", "fetched", "fetched"]
    assert provider.calls == 2  # loop stopped at the first quota error
    assert stats["quota_exhausted"] is True


def test_second_source_adds_corroboration_only(world, settings, storage, client):
    d1 = add_doc(world)
    d2 = add_doc(world, source_name="News", title="DU admission news")
    run(world, [result(), result()], settings, storage, client)
    events = world.scalars(select(TimelineEvent)).all()
    assert len(events) == 1 and events[0].document_id == d1.id
    links = world.scalars(select(EventDocument)).all()
    assert [(link.timeline_event_id, link.document_id) for link in links] == [(events[0].id, d2.id)]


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
