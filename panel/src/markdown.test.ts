// panel/src/markdown.test.ts
import { describe, expect, it } from "vitest";
import { parseInline, parseMarkdown } from "./markdown";

describe("markdown parsing", () => {
  it("keeps HTML as plain text values (escaping happens via textContent)", () => {
    const blocks = parseMarkdown('<script>alert(1)</script> <img src=x onerror=alert(1)>');
    expect(blocks).toEqual([
      { t: "p", inl: [{ t: "text", v: '<script>alert(1)</script> <img src=x onerror=alert(1)>' }] },
    ]);
  });

  it("only links http(s) URLs", () => {
    expect(parseInline("[x](javascript:alert(1))")).toEqual([{ t: "text", v: "[x](javascript:alert(1))" }]);
    expect(parseInline("[x](https://example.org/a)")).toEqual([{ t: "link", v: "x", href: "https://example.org/a" }]);
  });

  it("parses inline code and bold", () => {
    expect(parseInline("a `b` **c** d")).toEqual([
      { t: "text", v: "a " },
      { t: "code", v: "b" },
      { t: "text", v: " " },
      { t: "strong", v: "c" },
      { t: "text", v: " d" },
    ]);
  });

  it("parses fenced code verbatim, including unterminated fences", () => {
    expect(parseMarkdown("```\n<b>x</b>\n**y**\n```")).toEqual([{ t: "code", v: "<b>x</b>\n**y**" }]);
    expect(parseMarkdown("text\n```\nopen")).toEqual([
      { t: "p", inl: [{ t: "text", v: "text" }] },
      { t: "code", v: "open" },
    ]);
  });

  it("parses lists, headings and paragraphs", () => {
    const blocks = parseMarkdown("# Nadpis\n\n- a\n- **b**\n\nkonec");
    expect(blocks.map((b) => b.t)).toEqual(["h", "ul", "p"]);
  });
});
