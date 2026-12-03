// panel/src/ui/panel.ts
import { apiRequest } from "../api";
import { clear, el } from "../dom";
import { Session } from "../session";
import type { Engine, Me, Mode } from "../types";
import { createAttachments } from "./attach";
import { createChat } from "./chat";
import { createComposer } from "./composer";
import { createHeader } from "./header";
import { createProjectPicker } from "./projects";

const ENGINES: Engine[] = ["fast", "pi", "hermes"];

/** Reads text shared into the panel through the PWA share target (GET /?title=&text=&url=). */
function sharedText(): string {
  const q = new URLSearchParams(window.location.search);
  const parts = [q.get("title"), q.get("text"), q.get("url")].filter((s): s is string => !!s);
  if (parts.length) window.history.replaceState(null, "", window.location.pathname);
  return parts.join("\n");
}

export function renderPanel(root: HTMLElement, me: Me, onLogout: () => void): void {
  clear(root);
  const session = new Session();
  session.selection = sharedText();

  const chat = createChat(session);
  const note = el("div", { class: "note err", id: "toast" });
  note.hidden = true;
  const showError = (msg: string): void => {
    note.textContent = msg;
    note.hidden = false;
    window.setTimeout(() => { note.hidden = true; }, 5000);
  };
  const attach = createAttachments(session, showError);

  const picker = createProjectPicker(
    () => session.mode,
    () => session.project,
    (p) => { session.project = p; session.reset(); picker.refresh(); },
  );

  const header = createHeader(
    me,
    session.mode,
    (m: Mode) => {
      session.mode = m;
      // A project that does not allow Task mode must not stay selected.
      if (m === "task" && session.project && !session.project.task_ok) session.project = null;
      session.reset();
      picker.refresh();
    },
    () => {
      void apiRequest("/v1/logout", { method: "POST", handleUnauthorized: false })
        .catch(() => undefined)
        .finally(onLogout);
    },
  );

  const engine = el("select", { id: "engine" });
  engine.setAttribute("aria-label", "Engine");
  for (const e of ENGINES) engine.append(el("option", { value: e, text: e }));
  engine.addEventListener("change", () => { session.engine = engine.value as Engine; session.reset(); });

  const selection = el("textarea", { placeholder: "Vybraný text (volitelné)" });
  selection.rows = 2;
  selection.value = session.selection;
  selection.addEventListener("input", () => { session.selection = selection.value; });
  // The thread carries the selection, so editing it starts a new thread once finished.
  selection.addEventListener("change", () => session.reset());

  session.onReset = (hadThread) => {
    attach.render();
    if (hadThread) chat.clear();
  };

  const settings = el("div", { class: "settings" }, [engine, picker.node, selection]);
  root.append(header.node, header.warning, settings, chat.node, note, createComposer(chat, attach));
}
