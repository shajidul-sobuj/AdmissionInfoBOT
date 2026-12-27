"""Load the institution/source seed into the database and resolve free-text institution names."""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy import select
from sqlalchemy.orm import Session

from admission_bot.db.models import Institution, Source
from admission_bot.text import normalize

DEFAULT_SEED = Path(__file__).with_name("seed.yaml")

OTHER_SLUG = "other"
_ASCII_ALIAS = re.compile(r"[ -~]+")


@dataclass
class SeedStats:
    institutions_created: int = 0
    institutions_updated: int = 0
    sources_created: int = 0
    sources_updated: int = 0


def seed_registry(session: Session, path: Path = DEFAULT_SEED) -> SeedStats:
    """Upsert institutions (by slug) and sources (by url). Never deletes; keeps runtime state."""
    data: dict[str, Any] = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    stats = SeedStats()

    by_slug = {i.slug: i for i in session.scalars(select(Institution))}
    for row in data.get("institutions") or []:
        inst = by_slug.get(row["slug"])
        if inst is None:
            inst = Institution(slug=row["slug"])
            session.add(inst)
            by_slug[inst.slug] = inst
            stats.institutions_created += 1
        else:
            stats.institutions_updated += 1
        inst.name_bn = row["name_bn"]
        inst.name_en = row["name_en"]
        inst.category = row["category"]
        inst.short = row.get("short")
        inst.aliases = list(row.get("aliases") or [])
        inst.confirm_hosts = list(row.get("confirm_hosts") or [])
        inst.popularity_tier = row.get("popularity_tier", 2)
        for col in ("official_url", "logo_url", "accent"):
            if col in row:
                setattr(inst, col, row[col])
    session.flush()

    by_url = {s.url: s for s in session.scalars(select(Source))}
    for row in data.get("sources") or []:
        slug = row.get("institution")
        if slug is not None and slug not in by_slug:
            raise ValueError(f"source {row['url']} references unknown institution {slug!r}")
        src = by_url.get(row["url"])
        if src is None:
            src = Source(url=row["url"], enabled=True, baseline_done=False, fail_count=0)
            session.add(src)
            by_url[src.url] = src
            stats.sources_created += 1
        else:
            stats.sources_updated += 1
            if src.kind != row["kind"]:  # read in another way: everything looks new once, so start over
                src.baseline_done = False
        src.name = row["name"]
        src.kind = row["kind"]
        src.tier = row["trust_tier"]
        src.institution = by_slug[slug] if slug else None
        src.parser_config = dict(row.get("parser_config") or {})
        if row.get("enabled") is False:  # retired source; never re-enables one switched off by hand
            src.enabled = False
    session.commit()
    return stats


def _alias_matches(alias_norm: str, text_norm: str) -> bool:
    if _ASCII_ALIAS.fullmatch(alias_norm):
        pattern = rf"(?<![a-z0-9]){re.escape(alias_norm)}(?![a-z0-9])"
        return re.search(pattern, text_norm) is not None
    return alias_norm in text_norm


def resolve_institution(session: Session, name: str) -> Institution | None:
    """Best institution for `name` (a name or a longer text such as a title).

    Longest matching alias wins. ASCII aliases match on word boundaries (``CU`` never matches
    ``CUET``); other aliases match as normalized substrings. Ties: longer alias overall, then
    popularity_tier, then slug.
    """
    text = normalize(name or "")
    if not text:
        return None
    best: tuple[tuple[int, int, int, str], Institution] | None = None
    for inst in session.scalars(select(Institution).where(Institution.active.is_(True))):
        if inst.slug == OTHER_SLUG:  # fallback only; never matched by text
            continue
        aliases = [a for a in (inst.aliases or []) if a]
        if not aliases:  # names are only match strings when no explicit aliases exist
            aliases = [inst.name_bn, inst.name_en]
        norm = [normalize(a) for a in aliases if a]
        hits = [a for a in norm if a and _alias_matches(a, text)]
        if not hits:
            continue
        key = (-max(map(len, hits)), -max(map(len, norm)), inst.popularity_tier, inst.slug)
        if best is None or key < best[0]:
            best = (key, inst)
    return best[1] if best else None
