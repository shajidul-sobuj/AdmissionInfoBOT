"""Command-line entry point (`admission-bot`) for migrations, seeding, workers, and source checks."""

import json
import time
from datetime import UTC, datetime
from pathlib import Path

import typer
from alembic.config import Config
from sqlalchemy import select, text
from sqlalchemy.orm import sessionmaker

from admission_bot.collect.collector import _describe, _discover, host_allowed
from admission_bot.collect.http import Resolver, make_http_client
from admission_bot.config import Settings, get_settings
from admission_bot.db.models import AdmissionCycle, Document, Institution, Post, Source, WorkerRun
from admission_bot.db.session import get_engine, make_engine
from admission_bot.extra.posts import seed_extra
from admission_bot.registry.catalog_import import (
    DEFAULT_CATALOG,
    apply_plan,
    build_plan,
    format_plan,
    load_catalog,
    load_snapshot,
)
from admission_bot.registry.eligibility import (
    DEFAULT_RULES,
    apply_rules,
    load_rules,
    plan_rules,
    review_table,
)
from admission_bot.registry.loader import DEFAULT_SEED, seed_registry
from admission_bot.server import run_cycle_exclusive
from admission_bot.workers import WORKER_NAMES, run_all, run_one
from alembic import command

app = typer.Typer(help="Admission Info Bot workers CLI.")
cycle_app = typer.Typer(help="Manage institution admission cycles.")
app.add_typer(cycle_app, name="cycle")


def _default_resolver() -> Resolver | None:
    """Overridden in tests to avoid real DNS lookups."""
    return None


def _alembic_ini_path() -> Path:
    pkg_root = Path(__file__).resolve().parents[2]
    candidate = pkg_root / "alembic.ini"
    if candidate.is_file():
        return candidate
    return Path.cwd() / "alembic.ini"


def _print_run(run: WorkerRun) -> None:
    summary = json.dumps(run.stats, ensure_ascii=False, sort_keys=True)
    line = f"{run.worker}: {run.status} {summary}"
    if run.errors:
        line += f" errors={run.errors}"
    typer.echo(line)


@app.command("init-db")
def init_db() -> None:
    """Apply Alembic database migrations (`upgrade head`)."""
    get_settings.cache_clear()
    get_engine.cache_clear()
    ini_path = _alembic_ini_path()
    cfg = Config(str(ini_path))
    cfg.set_main_option("script_location", str(ini_path.parent / "alembic"))
    command.upgrade(cfg, "head")
    typer.echo("Database initialized (alembic upgrade head).")


@app.command("seed")
def seed(path: Path | None = None) -> None:
    """Upsert institutions and sources from the YAML seed file; add new extra posts as drafts."""
    cfg = Settings()
    engine = make_engine(cfg.database_url)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    seed_path = path or DEFAULT_SEED
    try:
        with factory() as session:
            stats = seed_registry(session, seed_path)
            extra = seed_extra(session)
    finally:
        engine.dispose()
    typer.echo(
        f"Seeded institutions (+{stats.institutions_created}/~{stats.institutions_updated}), "
        f"sources (+{stats.sources_created}/~{stats.sources_updated}), extra posts (+{extra})."
    )


@app.command("import-catalog")
def cmd_import_catalog(
    path: Path = DEFAULT_CATALOG,
    apply: bool = False,
    plan_out: Path | None = None,
) -> None:
    """Import the verified 2026-27 catalog. Dry run unless --apply; --plan-out PATH saves the plan as JSON."""
    catalog = load_catalog(path)
    cfg = Settings()
    engine = make_engine(cfg.database_url)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    try:
        with factory() as session:
            if apply:
                try:
                    plan = apply_plan(session, catalog)
                except ValueError as e:
                    session.rollback()
                    typer.echo(str(e), err=True)
                    raise typer.Exit(code=1) from e
                session.commit()
            else:
                # First statement of the transaction: the database itself rejects any write.
                if engine.dialect.name == "postgresql":
                    session.execute(text("SET TRANSACTION READ ONLY"))
                    ro = session.execute(text("SHOW transaction_read_only")).scalar()
                    typer.echo(f"read-only transaction: {ro}")
                elif engine.dialect.name == "sqlite":
                    session.execute(text("PRAGMA query_only = ON"))
                plan = build_plan(catalog, load_snapshot(session))
                session.rollback()
    finally:
        engine.dispose()
    if plan_out is not None:
        plan_out.write_text(json.dumps(plan.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    typer.echo(format_plan(plan))
    if apply:
        typer.echo("Applied.")
    else:
        typer.echo("\nDry run: nothing was written. Re-run with --apply to write.")


@app.command("import-eligibility")
def cmd_import_eligibility(
    path: Path = DEFAULT_RULES, apply: bool = False, table: Path | None = None
) -> None:
    """Write the reviewed eligibility rules. Dry run unless --apply; --table PATH saves the review table."""
    rules = load_rules(path)
    engine = make_engine(Settings().database_url)
    try:
        with sessionmaker(bind=engine, expire_on_commit=False)() as session:
            if apply:
                rows = apply_rules(session, rules)
                session.commit()
            else:
                if engine.dialect.name == "postgresql":
                    session.execute(text("SET TRANSACTION READ ONLY"))
                    ro = session.execute(text("SHOW transaction_read_only")).scalar()
                    typer.echo(f"read-only transaction: {ro}")
                rows = plan_rules(session, rules)
                session.rollback()
    finally:
        engine.dispose()
    if table is not None:
        table.write_text(review_table(rows), encoding="utf-8")
    for r in rows:
        typer.echo(f"{r.slug}: {r.status}")
    typer.echo("Applied." if apply else "Dry run: nothing was written. Re-run with --apply to write.")


@app.command("run-all")
def cmd_run_all(dry_run: bool = False) -> None:
    """Run collector -> analyst -> editor -> reminder -> publisher in sequence."""

    def runner() -> None:
        for r in run_all(dry_run=dry_run):
            _print_run(r)

    if not run_cycle_exclusive(runner):
        typer.echo("Another worker cycle is running (e.g. on Render); skipped.")


@app.command("serve")
def cmd_serve(
    host: str = "0.0.0.0",
    port: int = typer.Option(10000, envvar="PORT", help="Port to listen on (Render sets PORT)."),
) -> None:
    """Serve GET /healthz and POST /run (Bearer RUN_SECRET) so an outside scheduler can start cycles."""
    from admission_bot.server import STUCK_AFTER, RunGate, configure_logging, make_server, run_cycle_exclusive

    configure_logging()
    cfg = Settings()
    secret = cfg.run_secret.get_secret_value() if cfg.run_secret else ""
    if not secret:
        typer.echo("warning: RUN_SECRET is not set; POST /run will answer 503", err=True)

    def cycle() -> None:
        def runner() -> None:
            for r in run_all(settings=cfg):
                _print_run(r)

        run_cycle_exclusive(runner, settings=cfg)

    gate = RunGate(cycle)

    def healthy() -> bool:
        running = gate.running_for()
        return running is None or running < STUCK_AFTER

    server = make_server(host, port, secret=secret, start_run=gate.start, healthy=healthy)
    typer.echo(f"listening on {host}:{port}")
    try:
        server.serve_forever()
    finally:
        server.server_close()


@app.command("run")
def cmd_run(worker: str, dry_run: bool = False) -> None:
    """Run a single worker (collector, analyst, editor, reminder, publisher)."""
    if worker not in WORKER_NAMES:
        typer.echo(
            f"Unknown worker {worker!r}. Choose from: {', '.join(WORKER_NAMES)}",
            err=True,
        )
        raise typer.Exit(code=2)
    r = run_one(worker, dry_run=dry_run)
    _print_run(r)


@app.command("loop")
def cmd_loop(
    interval: int = 1800,
    dry_run: bool = False,
    max_runs: int | None = None,
) -> None:
    """Run all workers repeatedly, sleeping `interval` seconds between cycles."""
    completed = 0
    try:
        while max_runs is None or completed < max_runs:

            def runner() -> None:
                for r in run_all(dry_run=dry_run):
                    _print_run(r)

            if not run_cycle_exclusive(runner):
                typer.echo("Another worker cycle is running (e.g. on Render); skipped.")
            completed += 1
            if max_runs is not None and completed >= max_runs:
                break
            if interval > 0:
                time.sleep(interval)
    except KeyboardInterrupt:
        typer.echo("Loop stopped.")


@app.command("check-sources")
def cmd_check_sources() -> None:
    """Fetch every enabled source and print link count or error; exit 1 if any fail."""
    cfg = Settings()
    engine = make_engine(cfg.database_url)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    resolver = _default_resolver()
    had_failure = False

    try:
        with factory() as session, make_http_client(cfg, resolver=resolver) as client:
            insecure_client = None
            try:
                sources = session.scalars(select(Source).where(Source.enabled).order_by(Source.id)).all()
                for src in sources:
                    use_client = client
                    if (src.parser_config or {}).get("insecure_tls"):
                        insecure_client = insecure_client or make_http_client(
                            cfg, verify=False, resolver=resolver
                        )
                        use_client = insecure_client
                    try:
                        links, _ = _discover(src, use_client, session, cfg)
                        if src.kind != "page_watch":
                            links = [
                                x for x in links if host_allowed(x.url, src.url, src.parser_config or {})
                            ]
                        typer.echo(f"OK   {src.name} ({src.url}): {len(links)} links")
                    except Exception as e:  # noqa: BLE001 - report every source health error
                        had_failure = True
                        typer.echo(f"FAIL {src.name} ({src.url}): {_describe(e)}", err=True)
            finally:
                if insecure_client is not None:
                    insecure_client.close()
            session.rollback()
    finally:
        engine.dispose()

    if had_failure:
        raise typer.Exit(code=1)


@cycle_app.command("add")
def cmd_cycle_add(
    institution_slug: str,
    session_label: str = typer.Argument(..., metavar="SESSION"),
    activate: bool = False,
) -> None:
    """Create (or activate) an AdmissionCycle for an institution."""
    cfg = Settings()
    engine = make_engine(cfg.database_url)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    try:
        with factory() as db_session:
            inst = db_session.scalar(select(Institution).where(Institution.slug == institution_slug))
            if inst is None:
                typer.echo(f"Unknown institution slug: {institution_slug!r}", err=True)
                raise typer.Exit(code=1)
            cycle = db_session.scalar(
                select(AdmissionCycle).where(
                    AdmissionCycle.institution_id == inst.id,
                    AdmissionCycle.session == session_label,
                )
            )
            if cycle is None:
                cycle = AdmissionCycle(institution_id=inst.id, session=session_label, active=activate)
                db_session.add(cycle)
                action = "Created"
            else:
                if activate:
                    cycle.active = True
                action = "Updated"
            db_session.commit()
            typer.echo(f"{action} cycle {inst.slug} {cycle.session} (active={cycle.active}).")
    finally:
        engine.dispose()


@app.command("pending")
def cmd_pending() -> None:
    """List pending_approval posts (id, kind, reason, preview)."""
    cfg = Settings()
    engine = make_engine(cfg.database_url)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    try:
        with factory() as session:
            posts = session.scalars(
                select(Post).where(Post.status == "pending_approval").order_by(Post.id.asc())
            ).all()
            if not posts:
                typer.echo("No pending posts.")
                return
            for post in posts:
                preview = " ".join(post.text.split())[:80]
                typer.echo(f"#{post.id} | {post.kind} | {post.reason or '-'} | {preview}")
    finally:
        engine.dispose()


@app.command("approve")
def cmd_approve(post_id: int) -> None:
    """Approve a pending_approval post so Publisher sends it on the next run."""
    cfg = Settings()
    engine = make_engine(cfg.database_url)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    try:
        with factory() as session:
            post = session.get(Post, post_id)
            if post is None:
                typer.echo(f"Post #{post_id} not found.", err=True)
                raise typer.Exit(code=1)
            if post.status != "pending_approval":
                typer.echo(
                    f"Post #{post_id} is {post.status!r}, expected 'pending_approval'.",
                    err=True,
                )
                raise typer.Exit(code=1)
            post.status = "scheduled"
            post.scheduled_for = datetime.now(UTC)
            post.decided_by = "admin_cli"
            if post.document_id is not None:
                doc = session.get(Document, post.document_id)
                if doc is not None:
                    doc.public = True
            session.commit()
            typer.echo(f"Approved post #{post_id} (scheduled for publish).")
    finally:
        engine.dispose()


@app.command("reject")
def cmd_reject(post_id: int) -> None:
    """Reject a pending_approval post."""
    cfg = Settings()
    engine = make_engine(cfg.database_url)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    try:
        with factory() as session:
            post = session.get(Post, post_id)
            if post is None:
                typer.echo(f"Post #{post_id} not found.", err=True)
                raise typer.Exit(code=1)
            if post.status != "pending_approval":
                typer.echo(
                    f"Post #{post_id} is {post.status!r}, expected 'pending_approval'.",
                    err=True,
                )
                raise typer.Exit(code=1)
            post.status = "rejected"
            post.decided_by = "admin_cli"
            session.commit()
            typer.echo(f"Rejected post #{post_id}.")
    finally:
        engine.dispose()
