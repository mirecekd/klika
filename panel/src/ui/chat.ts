// panel/src/ui/chat.ts
import { ApiError, apiJson, apiRequest } from "../api";
import { el } from "../dom";
import { renderMarkdown } from "../markdown";
import { readSse, toStreamEvent, type StreamEvent } from "../sse";
import type { Session } from "../session";

export interface Chat {
  node: HTMLElement;
  /** Sends a message and streams the answer; resolves when the stream ends. */
  send(text: string): Promise<void>;
  abort(): void;
  clear(): void;
  isBusy(): boolean;
  onBusyChange: (busy: boolean) => void;
}

export function createChat(session: Session): Chat {
  const node = el("div", { class: "chat", id: "chat" });
  node.setAttribute("aria-live", "polite");
  let controller: AbortController | null = null;

  const chat: Chat = {
    node,
    send,
    abort,
    clear: () => node.replaceChildren(),
    isBusy: () => controller !== null,
    onBusyChange: () => {},
  };

  function scroll(): void {
    node.scrollTop = node.scrollHeight;
  }

  function note(text: string, cls: string): HTMLElement {
    const n = el("div", { class: "note " + cls, text });
    node.append(n);
    scroll();
    return n;
  }

  function addRemember(bubble: HTMLElement, getText: () => string): void {
    const btn = el("button", { type: "button", class: "btn small", text: "Uložit do paměti" });
    btn.addEventListener("click", () => {
      btn.disabled = true;
      apiJson<void>("/v1/remember", { json: { text: getText(), project_id: session.project?.id ?? null } }).then(
        () => { btn.textContent = "Uloženo"; },
        (e: unknown) => {
          btn.disabled = false;
          btn.textContent = e instanceof ApiError && e.status === 403 ? "Nemáte právo zápisu" : "Uložení selhalo";
        },
      );
    });
    bubble.append(btn);
  }

  function addConfirm(threadId: string, id: string, summary: string): void {
    const approve = el("button", { type: "button", class: "btn primary", text: "Schválit" });
    const reject = el("button", { type: "button", class: "btn", text: "Zamítnout" });
    const status = el("span", { class: "muted" });
    const box = el("div", { class: "confirm" }, [
      el("strong", { text: "Vyžaduje schválení" }),
      el("pre", { text: summary }),
      el("div", { class: "row" }, [approve, reject, status]),
    ]);
    const answer = (ok: boolean): void => {
      approve.disabled = true;
      reject.disabled = true;
      apiJson<unknown>(`/v1/threads/${encodeURIComponent(threadId)}/confirm`, { json: { id, approve: ok } }).then(
        () => { status.textContent = ok ? "Schváleno" : "Zamítnuto"; },
        () => {
          approve.disabled = false;
          reject.disabled = false;
          status.textContent = "Odeslání selhalo";
        },
      );
    };
    approve.addEventListener("click", () => answer(true));
    reject.addEventListener("click", () => answer(false));
    node.append(box);
    scroll();
  }

  async function send(text: string): Promise<void> {
    if (controller) return;
    const abortCtl = new AbortController();
    controller = abortCtl;
    chat.onBusyChange(true);
    const fileIds = session.files.map((f) => f.file_id);
    node.append(el("div", { class: "msg user", text }));
    session.files = [];

    let bubble: HTMLElement | null = null;
    let answer = "";
    let queued = false;
    const paint = (): void => {
      if (queued || !bubble) return;
      queued = true;
      requestAnimationFrame(() => {
        queued = false;
        if (bubble) { renderMarkdown(bubble.firstElementChild as HTMLElement, answer); scroll(); }
      });
    };
    const ensureBubble = (): HTMLElement => {
      if (!bubble) {
        bubble = el("div", { class: "msg assistant" }, [el("div", { class: "md" })]);
        node.append(bubble);
      }
      return bubble;
    };
    const chips = new Map<string, HTMLElement>();

    const handle = (ev: StreamEvent, threadId: string): void => {
      switch (ev.type) {
        case "delta":
          ensureBubble();
          answer += ev.text;
          paint();
          break;
        case "tool": {
          const existing = chips.get(ev.name);
          if (ev.status === "start") {
            const chip = el("span", { class: "tool running", text: ev.name });
            chips.set(ev.name, chip);
            node.append(chip);
          } else if (existing) {
            existing.className = "tool";
            chips.delete(ev.name);
          } else node.append(el("span", { class: "tool", text: ev.name }));
          scroll();
          break;
        }
        case "confirm":
          addConfirm(threadId, ev.id, ev.summary);
          break;
        case "error":
          note(ev.message || ev.error || "Chyba", "err");
          break;
        case "done":
          break;
      }
    };

    try {
      const threadId = await session.ensureThread();
      const res = await apiRequest(`/v1/threads/${encodeURIComponent(threadId)}/messages`, {
        json: { text, file_ids: fileIds },
        signal: abortCtl.signal,
      });
      for await (const raw of readSse(res)) {
        const ev = toStreamEvent(raw);
        if (ev) handle(ev, threadId);
      }
    } catch (e) {
      if (abortCtl.signal.aborted) note("Zastaveno.", "muted");
      else if (e instanceof ApiError && e.status === 501) note("Tento engine zatím není k dispozici.", "err");
      else if (e instanceof ApiError && e.status === 403) note("Nemáte právo zápisu.", "err");
      else if (!(e instanceof ApiError && e.status === 401)) note("Spojení se přerušilo.", "err");
    } finally {
      if (bubble) {
        renderMarkdown((bubble as HTMLElement).firstElementChild as HTMLElement, answer);
        addRemember(bubble, () => answer);
      }
      controller = null;
      chat.onBusyChange(false);
      scroll();
    }
  }

  function abort(): void {
    if (!controller) return;
    const id = session.threadId;
    controller.abort();
    if (id) void apiRequest(`/v1/threads/${encodeURIComponent(id)}/abort`, { method: "POST" }).catch(() => undefined);
  }

  return chat;
}
