// sw.js - what stands in for the workbench computer on the phone.
//
// The pages are the same ones the computer version uses, and they still ask for "api/search", "api/guide" and
// "zim/<page or photo>". Here this script answers those itself, out of the guides file kept on the phone, so nothing
// goes to a computer or the internet. It also keeps the app's own files, so RepairBench opens with no signal.
"use strict";
importScripts("fzstd.js", "zim.js", "words.js", "guides.js", "mybench.js");
const VERSION = "1.5.0", BUILD = "4a09fe5f6530", FILES = ["back.html","fzstd.js","getguides.js","guide.html","guides.js","index.html","log.html","mybench.js","parts.html","setup.html","static/ask.js","static/awake.js","static/common.js","static/icon-192.png","static/icon-512.png","static/kid.css","static/kid.js","static/manifest.webmanifest","static/mine.js","static/offline.js","static/style.css","static/voice.js","static/zoom.js","words.js","write.html","zim.js"], ALIASES = [["\\bps([1-5])\\b","PlayStation $1"],["\\bps vita\\b","PlayStation Vita"],["\\bxsx\\b","Xbox Series X"],["\\bxss\\b","Xbox Series S"],["\\bmbp\\b","MacBook Pro"],["\\bmba\\b","MacBook Air"],["\\bjoycon\\b","Joy-Con"],["\\bjoy cons?\\b","Joy-Con"],["\\bdualsense\\b","DualSense"],["\\bstick drift\\b","joystick"]];
const BASE = new URL(self.registration.scope).pathname, FOLDER = "repairbench";
const LIST = "https://download.kiwix.org/zim/ifixit/", CHECK_EVERY = 30 * 24 * 3600 * 1000;
const CREDIT = "Repair guides from iFixit (ifixit.com), shared under CC BY-NC-SA 3.0. Offline copy made by Kiwix.";

// -- the app's own files. They're in the database and not in the browser's cache store, because other apps on the
// same github.io address share that store and may tidy it. --
self.addEventListener("install", e => e.waitUntil((async () => {
  const got = await Promise.all(FILES.map(async f => {
    const r = await fetch(f, {cache: "reload"});
    if (!r.ok) throw new Error(f + " " + r.status);
    return [f, {type: r.headers.get("Content-Type") || "", body: await r.arrayBuffer(), build: BUILD}];
  }));
  await MyBench.tx("shell", "readwrite", s => { for (const [f, x] of got) s.put(x, BUILD + "/" + f); });
  await self.skipWaiting();
})()));
self.addEventListener("activate", e => e.waitUntil((async () => {
  await MyBench.tx("shell", "readwrite", s => { const r = s.getAllKeys(); r.onsuccess = () => { for (const k of r.result) if (!k.startsWith(BUILD + "/")) s.delete(k); }; });
  await self.clients.claim();
})()));
self.addEventListener("message", e => {
  if (e.data === "claim") e.waitUntil(self.clients.claim());
  if (e.data === "guides-changed") { library = null; }
});

const shellKept = new Map();
async function shell(name, req) {
  let f = shellKept.get(name);
  if (!f) { f = await MyBench.get(BUILD + "/" + name, "shell").catch(() => null); if (f) shellKept.set(name, f); }
  return f ? new Response(f.body, {headers: {"Content-Type": f.type}}) : fetch(req);
}

// -- the guides file --
let library = null;
class Library {
  static async open() {
    const rec = await MyBench.get("guides");
    if (!rec) return null;
    const dir = await (await navigator.storage.getDirectory()).getDirectoryHandle(FOLDER), file = await (await dir.getFileHandle(rec.name)).getFile();
    const l = new Library(); l.rec = rec;
    l.zim = await Zim.open(async (o, n) => new Uint8Array(await file.slice(o, o + n).arrayBuffer()), file.size);
    l.guides = new Map(); l.index = {};
    const list = await l.zim.find("listing/titleOrdered/v1", "X"), at = list && await l.zim.place(list);
    l.articles = at ? at.len / 4 : l.zim.count;
    return l;
  }
  words(name) {                                 // "title" or "fulltext": the word indexes inside the file
    if (!this.index[name]) this.index[name] = (async () => {
      const e = await this.zim.find(name + "/xapian", "X"), p = e && await this.zim.place(e);
      return p ? Words.open((o, n) => this.zim.read(p.off + o, Math.min(n, p.len - o))) : null;
    })().catch(() => null);
    return this.index[name];
  }
  async guide(path) {
    path = path.replace(/^\/+/, "");
    if (!Guides.isGuide(path)) return null;
    if (this.guides.has(path)) return this.guides.get(path);
    const got = await this.zim.get(path);
    if (!got || !got.mime.includes("html")) return null;
    const g = Guides.parse(new TextDecoder().decode(got.bytes), got.path);
    this.guides.set(path, g);
    if (this.guides.size > 200) this.guides.delete(this.guides.keys().next().value);
    return g;
  }
  async titleOf(path) { const e = await this.zim.find(path); return e ? e.title : ""; }

  // The same steps as the computer's library.py: titles first, then words inside the steps, then the best titles on top.
  async paths(query, limit) {
    const [titles, full] = await Promise.all([this.words("title"), this.words("fulltext")]), useful = p => Guides.isGuide(p) || p.startsWith("Device/");
    const [a, b] = await Promise.all([titles ? titles.search(query, limit * 3, true, useful) : [], full ? full.search(query, limit * 3, false, useful) : []]);
    return [...new Set([...a, ...b])];
  }
  async search(query, limit) {
    query = (String(query || "").match(/[\p{L}\p{N}_'+.-]+/gu) || []).join(" ").slice(0, 200);
    if (!query) return [];
    const more = expand(query), words = query.toLowerCase().split(" ");
    if (more !== query) words.push(...more.toLowerCase().split(/\s+/));
    const found = [...new Set([...(more !== query ? await this.paths(more, limit) : []), ...await this.paths(query, limit)])];
    const title = new Map(await Promise.all(found.map(async p => [p, await this.titleOf(p).catch(() => "")])));
    const score = p => { const t = (title.get(p) || p).toLowerCase(); return words.filter(w => t.includes(w)).length; };
    const guides = found.filter(Guides.isGuide).map((p, i) => ({p, i, s: score(p)})).sort((a, b) => b.s - a.s || a.i - b.i).slice(0, limit).map(x => x.p);
    const out = await Promise.all(guides.map(async p => {
      const r = {path: p, kind: p.startsWith("Teardown/") ? "teardown" : "guide", title: title.get(p) || p.split("/")[1].replace(/\+/g, " "), ifixit_url: Guides.ifixitUrl(p)};
      try {
        const g = await this.guide(p), c = [...g.introduction];
        Object.assign(r, {difficulty: g.difficulty, time_required: g.time_required, steps: g.steps.length, image: g.image, summary: c.length > 220 ? c.slice(0, 220).join("") + "..." : g.introduction});
      } catch (e) {}
      return r;
    }));
    for (const p of found.filter(x => x.startsWith("Device/")).slice(0, Math.max(3, Math.floor(limit / 4)))) out.push({path: p, kind: "device", title: title.get(p) || p.slice(7)});
    return out;
  }
}
function expand(q) { for (const [p, r] of ALIASES) q = q.replace(new RegExp(p, "gi"), r); return q; }
let loadError = "";
function lib() {
  if (!library) {
    const p = Library.open().then(l => { loadError = ""; if (!l && library === p) library = null; return l; }, e => { if (library === p) library = null; loadError = "The guides on this phone couldn't be opened: " + e.message; return null; });
    library = p;
  }
  return library;
}

// -- newer guides: looks at Kiwix's list about once a month, never downloads by itself --
async function checkNewer(force) {
  const was = await MyBench.get("newest") || {};
  if (!force && Date.now() - (was.checked || 0) < CHECK_EVERY) return was;
  const r = await fetch(LIST, {cache: "no-store"}); if (!r.ok) throw new Error("Kiwix answered " + r.status);
  const names = [...(await r.text()).matchAll(/ifixit_en_all_(\d{4}-\d\d)\.zim/g)].map(m => m[1]).sort(), newest = names.pop();
  const now = {checked: Date.now(), version: newest || was.version || ""};
  await MyBench.set("newest", now);
  return now;
}
const versionOf = name => (/_(\d{4}-\d\d)\.zim$/.exec(name || "") || [])[1] || "";
async function status(e) {
  const l = await lib(), newest = await MyBench.get("newest") || {}, have = l ? l.rec.version || versionOf(l.rec.name) : "";
  if (l && navigator.onLine) e.waitUntil(checkNewer(false).catch(() => {}));
  return {version: VERSION, libzim_installed: true, ready: !!l, load_error: loadError, credit: CREDIT, photo: {linked: false}, backup: {}, older_files: [], this_computer: false, phone: true,
    file: l && {file: l.rec.name, size_bytes: l.zim.size, articles: l.articles, date: have},
    update: {have, newest: newest.version || "", newer_available: !!(have && newest.version > have), last_check: (newest.checked || 0) / 1000}};
}

// -- answers --
const json = (x, code = 200) => new Response(JSON.stringify(x), {status: code, headers: {"Content-Type": "application/json", "Cache-Control": "no-store"}});
const NO_GUIDES = () => json({error: loadError || "No guides on this phone yet. Open Setup to get them."}, 503);
async function api(e, route, q) {
  const req = e.request;
  if (req.method === "POST") {
    const body = await req.json().catch(() => ({}));
    if (route === "bench") return json({took: await MyBench.put(body.items)});
    if (route === "bench-photo") return json({kept: await MyBench.savePicture(body.id, body.image)});
    if (route === "own") return json(await MyBench.ownSave(body.guide, body.path || "", body.was || 0));
    if (route === "own-delete") { await MyBench.ownDelete(body.path); return json({ok: true}); }
    if (route === "check-update") { try { await checkNewer(true); } catch (x) { return json({error: "Couldn't reach Kiwix to check. Is the phone online?"}); } return json((await status(e)).update); }
    return json({error: "That needs the workbench computer."}, 404);
  }
  if (route === "status") return json(await status(e));
  if (route === "bench") return json(await MyBench.everything());
  if (route === "own") return json({guides: await MyBench.ownCards()});
  if (route === "bench-photo") return picture(q.get("id"));
  if (route === "search") {
    const query = q.get("q") || "", limit = Math.max(1, Math.min(50, parseInt(q.get("limit") || "20", 10) || 20)), mine = await MyBench.ownSearch(query, expand(query), limit), l = await lib();
    if (!l && !mine.length) return NO_GUIDES();
    const rest = l ? await l.search(query, limit) : [];
    return json({query, results: [...mine, ...rest.filter(r => r.kind !== "device").slice(0, limit - mine.length), ...rest.filter(r => r.kind === "device")], credit: CREDIT});
  }
  if (route === "guide") {
    const path = q.get("path") || "";
    if (MyBench.isOwn(path)) { const g = await MyBench.ownGuide(path); return g ? json({...g, kid: Guides.annotate(g), credit: MyBench.CREDIT}) : json({error: "That guide of yours isn't here any more."}, 404); }
    const l = await lib(); if (!l) return NO_GUIDES();
    const g = await l.guide(path);
    return g ? json({...g, kid: Guides.annotate(g), credit: CREDIT}) : json({error: "That guide isn't in the guides on this phone."}, 404);
  }
  return json({error: "not found"}, 404);
}
async function picture(id) {
  const p = await MyBench.picture(id);
  return p ? new Response(p, {headers: {"Content-Type": "image/jpeg"}}) : json({error: "That photo isn't on this phone."}, 404);
}

const LINK = 'style="color:#fff;text-decoration:none;padding:8px 12px;border-radius:10px;background:rgba(255,255,255,.08)"';
const esc = s => s.replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
const zimUrl = p => BASE + "zim/" + p.split("/").map(encodeURIComponent).join("/");
async function page(path) {
  if (path.startsWith("Own-photo/")) return picture(MyBench.photoId(path));
  const l = await lib(), sorry = (text, code) => new Response(text, {status: code, headers: {"Content-Type": "text/plain; charset=utf-8"}});
  if (!l) return sorry("No guides on this phone yet.", 503);
  const got = await l.zim.get(path);
  if (!got) return sorry("That page isn't in the guides on this phone.", 404);
  if (got.path !== path.replace(/^\/+/, "")) return Response.redirect(new URL(zimUrl(got.path), self.registration.scope).href, 302);
  if (!got.mime.includes("html")) return new Response(got.bytes, {headers: {"Content-Type": got.mime, "Cache-Control": "max-age=86400"}});
  const more = Guides.isGuide(got.path) ? `<a href="${BASE}guide.html?path=${encodeURIComponent(got.path)}" ${LINK}>Step view</a><a href="${esc(Guides.ifixitUrl(got.path))}" target="_blank" rel="noopener" ${LINK}>On iFixit</a>` : "";
  const bar = `<div style="position:sticky;top:0;z-index:99999;background:#0f172a;color:#e5e7eb;font:600 15px system-ui,sans-serif;padding:8px 12px;display:flex;gap:8px;align-items:center;flex-wrap:wrap;box-shadow:0 2px 10px rgba(0,0,0,.2)"><a href="${BASE}" ${LINK}>&#8592; RepairBench search</a>${more}<span style="margin-left:auto;opacity:.7;font-weight:400;font-size:12.5px">From iFixit, CC BY-NC-SA</span></div>`;
  const html = new TextDecoder().decode(got.bytes), body = /<body(?:"[^"]*"|'[^']*'|[^'">])*>/i.exec(html), cut = body ? body.index + body[0].length : 0;
  // iFixit's own page, kept to what's in the file: its scripts don't run and nothing loads from the internet.
  return new Response(html.slice(0, cut) + bar + html.slice(cut), {headers: {"Content-Type": "text/html; charset=utf-8", "Content-Security-Policy": "default-src 'self' data: blob: 'unsafe-inline'; script-src 'none'; connect-src 'none'"}});
}

self.addEventListener("fetch", e => {
  const u = new URL(e.request.url);
  if (u.origin !== self.location.origin || !u.pathname.startsWith(BASE)) return;
  const rel = u.pathname.slice(BASE.length);
  const told = x => json({error: x instanceof MyBench.Told ? x.message : x && x.name === "QuotaExceededError" ? "The phone's storage is full." : "RepairBench ran into a problem: " + (x && x.message || x), ...(x && x.more)}, x && x.code >= 400 ? x.code : 500);
  if (rel.startsWith("api/")) return e.respondWith(api(e, rel.slice(4), u.searchParams).catch(told));
  if (e.request.method !== "GET") return;
  if (rel.startsWith("zim/")) { let p; try { p = decodeURIComponent(rel.slice(4)); } catch (x) { p = rel.slice(4); } return e.respondWith(page(p).catch(told)); }
  const name = rel === "" ? "index.html" : rel;
  if (FILES.includes(name)) e.respondWith(shell(name, e.request));
});
