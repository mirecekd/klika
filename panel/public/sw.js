// panel/public/sw.js
// Caches only the static shell. API (/v1/*), login and every non-GET request
// always go to the network and are never stored.
const CACHE = "klika-shell-v1";

self.addEventListener("install", () => self.skipWaiting());

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

function isShellRequest(request) {
  if (request.method !== "GET") return false;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return false;
  return !url.pathname.startsWith("/v1/") && !url.pathname.startsWith("/login");
}

async function store(request, response) {
  if (!response.ok || response.type !== "basic") return;
  const url = new URL(request.url);
  url.search = "";
  const cache = await caches.open(CACHE);
  await cache.put(url.href, response.clone());
}

async function lookup(request) {
  const url = new URL(request.url);
  url.search = "";
  return caches.match(url.href);
}

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (!isShellRequest(request)) return;
  event.respondWith(
    fetch(request)
      .then((response) => {
        event.waitUntil(store(request, response));
        return response;
      })
      .catch(async () => (await lookup(request)) || Response.error()),
  );
});
