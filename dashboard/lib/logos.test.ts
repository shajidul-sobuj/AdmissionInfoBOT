import { describe, expect, it } from "vitest";
import { localLogo } from "./logos";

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
