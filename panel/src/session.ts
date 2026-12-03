// panel/src/session.ts
// Conversation settings and the lazily created server thread.
import { apiJson } from "./api";
import type { Engine, Mode, Project, UploadedFile } from "./types";

export class Session {
  engine: Engine = "fast";
  mode: Mode = "query";
  project: Project | null = null;
  selection = "";
  threadId: string | null = null;
  files: UploadedFile[] = [];
  private creating: Promise<string> | null = null;

  /** Called after the thread was dropped because a setting changed. */
  onReset: (hadThread: boolean) => void = () => {};

  /** Any change of engine, mode, project or selection starts a new thread on next use. */
  reset(): void {
    const had = this.threadId !== null;
    this.threadId = null;
    this.creating = null;
    this.files = [];
    this.onReset(had);
  }

  ensureThread(): Promise<string> {
    if (this.threadId) return Promise.resolve(this.threadId);
    if (!this.creating) {
      const pending = apiJson<{ id: string }>("/v1/threads", {
        json: {
          engine: this.engine,
          mode: this.mode,
          project_id: this.project?.id ?? null,
          selection: this.selection.trim() ? this.selection : null,
        },
      }).then(
        (t) => {
          if (this.creating === pending) this.threadId = t.id;
          return t.id;
        },
        (e: unknown) => {
          if (this.creating === pending) this.creating = null;
          throw e;
        },
      );
      this.creating = pending;
    }
    return this.creating;
  }
}
