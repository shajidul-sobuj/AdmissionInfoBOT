import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { Badge, docStatusTone } from "@/components/status-badge";
import type { DocumentRow, ExtractionRow } from "@/lib/db-types";
import {
  DOC_STATUS_LABELS,
  formatDateTimeBn,
  safeExternalUrl,
  dropReasonText,
  readingFailed,
} from "@/lib/format";
import { requireAdmin } from "@/lib/supabase/require-admin";
import { MakePostButton } from "../../left-out/make-post-button";
import { RetryDocumentButton } from "./retry-button";

type DocumentDetailProps = {
  params: Promise<{ id: string }>;
};

type DocumentDetailRow = DocumentRow & {
  sources?: { name: string; url: string } | null;
  institutions?: { name_bn: string; short: string | null } | null;
};

async function DocumentDetailContent({ params }: DocumentDetailProps) {
  const { supabase } = await requireAdmin();
  const { id } = await params;
  const docId = Number.parseInt(id, 10);

  if (!Number.isFinite(docId) || docId <= 0) {
    notFound();
  }

  const [docRes, extractionRes] = await Promise.all([
    supabase.rpc("admin_document", { p_id: docId }),
    supabase
      .from("extractions")
      .select("*")
      .eq("document_id", docId)
      .order("created_at", { ascending: false })
      .limit(1)
      .maybeSingle(),
  ]);

  const doc = docRes.data as DocumentDetailRow | null;
  if (!doc) {
    notFound();
  }

  const extraction = (extractionRes.data as ExtractionRow | null) ?? null;
  const safeUrl = safeExternalUrl(doc.url);
  const canRetry = doc.status === "needs_review" || doc.status === "error";

  return (
    <div className="space-y-6">
      <div>
        <Link
          href="/documents"
          className="text-xs font-medium text-zinc-500 hover:text-zinc-900 dark:hover:text-zinc-100"
        >
          ← ডকুমেন্ট তালিকায় ফিরুন
        </Link>
        <div className="mt-2 flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-xs font-semibold text-zinc-500">
                #{doc.id}
              </span>
              <Badge tone={docStatusTone(doc.status)}>
                {DOC_STATUS_LABELS[doc.status] ?? doc.status}
              </Badge>
              <Badge tone="neutral">Tier {doc.tier}</Badge>
              {doc.public && <Badge tone="success">Public</Badge>}
              {doc.baseline && <Badge tone="neutral">Baseline</Badge>}
            </div>
            <h1 className="mt-2 text-xl font-semibold tracking-tight text-zinc-950 sm:text-2xl dark:text-zinc-50">
              {doc.title}
            </h1>
          </div>

          {canRetry && <RetryDocumentButton documentId={doc.id} />}
        </div>
      </div>

      {/* Metadata card */}
      <section className="rounded-2xl border border-zinc-200 bg-white p-5 shadow-xs dark:border-zinc-800 dark:bg-zinc-900">
        <dl className="grid gap-3 text-sm sm:grid-cols-2 lg:grid-cols-3">
          <div>
            <dt className="text-xs text-zinc-500">সোর্স (Source)</dt>
            <dd className="mt-0.5 font-medium text-zinc-900 dark:text-zinc-100">
              {doc.sources?.name ?? `#${doc.source_id}`}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-zinc-500">প্রতিষ্ঠান (Institution)</dt>
            <dd className="mt-0.5 font-medium text-zinc-900 dark:text-zinc-100">
              {doc.institutions
                ? `${doc.institutions.short ? `${doc.institutions.short} — ` : ""}${doc.institutions.name_bn}`
                : "—"}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-zinc-500">প্রকাশের সময়</dt>
            <dd className="mt-0.5 text-zinc-800 dark:text-zinc-200">
              {formatDateTimeBn(doc.published_at)}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-zinc-500">সংগ্রহের সময় (Fetched)</dt>
            <dd className="mt-0.5 text-zinc-800 dark:text-zinc-200">
              {formatDateTimeBn(doc.fetched_at ?? doc.created_at)}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-zinc-500">চেষ্টা (Attempts)</dt>
            <dd className="mt-0.5 font-mono text-zinc-800 dark:text-zinc-200">
              {doc.attempts}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-zinc-500">উৎস লিংক (Source URL)</dt>
            <dd className="mt-0.5 truncate">
              {safeUrl ? (
                <a
                  href={safeUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-sky-700 underline underline-offset-2 hover:text-sky-900 dark:text-sky-400"
                >
                  মূল লিংক খুলুন ↗
                </a>
              ) : (
                <span className="font-mono text-xs text-zinc-500">{doc.url}</span>
              )}
            </dd>
          </div>
        </dl>

        {doc.storage_path && (
          <p className="mt-3 border-t border-zinc-100 pt-3 font-mono text-xs text-zinc-500 dark:border-zinc-800">
            Storage PDF: {doc.storage_path}
          </p>
        )}

        {doc.status === "irrelevant" && (
          <p className="mt-3 rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950 dark:border-amber-900/60 dark:bg-amber-950/40 dark:text-amber-200">
            <strong className="font-medium">কেন বাদ পড়ল (Why it was left out):</strong> {dropReasonText(doc.error)}
          </p>
        )}

        {(doc.status === "irrelevant" || readingFailed(doc)) && (
          <div className="mt-3">
            <MakePostButton documentId={doc.id} />
          </div>
        )}

        {doc.error && doc.status !== "irrelevant" && (
          <div className="mt-3 rounded-xl border border-red-200 bg-red-50 p-3 font-mono text-xs text-red-900 dark:border-red-900 dark:bg-red-950/60 dark:text-red-200">
            এরর: {doc.error}
          </div>
        )}
      </section>

      {/* Latest Extraction */}
      <section className="rounded-2xl border border-zinc-200 bg-white p-5 shadow-xs dark:border-zinc-800 dark:bg-zinc-900">
        <h2 className="text-base font-semibold text-zinc-950 dark:text-zinc-50">
          সর্বশেষ AI এক্সট্রাকশন (Latest Extraction)
        </h2>

        {!extraction ? (
          <p className="mt-2 text-sm text-zinc-500 dark:text-zinc-400">
            এই ডকুমেন্টের জন্য এখনো কোনো এক্সট্রাকশন রেকর্ড হয়নি।
          </p>
        ) : (
          <div className="mt-3 space-y-4">
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <Badge tone={extraction.publishable ? "success" : "warning"}>
                {extraction.publishable ? "Publishable: হ্যাঁ" : "Publishable: না"}
              </Badge>
              <Badge tone="info">
                Confidence:{" "}
                {extraction.confidence !== null
                  ? Number(extraction.confidence).toFixed(2)
                  : "—"}
              </Badge>
              <Badge tone="neutral">
                {extraction.provider} / {extraction.model}
              </Badge>
              {extraction.scanned && <Badge tone="warning">Scanned PDF</Badge>}
              {extraction.confirmed_official && (
                <Badge tone="success">T1 Confirmed</Badge>
              )}
              <span className="text-zinc-500">
                সময়: {formatDateTimeBn(extraction.created_at)}
              </span>
            </div>

            {((extraction.evidence_problems?.length ?? 0) > 0 ||
              (extraction.validation_problems?.length ?? 0) > 0) && (
              <div className="grid gap-3 sm:grid-cols-2">
                <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 dark:border-amber-900/60 dark:bg-amber-950/40">
                  <p className="text-xs font-semibold text-amber-900 dark:text-amber-300">
                    Evidence problems ({extraction.evidence_problems?.length ?? 0})
                  </p>
                  {extraction.evidence_problems?.length ? (
                    <ul className="mt-1.5 list-disc space-y-1 pl-4 font-mono text-xs text-amber-950 dark:text-amber-200">
                      {extraction.evidence_problems.map((p, i) => (
                        <li key={i} className="break-words">
                          {p}
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="mt-1 text-xs text-amber-800/70">কোনো সমস্যা নেই</p>
                  )}
                </div>

                <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 dark:border-amber-900/60 dark:bg-amber-950/40">
                  <p className="text-xs font-semibold text-amber-900 dark:text-amber-300">
                    Validation problems ({extraction.validation_problems?.length ?? 0})
                  </p>
                  {extraction.validation_problems?.length ? (
                    <ul className="mt-1.5 list-disc space-y-1 pl-4 font-mono text-xs text-amber-950 dark:text-amber-200">
                      {extraction.validation_problems.map((p, i) => (
                        <li key={i} className="break-words">
                          {p}
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="mt-1 text-xs text-amber-800/70">কোনো সমস্যা নেই</p>
                  )}
                </div>
              </div>
            )}

            <div>
              <p className="mb-1.5 text-xs font-medium text-zinc-500">
                AI আউটপুট JSON (raw)
              </p>
              <pre className="max-h-[420px] overflow-auto rounded-xl bg-zinc-50 p-3.5 font-mono text-xs leading-relaxed text-zinc-800 dark:bg-zinc-950 dark:text-zinc-200">
                {JSON.stringify(extraction.raw, null, 2)}
              </pre>
            </div>
          </div>
        )}
      </section>

      {/* Extracted text */}
      <section className="rounded-2xl border border-zinc-200 bg-white p-5 shadow-xs dark:border-zinc-800 dark:bg-zinc-900">
        <h2 className="text-base font-semibold text-zinc-950 dark:text-zinc-50">
          ডকুমেন্ট টেক্সট (Extracted Text)
        </h2>
        {doc.text ? (
          <pre className="mt-3 max-h-[500px] overflow-auto whitespace-pre-wrap break-words rounded-xl bg-zinc-50 p-4 font-sans text-sm leading-relaxed text-zinc-800 dark:bg-zinc-950 dark:text-zinc-200">
            {doc.text}
          </pre>
        ) : (
          <p className="mt-2 text-sm text-zinc-500 dark:text-zinc-400">
            কোনো টেক্সট সংরক্ষিত নেই (সম্ভবত স্ক্যান করা PDF বা এখনো ফেচ হয়নি)।
          </p>
        )}
      </section>
    </div>
  );
}

export default function DocumentDetailPage({ params }: DocumentDetailProps) {
  return (
    <Suspense
      fallback={
        <div className="space-y-4">
          <div className="h-8 w-64 animate-pulse rounded bg-zinc-200 dark:bg-zinc-800" />
          <div className="h-44 animate-pulse rounded-2xl bg-zinc-200/70 dark:bg-zinc-800/70" />
          <div className="h-72 animate-pulse rounded-2xl bg-zinc-200/70 dark:bg-zinc-800/70" />
        </div>
      }
    >
      <DocumentDetailContent params={params} />
    </Suspense>
  );
}
