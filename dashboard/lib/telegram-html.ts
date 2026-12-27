const ALLOWED_SIMPLE_TAGS = new Set(["b", "i", "code", "blockquote", "tg-spoiler"]);

function escapeHtmlText(text: string): string {
  // Preserve already-escaped basic HTML entities produced by Telegram HTML
  // composition so literal `&lt;script&gt;` renders as `<script>`, while
  // escaping any raw `<`, `>`, `"`, `'` and stray `&`.
  return text
    .replace(/&(?!amp;|lt;|gt;|quot;|#39;|#x27;)/gi, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function escapeAttrValue(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

function decodeBasicEntities(value: string): string {
  return value
    .replace(/&quot;/gi, '"')
    .replace(/&#39;|&#x27;/gi, "'")
    .replace(/&lt;/gi, "<")
    .replace(/&gt;/gi, ">")
    .replace(/&amp;/gi, "&");
}

function extractSafeHref(attrs: string): string | null {
  const match = /\bhref\s*=\s*(?:"([^"]*)"|'([^']*)')/i.exec(attrs);
  if (!match) return null;
  const rawHref = decodeBasicEntities((match[1] ?? match[2] ?? "").trim());
  if (!rawHref) return null;

  try {
    const parsed = new URL(rawHref);
    if (parsed.protocol === "http:" || parsed.protocol === "https:") {
      return parsed.toString();
    }
    return null;
  } catch {
    return null;
  }
}

/**
 * Sanitize Telegram HTML so ONLY `<b>`, `<i>`, `<a href="http(s)://...">`,
 * `<code>`, `<blockquote>` and `<tg-spoiler>` tags are rendered; every other tag, attribute, or unsafe link is
 * HTML-escaped as plain text. Unclosed tags are auto-closed at the end.
 */
export function sanitizeTelegramHtml(raw: string): string {
  const out: string[] = [];
  const openStack: string[] = [];

  const tokenRegex = /(<[^>]*>)|([^<]+)/g;
  let match: RegExpExecArray | null;

  while ((match = tokenRegex.exec(raw)) !== null) {
    const [, tagToken, textToken] = match;

    if (textToken !== undefined) {
      out.push(escapeHtmlText(textToken));
      continue;
    }

    if (!tagToken) continue;

    // Closing tag: </b>, </i>, </code>, </a>
    const closeMatch = /^<\/\s*([a-zA-Z0-9-]+)\s*>$/.exec(tagToken);
    if (closeMatch) {
      const name = closeMatch[1].toLowerCase();
      const idx = openStack.lastIndexOf(name);
      if (idx !== -1 && (ALLOWED_SIMPLE_TAGS.has(name) || name === "a")) {
        // Close any nested tags opened after this one to keep valid HTML.
        while (openStack.length > idx) {
          const popped = openStack.pop()!;
          out.push(`</${popped}>`);
        }
      } else {
        out.push(escapeHtmlText(tagToken));
      }
      continue;
    }

    // Opening simple tag: <b>, <i>, <code>, <blockquote> (no attributes, except the bot's "expandable")
    const simpleOpen = /^<\s*(?:([a-zA-Z0-9-]+)|(blockquote) expandable)\s*>$/.exec(tagToken);
    if (simpleOpen) {
      const name = (simpleOpen[1] ?? simpleOpen[2]).toLowerCase();
      if (ALLOWED_SIMPLE_TAGS.has(name)) {
        openStack.push(name);
        out.push(`<${name}>`);
        continue;
      }
    }

    // Opening anchor tag: <a href="https://...">
    const anchorOpen = /^<\s*a(\s+[^>]*)>$/i.exec(tagToken);
    if (anchorOpen) {
      const safeHref = extractSafeHref(anchorOpen[1]);
      if (safeHref) {
        openStack.push("a");
        out.push(
          `<a href="${escapeAttrValue(safeHref)}" target="_blank" rel="noopener noreferrer" class="underline decoration-zinc-400 underline-offset-2 hover:text-zinc-950 dark:hover:text-white">`,
        );
        continue;
      }
    }

    // Everything else is escaped verbatim.
    out.push(escapeHtmlText(tagToken));
  }

  while (openStack.length > 0) {
    const popped = openStack.pop()!;
    out.push(`</${popped}>`);
  }

  return out.join("");
}

/** Why Telegram would refuse this HTML, or null. Checked before saving, because a refused post never goes out. */
export function telegramHtmlProblem(raw: string): string | null {
  const open: string[] = [];
  const text = raw.replace(/<(\/?)([a-z-]+)((?:\s[^<>]*)?)>/gi, (tag, close: string, rawName: string, attrs: string) => {
    const name = rawName.toLowerCase();
    if (close) return !attrs && open.at(-1) === name ? (open.pop(), "") : tag;
    const allowed = name === "a" ? extractSafeHref(attrs) !== null : ALLOWED_SIMPLE_TAGS.has(name) && !attrs;
    if (!allowed) return tag;
    open.push(name);
    return "";
  });
  const stray = /<[^<]{0,20}/.exec(text);
  if (stray) return `এই অংশটা ঠিক নেই: ${stray[0]} (শুধু চিহ্ন লাগলে &lt; লিখুন)`;
  return open.length > 0 ? `<${open.at(-1)}> ট্যাগটা বন্ধ করা হয়নি` : null;
}
