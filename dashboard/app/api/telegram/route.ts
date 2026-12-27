import { timingSafeEqual } from "node:crypto";
import { createClient, type SupabaseClient } from "@supabase/supabase-js";
import { NextResponse, type NextRequest } from "next/server";
import { getDhakaTodayStartIso, requestPostText } from "@/lib/format";
import {
  answerCallbackQuery,
  escapeTelegramHtml,
  removeInlineKeyboard,
  sendTelegramMessage,
  stripHtmlTags,
} from "./telegram-api";

type TelegramUser = {
  id: number;
};

type TelegramChat = {
  id: number;
  type?: string;
};

type TelegramMessage = {
  message_id: number;
  from?: TelegramUser;
  chat: TelegramChat;
  text?: string;
};

type TelegramCallbackQuery = {
  id: string;
  from: TelegramUser;
  message?: TelegramMessage;
  data?: string;
};

type TelegramUpdate = {
  update_id?: number;
  message?: TelegramMessage;
  callback_query?: TelegramCallbackQuery;
};

type PendingPostSummary = {
  id: number;
  kind: string;
  priority_level: string;
  reason: string | null;
  text: string;
};

type FailingSourceSummary = {
  id: number;
  name: string;
  tier: number;
  enabled: boolean;
  fail_count: number;
  last_error: string | null;
};

function secretsMatch(provided: string | null, expected: string | undefined): boolean {
  if (!provided || !expected) return false;
  const a = Buffer.from(provided, "utf8");
  const b = Buffer.from(expected, "utf8");
  if (a.length !== b.length) return false;
  return timingSafeEqual(a, b);
}

function parseAdminUserId(raw: string | undefined): number | null {
  const trimmed = raw?.trim();
  if (!trimmed || !/^\d+$/.test(trimmed)) return null;
  const id = Number(trimmed);
  return Number.isSafeInteger(id) && id > 0 ? id : null;
}

function createServiceSupabase(): SupabaseClient {
  const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const serviceKey = process.env.SUPABASE_SERVICE_KEY;
  if (!url || !serviceKey) {
    throw new Error("Missing NEXT_PUBLIC_SUPABASE_URL or SUPABASE_SERVICE_KEY");
  }
  return createClient(url, serviceKey, {
    auth: {
      autoRefreshToken: false,
      persistSession: false,
    },
  });
}

function buildDashboardPostUrl(postId: number): string | null {
  const base = process.env.DASHBOARD_URL?.trim().replace(/\/+$/, "");
  if (!base) return null;
  return `${base}/posts?id=${postId}`;
}

async function handleCallbackQuery(
  cb: TelegramCallbackQuery,
  supabase: SupabaseClient,
  botToken: string,
  adminUserId: number,
): Promise<void> {
  const data = cb.data?.trim() ?? "";
  const make = /^mk:(\d{1,15})$/.exec(data);
  if (make) {
    // The buttons stay: the same message lists other notices.
    const { data: result, error } = await supabase.rpc("bot_request_post", { p_id: Number(make[1]) });
    await answerCallbackQuery(
      botToken,
      cb.id,
      error ? `ত্রুটি: ${error.message}` : requestPostText(String(result ?? "")),
      true,
    );
    return;
  }

  const match = /^(ap|rj|ed):(\d+)$/.exec(data);
  if (!match) {
    await answerCallbackQuery(botToken, cb.id, "অজানা অ্যাকশন");
    return;
  }

  const action = match[1];
  const postId = Number(match[2]);
  if (!Number.isSafeInteger(postId) || postId <= 0) {
    await answerCallbackQuery(botToken, cb.id, "অবৈধ পোস্ট আইডি");
    return;
  }

  const chatId = cb.message?.chat.id ?? adminUserId;
  const messageId = cb.message?.message_id;

  if (action === "ed") {
    const editUrl = buildDashboardPostUrl(postId);
    if (!editUrl) {
      await answerCallbackQuery(
        botToken,
        cb.id,
        "DASHBOARD_URL সেট করা নেই",
        true,
      );
      return;
    }

    await answerCallbackQuery(botToken, cb.id, "সম্পাদনার লিংক পাঠানো হয়েছে");
    await sendTelegramMessage(
      botToken,
      chatId,
      `✏️ পোস্ট #${postId} সম্পাদনা করুন:\n${editUrl}`,
      { replyToMessageId: messageId },
    );
    return;
  }

  const decision = action === "ap" ? "approve" : "reject";
  const { data: resultStatus, error } = await supabase.rpc("bot_decide_post", {
    p_id: postId,
    p_decision: decision,
    p_text: null,
    p_actor: "telegram",
  });

  if (error) {
    await answerCallbackQuery(
      botToken,
      cb.id,
      `ত্রুটি: ${error.message}`,
      true,
    );
    return;
  }

  const status = String(resultStatus ?? "");
  let answerText: string;
  if (decision === "approve" && status === "scheduled") {
    answerText = "অনুমোদিত, পরের রানে পোস্ট হবে";
  } else if (decision === "reject" && status === "rejected") {
    answerText = "বাতিল";
  } else {
    answerText = `আগেই ${status}`;
  }

  await answerCallbackQuery(botToken, cb.id, answerText);

  if (messageId) {
    await removeInlineKeyboard(botToken, chatId, messageId);
  }
}

async function handlePendingCommand(
  supabase: SupabaseClient,
): Promise<string> {
  const { data, error } = await supabase
    .from("posts")
    .select("id,kind,priority_level,reason,text")
    .eq("status", "pending_approval")
    .order("created_at", { ascending: false })
    .limit(10);

  if (error) {
    return `ত্রুটি: ${escapeTelegramHtml(error.message)}`;
  }

  const posts = (data ?? []) as PendingPostSummary[];
  if (posts.length === 0) {
    return "✅ কোনো অপেক্ষমাণ পোস্ট নেই।";
  }

  const lines = [`<b>অপেক্ষমাণ পোস্ট (${posts.length}টি)</b>`];
  for (const post of posts) {
    const plain = stripHtmlTags(post.text);
    const snippet = plain.length > 90 ? `${plain.slice(0, 89)}…` : plain;
    const url = buildDashboardPostUrl(post.id);
    const idLabel = url
      ? `<a href="${escapeTelegramHtml(url)}">#${post.id}</a>`
      : `<code>#${post.id}</code>`;
    const meta = [post.priority_level, post.kind, post.reason]
      .filter(Boolean)
      .join(" · ");
    lines.push(
      `• ${idLabel} [${escapeTelegramHtml(meta)}]\n  ${escapeTelegramHtml(snippet || "(খালি)")}`,
    );
  }

  return lines.join("\n");
}

async function handleStatsCommand(supabase: SupabaseClient): Promise<string> {
  const todayStart = getDhakaTodayStartIso(new Date());

  const [
    docsTodayRes,
    postsSentRes,
    pendingPostsRes,
    pendingChangesRes,
    badRunsRes,
    errorDocsRes,
    failedPostsRes,
    pausedRes,
  ] = await Promise.all([
    supabase
      .from("documents")
      .select("*", { count: "exact", head: true })
      .eq("baseline", false)
      .gte("created_at", todayStart),
    supabase
      .from("posts")
      .select("*", { count: "exact", head: true })
      .eq("status", "posted")
      .gte("posted_at", todayStart),
    supabase
      .from("posts")
      .select("*", { count: "exact", head: true })
      .eq("status", "pending_approval"),
    supabase
      .from("changes")
      .select("*", { count: "exact", head: true })
      .eq("status", "pending"),
    supabase
      .from("worker_runs")
      .select("*", { count: "exact", head: true })
      .in("status", ["failed", "partial"])
      .gte("started_at", todayStart),
    supabase
      .from("documents")
      .select("*", { count: "exact", head: true })
      .eq("status", "error")
      .gte("updated_at", todayStart),
    supabase
      .from("posts")
      .select("*", { count: "exact", head: true })
      .eq("status", "failed")
      .gte("updated_at", todayStart),
    supabase.from("settings").select("value").eq("key", "paused").maybeSingle(),
  ]);

  const totalErrors =
    (badRunsRes.count ?? 0) +
    (errorDocsRes.count ?? 0) +
    (failedPostsRes.count ?? 0);
  const isPaused = pausedRes.data?.value === true;

  return [
    "<b>আজকের পরিসংখ্যান (Asia/Dhaka)</b>",
    `• নতুন ডকুমেন্ট: <b>${docsTodayRes.count ?? 0}</b>`,
    `• পাঠানো পোস্ট: <b>${postsSentRes.count ?? 0}</b>`,
    `• অনুমোদনের অপেক্ষায় পোস্ট: <b>${pendingPostsRes.count ?? 0}</b>`,
    `• অপেক্ষমাণ পরিবর্তন: <b>${pendingChangesRes.count ?? 0}</b>`,
    `• আজকের ত্রুটি: <b>${totalErrors}</b>`,
    `• অটো-পোস্ট: <b>${isPaused ? "⏸ পজ করা (paused)" : "▶️ চালু (active)"}</b>`,
  ].join("\n");
}

async function handleSourcesCommand(supabase: SupabaseClient): Promise<string> {
  const { data, error } = await supabase
    .from("sources")
    .select("id,name,tier,enabled,fail_count,last_error")
    .gt("fail_count", 0)
    .order("fail_count", { ascending: false })
    .limit(20);

  if (error) {
    return `ত্রুটি: ${escapeTelegramHtml(error.message)}`;
  }

  const sources = (data ?? []) as FailingSourceSummary[];
  if (sources.length === 0) {
    return "✅ কোনো ব্যর্থ সোর্স নেই।";
  }

  const lines = [`<b>ব্যর্থ সোর্স (${sources.length}টি)</b>`];
  for (const src of sources) {
    const errText = src.last_error
      ? src.last_error.length > 100
        ? `${src.last_error.slice(0, 99)}…`
        : src.last_error
      : null;
    const statusLabel = src.enabled ? "চালু" : "বন্ধ";
    lines.push(
      `• <b>${escapeTelegramHtml(src.name)}</b> (T${src.tier}, ${statusLabel}) — ব্যর্থ: <code>${src.fail_count}</code>${
        errText ? `\n  <i>${escapeTelegramHtml(errText)}</i>` : ""
      }`,
    );
  }
  return lines.join("\n");
}

async function handlePauseCommand(
  supabase: SupabaseClient,
  paused: boolean,
): Promise<string> {
  const { error } = await supabase.from("settings").upsert(
    {
      key: "paused",
      value: paused,
      updated_at: new Date().toISOString(),
    },
    { onConflict: "key" },
  );

  if (error) {
    return `ত্রুটি: ${escapeTelegramHtml(error.message)}`;
  }

  return paused
    ? "⏸ অটো-পোস্ট পজ করা হয়েছে। নতুন পোস্ট অনুমোদনের অপেক্ষায় জমা থাকবে।"
    : "▶️ অটো-পোস্ট পুনরায় চালু করা হয়েছে।";
}

async function handleMessage(
  msg: TelegramMessage,
  supabase: SupabaseClient,
  botToken: string,
): Promise<void> {
  const rawText = msg.text?.trim();
  if (!rawText || !rawText.startsWith("/")) {
    return;
  }

  const command = rawText.split(/\s+/)[0].split("@")[0].toLowerCase();
  let replyHtml: string;

  switch (command) {
    case "/pending":
      replyHtml = await handlePendingCommand(supabase);
      break;
    case "/stats":
      replyHtml = await handleStatsCommand(supabase);
      break;
    case "/sources":
      replyHtml = await handleSourcesCommand(supabase);
      break;
    case "/pause":
      replyHtml = await handlePauseCommand(supabase, true);
      break;
    case "/resume":
      replyHtml = await handlePauseCommand(supabase, false);
      break;
    default:
      replyHtml =
        "ব্যবহারযোগ্য কমান্ড:\n<code>/pending</code> · <code>/stats</code> · <code>/sources</code> · <code>/pause</code> · <code>/resume</code>";
      break;
  }

  await sendTelegramMessage(botToken, msg.chat.id, replyHtml, {
    parseMode: "HTML",
  });
}

export async function POST(request: NextRequest) {
  const secretHeader = request.headers.get("x-telegram-bot-api-secret-token");
  if (!secretsMatch(secretHeader, process.env.TELEGRAM_WEBHOOK_SECRET)) {
    return NextResponse.json(
      { ok: false, error: "unauthorized" },
      { status: 401 },
    );
  }

  let update: TelegramUpdate;
  try {
    update = (await request.json()) as TelegramUpdate;
  } catch {
    return NextResponse.json(
      { ok: false, error: "invalid json" },
      { status: 400 },
    );
  }

  const adminUserId = parseAdminUserId(process.env.TELEGRAM_ADMIN_USER_ID);
  const botToken = process.env.TELEGRAM_BOT_TOKEN?.trim();

  if (!adminUserId || !botToken) {
    return NextResponse.json({ ok: true, ignored: true });
  }

  if (update.callback_query) {
    const cbChat = update.callback_query.message?.chat;
    if (
      update.callback_query.from?.id !== adminUserId ||
      (cbChat && (cbChat.type !== "private" || cbChat.id !== adminUserId))
    ) {
      return NextResponse.json({ ok: true, ignored: true });
    }
    const supabase = createServiceSupabase();
    await handleCallbackQuery(
      update.callback_query,
      supabase,
      botToken,
      adminUserId,
    );
    return NextResponse.json({ ok: true });
  }

  if (update.message) {
    // Only the admin's private chat with the bot: never answer inside groups or channels.
    if (
      update.message.from?.id !== adminUserId ||
      update.message.chat.type !== "private" ||
      update.message.chat.id !== adminUserId
    ) {
      return NextResponse.json({ ok: true, ignored: true });
    }
    const supabase = createServiceSupabase();
    await handleMessage(update.message, supabase, botToken);
    return NextResponse.json({ ok: true });
  }

  return NextResponse.json({ ok: true, ignored: true });
}
