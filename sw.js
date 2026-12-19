// Spieleregal – Offline-Speicher
const VERSION = "v4";
const SHELL = "shell-" + VERSION, COVERS = "covers-v2";
const SHELL_FILES = ["./", "index.html", "manifest.webmanifest", "data/games.json", "icons/icon-192.png", "icons/icon-512.png"];

self.addEventListener("install", e => {
  e.waitUntil(caches.open(SHELL).then(c => c.addAll(SHELL_FILES)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(k => k !== SHELL && k !== COVERS).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});
// Nach dem ersten Laden alle Cover im Hintergrund vorhalten
self.addEventListener("message", e => {
  if (e.data && e.data.type === "precache-covers") {
    caches.open(COVERS).then(async c => {
      for (const u of e.data.urls) { if (!(await c.match(u))) { try { await c.add(u); } catch (_) {} } }
    });
  }
});
self.addEventListener("fetch", e => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET") return;
  // Spieldaten und Seite: erst Netz (aktuell), sonst Offline-Kopie
  if (url.origin === location.origin && (url.pathname.endsWith("/games.json") || e.request.mode === "navigate" || url.pathname.endsWith("/index.html"))) {
    e.respondWith(fetch(e.request).then(r => { const cp = r.clone(); caches.open(SHELL).then(c => c.put(e.request, cp)); return r; })
      .catch(() => caches.match(e.request, {ignoreSearch: true}).then(r => r || caches.match("index.html"))));
    return;
  }
  // Cover: sofort aus dem Offline-Speicher, im Hintergrund aktualisieren (ausgetauschte Cover kommen so nach)
  if (url.origin === location.origin && url.pathname.includes("/covers/")) {
    e.respondWith(caches.open(COVERS).then(async c => {
      const cached = await c.match(e.request);
      const net = fetch(e.request, {cache: "no-cache"}).then(resp => { if (resp.ok) c.put(e.request, resp.clone()); return resp; }).catch(() => cached);
      if (cached) { e.waitUntil(net); return cached; }
      return net;
    }));
    return;
  }
  // übrige eigene Dateien (Icons usw.): erst Offline-Speicher, sonst Netz
  if (url.origin === location.origin) {
    e.respondWith(caches.match(e.request).then(r => r || fetch(e.request)));
  }
});
