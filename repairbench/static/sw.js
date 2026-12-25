// RepairBench's service worker: lets saved guides open on a phone with no signal.
// It only works on a secure address (the https Tailscale one, or localhost on the workbench computer).
//
// - The pages and their scripts load from the workbench computer as usual. Each time they do, a copy is kept, so
//   they still open when the computer can't be reached.
// - A guide saved for offline (see offline.js) is kept with all its photos. Those open from the copy, and the copy
//   is refreshed whenever the guide opens while the computer can be reached.
// - Search, Setup and everything else always ask the workbench computer.
const SHELL = "rb-shell-v2", OFFLINE = "rb-offline";
const PAGES = ["/", "/guide", "/back", "/write", "/parts", "/log"];
const FILES = ["common.js", "style.css", "zoom.js", "kid.js", "kid.css", "offline.js", "awake.js", "mine.js", "voice.js", "ask.js",
  "manifest.webmanifest", "icon-192.png", "icon-512.png"].map(f => "/static/" + f);
const SHELL_PATHS = new Set([...PAGES, ...FILES]);
const WAIT_MS = 7000;

self.addEventListener("install", e => {
  e.waitUntil(caches.open(SHELL).then(c => Promise.all([...PAGES, ...FILES].map(u => c.add(u).catch(() => {})))).then(() => self.skipWaiting()));
});
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(k => k.startsWith("rb-shell") && k !== SHELL).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});

// The network, but give up after WAIT_MS (a phone with a weak signal can hang for a long time). The answer still
// refreshes the copy when it does come in.
function network(req, keep) {
  const got = fetch(req).then(r => { if (r.ok && keep) keep(r.clone()); return r; });
  return Promise.race([got, new Promise((_, no) => setTimeout(() => no(new Error("slow")), WAIT_MS))]);
}

async function shell(req, pathname) {
  const c = await caches.open(SHELL);
  const key = PAGES.includes(pathname) ? pathname : req;       // every guide uses the same page
  try { return await network(req, r => c.put(key, r)); }
  catch (e) {
    const hit = await c.match(key, {ignoreSearch: true});
    if (hit) return hit;
    throw e;
  }
}

async function guide(req) {
  const c = await caches.open(OFFLINE);
  const kept = await c.match(req);
  try { return await network(req, kept ? r => c.put(req, r) : null); }
  catch (e) {
    if (kept) return kept;
    return new Response(JSON.stringify({error: "You're offline, and this guide isn't saved on this phone. Save a guide while " +
      "you can reach the workbench computer and it opens anywhere."}), {status: 503, headers: {"Content-Type": "application/json"}});
  }
}

async function photo(req) {
  const c = await caches.open(OFFLINE);
  return (await c.match(req)) || fetch(req);
}

self.addEventListener("fetch", e => {
  const req = e.request, u = new URL(req.url);
  if (req.method !== "GET" || u.origin !== self.location.origin) return;
  if (u.pathname.startsWith("/zim/")) return e.respondWith(photo(req));
  if (u.pathname === "/api/guide") return e.respondWith(guide(req));
  if (SHELL_PATHS.has(u.pathname)) return e.respondWith(shell(req, u.pathname));
});
