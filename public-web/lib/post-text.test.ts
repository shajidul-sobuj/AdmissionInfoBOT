import { describe, expect, it } from "vitest";
import { postPlainText } from "./post-text";

describe("postPlainText", () => {
  it("strips tags and keeps their text", () => {
    expect(postPlainText("<b>আবেদন</b> শুরু <a href='x'>লিংক</a>")).toBe("আবেদন শুরু লিংক");
  });
  it("removes script/style content entirely", () => {
    expect(postPlainText("a<script>alert(1)</script>b<style>p{}</style>c")).toBe("abc");
  });
  it("turns br and block ends into line breaks", () => {
    expect(postPlainText("এক<br>দুই<br/>তিন</p><p>চার")).toBe("এক\nদুই\nতিন\nচার");
  });
  it("decodes basic and numeric entities once", () => {
    expect(postPlainText("A &amp; B &lt;c&gt; &quot;d&quot; &#39;e&#39; &#x41;&nbsp;z")).toBe(
      "A & B <c> \"d\" 'e' A z",
    );
    expect(postPlainText("&amp;lt;")).toBe("&lt;");
  });
  it("does not turn decoded entities into tags that are then kept as markup", () => {
    expect(postPlainText("&lt;b&gt;x")).toBe("<b>x");
  });
  it("normalizes whitespace and blank lines", () => {
    expect(postPlainText("  a  \r\n\r\n\r\n\r\nb \t c  ")).toBe("a\n\nb c");
  });
  it("handles empty input", () => {
    expect(postPlainText("")).toBe("");
  });
});
