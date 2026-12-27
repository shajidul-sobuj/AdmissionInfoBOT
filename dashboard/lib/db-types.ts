export const PAGE_SIZE = 50;

export const WORKER_NAMES = [
  "health",
  "collector",
  "analyst",
  "editor",
  "reminder",
  "publisher",
  "cleanup",
] as const;
export type WorkerName = (typeof WORKER_NAMES)[number];

export const POST_STATUSES = [
  "pending_approval",
  "scheduled",
  "sending",
  "posted",
  "rejected",
  "failed",
  "expired",
] as const;
export type PostStatus = (typeof POST_STATUSES)[number];

export const POST_KINDS = [
  "new_notice",
  "date_change",
  "correction",
  "reminder",
  "digest",
  "manual",
  "alert",
  "extra",
] as const;
export type PostKind = (typeof POST_KINDS)[number];

export const POST_PRIORITIES = ["urgent", "normal", "low"] as const;
export type PostPriority = (typeof POST_PRIORITIES)[number];

export const DOC_STATUSES = [
  "new",
  "fetched",
  "analyzed",
  "irrelevant",
  "needs_review",
  "error",
] as const;
export type DocStatus = (typeof DOC_STATUSES)[number];

export const RUN_STATUSES = [
  "running",
  "success",
  "partial",
  "failed",
  "skipped",
] as const;
export type RunStatus = (typeof RUN_STATUSES)[number];

export const CHANGE_STATUSES = ["pending", "applied", "rejected"] as const;
export type ChangeStatus = (typeof CHANGE_STATUSES)[number];

export const VERIFICATION_STATES = [
  "unverified",
  "official",
  "admin_approved",
] as const;
export type VerificationState = (typeof VERIFICATION_STATES)[number];

export interface InstitutionRow {
  id: number;
  slug: string;
  name_bn: string;
  name_en: string;
  short: string | null;
  category: string;
  aliases: string[];
  confirm_hosts: string[];
  popularity_tier: number;
  official_url: string | null;
  logo_url: string | null;
  accent: string | null;
  active: boolean;
  created_at: string;
  updated_at: string;
}

export interface AdmissionCycleRow {
  id: number;
  institution_id: number;
  session: string;
  active: boolean;
  apply_url: string | null;
  admit_url: string | null;
  result_url: string | null;
  application_fee_bn: string | null;
  eligibility_bn: string | null;
  eligibility_rules: Record<string, unknown> | null;
  exam_pattern_bn: string | null;
  negative_marking_bn: string | null;
  second_time_bn: string | null;
  exam_centers_bn: string | null;
  status: string | null;
  verified_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface UnitRow {
  id: number;
  cycle_id: number;
  code: string;
  name_bn: string | null;
  created_at: string;
  updated_at: string;
}

export interface TimelineEventRow {
  id: number;
  cycle_id: number;
  unit_id: number | null;
  unit_key: number;
  event_type: string;
  date: string | null;
  end_date: string | null;
  time_text: string | null;
  display_bn: string | null;
  key_date: string;
  verification: VerificationState;
  status: string | null;
  document_id: number | null;
  created_at: string;
  updated_at: string;
}

export interface SourceRow {
  id: number;
  name: string;
  url: string;
  kind: "html" | "rss" | "page_watch";
  tier: number;
  institution_id: number | null;
  parser_config: Record<string, unknown>;
  enabled: boolean;
  baseline_done: boolean;
  last_checked_at: string | null;
  last_success_at: string | null;
  fail_count: number;
  last_error: string | null;
  created_at: string;
  updated_at: string;
}

export interface DocumentRow {
  id: number;
  source_id: number;
  institution_id: number | null;
  url: string;
  title: string;
  published_at: string | null;
  content_hash: string;
  text: string | null;
  storage_path: string | null;
  tier: number;
  status: DocStatus;
  baseline: boolean;
  public: boolean;
  error: string | null;
  attempts: number;
  fetched_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ExtractionRow {
  id: number;
  document_id: number;
  provider: string;
  model: string;
  raw: unknown;
  evidence_problems: string[];
  validation_problems: string[];
  confidence: number | string | null;
  publishable: boolean;
  scanned: boolean;
  confirmed_official: boolean;
  edited_at: string | null;
  created_at: string;
}

export interface ChangeRow {
  id: number;
  entity: string;
  entity_id: number | null;
  cycle_id: number;
  field: string;
  old_value: string | null;
  new_value: string | null;
  document_id: number | null;
  status: ChangeStatus;
  decided_by: string | null;
  created_at: string;
}

export interface PostRow {
  id: number;
  kind: PostKind;
  text: string;
  /** [label, url] pairs shown under the post; missing before migration 0009. */
  buttons?: [string, string][] | null;
  status: PostStatus;
  priority_level: PostPriority;
  reason: string | null;
  document_id: number | null;
  timeline_event_id: number | null;
  telegram_message_id: number | null;
  admin_message_id: number | null;
  scheduled_for: string | null;
  posted_at: string | null;
  decided_by: string | null;
  error: string | null;
  created_at: string;
  updated_at: string;
}

export interface WorkerRunRow {
  id: number;
  worker: string;
  started_at: string;
  finished_at: string | null;
  status: RunStatus;
  stats: Record<string, unknown>;
  errors: string[];
}

export interface AppSettingRow {
  key: string;
  value: unknown;
  updated_at: string;
}

export interface ServiceHealthRow {
  service: string;
  status: "ok" | "degraded" | "down" | "unknown";
  detail: string | null;
  latency_ms: number | null;
  checked_at: string;
}

export interface ActivityRow {
  at: string;
  agent: string;
  level: "info" | "warn" | "error";
  title: string | null;
  ref_type: string | null;
  ref_id: number | null;
}
