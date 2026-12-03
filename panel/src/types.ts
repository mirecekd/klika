// panel/src/types.ts
export type Engine = "fast" | "pi" | "hermes";
export type Mode = "query" | "task";

export interface Me {
  device: string;
  scope: "read" | "write";
}

export interface Project {
  id: string;
  name: string;
  cwd: string;
  last_active: string | null;
  active: boolean;
  task_ok: boolean;
}

export interface ProjectPage {
  items: Project[];
  next_cursor: string | null;
}

export interface UploadedFile {
  file_id: string;
  name: string;
  size: number;
  mime: string;
}
