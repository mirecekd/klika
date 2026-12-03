// panel/dev/mock.mjs
// Dependency-free mock of the KLIKA API contract for exercising the panel.
// Usage: node dev/mock.mjs [port]   (serves ./dist, token below)
import http from "node:http";
import { readFile } from "node:fs/promises";
import { extname, join, normalize } from "node:path";
import { fileURLToPath } from "node:url";

const PORT = Number(process.argv[2] || 8690);
const TOKEN = "mock-" + "x".repeat(40); // dev-only mock token, matches no real device
const DIST = join(fileURLToPath(new URL(".", import.meta.url)), "..", "dist");
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".png": "image/png", ".webmanifest": "application/manifest+json" };
const HEADERS = {
  "X-Content-Type-Options": "nosniff",
  "X-Frame-Options": "DENY",
  "Referrer-Policy": "no-referrer",
  "Content-Security-Policy": "default-src 'self'; img-src 'self' data: blob:; connect-src 'self'; frame-ancestors 'none'",
};

const PROJECTS = Array.from({ length: 23 }, (_, i) => ({
  id: "p" + (i + 1),
  name: "Projekt " + (i + 1),
  cwd: "/srv/projects/demo" + (i + 1),
  last_active: "2026-12-03T10:00:00Z",
  active: i % 5 === 0,
  task_ok: i % 3 !== 0,
}));
const threads = new Map();

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const authed = (req) => /(?:^|;\s*)klika_token=([^;]+)/.exec(req.headers.cookie || "")?.[1] === TOKEN
  || req.headers.authorization === "Bearer " + TOKEN;

function json(res, status, body, extra = {}) {
  res.writeHead(status, { ...HEADERS, "Content-Type": "application/json", ...extra });
  res.end(body === undefined ? undefined : JSON.stringify(body));
}
const unauthorized = (res) => json(res, 401, { error: "unauthorized", message: "Unauthorized" });

async function readBody(req) {
  const chunks = [];
  for await (const c of req) chunks.push(c);
  return Buffer.concat(chunks);
}

async function sse(res, thread, text, signal) {
  res.writeHead(200, { ...HEADERS, "Content-Type": "text/event-stream", "Cache-Control": "no-store" });
  const send = (event, data) => res.write(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`);
  send("tool", { name: "search", status: "start" });
  await sleep(300);
  send("tool", { name: "search", status: "end" });
  const answer = `Odpověď (${thread.engine}, ${thread.mode}): **${text}**\n\n- první bod\n- druhý \`kód\`\n\n\`\`\`\n<b>neescapované</b>\n\`\`\``;
  for (const word of answer.split(/(?<= )/)) {
    if (signal.aborted) return res.end();
    send("delta", { text: word });
    await sleep(60);
  }
  if (thread.mode === "task") send("confirm", { id: "c1", summary: "Upravit soubor README.md (+3 / -1 řádků)" });
  send("done", {});
  res.end();
}

async function api(req, res, url) {
  const path = url.pathname;
  if (path === "/v1/login" && req.method === "POST") {
    const body = JSON.parse((await readBody(req)).toString() || "{}");
    if (body.token !== TOKEN) return unauthorized(res);
    // Secure is omitted only because the mock runs on plain http.
    return json(res, 204, undefined, { "Set-Cookie": `klika_token=${TOKEN}; HttpOnly; SameSite=Strict; Path=/; Max-Age=31536000` });
  }
  if (!authed(req)) return unauthorized(res);
  if (path === "/v1/logout" && req.method === "POST") return json(res, 204, undefined, { "Set-Cookie": "klika_token=; HttpOnly; Path=/; Max-Age=0" });
  if (path === "/v1/me") return json(res, 200, { device: "phone", scope: "write" });
  if (path === "/v1/projects") {
    const start = Number(url.searchParams.get("cursor") || 0);
    const items = PROJECTS.slice(start, start + 10);
    return json(res, 200, { items, next_cursor: start + 10 < PROJECTS.length ? String(start + 10) : null });
  }
  if (path === "/v1/threads" && req.method === "POST") {
    const body = JSON.parse((await readBody(req)).toString());
    const id = "t" + (threads.size + 1);
    threads.set(id, { id, ...body, messages: [] });
    return json(res, 200, { id });
  }
  if (path === "/v1/remember" && req.method === "POST") { await readBody(req); return json(res, 204); }
  const m = /^\/v1\/threads\/([^/]+)(?:\/(messages|abort|files|confirm))?$/.exec(path);
  if (m) {
    const thread = threads.get(m[1]);
    if (!thread) return json(res, 404, { error: "not_found", message: "Vlákno neexistuje" });
    if (!m[2]) return json(res, 200, thread);
    if (m[2] === "abort") return json(res, 204);
    if (m[2] === "confirm") { await readBody(req); return json(res, 200, { ok: true }); }
    if (m[2] === "files") {
      const raw = await readBody(req);
      return json(res, 200, { file_id: "f" + Date.now(), name: "soubor.bin", size: raw.length, mime: "application/octet-stream" });
    }
    if (m[2] === "messages") {
      if (thread.engine !== "fast") return json(res, 501, { error: "not_implemented", message: "Engine není hotový" });
      const body = JSON.parse((await readBody(req)).toString());
      const ctl = new AbortController();
      res.on("close", () => ctl.abort());
      return sse(res, thread, body.text, ctl.signal);
    }
  }
  return json(res, 404, { error: "not_found", message: "Not found" });
}

async function serveStatic(req, res, url) {
  let rel = normalize(decodeURIComponent(url.pathname)).replace(/^([/\\])+/, "");
  if (rel === "" ) rel = "index.html";
  if (rel.includes("..")) return unauthorized(res);
  try {
    const data = await readFile(join(DIST, rel));
    res.writeHead(200, { ...HEADERS, "Content-Type": TYPES[extname(rel)] || "application/octet-stream" });
    res.end(data);
  } catch {
    json(res, 404, { error: "not_found", message: "Not found" });
  }
}

http.createServer(async (req, res) => {
  try {
    const url = new URL(req.url, "http://localhost");
    if (url.pathname === "/healthz") return json(res, 200, { ok: true, version: "mock" });
    if (url.pathname === "/login" && req.method === "GET") {
      if (url.searchParams.get("t") !== TOKEN) return unauthorized(res);
      res.writeHead(303, { ...HEADERS, Location: "/", "Cache-Control": "no-store", "Set-Cookie": `klika_token=${TOKEN}; HttpOnly; SameSite=Strict; Path=/` });
      return res.end();
    }
    if (url.pathname.startsWith("/v1/")) return await api(req, res, url);
    // The login screen itself needs the shell files, so static assets are open in the mock only for the shell.
    return await serveStatic(req, res, url);
  } catch {
    json(res, 500, { error: "internal", message: "Mock error" });
  }
}).listen(PORT, "127.0.0.1", () => console.log(`mock listening on http://127.0.0.1:${PORT}  token: ${TOKEN}`));
