// panel/src/ui/attach.ts
import { apiJson } from "../api";
import { clear, el } from "../dom";
import { icon } from "../icons";
import type { Session } from "../session";
import type { UploadedFile } from "../types";

export interface Attachments {
  /** Buttons for the composer toolbar. */
  buttons: HTMLElement;
  /** Chip row listing pending files. */
  chips: HTMLElement;
  /** Wires drop and paste on the given element. */
  bind(target: HTMLElement): void;
  render(): void;
}

export function createAttachments(session: Session, onError: (msg: string) => void): Attachments {
  const chips = el("div", { class: "chips" });
  let uploading = 0;

  const fileInput = el("input", { type: "file" });
  fileInput.multiple = true;
  fileInput.hidden = true;
  const cameraInput = el("input", { type: "file" });
  cameraInput.accept = "image/*";
  cameraInput.setAttribute("capture", "environment");
  cameraInput.hidden = true;

  const fileBtn = el("button", { type: "button", class: "icon-btn", title: "Přiložit soubor" }, [icon("clip")]);
  const camBtn = el("button", { type: "button", class: "icon-btn", title: "Vyfotit" }, [icon("camera")]);
  fileBtn.setAttribute("aria-label", "Přiložit soubor");
  camBtn.setAttribute("aria-label", "Vyfotit");
  fileBtn.addEventListener("click", () => fileInput.click());
  camBtn.addEventListener("click", () => cameraInput.click());
  for (const input of [fileInput, cameraInput]) {
    input.addEventListener("change", () => {
      void upload(Array.from(input.files ?? []));
      input.value = "";
    });
  }

  async function upload(files: File[]): Promise<void> {
    if (files.length === 0) return;
    uploading += files.length;
    render();
    try {
      const threadId = await session.ensureThread();
      for (const file of files) {
        const form = new FormData();
        form.append("file", file, file.name);
        try {
          const up = await apiJson<UploadedFile>(`/v1/threads/${encodeURIComponent(threadId)}/files`, { method: "POST", body: form });
          // The thread may have been reset while uploading.
          if (session.threadId === threadId) session.files.push(up);
        } catch {
          onError(`Soubor ${file.name} se nepodařilo nahrát.`);
        } finally {
          uploading -= 1;
          render();
        }
      }
    } catch {
      uploading = 0;
      onError("Vlákno se nepodařilo vytvořit.");
      render();
    }
  }

  function render(): void {
    clear(chips);
    for (const f of session.files) {
      const rm = el("button", { type: "button", class: "chip-x", title: "Odebrat" }, [icon("x")]);
      rm.setAttribute("aria-label", "Odebrat " + f.name);
      rm.addEventListener("click", () => {
        session.files = session.files.filter((x) => x.file_id !== f.file_id);
        render();
      });
      chips.append(el("span", { class: "chip" }, [el("span", { text: f.name }), rm]));
    }
    if (uploading > 0) chips.append(el("span", { class: "chip muted", text: "Nahrávám: " + uploading }));
    chips.hidden = chips.childElementCount === 0;
  }

  function bind(target: HTMLElement): void {
    target.addEventListener("dragover", (ev) => {
      if (ev.dataTransfer?.types.includes("Files")) {
        ev.preventDefault();
        target.classList.add("drop");
      }
    });
    target.addEventListener("dragleave", () => target.classList.remove("drop"));
    target.addEventListener("drop", (ev) => {
      ev.preventDefault();
      target.classList.remove("drop");
      void upload(Array.from(ev.dataTransfer?.files ?? []));
    });
    target.addEventListener("paste", (ev) => {
      const files = Array.from(ev.clipboardData?.files ?? []);
      if (files.length === 0) return;
      ev.preventDefault();
      void upload(files);
    });
  }

  render();
  return { buttons: el("div", { class: "tools" }, [fileBtn, camBtn, fileInput, cameraInput]), chips, bind, render };
}
