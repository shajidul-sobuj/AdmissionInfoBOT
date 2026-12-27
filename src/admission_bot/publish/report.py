"""The admin's report after every check: which sites were read, what is new, what waits. No AI."""

import re
from datetime import datetime, timedelta
from urllib.parse import quote

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from admission_bot.config import QUIET_FROM, QUIET_UNTIL, Settings
from admission_bot.db.models import Change, Document, ExtraPost, Post, ServiceHealth, Source, WorkerRun
from admission_bot.edit.compose import _fit_escaped, bn_time
from admission_bot.publish.telegram import ButtonRow
from admission_bot.text import TITLE_ONLY, bn_date, html_escape, to_bn_digits

MAX_LISTED = 5
MAX_LINE = 100  # keeps the longest report under Telegram's 4096 characters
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


# Why a notice was left out (documents.error); the same words are in dashboard/lib/format.ts (DROP_LABELS).
DROP_LABELS = {
    "audience: postgraduate": "মাস্টার্স, পিএইচডি বা এ ধরনের ভর্তি",
    "audience: current_students": "ভর্তি হয়ে যাওয়া শিক্ষার্থীদের জন্য",
    "audience: other": "অনার্স ভর্তির নোটিশ না",
    "not an admission notice": "ভর্তির নোটিশ না",
    TITLE_ONLY: "শিরোনামে ভর্তির কথা নেই, তাই খুলে পড়া হয়নি",
    "menu label": "সাইটের মেনুর লেখা, নোটিশ না",
    "earlier session": "আগের শিক্ষাবর্ষের নোটিশ",
}
MAX_LEFT_OUT = 8  # buttons Telegram fits in one row
REQUEST_WAIT_HOURS = 3  # a post asked for longer ago than this is late (its site may not open)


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
    if e.startswith("ChallengePage"):
        return "সাইট রোবট কিনা যাচাই করছে, এবার পড়তে দেয়নি"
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
    session: Session, runs: list[WorkerRun], settings: Settings, started: datetime, killed: bool = False
) -> tuple[str, bool]:
    """(HTML text, silent). `started` is when this cycle began; posts and notices since then are new.

    `killed`: the cycle before this one was cut off, so it could not send a report itself.
    """
    by_name = {r.worker: r for r in runs}
    stats = {name: run.stats or {} for name, run in by_name.items()}
    problems: list[str] = []
    notes: list[str] = []

    if killed:
        problems.append("আগের বারের কাজ মাঝপথে থেমে গিয়েছিল")
    for run in runs:
        label = WORKER_LABELS.get(run.worker, run.worker)
        if run.status == "failed":
            problems.append(f"{label}: কাজ হয়নি")
        elif run.status == "skipped":
            notes.append(f"{label} বন্ধ আছে")
    for row in session.scalars(select(ServiceHealth).order_by(ServiceHealth.service)):
        label = SERVICE_LABELS.get(row.service, row.service)
        if row.status == "down":
            problems.append(f"{label}: বন্ধ")
        elif row.status == "degraded":  # a used-up AI limit or a filling disk; the bot works on
            (problems if row.service == "channel" else notes).append(f"{label}: {row.detail or 'সমস্যা'}")
    sites_failed = stats.get("collector", {}).get("sources_failed", 0)
    sites_ok = stats.get("collector", {}).get("sources_ok", 0)
    if sites_failed >= MANY_SITES:
        problems.append(f"একসাথে {_count(sites_failed)} সাইট পড়া যায়নি")
    if n := stats.get("publisher", {}).get("failed", 0):
        problems.append(f"{_count(n)} মেসেজ পাঠানো যায়নি")
    read = stats.get("analyst", {})
    unread = read.get("needs_review", 0) + read.get("retry_later", 0)
    if unread:
        problems.append(f"{_count(unread)} নোটিশ AI পড়তে পারেনি")
    if n := stats.get("editor", {}).get("errors", 0):
        problems.append(f"{_count(n)} নোটিশের তথ্য লেখা যায়নি")
    if stats.get("publisher", {}).get("retry_later"):
        problems.append("চ্যানেলে পাঠানো যায়নি, পরের বার আবার চেষ্টা হবে")
    if stats.get("collector", {}).get("deadline_hit"):
        notes.append("সময় শেষ, সব সাইট দেখা হয়নি")
    if n := stats.get("publisher", {}).get("files_failed", 0):
        notes.append(f"{_count(n)} PDF পাঠানো যায়নি")
    if stats.get("publisher", {}).get("channel_unavailable"):
        problems.append("চ্যানেলে পোস্ট করা যাচ্ছে না")
    if stats.get("analyst", {}).get("quota_exhausted"):
        notes.append("AI-এর আজকের সীমা শেষ, বাকি নোটিশ পরে পড়বে")
    if stats.get("publisher", {}).get("paused"):
        notes.append("বট থামানো আছে, চ্যানেলে কিছু যাবে না")

    if not (problems or notes or sites_failed):
        partial = [r.worker for r in runs if r.status == "partial"]
        notes += [f"{WORKER_LABELS.get(w, w)}: পুরো কাজ হয়নি" for w in partial]

    local = started.astimezone(settings.tz)
    when = f"{bn_date(local.date())}, {bn_time(local.strftime('%I:%M %p'))}"
    head = [f"🤖 <b>বট রিপোর্ট</b> ({when})"]
    if problems:
        head += [f"⚠️ <b>{_count(len(problems))} সমস্যা</b>", *_bullets(problems)]
    else:
        head.append("✅ বড় কোনো সমস্যা নেই" if notes or sites_failed else "✅ সব ঠিক আছে")
    head += [f"ℹ️ {_fit_escaped(note, MAX_LINE)}" for note in notes]

    sites = f"🌐 {_count(sites_ok + sites_failed)} সাইট দেখা হয়েছে, {_count(sites_ok)} ঠিক"
    block = [sites + (f", {to_bn_digits(sites_failed)}টিতে সমস্যা" if sites_failed else "")]
    if sites_failed:
        bad = session.scalars(
            select(Source).where(Source.enabled, Source.fail_count > 0).order_by(Source.fail_count, Source.id)
        ).all()
        # The reason comes last, so a long name is cut instead of it.
        block += _bullets([f"{s.name[:60]}: {_site_error(s.last_error)}" for s in bad])

    new = session.scalars(
        select(Document.title)
        .where(Document.created_at >= started, Document.baseline.is_(False))
        .order_by(Document.id)
    ).all()
    block += [f"🆕 নতুন নোটিশ: {_count(len(new))}", *_bullets(list(new))]
    checked = read.get("processed", 0) - unread
    if checked > 0:
        block.append(
            f"🧠 যাচাই হয়েছে: {_count(checked)} নোটিশ (ভর্তির বাইরে বলে বাদ {_count(read.get('irrelevant', 0))})"
        )

    stuck = session.scalars(
        select(Document.title)
        .where(Document.requested_at >= started - timedelta(days=1))
        .where(
            or_(
                Document.status == "needs_review",
                and_(Document.status == "error", Document.attempts >= 3),
                and_(
                    Document.status.in_(("error", "fetched")),
                    Document.requested_at < started - timedelta(hours=REQUEST_WAIT_HOURS),
                ),
            )
        )
        .order_by(Document.id)
    ).all()
    if stuck:
        block += ["✍️ আপনার চাওয়া পোস্ট এখনো বানানো যায়নি:", *_bullets(list(stuck))]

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


def _notice_href(url: str) -> str | None:
    """The address as it is, however long; unlike `safe_url`, which keeps channel posts short."""
    if not re.match(r"https?://", url, re.IGNORECASE):
        return None
    return html_escape(quote(url, safe="%/:=&?~#+!$,;'@()*[]"))


def build_left_out(session: Session, started: datetime) -> tuple[str, ButtonRow] | None:
    """The notices left out since `started`, each with its link and a "make a post" button; None if none."""
    rows = session.execute(
        select(Document, Source.name)
        .join(Source, Document.source_id == Source.id)
        .where(Document.status == "irrelevant", Document.updated_at >= started)
        .where(or_(Document.baseline.is_(False), Document.error == TITLE_ONLY))
        .order_by(Document.id)
    ).all()
    if not rows:
        return None
    lines, buttons = [], []
    for n, (doc, source) in enumerate(rows[:MAX_LEFT_OUT], 1):
        title = _fit_escaped(doc.title, 150)
        href = _notice_href(doc.url)
        why = DROP_LABELS.get(doc.error or "", "ভর্তির সাথে সম্পর্ক পাওয়া যায়নি")
        lines.append(
            f"<b>{to_bn_digits(n)}.</b> "
            + (f'<a href="{href}">{title}</a>' if href else title)
            + f"\n<i>{_fit_escaped(source, 50)}: {why}</i>"
        )
        buttons.append((f"📝 {to_bn_digits(n)}", f"mk:{doc.id}"))
    parts = [f"🗂 <b>বট যেগুলো বাদ দিয়েছে: {_count(len(rows))}</b>", *lines]
    if len(rows) > MAX_LEFT_OUT:
        parts.append(f"আরও {_count(len(rows) - MAX_LEFT_OUT)} ড্যাশবোর্ডের “বাদ দেওয়া নোটিশ” পাতায় আছে।")
    parts.append("কোনোটার পোস্ট চাইলে নিচে তার নম্বরে চাপ দিন। পোস্ট বানিয়ে আগে আপনার অনুমোদন চাইব।")
    return "\n\n".join(parts), buttons
