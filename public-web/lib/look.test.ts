import { readFileSync, readdirSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { themeScript } from "./theme";

const root = path.resolve(import.meta.dirname, "..");
const css = readFileSync(path.join(root, "app/ail.css"), "utf8");

function tokens(selector: string): Record<string, string> {
  const block = css.slice(css.indexOf(`${selector} {`)).split("}")[0];
  return Object.fromEntries([...block.matchAll(/--([\w-]+):\s*(#[0-9a-f]{6})/gi)].map((m) => [m[1], m[2]]));
}
function luminance(hex: string) {
  const [r, g, b] = [1, 3, 5]
    .map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
function contrast(a: string, b: string) {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

describe.each([":root", "html.dark"])("colours in %s", (theme) => {
  const t = tokens(theme);
  const pairs = [
    ...["ink", "ink-2", "muted", "brand", "ok", "warn", "bad"].flatMap((c) =>
      ["paper", "paper-2", "card", "card-2"].map((bg) => [c, bg]),
    ),
    ["on-brand", "brand"],
    ["on-brand", "brand-ink"],
    ["brand-ink", "brand-soft"],
    ["gold-ink", "gold-soft"],
    ["ok", "ok-soft"],
    ["warn", "warn-soft"],
    ["bad", "bad-soft"],
    ["on-navy", "navy"],
    ["gold", "navy"],
  ];
  it.each(pairs)("%s on %s is readable", (fg, bg) => {
    expect(contrast(t[fg], t[bg])).toBeGreaterThanOrEqual(4.5);
  });
  it("the focus ring stands out", () => {
    for (const bg of ["paper", "card"]) expect(contrast(t.focus, t[bg])).toBeGreaterThanOrEqual(3);
  });
});

it("no text is smaller than 14px", () => {
  const small = [...css.matchAll(/font-size:\s*([\d.]+)px/g)].filter((m) => Number(m[1]) < 14);
  expect(small.map((m) => m[0])).toEqual([]);
});

it("reduced motion also removes the delays, so nothing waits half drawn", () => {
  const block = css.slice(css.indexOf("prefers-reduced-motion: reduce"));
  for (const rule of ["animation-duration: 0.001ms", "animation-delay: 0s", "transition-duration: 0.001ms", "transition-delay: 0s"]) {
    expect(block).toContain(`${rule} !important`);
  }
});

describe("themeScript", () => {
  function run(stored: Record<string, string> | "throws", systemDark: boolean) {
    const classes = new Set<string>();
    const doc = { documentElement: { classList: { add: (c: string) => classes.add(c) } } };
    const storage = {
      getItem: (k: string) => {
        if (stored === "throws") throw new Error("blocked");
        return stored[k] ?? null;
      },
    };
    new Function("document", "localStorage", "matchMedia", themeScript)(doc, storage, () => ({ matches: systemDark }));
    return [...classes];
  }
  it("a stored theme wins over the system one", () => {
    expect(run({ "ail.theme": "dark" }, false)).toEqual(["dark"]);
    expect(run({ "ail.theme": "light" }, true)).toEqual([]);
  });
  it("follows the system without a stored theme or with blocked storage", () => {
    expect(run({}, true)).toEqual(["dark"]);
    expect(run("throws", true)).toEqual(["dark"]);
    expect(run("throws", false)).toEqual([]);
  });
  it("marks a returning student before the page paints", () => {
    const plan = JSON.stringify({ v: 1, saved: [], group: "science", ssc: 5, hsc: 4 });
    expect(run({ "ail.plan.v1": plan }, false)).toEqual(["has-profile"]);
    expect(run({ "ail.plan.v1": "{bad" }, false)).toEqual([]);
  });
});

it("one voice and one name across the site", () => {
  const files = ["app", "components", "lib"].flatMap((d) =>
    readdirSync(path.join(root, d), { recursive: true, encoding: "utf8" })
      .filter((f) => /\.tsx?$/.test(f) && !f.endsWith(".test.ts") && f !== "hsc.ts") // hsc.ts: book chapter names
      .map((f) => path.join(d, f)),
  );
  const found = files.flatMap((f) =>
    readFileSync(path.join(root, f), "utf8")
      .split("\n")
      .flatMap((line, i) =>
        /আপনি|আপনার|ভর্তি তথ্য লাগবে| · |করুন|দেখুন|(দিন|যান|চাপুন|থাকুন|খুঁজুন|লিখুন|সরান|থামান)[।"<, ]*$/.test(line) &&
        !/বাকি|আগের দিন|শেষ দিন|প্রতিদিন/.test(line)
          ? [`${f}:${i + 1} ${line.trim()}`]
          : [],
      ),
  );
  expect(found).toEqual([]);
});
