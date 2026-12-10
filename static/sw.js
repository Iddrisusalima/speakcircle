/*
 * SpeakCircle service worker: a small script the browser runs in the background.
 *
 * Strategy: network first, cache as a backup.
 *   - Online: always fetch fresh files (so updates show up at once).
 *   - Offline: show the last saved copy of the page, CSS, JS and icons instead of an error.
 * API answers (/api/...) are never cached: rooms must always be live.
 */

const CACHE = "speakcircle-v1";
const SHELL = [
  "/",
  "/static/style.css",
  "/static/app.js",
  "/static/icons/mark.svg",
  "/static/icons/icon-192.png",
];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(SHELL)));
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  // Delete caches from older versions
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((key) => key !== CACHE).map((key) => caches.delete(key)))),
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET" || url.origin !== location.origin || url.pathname.startsWith("/api/")) {
    return; // let the browser handle it normally
  }

  event.respondWith(
    fetch(event.request)
      .then((response) => {
        const copy = response.clone();
        caches.open(CACHE).then((cache) => cache.put(event.request, copy));
        return response;
      })
      .catch(() => caches.match(event.request).then((saved) => saved || caches.match("/"))),
  );
});
