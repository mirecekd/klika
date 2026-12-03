// panel/src/ui/header.ts
import { el } from "../dom";
import type { Me, Mode } from "../types";

export interface Header {
  node: HTMLElement;
  warning: HTMLElement;
}

export function createHeader(
  me: Me,
  mode: Mode,
  onMode: (m: Mode) => void,
  onLogout: () => void,
): Header {
  const query = el("button", { type: "button", class: "seg", text: "Dotaz" });
  const task = el("button", { type: "button", class: "seg", text: "Úkol" });
  const logout = el("button", { type: "button", class: "btn", text: "Odhlásit" });
  const warning = el("div", { class: "warn", text: "Režim Úkol: agent může měnit soubory. Každý krok vyžaduje schválení." });
  warning.setAttribute("role", "status");

  const sync = (m: Mode): void => {
    query.setAttribute("aria-pressed", String(m === "query"));
    task.setAttribute("aria-pressed", String(m === "task"));
    warning.hidden = m !== "task";
  };
  sync(mode);
  query.addEventListener("click", () => { sync("query"); onMode("query"); });
  task.addEventListener("click", () => { sync("task"); onMode("task"); });
  if (me.scope !== "write") {
    task.disabled = true;
    task.title = "Token má jen právo čtení";
  }
  logout.addEventListener("click", onLogout);

  const node = el("header", { class: "bar" }, [
    el("strong", { class: "device", text: me.device }),
    el("div", { class: "segs" }, [query, task]),
    logout,
  ]);
  return { node, warning };
}
