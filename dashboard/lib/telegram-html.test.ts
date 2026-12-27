import { describe, expect, it } from "vitest";
import { sanitizeTelegramHtml, telegramHtmlProblem } from "./telegram-html";

describe("sanitizeTelegramHtml", () => {
  it("allows b, i, code, and safe http(s) links", () => {
    const out = sanitizeTelegramHtml(
      '<b>ঢাবি</b> <i>নোটিশ</i> <code>DU</code> <a href="https://du.ac.bd/a?x=1&amp;y=2">বিস্তারিত</a>',
    );
    expect(out).toContain("<b>ঢাবি</b>");
    expect(out).toContain("<i>নোটিশ</i>");
    expect(out).toContain("<code>DU</code>");
    expect(out).toContain('href="https://du.ac.bd/a?x=1&amp;y=2"');
  });

  it("shows the bot's quote blocks, without any other attribute", () => {
    expect(sanitizeTelegramHtml("<blockquote expandable>ক</blockquote><blockquote>খ</blockquote>")).toBe(
      "<blockquote>ক</blockquote><blockquote>খ</blockquote>",
    );
    expect(sanitizeTelegramHtml("<blockquote onclick=x>")).toBe("&lt;blockquote onclick=x&gt;");
  });

  it("shows hidden answers", () => {
    expect(sanitizeTelegramHtml("<tg-spoiler>গ) ১০০</tg-spoiler>")).toBe("<tg-spoiler>গ) ১০০</tg-spoiler>");
  });

  it("escapes disallowed tags and unsafe href protocols", () => {
    expect(sanitizeTelegramHtml("<script>alert(1)</script>")).toBe(
      "&lt;script&gt;alert(1)&lt;/script&gt;",
    );
    expect(sanitizeTelegramHtml("<img src=x onerror=alert(1)>")).toBe(
      "&lt;img src=x onerror=alert(1)&gt;",
    );
    expect(sanitizeTelegramHtml('<a href="javascript:alert(1)">click</a>')).toBe(
      "&lt;a href=&quot;javascript:alert(1)&quot;&gt;click&lt;/a&gt;",
    );
  });

  it("preserves already-escaped entities and auto-closes unclosed tags", () => {
    expect(sanitizeTelegramHtml("&lt;b&gt;literal&lt;/b&gt;")).toBe(
      "&lt;b&gt;literal&lt;/b&gt;",
    );
    expect(sanitizeTelegramHtml("<i>unclosed <code>x")).toBe(
      "<i>unclosed <code>x</code></i>",
    );
  });
});

describe("telegramHtmlProblem", () => {
  it("accepts what Telegram accepts", () => {
    for (const ok of ["সাধারণ লেখা", "<b>ক <i>খ</i></b>", "<tg-spoiler>x</tg-spoiler>", '<a href="https://a.bd/?x=1&amp;y=2">y</a>', "3 &lt; 5"]) {
      expect(telegramHtmlProblem(ok)).toBeNull();
    }
  });
  it("finds what Telegram would refuse", () => {
    for (const bad of ["<b>খোলা", "বন্ধ</b>", "<b><i>x</b></i>", "<p>x</p>", "3 < 5", "a <- b", '<a href="javascript:x">y</a>']) {
      expect(telegramHtmlProblem(bad)).not.toBeNull();
    }
  });
});
