// panel/src/ui/composer.ts
import { el } from "../dom";
import { icon } from "../icons";
import type { Attachments } from "./attach";
import type { Chat } from "./chat";

export function createComposer(chat: Chat, attach: Attachments): HTMLElement {
  const input = el("textarea", { placeholder: "Napište zprávu" });
  input.rows = 2;
  const sendBtn = el("button", { type: "button", class: "icon-btn primary", title: "Odeslat" }, [icon("send")]);
  sendBtn.setAttribute("aria-label", "Odeslat");
  const stopBtn = el("button", { type: "button", class: "icon-btn danger", title: "Zastavit" }, [icon("stop")]);
  stopBtn.setAttribute("aria-label", "Zastavit");
  stopBtn.hidden = true;

  const submit = (): void => {
    const text = input.value.trim();
    if (!text || chat.isBusy()) return;
    input.value = "";
    void chat.send(text).then(attach.render);
    attach.render();
  };
  sendBtn.addEventListener("click", submit);
  stopBtn.addEventListener("click", () => chat.abort());
  input.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter" && ev.ctrlKey) {
      ev.preventDefault();
      submit();
    }
  });
  chat.onBusyChange = (busy) => {
    sendBtn.hidden = busy;
    stopBtn.hidden = !busy;
  };

  const node = el("div", { class: "composer" }, [
    attach.chips,
    el("div", { class: "row" }, [attach.buttons, input, sendBtn, stopBtn]),
  ]);
  attach.bind(node);
  return node;
}
