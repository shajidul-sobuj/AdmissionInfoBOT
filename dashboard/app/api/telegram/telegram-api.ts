const TELEGRAM_API_BASE = "https://api.telegram.org";
const MAX_TELEGRAM_TEXT = 4096;

export function escapeTelegramHtml(text: string): string {
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

export function stripHtmlTags(text: string): string {
  return text
    .replace(/<[^>]+>/g, " ")
    .replace(/&amp;/gi, "&")
    .replace(/&lt;/gi, "<")
    .replace(/&gt;/gi, ">")
    .replace(/&quot;/gi, '"')
    .replace(/\s+/g, " ")
    .trim();
}

function truncateText(text: string, maxLen: number): string {
  if (text.length <= maxLen) return text;
  return `${text.slice(0, Math.max(0, maxLen - 1))}…`;
}

async function callTelegram(
  token: string,
  method: string,
  payload: Record<string, unknown>,
): Promise<boolean> {
  const res = await fetch(`${TELEGRAM_API_BASE}/bot${token}/${method}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return res.ok;
}

export async function answerCallbackQuery(
  token: string,
  callbackQueryId: string,
  text: string,
  showAlert = false,
): Promise<boolean> {
  return callTelegram(token, "answerCallbackQuery", {
    callback_query_id: callbackQueryId,
    text: truncateText(text, 200),
    show_alert: showAlert,
  });
}

export async function removeInlineKeyboard(
  token: string,
  chatId: number,
  messageId: number,
): Promise<boolean> {
  return callTelegram(token, "editMessageReplyMarkup", {
    chat_id: chatId,
    message_id: messageId,
    reply_markup: { inline_keyboard: [] },
  });
}

export async function sendTelegramMessage(
  token: string,
  chatId: number,
  text: string,
  options?: {
    parseMode?: "HTML";
    replyToMessageId?: number;
  },
): Promise<boolean> {
  const payload: Record<string, unknown> = {
    chat_id: chatId,
    text: truncateText(text, MAX_TELEGRAM_TEXT),
    link_preview_options: { is_disabled: true },
  };
  if (options?.parseMode) {
    payload.parse_mode = options.parseMode;
  }
  if (options?.replyToMessageId) {
    payload.reply_parameters = { message_id: options.replyToMessageId };
  }
  return callTelegram(token, "sendMessage", payload);
}
