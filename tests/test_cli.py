import json

import httpx
import respx
from sqlalchemy import select
from sqlalchemy.orm import Session
from typer.testing import CliRunner

from admission_bot.cli import app
from admission_bot.db.models import AdmissionCycle, Base, Institution, Source, TimelineEvent, WorkerRun
from admission_bot.db.session import make_engine
from tests.test_collector import fake_resolver

runner = CliRunner()


def test_cli_init_db_seed_and_run_all_dry_run_fake(tmp_path, monkeypatch):
    db_url = f"sqlite:///{tmp_path}/cli.db"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("ADMISSION_BOT_FAKE", "1")

    res_init = runner.invoke(app, ["init-db"])
    assert res_init.exit_code == 0, res_init.output

    res_seed = runner.invoke(app, ["seed"])
    assert res_seed.exit_code == 0, res_seed.output

    res_run = runner.invoke(app, ["run-all", "--dry-run"])
    assert res_run.exit_code == 0, res_run.output

    engine = make_engine(db_url)
    from sqlalchemy.orm import Session

    with Session(engine) as s:
        assert len(s.scalars(select(Institution)).all()) > 0
        runs = s.scalars(select(WorkerRun).order_by(WorkerRun.id)).all()
        assert [r.worker for r in runs] == [
            "health",
            "collector",
            "analyst",
            "editor",
            "reminder",
            "publisher",
            "cleanup",
        ]
        assert all(r.status == "success" for r in runs)


def test_cli_run_single_worker_and_invalid_name(tmp_path, monkeypatch):
    db_url = f"sqlite:///{tmp_path}/single.db"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("ADMISSION_BOT_FAKE", "1")

    assert runner.invoke(app, ["init-db"]).exit_code == 0

    ok = runner.invoke(app, ["run", "editor", "--dry-run"])
    assert ok.exit_code == 0, ok.output
    assert "editor" in ok.output

    bad = runner.invoke(app, ["run", "unknown_worker"])
    assert bad.exit_code != 0


def test_cli_check_sources_ok_and_exit_1_on_error(tmp_path, monkeypatch):
    from sqlalchemy.orm import Session

    from admission_bot import cli as cli_mod

    db_url = f"sqlite:///{tmp_path}/check.db"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setattr(cli_mod, "_default_resolver", lambda: fake_resolver)

    engine = make_engine(db_url)
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        s.add(Source(name="DU", url="https://www.du.ac.bd/notices", kind="html", tier=1, enabled=True))
        s.add(Source(name="Disabled", url="https://bad.example.com/", kind="html", tier=1, enabled=False))
        s.commit()

    with respx.mock:
        respx.get("https://www.du.ac.bd/notices").mock(
            return_value=httpx.Response(
                200,
                content=b'<html><body><a href="/n/1">Admission notice 2026-27</a></body></html>',
            )
        )
        ok = runner.invoke(app, ["check-sources"])
    assert ok.exit_code == 0, ok.output
    assert "DU" in ok.output and "1" in ok.output

    with respx.mock:
        respx.get("https://www.du.ac.bd/notices").mock(return_value=httpx.Response(500))
        fail = runner.invoke(app, ["check-sources"])
    assert fail.exit_code == 1
    assert "DU" in fail.output


def test_cli_loop_runs_once_with_max_runs(tmp_path, monkeypatch):
    db_url = f"sqlite:///{tmp_path}/loop.db"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("ADMISSION_BOT_FAKE", "1")

    assert runner.invoke(app, ["init-db"]).exit_code == 0
    res = runner.invoke(app, ["loop", "--interval", "0", "--max-runs", "1", "--dry-run"])
    assert res.exit_code == 0, res.output


def test_cli_cycle_add_pending_approve_reject(tmp_path, monkeypatch):
    from sqlalchemy.orm import Session

    from admission_bot.db.models import AdmissionCycle, Document, Post

    db_url = f"sqlite:///{tmp_path}/admin.db"
    monkeypatch.setenv("DATABASE_URL", db_url)

    assert runner.invoke(app, ["init-db"]).exit_code == 0
    assert runner.invoke(app, ["seed"]).exit_code == 0

    # cycle add --activate creates active cycle
    res_cycle = runner.invoke(app, ["cycle", "add", "du", "2026-27", "--activate"])
    assert res_cycle.exit_code == 0, res_cycle.output

    engine = make_engine(db_url)
    with Session(engine) as s:
        du = s.scalar(select(Institution).where(Institution.slug == "du"))
        cycle = s.scalar(select(AdmissionCycle).where(AdmissionCycle.institution_id == du.id))
        assert cycle is not None and cycle.session == "2026-27" and cycle.active is True

        src = s.scalar(select(Source))
        doc = Document(
            source_id=src.id, institution_id=du.id, url="https://www.du.ac.bd/n/1",
            title="ভর্তি", content_hash="a" * 64, tier=1, status="analyzed", public=False,
        )  # fmt: skip
        s.add(doc)
        s.flush()
        p1 = Post(
            kind="new_notice", text="ঢাবি ভর্তি বিজ্ঞপ্তি ২০২৬-২৭", status="pending_approval",
            reason="unconfirmed_t2", document_id=doc.id,
        )  # fmt: skip
        p2 = Post(
            kind="date_change", text="তারিখ পরিবর্তন নোটিশ", status="pending_approval",
            reason="recency_unknown",
        )  # fmt: skip
        s.add_all([p1, p2])
        s.commit()
        p1_id, p2_id, doc_id = p1.id, p2.id, doc.id

    res_pend = runner.invoke(app, ["pending"])
    assert res_pend.exit_code == 0, res_pend.output
    assert str(p1_id) in res_pend.output and "unconfirmed_t2" in res_pend.output
    assert str(p2_id) in res_pend.output and "date_change" in res_pend.output

    res_ap = runner.invoke(app, ["approve", str(p1_id)])
    assert res_ap.exit_code == 0, res_ap.output
    # Approving an already-scheduled post fails cleanly.
    assert runner.invoke(app, ["approve", str(p1_id)]).exit_code != 0

    res_rj = runner.invoke(app, ["reject", str(p2_id)])
    assert res_rj.exit_code == 0, res_rj.output

    with Session(engine) as s:
        ap = s.get(Post, p1_id)
        rj = s.get(Post, p2_id)
        d = s.get(Document, doc_id)
        assert ap.status == "scheduled" and ap.scheduled_for is not None and ap.decided_by == "admin_cli"
        assert d.public is True
        assert rj.status == "rejected" and rj.decided_by == "admin_cli"
    engine.dispose()


def test_cli_import_catalog_dry_run_then_apply(tmp_path, monkeypatch):
    db_url = f"sqlite:///{tmp_path}/catalog.db"
    monkeypatch.setenv("DATABASE_URL", db_url)
    assert runner.invoke(app, ["init-db"]).exit_code == 0

    # Institutions missing: dry run reports them, --apply refuses and writes nothing.
    out = tmp_path / "plan.json"
    res = runner.invoke(app, ["import-catalog", "--plan-out", str(out)])
    assert res.exit_code == 0, res.output
    assert "needs seed" in res.output and "Dry run" in res.output
    assert json.loads(out.read_text(encoding="utf-8"))["counts"]["needs_seed"] == 27
    assert runner.invoke(app, ["import-catalog", "--apply"]).exit_code == 1

    assert runner.invoke(app, ["seed"]).exit_code == 0
    dry = runner.invoke(app, ["import-catalog"])
    assert dry.exit_code == 0 and "cycles to create:     27" in dry.output
    engine = make_engine(db_url)
    with Session(engine) as s:
        assert s.scalars(select(AdmissionCycle)).all() == []  # dry run wrote nothing

    res = runner.invoke(app, ["import-catalog", "--apply"])
    assert res.exit_code == 0 and "Applied." in res.output, res.output
    with Session(engine) as s:
        assert len(s.scalars(select(AdmissionCycle)).all()) == 27
        assert {e.verification for e in s.scalars(select(TimelineEvent))} == {"admin_approved"}
    again = runner.invoke(app, ["import-catalog"])
    assert "events to create:     0" in again.output and "cycles to create:     0" in again.output
    engine.dispose()
