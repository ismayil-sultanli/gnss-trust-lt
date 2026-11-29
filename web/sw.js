/* GNSS Trust LT service worker — RRT rule 2: "assume the network is down".
   App shell & data: network first (always fresh when online), cached copy when offline.
   Cached data responses carry X-GTL-Cached-At so the page can say how old they are.
   Map tiles and CDN libraries: cache first (tiles you have looked at stay available offline). */
const SHELL = "gtl-shell-v8", DATA = "gtl-data-v1", TILES = "gtl-tiles-v2";
const MAX_TILES = 800;
const CDN = [
  "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.css",
  "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.js",
  "https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.min.js",
];
const DATA_FILES = ["hex_grid.geojson", "air_timeseries.json", "ground_stations.geojson", "ground_timeseries.json",
  "ground_events.json", "events.json", "impact.json", "key_sites.geojson", "gpsjam_daily.json", "validation.json", "api/places.json", "footprints.json", "position_check.json"];

self.addEventListener("install", (e) => {
  e.waitUntil((async () => {
    const shell = await caches.open(SHELL);
    await shell.addAll(["./", "index.html", "app.js", "style.css", "manifest.webmanifest", "icon.svg", "devices.js", "i18n.js", "traffic.js", "sim.js"]);
    await Promise.all(CDN.map((u) => fetch(u, { mode: "no-cors" }).then((r) => shell.put(u, r)).catch(() => {})));
    // pre-cache the data so a crew that opened the page once is covered
    await Promise.all(DATA_FILES.map((f) => stampAndCache(new Request(new URL("../data/" + f, self.location).href)).catch(() => {})));
    self.skipWaiting();
  })());
});

self.addEventListener("activate", (e) => e.waitUntil((async () => {
  const keep = new Set([SHELL, DATA, TILES]);
  for (const k of await caches.keys()) if (k.startsWith("gtl-") && !keep.has(k)) await caches.delete(k);
  await self.clients.claim();
})()));

async function stampAndCache(req) {
  const resp = await fetch(req, { cache: "no-cache" });
  if (!resp.ok) return resp;
  const body = await resp.clone().blob();
  const headers = new Headers(resp.headers);
  headers.set("X-GTL-Cached-At", new Date().toISOString());
  const c = await caches.open(DATA);
  await c.put(req.url, new Response(body, { status: resp.status, statusText: resp.statusText, headers }));
  return resp;
}

async function networkFirstData(req) {
  try {
    return await stampAndCache(req);
  } catch (_) {
    const hit = await caches.match(req.url, { cacheName: DATA });
    return hit || new Response("offline and not cached", { status: 504 });
  }
}

async function networkFirstShell(req) {
  try {
    const resp = await fetch(req);
    if (resp.ok) (await caches.open(SHELL)).put(req, resp.clone());
    return resp;
  } catch (_) {
    return (await caches.match(req, { cacheName: SHELL, ignoreSearch: true })) ||
      (req.mode === "navigate" ? caches.match("index.html", { cacheName: SHELL }) : new Response("", { status: 504 }));
  }
}

async function cacheFirst(req, name, limit) {
  const hit = await caches.match(req, { cacheName: name });
  if (hit) return hit;
  try {
    const resp = await fetch(req);
    if (resp.ok || resp.type === "opaque") {
      // never let a failed cache write turn a good response into an error
      const copy = resp.clone();
      caches.open(name).then((c) => c.put(req, copy).then(() => {
        if (limit) c.keys().then((k) => { if (k.length > limit) k.slice(0, k.length - limit).forEach((x) => c.delete(x)); });
      })).catch(() => {});
    }
    return resp;
  } catch (_) {
    return new Response("", { status: 504 });
  }
}

self.addEventListener("fetch", (e) => {
  const req = e.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.pathname.includes("/data/") && /\.(geo)?json$/.test(url.pathname)) e.respondWith(networkFirstData(req));
  else if (url.hostname === "tile.openstreetmap.org") e.respondWith(cacheFirst(req, TILES, MAX_TILES));
  else if (url.hostname === "cdnjs.cloudflare.com" || url.hostname === "fonts.googleapis.com" || url.hostname === "fonts.gstatic.com")
    e.respondWith(cacheFirst(req, SHELL));
  else if (url.origin === self.location.origin) e.respondWith(networkFirstShell(req));
});
