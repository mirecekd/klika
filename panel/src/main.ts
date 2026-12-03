// panel/src/main.ts
import "./style.css";
import { ApiError, apiJson, setUnauthorizedHandler } from "./api";
import { registerServiceWorker } from "./pwa";
import { renderLogin } from "./ui/login";
import { renderPanel } from "./ui/panel";
import type { Me } from "./types";

const root = document.getElementById("app") as HTMLElement;

function showLogin(): void {
  renderLogin(root, () => void start());
}

async function start(): Promise<void> {
  try {
    const me = await apiJson<Me>("/v1/me", { handleUnauthorized: false });
    renderPanel(root, me, showLogin);
  } catch (e) {
    if (e instanceof ApiError && e.status === 401) showLogin();
    else root.textContent = "Server není dostupný.";
  }
}

// Any 401 after startup returns the user to the login screen.
setUnauthorizedHandler(showLogin);
void start();
registerServiceWorker();
