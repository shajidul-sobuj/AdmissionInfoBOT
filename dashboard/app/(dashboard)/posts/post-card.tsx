"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Badge, postStatusTone, priorityTone } from "@/components/status-badge";
import type { PostRow } from "@/lib/db-types";
import {
  formatDateTimeBn,
  POST_KIND_LABELS,
  POST_PRIORITY_LABELS,
  POST_STATUS_LABELS,
  reasonText,
} from "@/lib/format";
import { createClient } from "@/lib/supabase/client";
import { sanitizeTelegramHtml } from "@/lib/telegram-html";

const MAX_POST_LENGTH = 4096;

type PostCardProps = {
  post: PostRow;
  adminEmail: string;
  channelUsername: string | null;
  autoOpenEdit?: boolean;
};

export function PostCard({
  post,
  adminEmail,
  channelUsername,
  autoOpenEdit = false,
}: PostCardProps) {
  const router = useRouter();
  const [editing, setEditing] = useState(
    autoOpenEdit && post.status === "pending_approval",
  );
  const [draftText, setDraftText] = useState(post.text);
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<{
    tone: "success" | "error";
    text: string;
  } | null>(null);

  const safeHtml = sanitizeTelegramHtml(post.text);
  const actor = `dashboard:${adminEmail}`;
  const telegramLink =
    post.status === "posted" && post.telegram_message_id && channelUsername
      ? `https://t.me/${channelUsername.replace(/^@/, "")}/${post.telegram_message_id}`
      : null;

  async function decide(decision: "approve" | "reject", editedText?: string) {
    if (editedText !== undefined) {
      const trimmed = editedText.trim();
      if (!trimmed) {
        setFeedback({ tone: "error", text: "পোস্টের লেখা খালি রাখা যাবে না।" });
        return;
      }
      if (editedText.length > MAX_POST_LENGTH) {
        setFeedback({
          tone: "error",
          text: `পোস্ট সর্বোচ্চ ${MAX_POST_LENGTH} অক্ষরের হতে হবে।`,
        });
        return;
      }
    }

    setBusy(true);
    setFeedback(null);
    try {
      const supabase = createClient();
      const { data, error } = await supabase.rpc("admin_decide_post", {
        p_id: post.id,
        p_decision: decision,
        p_text: editedText ?? null,
        p_actor: actor,
      });

      if (error) {
        setFeedback({ tone: "error", text: error.message });
        return;
      }

      const resultStatus = String(data ?? "");
      if (decision === "approve" && resultStatus === "scheduled") {
        setFeedback({
          tone: "success",
          text: "অনুমোদিত হয়েছে — পরের পাবলিশার রানে চ্যানেলে পোস্ট হবে।",
        });
        setEditing(false);
      } else if (decision === "reject" && resultStatus === "rejected") {
        setFeedback({ tone: "success", text: "পোস্টটি বাতিল করা হয়েছে।" });
        setEditing(false);
      } else {
        setFeedback({
          tone: "success",
          text: `আগেই সিদ্ধান্ত নেওয়া হয়েছে (বর্তমান অবস্থা: ${resultStatus})।`,
        });
      }
      router.refresh();
    } catch (err) {
      setFeedback({
        tone: "error",
        text: err instanceof Error ? err.message : "অপারেশন ব্যর্থ হয়েছে।",
      });
    } finally {
      setBusy(false);
    }
  }

  return (
    <article
      className={`rounded-2xl border bg-white p-4 shadow-xs sm:p-5 dark:bg-zinc-900 ${
        autoOpenEdit
          ? "border-amber-400 ring-2 ring-amber-400/30 dark:border-amber-600"
          : "border-zinc-200 dark:border-zinc-800"
      }`}
    >
      {/* Header metadata */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-zinc-100 pb-3 dark:border-zinc-800">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="font-mono text-xs font-semibold text-zinc-500">
            #{post.id}
          </span>
          <Badge tone={postStatusTone(post.status)}>
            {POST_STATUS_LABELS[post.status] ?? post.status}
          </Badge>
          <Badge tone={priorityTone(post.priority_level)}>
            {POST_PRIORITY_LABELS[post.priority_level] ?? post.priority_level}
          </Badge>
          <Badge tone="neutral">
            {POST_KIND_LABELS[post.kind] ?? post.kind}
          </Badge>
        </div>

        <div className="flex flex-wrap items-center gap-3 text-xs text-zinc-500 dark:text-zinc-400">
          {post.document_id && (
            <Link
              href={`/documents/${post.document_id}`}
              className="font-medium text-zinc-700 underline underline-offset-2 hover:text-zinc-950 dark:text-zinc-300 dark:hover:text-white"
            >
              ডকুমেন্ট #{post.document_id}
            </Link>
          )}
          {telegramLink && (
            <a
              href={telegramLink}
              target="_blank"
              rel="noopener noreferrer"
              className="font-medium text-sky-700 underline underline-offset-2 hover:text-sky-900 dark:text-sky-400 dark:hover:text-sky-300"
            >
              টেলিগ্রামে দেখুন ↗
            </a>
          )}
          <span>তৈরি: {formatDateTimeBn(post.created_at)}</span>
        </div>
      </div>

      {/* Rendered Telegram-safe HTML */}
      <div
        className="mt-3 whitespace-pre-wrap break-words rounded-xl bg-zinc-50 p-3.5 text-sm leading-relaxed text-zinc-900 dark:bg-zinc-950 dark:text-zinc-100 [&_code]:rounded [&_code]:bg-zinc-200/80 [&_code]:px-1 [&_code]:py-0.5 [&_code]:font-mono [&_code]:text-xs dark:[&_code]:bg-zinc-800 [&_blockquote]:border-l-2 [&_blockquote]:border-sky-500 [&_blockquote]:pl-3"
        dangerouslySetInnerHTML={{ __html: safeHtml }}
      />

      {/* Links of older posts, sent as buttons; newer ones have them in the text */}
      {!!post.buttons?.length && (
        <div className="mt-2 grid gap-1.5 sm:grid-cols-2">
          {post.buttons.map(([label, url]) => (
            <a
              key={url}
              href={/^https?:\/\//.test(url) ? url : undefined}
              title={url}
              target="_blank"
              rel="noopener noreferrer"
              className="flex min-h-11 items-center justify-center rounded-xl bg-sky-50 px-3 text-center text-sm font-medium text-sky-800 hover:bg-sky-100 dark:bg-sky-950/60 dark:text-sky-200 dark:hover:bg-sky-950"
            >
              {label} ↗
            </a>
          ))}
        </div>
      )}

      {/* Reason, decided_by, schedule, errors */}
      <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-zinc-600 dark:text-zinc-400">
        {post.reason && (
          <span>
            <strong className="font-medium text-zinc-800 dark:text-zinc-200">
              কারণ (Reason):
            </strong>{" "}
            {reasonText(post.reason)}
          </span>
        )}
        {post.decided_by && (
          <span>
            <strong className="font-medium text-zinc-800 dark:text-zinc-200">
              সিদ্ধান্তকারী:
            </strong>{" "}
            <span className="font-mono">{post.decided_by}</span>
          </span>
        )}
        {post.scheduled_for && (
          <span>
            <strong className="font-medium text-zinc-800 dark:text-zinc-200">
              শিডিউল:
            </strong>{" "}
            {formatDateTimeBn(post.scheduled_for)}
          </span>
        )}
        {post.posted_at && (
          <span>
            <strong className="font-medium text-zinc-800 dark:text-zinc-200">
              পোস্টের সময়:
            </strong>{" "}
            {formatDateTimeBn(post.posted_at)}
          </span>
        )}
      </div>

      {post.error && (
        <div className="mt-2.5 rounded-lg border border-red-200 bg-red-50 px-3 py-2 font-mono text-xs text-red-800 dark:border-red-900 dark:bg-red-950/60 dark:text-red-200">
          এরর: {post.error}
        </div>
      )}

      {feedback && (
        <div
          role="status"
          className={`mt-3 rounded-lg px-3 py-2 text-xs font-medium ${
            feedback.tone === "error"
              ? "border border-red-200 bg-red-50 text-red-900 dark:border-red-900 dark:bg-red-950/60 dark:text-red-200"
              : "border border-emerald-200 bg-emerald-50 text-emerald-900 dark:border-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200"
          }`}
        >
          {feedback.text}
        </div>
      )}

      {/* Pending approval controls */}
      {post.status === "pending_approval" && (
        <div className="mt-4 space-y-3 border-t border-zinc-100 pt-3 dark:border-zinc-800">
          {editing ? (
            <div className="space-y-2.5">
              <div className="flex items-center justify-between text-xs">
                <label
                  htmlFor={`edit-post-${post.id}`}
                  className="font-medium text-zinc-700 dark:text-zinc-300"
                >
                  পোস্ট সম্পাদনা করুন (টেলিগ্রাম HTML: b, i, a, code)
                </label>
                <span
                  className={`font-mono ${
                    draftText.length > MAX_POST_LENGTH
                      ? "font-semibold text-red-600"
                      : "text-zinc-500"
                  }`}
                >
                  {draftText.length} / {MAX_POST_LENGTH}
                </span>
              </div>
              <textarea
                id={`edit-post-${post.id}`}
                rows={8}
                maxLength={MAX_POST_LENGTH}
                value={draftText}
                onChange={(e) => setDraftText(e.target.value)}
                disabled={busy}
                className="w-full rounded-xl border border-zinc-300 bg-white p-3 font-mono text-xs leading-relaxed text-zinc-950 outline-none focus:border-zinc-900 focus:ring-2 focus:ring-zinc-900/10 dark:border-zinc-700 dark:bg-zinc-950 dark:text-zinc-100"
              />
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => decide("approve", draftText)}
                  className="rounded-xl bg-emerald-700 px-3.5 py-2 text-xs font-medium text-white transition hover:bg-emerald-800 disabled:opacity-60"
                >
                  {busy ? "প্রক্রিয়াধীন..." : "সম্পাদনা সংরক্ষণ ও অনুমোদন"}
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => {
                    setEditing(false);
                    setDraftText(post.text);
                  }}
                  className="rounded-xl border border-zinc-300 px-3.5 py-2 text-xs font-medium text-zinc-700 hover:bg-zinc-100 dark:border-zinc-700 dark:text-zinc-300 dark:hover:bg-zinc-800"
                >
                  বাতিল (Cancel)
                </button>
              </div>
            </div>
          ) : (
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                disabled={busy}
                onClick={() => decide("approve")}
                className="rounded-xl bg-emerald-700 px-3.5 py-2 text-xs font-medium text-white transition hover:bg-emerald-800 disabled:opacity-60"
              >
                {busy ? "প্রক্রিয়াধীন..." : "✅ অনুমোদন (Approve)"}
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => {
                  setDraftText(post.text); // a live update may have changed it
                  setEditing(true);
                }}
                className="rounded-xl border border-zinc-300 bg-white px-3.5 py-2 text-xs font-medium text-zinc-800 transition hover:bg-zinc-50 disabled:opacity-60 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-200 dark:hover:bg-zinc-800"
              >
                ✏️ সম্পাদনা ও অনুমোদন (Edit then approve)
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => decide("reject")}
                className="rounded-xl border border-red-300 bg-red-50 px-3.5 py-2 text-xs font-medium text-red-800 transition hover:bg-red-100 disabled:opacity-60 dark:border-red-900 dark:bg-red-950/60 dark:text-red-200 dark:hover:bg-red-950"
              >
                ❌ বাতিল (Reject)
              </button>
            </div>
          )}
        </div>
      )}
    </article>
  );
}
