import { existsSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { localLogo, logoFor } from "./logos";

describe("localLogo", () => {
  it("accepts shipped logo paths", () => {
    expect(localLogo("/logos/du.png")).toBe("/logos/du.png");
    expect(localLogo("/logos/ruet.jpg")).toBe("/logos/ruet.jpg");
  });
  it("rejects anything else", () => {
    expect(localLogo(null)).toBeNull();
    expect(localLogo("https://evil.example/x.png")).toBeNull();
    expect(localLogo("/logos/../secret.png")).toBeNull();
    expect(localLogo("javascript:alert(1)")).toBeNull();
  });
});

describe("logoFor", () => {
  it("prefers the stored logo and falls back to the shipped one", () => {
    expect(logoFor({ slug: "sau", logo_url: "/logos/du.png" })).toBe("/logos/du.png");
    expect(logoFor({ slug: "other", logo_url: null })).toBeNull();
  });
  it("points only to files that exist", () => {
    for (const slug of ["aaub", "agri", "aiub", "aust", "bmu", "bou", "ckruet", "college", "dcu", "diu", "ewu", "gst", "iut", "jkkniu", "mist", "pust", "sau", "ulab"])
      expect(existsSync(`public${logoFor({ slug, logo_url: null })}`), slug).toBe(true);
  });
});
