// Offline cache. Bump VERSION to invalidate old caches on the next activate.
const VERSION = "v2";
const PAGES = `pages-${VERSION}`;
const ASSETS = `assets-${VERSION}`;
const KEEP = [PAGES, ASSETS];

self.addEventListener("install", () => self.skipWaiting());

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => !KEEP.includes(k)).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

// Outage pages are HTTP 200 with the error state; they carry this marker and
// must never replace the last good cached copy.
// Matches only the rendered HTML attribute, not flight-payload mentions of the key.
const ERROR_MARKER = /data-load-error="true"/;

async function cacheIfGood(cacheName, request, response) {
  if (!response.ok) return;
  const copy = response.clone();
  if (copy.headers.get("content-type")?.includes("text/html")) {
    const body = await copy.clone().text();
    if (ERROR_MARKER.test(body)) return;
  }
  const cache = await caches.open(cacheName);
  await cache.put(request, copy);
}

function cacheInBackground(event, cacheName, request, response) {
  event.waitUntil(cacheIfGood(cacheName, request, response).catch(() => {}));
}

async function networkFirst(event) {
  const { request } = event;
  let res;
  try {
    res = await fetch(request);
  } catch (err) {
    const cached = await (await caches.open(PAGES)).match(request);
    if (cached) return cached;
    throw err;
  }
  cacheInBackground(event, PAGES, request, res);
  return res;
}

async function cacheFirst(event) {
  const { request } = event;
  const cached = await (await caches.open(ASSETS)).match(request);
  if (cached) return cached;
  const res = await fetch(request);
  cacheInBackground(event, ASSETS, request, res);
  return res;
}

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  if (request.mode === "navigate") {
    event.respondWith(networkFirst(event));
  } else if (url.pathname.startsWith("/_next/static/") || /^\/(logos|brand)\//.test(url.pathname)) {
    event.respondWith(cacheFirst(event));
  }
});
