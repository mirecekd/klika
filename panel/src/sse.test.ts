// panel/src/sse.test.ts
import { describe, expect, it } from "vitest";
import { SseParser, readSse, toStreamEvent } from "./sse";

describe("SseParser", () => {
  it("parses complete events", () => {
    const p = new SseParser();
    const evs = p.push('event: delta\ndata: {"text":"ahoj"}\n\nevent: done\ndata: {}\n\n');
    expect(evs).toEqual([
      { event: "delta", data: '{"text":"ahoj"}' },
      { event: "done", data: "{}" },
    ]);
  });

  it("handles events split across chunks at any position", () => {
    const raw = 'event: delta\ndata: {"text":"x"}\n\n';
    for (let i = 1; i < raw.length; i++) {
      const p = new SseParser();
      const evs = [...p.push(raw.slice(0, i)), ...p.push(raw.slice(i))];
      expect(evs).toEqual([{ event: "delta", data: '{"text":"x"}' }]);
    }
  });

  it("handles CRLF split between chunks", () => {
    const p = new SseParser();
    const evs = [...p.push("event: done\r"), ...p.push("\ndata: {}\r\n\r"), ...p.push("\n")];
    expect(evs).toEqual([{ event: "done", data: "{}" }]);
  });

  it("joins multi-line data, skips comments, defaults event to message", () => {
    const p = new SseParser();
    expect(p.push(": keepalive\ndata: a\ndata: b\n\n")).toEqual([{ event: "message", data: "a\nb" }]);
  });

  it("does not emit an incomplete event", () => {
    const p = new SseParser();
    expect(p.push('event: delta\ndata: {"text":"x"}\n')).toEqual([]);
  });
});

describe("toStreamEvent", () => {
  it("maps contract events", () => {
    expect(toStreamEvent({ event: "delta", data: '{"text":"a"}' })).toEqual({ type: "delta", text: "a" });
    expect(toStreamEvent({ event: "tool", data: '{"name":"grep","status":"end"}' })).toEqual({ type: "tool", name: "grep", status: "end" });
    expect(toStreamEvent({ event: "confirm", data: '{"id":"c1","summary":"s"}' })).toEqual({ type: "confirm", id: "c1", summary: "s" });
    expect(toStreamEvent({ event: "error", data: '{"error":"e","message":"m"}' })).toEqual({ type: "error", error: "e", message: "m" });
    expect(toStreamEvent({ event: "done", data: "{}" })).toEqual({ type: "done" });
  });

  it("ignores unknown events and bad JSON", () => {
    expect(toStreamEvent({ event: "zzz", data: "{}" })).toBeNull();
    expect(toStreamEvent({ event: "delta", data: "not json" })).toBeNull();
  });
});

describe("readSse", () => {
  it("reads events from a streamed Response", async () => {
    const enc = new TextEncoder();
    const stream = new ReadableStream<Uint8Array>({
      start(c) {
        c.enqueue(enc.encode('event: delta\ndata: {"text":"č'));
        c.enqueue(enc.encode('"}\n\nevent: done\ndata: {}\n\n'));
        c.close();
      },
    });
    const out: string[] = [];
    for await (const ev of readSse(new Response(stream))) out.push(ev.event);
    expect(out).toEqual(["delta", "done"]);
  });
});
