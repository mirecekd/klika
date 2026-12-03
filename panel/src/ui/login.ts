// panel/src/ui/login.ts
import { ApiError, apiJson } from "../api";
import { clear, el } from "../dom";

/** Renders the login screen; calls onSuccess after the server set the cookie. */
export function renderLogin(root: HTMLElement, onSuccess: () => void): void {
  clear(root);
  const input = el("input", { type: "password", id: "token", placeholder: "Přístupový token" });
  input.autocomplete = "off";
  input.spellcheck = false;
  const error = el("p", { class: "error" });
  error.setAttribute("role", "alert");
  const button = el("button", { type: "submit", class: "btn primary", text: "Přihlásit" });
  const form = el("form", { class: "login" }, [
    el("h1", { text: "KLIKA" }),
    el("label", { text: "Token zařízení" }),
    input,
    button,
    error,
  ]);
  form.addEventListener("submit", (ev) => {
    ev.preventDefault();
    void submit();
  });

  async function submit(): Promise<void> {
    const token = input.value.trim();
    if (!token) return;
    button.disabled = true;
    error.textContent = "";
    try {
      await apiJson<void>("/v1/login", { method: "POST", json: { token }, handleUnauthorized: false });
      input.value = "";
      onSuccess();
    } catch (e) {
      error.textContent = loginErrorText(e);
      button.disabled = false;
    }
  }

  root.append(el("main", { class: "center" }, [form]));
  input.focus();
}

function loginErrorText(e: unknown): string {
  if (e instanceof ApiError) {
    if (e.status === 401) return "Neplatný token.";
    if (e.status === 429) return "Příliš mnoho pokusů. Zkuste to později.";
  }
  return "Přihlášení se nezdařilo.";
}
