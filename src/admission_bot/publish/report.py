"""The admin's report after every check: which sites were read, what is new, what waits. No AI."""

import re
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from admission_bot.config import QUIET_FROM, QUIET_UNTIL, Settings
from admission_bot.db.models import Change, Document, ExtraPost, Post, ServiceHealth, Source, WorkerRun
from admission_bot.edit.compose import _fit_escaped, bn_time
from admission_bot.text import bn_date, to_bn_digits

MAX_LISTED = 5
MAX_LINE = 90  # keeps the longest report under Telegram's 4096 characters
MANY_SITES = 5  # one or two sites are always down; this many at once means trouble
_TAG_RE = re.compile(r"<[^>]+>")

WORKER_LABELS = {
    "health": "সেবা পরীক্ষা",
    "collector": "সাইট দেখা",
    "analyst": "AI দিয়ে পড়া",
    "editor": "তথ্য মেলানো ও লেখা",
    "reminder": "রিমাইন্ডার",
    "publisher": "পোস্ট পাঠানো",
    "cleanup": "পুরোনো ফাইল মোছা",
}
SERVICE_LABELS = {
    "telegram": "টেলিগ্রাম",
    "channel": "চ্যানেল",
    "database": "ডেটাবেস",
    "storage": "ফাইল রাখার জায়গা",
    "gemini": "Gemini AI",
    "gemini-lite": "Gemini Lite AI",
    "groq": "Groq AI",
}
SERVICE_STATES = {"down": "বন্ধ", "degraded": "সমস্যা"}


def _count(n: int) -> str:
    return f"{to_bn_digits(n)}টি"


def _bullets(lines: list[str], total: int | None = None) -> list[str]:
    more = (len(lines) if total is None else total) - min(len(lines), MAX_LISTED)
    out = [f"  • {_fit_escaped(line, MAX_LINE)}" for line in lines[:MAX_LISTED]]
    return out + ([f"  • আরও {_count(more)}"] if more > 0 else [])


def _headline(post: Post) -> str:
    """The post's first line, as plain text."""
    text = _TAG_RE.sub("", post.text).strip().split("\n")[0]
    for entity, char in (("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"'), ("&amp;", "&")):
        text = text.replace(entity, char)
    return text


def _site_error(error: str | None) -> str:
    e = error or ""
    if m := re.search(r"HTTP (\d{3})", e):
        code = m[1]
        if code in ("401", "403", "429"):
            return f"সাইট বটকে ঢুকতে দেয়নি ({code})"
        return f"পাতাটা পাওয়া যায়নি ({code})" if code in ("404", "410") else f"সাইটের নিজের সমস্যা ({code})"
    if re.search(r"(?i)timeout|timed out", e):
        return "সাইট সাড়া দেয়নি"
    if re.search(r"(?i)certificate|ssl", e):
        return "সাইটের নিরাপত্তা সনদে সমস্যা"
    if re.search(r"(?i)connect|name or service|reset|disconnected", e):
        return "সাইটে সংযোগ হয়নি"
    return "পড়া যায়নি"


def build_report(
    session: Session, runs: list[WorkerRun], settings: Settings, started: datetime
) -> tuple[str, bool]:
    """(HTML text, silent). `started` is when this cycle began; posts and notices since then are new."""
    by_name = {r.worker: r for r in runs}
    stats = {name: run.stats or {} for name, run in by_name.items()}
    problems: list[str] = []
    notes: list[str] = []

    for run in runs:
        label = WORKER_LABELS.get(run.worker, run.worker)
        if run.status == "failed":
            problems.append(f"{label}: কাজ হয়নি")
        elif run.status == "skipped":
            notes.append(f"{label} বন্ধ আছে")
    for row in session.scalars(select(ServiceHealth).order_by(ServiceHealth.service)):
        if row.status in SERVICE_STATES:
            problems.append(f"{SERVICE_LABELS.get(row.service, row.service)}: {SERVICE_STATES[row.status]}")
    sites_failed = stats.get("collector", {}).get("sources_failed", 0)
    sites_ok = stats.get("collector", {}).get("sources_ok", 0)
    if sites_failed >= MANY_SITES:
        problems.append(f"একসাথে {_count(sites_failed)} সাইট পড়া যায়নি")
    if n := stats.get("publisher", {}).get("failed", 0):
        problems.append(f"{_count(n)} মেসেজ পাঠানো যায়নি")
    if stats.get("publisher", {}).get("channel_unavailable"):
        problems.append("চ্যানেলে পোস্ট করা যাচ্ছে না")
    if stats.get("analyst", {}).get("quota_exhausted"):
        notes.append("AI-এর আজকের সীমা শেষ, বাকি নোটিশ পরে পড়বে")
    if stats.get("publisher", {}).get("paused"):
        notes.append("বট থামানো আছে, চ্যানেলে কিছু যাবে না")

    local = started.astimezone(settings.tz)
    when = f"{bn_date(local.date())}, {bn_time(local.strftime('%I:%M %p'))}"
    head = [f"🤖 <b>বট রিপোর্ট</b> ({when})"]
    if problems:
        head += [f"⚠️ <b>{_count(len(problems))} সমস্যা</b>", *_bullets(problems)]
    else:
        head.append("✅ সব ঠিক আছে")
    head += [f"ℹ️ {_fit_escaped(note, MAX_LINE)}" for note in notes]

    sites = f"🌐 {_count(sites_ok + sites_failed)} সাইট দেখা হয়েছে, {_count(sites_ok)} ঠিক"
    block = [sites + (f", {to_bn_digits(sites_failed)}টিতে সমস্যা" if sites_failed else "")]
    if sites_failed:
        bad = session.scalars(
            select(Source).where(Source.enabled, Source.fail_count > 0).order_by(Source.fail_count, Source.id)
        ).all()
        # The reason comes last, so a long name is cut instead of it.
        block += _bullets([f"{s.name[:45]}: {_site_error(s.last_error)}" for s in bad])

    new = session.scalars(
        select(Document.title)
        .where(Document.created_at >= started, Document.baseline.is_(False))
        .order_by(Document.id)
    ).all()
    block += [f"🆕 নতুন নোটিশ: {_count(len(new))}", *_bullets(list(new))]
    read = stats.get("analyst", {})
    if read.get("processed"):
        block.append(
            f"🧠 AI পড়েছে: {_count(read['processed'])} "
            f"(ভর্তির বাইরে বলে বাদ {_count(read.get('irrelevant', 0))})"
        )

    channel = Post.kind != "alert"
    sent = session.scalars(
        select(Post)
        .where(channel, Post.status == "posted", Post.telegram_message_id.is_not(None))
        .where(Post.posted_at >= started)
        .order_by(Post.id)
    ).all()
    queued = session.scalars(
        select(Post).where(channel, Post.status == "scheduled").order_by(Post.scheduled_for, Post.id)
    ).all()
    waiting = session.scalars(
        select(Post).where(channel, Post.status == "pending_approval").order_by(Post.id)
    ).all()
    posts = [
        f"📤 এবার চ্যানেলে গেছে: {_count(len(sent))}",
        *_bullets([_headline(p) for p in sent]),
        f"🗓 পোস্টের সারিতে: {_count(len(queued))}",
        *_bullets([_headline(p) for p in queued]),
    ]
    if queued and stats.get("publisher", {}).get("waiting_for_morning"):
        posts.append(f"  (রাতে পোস্ট বন্ধ, সকাল {to_bn_digits(QUIET_UNTIL)}টার পর যাবে)")

    approval = [
        f"🕵️ আপনার অনুমোদনের অপেক্ষায়: {_count(len(waiting))}",
        *_bullets([_headline(p) for p in waiting]),
    ]
    changes = session.scalar(select(func.count(Change.id)).where(Change.status == "pending"))
    drafts = session.scalar(select(func.count(ExtraPost.id)).where(ExtraPost.status == "draft"))
    if changes:
        approval.append(f"  • তথ্য বদল: {_count(changes)} (ড্যাশবোর্ডে)")
    if drafts:
        approval.append(f"  • মোটিভেশন ও টিপস: {_count(drafts)} (ড্যাশবোর্ডে)")

    night = local.hour >= QUIET_FROM or local.hour < QUIET_UNTIL
    text = "\n\n".join("\n".join(part) for part in (head, block, posts, approval))
    return text, night or not problems
