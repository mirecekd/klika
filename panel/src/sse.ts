// panel/src/sse.ts
// text/event-stream parsing over fetch + ReadableStream (EventSource cannot POST).

export interface SseEvent {
  event: string;
  data: string;
}

/** Incremental parser: feed decoded text chunks, get complete events back. */
export class SseParser {
  private buffer = "";
  private eventName = "";
  private dataLines: string[] = [];

  push(chunk: string): SseEvent[] {
    this.buffer += chunk;
    const out: SseEvent[] = [];
    const lineEnd = /\r\n|\n|\r/g;
    let start = 0;
    let match: RegExpExecArray | null;
    while ((match = lineEnd.exec(this.buffer)) !== null) {
      // A trailing CR may be the first half of CRLF: wait for more input.
      if (match[0] === "\r" && match.index + 1 === this.buffer.length) break;
      const line = this.buffer.slice(start, match.index);
      start = match.index + match[0].length;
      const ev = this.line(line);
      if (ev) out.push(ev);
    }
    this.buffer = this.buffer.slice(start);
    return out;
  }

  /** Call when the stream ends; a final unterminated event is discarded per the SSE spec. */
  reset(): void {
    this.buffer = "";
    this.eventName = "";
    this.dataLines = [];
  }

  private line(line: string): SseEvent | null {
    if (line === "") {
      if (this.dataLines.length === 0) {
        this.eventName = "";
        return null;
      }
      const ev = { event: this.eventName || "message", data: this.dataLines.join("\n") };
      this.eventName = "";
      this.dataLines = [];
      return ev;
    }
    if (line.startsWith(":")) return null;
    const idx = line.indexOf(":");
    const field = idx === -1 ? line : line.slice(0, idx);
    let value = idx === -1 ? "" : line.slice(idx + 1);
    if (value.startsWith(" ")) value = value.slice(1);
    if (field === "event") this.eventName = value;
    else if (field === "data") this.dataLines.push(value);
    return null;
  }
}

/** Reads a streaming Response body as SSE events. */
export async function* readSse(res: Response): AsyncGenerator<SseEvent> {
  if (!res.body) return;
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  const parser = new SseParser();
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      for (const ev of parser.push(decoder.decode(value, { stream: true }))) yield ev;
    }
    for (const ev of parser.push(decoder.decode())) yield ev;
  } finally {
    parser.reset();
    reader.releaseLock();
  }
}

export type StreamEvent =
  | { type: "delta"; text: string }
  | { type: "tool"; name: string; status: "start" | "end" }
  | { type: "confirm"; id: string; summary: string }
  | { type: "error"; error: string; message: string }
  | { type: "done" };

/** Maps a raw SSE event to a typed contract event; unknown or malformed events give null. */
export function toStreamEvent(raw: SseEvent): StreamEvent | null {
  let data: Record<string, unknown>;
  try {
    const parsed: unknown = JSON.parse(raw.data || "{}");
    if (typeof parsed !== "object" || parsed === null) return null;
    data = parsed as Record<string, unknown>;
  } catch {
    return null;
  }
  const str = (v: unknown): string => (typeof v === "string" ? v : "");
  switch (raw.event) {
    case "delta":
      return { type: "delta", text: str(data.text) };
    case "tool":
      return { type: "tool", name: str(data.name), status: data.status === "end" ? "end" : "start" };
    case "confirm":
      return { type: "confirm", id: str(data.id), summary: str(data.summary) };
    case "error":
      return { type: "error", error: str(data.error), message: str(data.message) };
    case "done":
      return { type: "done" };
    default:
      return null;
  }
}
