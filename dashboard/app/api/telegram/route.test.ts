import { NextRequest } from "next/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const rpcMock = vi.fn();
const fromMock = vi.fn();
const createClientMock = vi.fn((...args: unknown[]) => {
  void args;
  return {
    rpc: rpcMock,
    from: fromMock,
  };
});

vi.mock("@supabase/supabase-js", () => ({
  createClient: (...args: unknown[]) => createClientMock(...args),
}));

import { POST } from "./route";

const TEST_SECRET = "test-webhook-secret-123";
const TEST_ADMIN_ID = 987654321;
const TEST_BOT_TOKEN = "123456:TEST_TOKEN";
const TEST_DASHBOARD_URL = "https://dashboard.example.com";

function makeRequest(body: unknown, secret?: string | null): NextRequest {
  const headers = new Headers({ "content-type": "application/json" });
  if (secret !== undefined && secret !== null) {
    headers.set("X-Telegram-Bot-Api-Secret-Token", secret);
  }
  return new NextRequest("https://dashboard.example.com/api/telegram", {
    method: "POST",
    headers,
    body: JSON.stringify(body),
  });
}

describe("POST /api/telegram", () => {
  const fetchMock = vi.fn();
  const savedEnv = { ...process.env };

  beforeEach(() => {
    vi.clearAllMocks();
    process.env.TELEGRAM_WEBHOOK_SECRET = TEST_SECRET;
    process.env.TELEGRAM_ADMIN_USER_ID = String(TEST_ADMIN_ID);
    process.env.TELEGRAM_BOT_TOKEN = TEST_BOT_TOKEN;
    process.env.NEXT_PUBLIC_SUPABASE_URL = "https://example.supabase.co";
    process.env.SUPABASE_SERVICE_KEY = "test-service-key";
    process.env.DASHBOARD_URL = TEST_DASHBOARD_URL;

    fetchMock.mockResolvedValue(
      new Response(JSON.stringify({ ok: true }), { status: 200 }),
    );
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    process.env = { ...savedEnv };
  });

  it("returns 401 when secret header is missing or wrong", async () => {
    const missingRes = await POST(makeRequest({ update_id: 1 }, null));
    expect(missingRes.status).toBe(401);

    const wrongRes = await POST(
      makeRequest({ update_id: 2 }, "wrong-secret"),
    );
    expect(wrongRes.status).toBe(401);
    expect(createClientMock).not.toHaveBeenCalled();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("ignores admin commands sent inside a group chat", async () => {
    const res = await POST(
      makeRequest(
        {
          update_id: 12,
          message: {
            message_id: 52,
            from: { id: TEST_ADMIN_ID },
            chat: { id: -1001234, type: "supergroup" },
            text: "/pending",
          },
        },
        TEST_SECRET,
      ),
    );
    expect(res.status).toBe(200);
    expect(await res.json()).toEqual({ ok: true, ignored: true });
    expect(createClientMock).not.toHaveBeenCalled();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("ignores callback queries and messages from non-admin users with 200", async () => {
    const cbRes = await POST(
      makeRequest(
        {
          update_id: 10,
          callback_query: {
            id: "cb-non-admin",
            from: { id: 111111 },
            data: "ap:12",
            message: { message_id: 50, chat: { id: 111111 } },
          },
        },
        TEST_SECRET,
      ),
    );
    expect(cbRes.status).toBe(200);
    expect(await cbRes.json()).toEqual({ ok: true, ignored: true });

    const msgRes = await POST(
      makeRequest(
        {
          update_id: 11,
          message: {
            message_id: 51,
            from: { id: 222222 },
            chat: { id: 222222, type: "private" },
            text: "/pause",
          },
        },
        TEST_SECRET,
      ),
    );
    expect(msgRes.status).toBe(200);
    expect(await msgRes.json()).toEqual({ ok: true, ignored: true });

    expect(createClientMock).not.toHaveBeenCalled();
    expect(rpcMock).not.toHaveBeenCalled();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("handles mk:7 by asking for a post and keeps the other buttons", async () => {
    rpcMock.mockResolvedValueOnce({ data: "requested", error: null });
    const res = await POST(
      makeRequest(
        {
          update_id: 21,
          callback_query: {
            id: "cb-mk",
            from: { id: TEST_ADMIN_ID },
            data: "mk:7",
            message: { message_id: 90, chat: { id: TEST_ADMIN_ID, type: "private" } },
          },
        },
        TEST_SECRET,
      ),
    );
    expect(res.status).toBe(200);
    expect(rpcMock).toHaveBeenCalledWith("bot_request_post", { p_id: 7 });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(String(fetchMock.mock.calls[0][0])).toContain("answerCallbackQuery");
  });

  it("handles ap:12 by calling bot_decide_post with id 12, answering callback, and removing buttons", async () => {
    rpcMock.mockResolvedValue({ data: "scheduled", error: null });

    const res = await POST(
      makeRequest(
        {
          update_id: 20,
          callback_query: {
            id: "cb-12",
            from: { id: TEST_ADMIN_ID },
            data: "ap:12",
            message: { message_id: 77, chat: { id: TEST_ADMIN_ID, type: "private" } },
          },
        },
        TEST_SECRET,
      ),
    );

    expect(res.status).toBe(200);
    expect(rpcMock).toHaveBeenCalledTimes(1);
    expect(rpcMock).toHaveBeenCalledWith("bot_decide_post", {
      p_id: 12,
      p_decision: "approve",
      p_text: null,
      p_actor: "telegram",
    });

    expect(fetchMock).toHaveBeenCalledTimes(2);
    const [answerUrl, answerInit] = fetchMock.mock.calls[0];
    expect(answerUrl).toBe(
      `https://api.telegram.org/bot${TEST_BOT_TOKEN}/answerCallbackQuery`,
    );
    expect(JSON.parse(String(answerInit?.body))).toMatchObject({
      callback_query_id: "cb-12",
      text: "অনুমোদিত, পরের রানে পোস্ট হবে",
    });

    const [editUrl, editInit] = fetchMock.mock.calls[1];
    expect(editUrl).toBe(
      `https://api.telegram.org/bot${TEST_BOT_TOKEN}/editMessageReplyMarkup`,
    );
    expect(JSON.parse(String(editInit?.body))).toEqual({
      chat_id: TEST_ADMIN_ID,
      message_id: 77,
      reply_markup: { inline_keyboard: [] },
    });
  });

  it("handles rj:12 and idempotent already-decided responses", async () => {
    rpcMock.mockResolvedValueOnce({ data: "rejected", error: null });

    const rejectRes = await POST(
      makeRequest(
        {
          update_id: 21,
          callback_query: {
            id: "cb-rj",
            from: { id: TEST_ADMIN_ID },
            data: "rj:12",
            message: { message_id: 78, chat: { id: TEST_ADMIN_ID, type: "private" } },
          },
        },
        TEST_SECRET,
      ),
    );
    expect(rejectRes.status).toBe(200);
    expect(rpcMock).toHaveBeenCalledWith("bot_decide_post", {
      p_id: 12,
      p_decision: "reject",
      p_text: null,
      p_actor: "telegram",
    });
    expect(JSON.parse(String(fetchMock.mock.calls[0][1]?.body))).toMatchObject({
      callback_query_id: "cb-rj",
      text: "বাতিল",
    });

    // Repeat click on an already-posted post
    vi.clearAllMocks();
    fetchMock.mockResolvedValue(
      new Response(JSON.stringify({ ok: true }), { status: 200 }),
    );
    rpcMock.mockResolvedValueOnce({ data: "posted", error: null });

    const dupRes = await POST(
      makeRequest(
        {
          update_id: 22,
          callback_query: {
            id: "cb-dup",
            from: { id: TEST_ADMIN_ID },
            data: "ap:12",
            message: { message_id: 78, chat: { id: TEST_ADMIN_ID, type: "private" } },
          },
        },
        TEST_SECRET,
      ),
    );
    expect(dupRes.status).toBe(200);
    expect(JSON.parse(String(fetchMock.mock.calls[0][1]?.body))).toMatchObject({
      callback_query_id: "cb-dup",
      text: "আগেই posted",
    });
  });

  it("handles ed:12 by sending a link to the dashboard post editor", async () => {
    const res = await POST(
      makeRequest(
        {
          update_id: 23,
          callback_query: {
            id: "cb-ed",
            from: { id: TEST_ADMIN_ID },
            data: "ed:12",
            message: { message_id: 80, chat: { id: TEST_ADMIN_ID, type: "private" } },
          },
        },
        TEST_SECRET,
      ),
    );

    expect(res.status).toBe(200);
    expect(rpcMock).not.toHaveBeenCalled();
    expect(fetchMock).toHaveBeenCalledTimes(2);
    const [sendUrl, sendInit] = fetchMock.mock.calls[1];
    expect(sendUrl).toBe(
      `https://api.telegram.org/bot${TEST_BOT_TOKEN}/sendMessage`,
    );
    const sendBody = JSON.parse(String(sendInit?.body));
    expect(sendBody.chat_id).toBe(TEST_ADMIN_ID);
    expect(sendBody.text).toContain(`${TEST_DASHBOARD_URL}/posts?id=12`);
  });

  it("handles /pause and /resume commands by updating settings.paused", async () => {
    const upsertMock = vi.fn().mockResolvedValue({ error: null });
    fromMock.mockReturnValue({ upsert: upsertMock });

    const pauseRes = await POST(
      makeRequest(
        {
          update_id: 30,
          message: {
            message_id: 90,
            from: { id: TEST_ADMIN_ID },
            chat: { id: TEST_ADMIN_ID, type: "private" },
            text: "/pause",
          },
        },
        TEST_SECRET,
      ),
    );

    expect(pauseRes.status).toBe(200);
    expect(fromMock).toHaveBeenCalledWith("settings");
    expect(upsertMock).toHaveBeenCalledWith(
      expect.objectContaining({ key: "paused", value: true }),
      { onConflict: "key" },
    );

    const resumeRes = await POST(
      makeRequest(
        {
          update_id: 31,
          message: {
            message_id: 91,
            from: { id: TEST_ADMIN_ID },
            chat: { id: TEST_ADMIN_ID, type: "private" },
            text: "/resume",
          },
        },
        TEST_SECRET,
      ),
    );

    expect(resumeRes.status).toBe(200);
    expect(upsertMock).toHaveBeenLastCalledWith(
      expect.objectContaining({ key: "paused", value: false }),
      { onConflict: "key" },
    );
  });

  it("handles /pending command with up to 10 pending posts", async () => {
    const limitMock = vi.fn().mockResolvedValue({
      data: [
        {
          id: 42,
          kind: "new_notice",
          priority_level: "urgent",
          reason: "low_confidence",
          text: "<b>ঢাকা বিশ্ববিদ্যালয়</b> ফলাফল প্রকাশিত",
        },
      ],
      error: null,
    });
    const orderMock = vi.fn(() => ({ limit: limitMock }));
    const eqMock = vi.fn(() => ({ order: orderMock }));
    const selectMock = vi.fn(() => ({ eq: eqMock }));
    fromMock.mockReturnValue({ select: selectMock });

    const res = await POST(
      makeRequest(
        {
          update_id: 32,
          message: {
            message_id: 92,
            from: { id: TEST_ADMIN_ID },
            chat: { id: TEST_ADMIN_ID, type: "private" },
            text: "/pending",
          },
        },
        TEST_SECRET,
      ),
    );

    expect(res.status).toBe(200);
    expect(fromMock).toHaveBeenCalledWith("posts");
    expect(limitMock).toHaveBeenCalledWith(10);
    const sendBody = JSON.parse(String(fetchMock.mock.calls[0][1]?.body));
    expect(sendBody.text).toContain("#42");
    expect(sendBody.text).toContain(`${TEST_DASHBOARD_URL}/posts?id=42`);
  });
});
