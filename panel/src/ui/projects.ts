// panel/src/ui/projects.ts
import { apiJson } from "../api";
import { clear, el } from "../dom";
import type { Mode, Project, ProjectPage } from "../types";

export interface ProjectPicker {
  node: HTMLElement;
  /** Re-renders the list after the mode changed (task_ok restrictions). */
  refresh(): void;
}

export function createProjectPicker(
  getMode: () => Mode,
  getSelected: () => Project | null,
  onSelect: (p: Project | null) => void,
): ProjectPicker {
  let items: Project[] = [];
  let nextCursor: string | null = null;
  let loading = false;
  let loadedOnce = false;
  let failed = false;

  const summary = el("summary", { text: "Projekt: bez projektu" });
  const search = el("input", { type: "search", placeholder: "Hledat projekt" });
  const list = el("ul", { class: "plist" });
  const more = el("button", { type: "button", class: "btn", text: "Další" });
  const body = el("div", { class: "pbody" }, [search, list, more]);
  const node = el("details", { class: "picker" }, [summary, body]);

  async function load(): Promise<void> {
    if (loading) return;
    loading = true;
    failed = false;
    render();
    try {
      const qs = nextCursor ? "?cursor=" + encodeURIComponent(nextCursor) : "";
      const page = await apiJson<ProjectPage>("/v1/projects" + qs);
      items = items.concat(page.items);
      nextCursor = page.next_cursor;
      loadedOnce = true;
    } catch {
      failed = true;
    } finally {
      loading = false;
      render();
    }
  }

  function row(p: Project | null): HTMLElement {
    const mode = getMode();
    const disabled = p !== null && mode === "task" && !p.task_ok;
    const name = p ? p.name : "Bez projektu";
    const btn = el("button", { type: "button", class: "prow", text: name }, [
      p && p.active ? el("span", { class: "tag", text: "aktivní" }) : null,
      disabled ? el("span", { class: "tag off", text: "bez úkolů" }) : null,
    ]);
    btn.disabled = disabled;
    const sel = getSelected();
    btn.setAttribute("aria-pressed", String((sel?.id ?? null) === (p?.id ?? null)));
    if (p) btn.title = p.cwd;
    btn.addEventListener("click", () => {
      onSelect(p);
      node.open = false;
    });
    return el("li", {}, [btn]);
  }

  function render(): void {
    const sel = getSelected();
    summary.textContent = "Projekt: " + (sel ? sel.name : "bez projektu");
    const q = search.value.trim().toLowerCase();
    clear(list);
    list.append(row(null));
    for (const p of items) {
      if (q && !p.name.toLowerCase().includes(q)) continue;
      list.append(row(p));
    }
    if (failed) list.append(el("li", { class: "muted", text: "Projekty se nepodařilo načíst." }));
    more.hidden = nextCursor === null;
    more.disabled = loading;
  }

  node.addEventListener("toggle", () => {
    if (node.open && !loadedOnce && !loading) void load();
  });
  search.addEventListener("input", render);
  more.addEventListener("click", () => void load());
  render();
  return { node, refresh: render };
}
