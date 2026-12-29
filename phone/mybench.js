// mybench.js - your progress, notes, pins, photos and own guides on the phone (the phone's bench.py and own.py).
//
// The pages keep these in the browser, the same as on any device, and "send" them to the workbench computer. In the
// phone version sw.js answers in its place and keeps the second copy here, in the browser's own database.
"use strict";
const MyBench = (() => {
  const KINDS = ["progress", "saved", "recent", "finished", "checks", "notes", "photos"], ID = /^[a-z0-9]{6,24}$/;
  const MAX_ITEMS = 3000, MAX_VALUE = 32 * 1024;
  const CREDIT = "This is your own guide, written in RepairBench. It's kept on this phone.";
  class Told extends Error { constructor(m, code = 400, more) { super(m); this.code = code; this.more = more; } }     // something to show on the page, in words

  // -- the database: "kv" (small things by name), "pictures" (own guides' photos and ones brought in), "shell" (the app's own files) --
  let opened = null;
  function db() {
    if (!opened) opened = new Promise((ok, no) => {
      const r = indexedDB.open("rb-phone", 1);
      r.onupgradeneeded = () => ["kv", "pictures", "shell"].forEach(s => r.result.createObjectStore(s));
      r.onsuccess = () => { r.result.onversionchange = () => { r.result.close(); opened = null; }; r.result.onclose = () => { opened = null; }; ok(r.result); };
      r.onerror = () => { opened = null; no(r.error); };
    });
    return opened;
  }
  async function tx(store, mode, fn) {
    const d = await db();
    return new Promise((ok, no) => {
      const t = d.transaction(store, mode), r = fn(t.objectStore(store));
      t.oncomplete = () => ok(r && r.result); t.onerror = t.onabort = () => no(t.error || new Told("The phone's storage is full.", 500));
    });
  }
  const get = (k, s = "kv") => tx(s, "readonly", o => o.get(k)), set = (k, v, s = "kv") => tx(s, "readwrite", o => o.put(v, k)), drop = (k, s = "kv") => tx(s, "readwrite", o => o.delete(k));
  // One change at a time, so two tabs' changes can't undo each other.
  let line = Promise.resolve();
  const turn = fn => { const p = line.then(() => navigator.locks ? navigator.locks.request("rb-mybench", fn) : fn()); line = p.catch(() => {}); return p; };

  // The photos you take on a guide's steps are in the pages' own database (mine.js). Only looked at from here.
  async function mine(fn) {
    const known = indexedDB.databases ? (await indexedDB.databases()).some(d => d.name === "repairbench") : true;
    if (!known) return undefined;                       // opening it would make an empty one and break mine.js
    const d = await new Promise((ok, no) => { const r = indexedDB.open("repairbench"); r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error); });
    try {
      if (!d.objectStoreNames.contains("photos")) return undefined;
      return await new Promise((ok, no) => { const r = fn(d.transaction("photos", "readonly").objectStore("photos")); r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error); });
    } finally { d.close(); }
  }
  async function picture(id) {
    if (!ID.test(id || "")) return null;
    const kept = await get(id, "pictures"); if (kept) return kept;
    const r = await mine(s => s.get(id)); return (r && r.blob) || null;
  }
  async function savePicture(id, image) {
    if (!ID.test(id || "")) throw new Told("bad photo");
    const m = /^data:image\/jpeg;base64,([A-Za-z0-9+\/=]+)$/.exec(String(image || ""));
    if (!m) throw new Told("That didn't arrive as a photo.");
    const r = await mine(s => s.get(id));
    if (r && r.blob) return true;                       // already on this phone, so no second copy of it
    const raw = Uint8Array.from(atob(m[1]), c => c.charCodeAt(0));
    if (raw[0] !== 0xff || raw[1] !== 0xd8) throw new Told("That didn't arrive as a photo.");
    await set(id, new Blob([raw], {type: "image/jpeg"}), "pictures");
    return true;
  }

  // -- progress and notes: {kind: {key: {value, at}}}, the newest change wins, a deleted item stays as a mark --
  const plain = x => x && typeof x === "object" && !Array.isArray(x);
  async function everything() { const d = await get("bench"), out = {}; for (const k of KINDS) out[k] = plain(d && d[k]) ? d[k] : {}; return out; }
  function put(items) {
    if (!Array.isArray(items) || items.length > 200) throw new Told("bad request");
    return turn(async () => {
      const all = await everything(), late = Date.now() + 86400000;
      let took = 0;
      for (const it of items) {
        if (!plain(it) || !KINDS.includes(it.kind) || typeof it.key !== "string" || !it.key || it.key.length > 600 || !(Number.isInteger(it.at) && it.at > 0)) throw new Told("bad request");
        if (it.kind === "photos" && !ID.test(it.key)) throw new Told("bad photo");
        const value = it.value === undefined ? null : it.value, at = Math.min(it.at, late), shelf = all[it.kind];
        if (value !== null && JSON.stringify(value).length > MAX_VALUE) throw new Told("That note is too long to keep.");
        if (Object.hasOwn(shelf, it.key) && shelf[it.key].at >= at) continue;
        const keys = Object.keys(shelf);
        if (!Object.hasOwn(shelf, it.key) && keys.length >= MAX_ITEMS) delete shelf[keys.sort((a, b) => (shelf[a].value === null ? 0 : 1) - (shelf[b].value === null ? 0 : 1) || shelf[a].at - shelf[b].at)[0]];
        shelf[it.key] = {value, at}; took++;
        if (it.kind === "photos" && value === null) await drop(it.key, "pictures");
      }
      if (took) await set("bench", all);
      return took;
    });
  }

  // -- guides you write yourself (own.py) --
  const PRE = "Own/", PHOTO = "Own-photo/", isOwn = p => String(p || "").replace(/^\/+/, "").startsWith(PRE);
  const photoId = p => { const s = String(p || ""), id = s.startsWith(PHOTO) ? s.slice(PHOTO.length) : ""; return ID.test(id) ? id : ""; };
  const long = s => [...s].length;
  function words(v, most, what) {
    if (v == null) return "";
    if (typeof v !== "string") throw new Told("bad request");
    v = v.replace(/\r\n/g, "\n").split("\n").map(l => l.replace(/[ \t\x00-\x08\x0b-\x1f]+/g, " ").trim()).join("\n").trim();
    if (long(v) > most) throw new Told(what + " is too long. Keep it under " + most + " characters.");
    return v;
  }
  const oneLine = (v, most, what) => [...words(v, most * 2, what).replace(/\s+/g, " ")].slice(0, most).join("");
  function list(v, what, most) { if (v == null) return []; if (!Array.isArray(v)) throw new Told("bad request"); if (v.length > most) throw new Told("That's too many " + what + ". The most is " + most + "."); return v; }
  function clean(g) {
    if (!plain(g)) throw new Told("bad request");
    const title = oneLine(g.title, 160, "The title"); if (!title) throw new Told("Give the guide a title first.");
    const difficulty = g.difficulty || ""; if (!["", "Very easy", "Easy", "Moderate", "Difficult", "Very difficult"].includes(difficulty)) throw new Told("bad request");
    const names = k => [...new Set(list(g[k], k, 80).map(x => oneLine(x, 200, "That name")).filter(Boolean))];
    const photos = v => { const out = []; for (const p of list(v, "photos on one step", 12)) { if (!photoId(p)) throw new Told("bad photo"); if (!out.includes(p)) out.push(p); } return out; };
    const steps = [];
    for (const s of list(g.steps, "steps", 150)) {
      if (!plain(s)) throw new Told("bad request");
      const lines = [];
      for (const l of list(s.lines, "lines in one step", 40)) {
        if (!plain(l) || !["", "caution", "note", "reminder"].includes(l.kind || "")) throw new Told("bad request");
        const text = oneLine(l.text, 2000, "A line");
        if (text) lines.push({text, level: l.level ? 1 : 0, kind: l.kind || ""});
      }
      const images = photos(s.images);
      if (lines.length || images.length) steps.push({number: steps.length + 1, lines, images});
    }
    const cover = g.image ? photos([g.image])[0] : ((steps.find(s => s.images.length) || {images: [""]}).images[0]);
    return {title, difficulty, time_required: oneLine(g.time_required, 60, "The time"), introduction: words(g.introduction, 8000, "The introduction"), conclusion: words(g.conclusion, 8000, "The ending"),
      tools: names("tools"), parts: names("parts"), steps, image: cover};
  }
  const photosIn = g => new Set([g.image, ...(g.steps || []).flatMap(s => s.images || [])].map(photoId).filter(Boolean));
  function tidy(data) {
    const out = {};
    for (const [id, r] of Object.entries(plain(data) ? data : {})) try { if (ID.test(id) && Number.isFinite(r.made) && Number.isFinite(r.changed)) out[id] = {guide: clean(r.guide), made: r.made, changed: r.changed}; } catch (e) {}
    return out;
  }
  const owns = async () => tidy(await get("own"));
  const shape = (id, r) => ({...structuredClone(r.guide), path: PRE + id, id, kind: "own", ifixit_url: "", made: r.made, changed: r.changed, image: r.guide.image || null});
  const card = g => { const s = g.introduction.split(/\s+/).filter(Boolean).join(" "); return {path: g.path, kind: "own", title: g.title, ifixit_url: "", difficulty: g.difficulty, time_required: g.time_required, steps: g.steps.length, image: g.image,
    summary: s.length > 220 ? s.slice(0, 220) + "..." : s, changed: g.changed}; };
  async function ownGuide(path) { const id = String(path).replace(/^\/+/, "").slice(PRE.length), all = await owns(); return Object.hasOwn(all, id) ? shape(id, all[id]) : null; }
  async function ownCards() { return Object.entries(await owns()).sort((a, b) => b[1].changed - a[1].changed).map(([id, r]) => card(shape(id, r))); }
  const SKIP = new Set("a an the to of for my on in and or how do i is with it".split(" ")), WORD = /[\p{L}\p{N}_'+.-]+/gu;
  const tokens = t => new Set((String(t || "").match(WORD) || []).map(w => w.toLowerCase()));
  const hit = (w, t) => t.has(w) || w.length > 2 && [...t].some(x => x.startsWith(w) || x.length > 3 && w.startsWith(x));
  async function ownSearch(query, expanded, limit) {
    const asked = [query, expanded].map(q => [...tokens(q)].filter(w => !SKIP.has(w))), found = [];
    for (const [id, r] of Object.entries(await owns())) {
      const g = r.guide, title = tokens(g.title), body = new Set([...title, ...tokens([g.introduction, g.conclusion, ...g.tools, ...g.parts, ...g.steps.flatMap(s => s.lines.map(l => l.text))].join(" "))]);
      let best = 0;
      for (const ws of asked) {
        if (!ws.length) continue;
        const inTitle = ws.filter(w => hit(w, title)).length, any = ws.filter(w => hit(w, body)).length;
        if (any === ws.length || inTitle * 2 > ws.length) best = Math.max(best, 2 * inTitle + any);
      }
      if (best) found.push([best, r.changed, id, r]);
    }
    return found.sort((a, b) => b[0] - a[0] || b[1] - a[1]).slice(0, limit).map(f => card(shape(f[2], f[3])));
  }
  async function dropUnused(ids, all) {
    const used = new Set(Object.values(all).flatMap(r => [...photosIn(r.guide)])), bench = await everything();
    for (const id of ids) if (!used.has(id) && !(bench.photos[id] && bench.photos[id].value)) await drop(id, "pictures");
  }
  function ownSave(guide, path = "", was = 0) {
    return turn(async () => {
      const g = clean(guide), all = await owns();
      for (const id of photosIn(g)) if (!await picture(id)) throw new Told("A photo in this guide isn't on this phone any more. Take it off the guide and add it again.");
      let id, now = Date.now(), made = now, before = new Set();
      if (path) {
        id = isOwn(path) ? String(path).slice(PRE.length) : "";
        if (!Object.hasOwn(all, id)) throw new Told("That guide was deleted.");
        if (was !== all[id].changed) throw new Told("This guide was changed in another window since you opened it.", 409, {changed: true});
        before = photosIn(all[id].guide); made = all[id].made; now = Math.max(now, all[id].changed + 1);
      } else {
        if (Object.keys(all).length >= 500) throw new Told("That's 500 guides already, the most RepairBench keeps.");
        id = [...crypto.getRandomValues(new Uint8Array(6))].map(b => b.toString(16).padStart(2, "0")).join("");
      }
      all[id] = {guide: g, made, changed: now};
      await set("own", all);
      await dropUnused(before, all);
      return shape(id, all[id]);
    });
  }
  function ownDelete(path) {
    return turn(async () => {
      const all = await owns(), id = isOwn(path) ? String(path).slice(PRE.length) : "";
      if (!Object.hasOwn(all, id)) throw new Told("That guide isn't here any more.");
      const gone = photosIn(all[id].guide); delete all[id];
      await set("own", all); await dropUnused(gone, all);
    });
  }

  // -- a copy of all of it in one file, laid out like the workbench computer's backup folder (backup.py) --
  const CRC = (() => { const t = new Uint32Array(256); for (let i = 0; i < 256; i++) { let c = i; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ c >>> 1 : c >>> 1; t[i] = c; } return t; })();
  const crc = b => { let c = -1; for (let i = 0; i < b.length; i++) c = CRC[(c ^ b[i]) & 255] ^ c >>> 8; return (c ^ -1) >>> 0; };
  async function zip(files) {                       // [[name, Uint8Array or Blob]] -> a .zip, not squeezed (photos don't shrink)
    const parts = [], dir = []; let at = 0;
    for (const [name, data] of files) {
      const b = data instanceof Blob ? new Uint8Array(await data.arrayBuffer()) : data, n = new TextEncoder().encode(name), h = new DataView(new ArrayBuffer(30)), d = new DataView(new ArrayBuffer(46)), sum = crc(b);
      h.setUint32(0, 0x04034b50, true); h.setUint16(4, 20, true); h.setUint16(6, 0x800, true); h.setUint32(10, 0x00210000, true); h.setUint32(14, sum, true); h.setUint32(18, b.length, true); h.setUint32(22, b.length, true); h.setUint16(26, n.length, true);
      d.setUint32(0, 0x02014b50, true); d.setUint16(4, 20, true); d.setUint16(6, 20, true); d.setUint16(8, 0x800, true); d.setUint32(12, 0x00210000, true); d.setUint32(16, sum, true); d.setUint32(20, b.length, true); d.setUint32(24, b.length, true); d.setUint16(28, n.length, true); d.setUint32(42, at, true);
      parts.push(h.buffer, n, new Blob([b])); dir.push(d.buffer, n); at += 30 + n.length + b.length;
    }
    const size = dir.reduce((s, x) => s + x.byteLength, 0), e = new DataView(new ArrayBuffer(22));
    e.setUint32(0, 0x06054b50, true); e.setUint16(8, files.length, true); e.setUint16(10, files.length, true); e.setUint32(12, size, true); e.setUint32(16, at, true);
    return new Blob([...parts, ...dir, e.buffer], {type: "application/zip"});
  }
  async function unzip(file) {                      // -> Map name -> () => Promise<Uint8Array>
    const bad = () => new Told("That file isn't a RepairBench backup."), tail = new Uint8Array(await file.slice(Math.max(0, file.size - 66000)).arrayBuffer()), v = new DataView(tail.buffer);
    let i = tail.length - 22; while (i >= 0 && v.getUint32(i, true) !== 0x06054b50) i--;
    if (i < 0) throw bad();
    const n = v.getUint16(i + 10, true), size = v.getUint32(i + 12, true), start = v.getUint32(i + 16, true), dir = new Uint8Array(await file.slice(start, start + size).arrayBuffer()), d = new DataView(dir.buffer), out = new Map();
    for (let at = 0, k = 0; k < n; k++) {
      if (at + 46 > dir.length || d.getUint32(at, true) !== 0x02014b50) throw bad();
      const how = d.getUint16(at + 10, true), len = d.getUint32(at + 20, true), full = d.getUint32(at + 24, true), nl = d.getUint16(at + 28, true), off = d.getUint32(at + 42, true), name = new TextDecoder().decode(dir.subarray(at + 46, at + 46 + nl)).replace(/\\/g, "/");
      out.set(name, async () => {
        if (full > 64 * 1024 * 1024) throw bad();
        const h = new DataView(await file.slice(off, off + 30).arrayBuffer()), from = off + 30 + h.getUint16(26, true) + h.getUint16(28, true), raw = file.slice(from, from + len);
        if (how === 0) return new Uint8Array(await raw.arrayBuffer());
        if (how !== 8) throw bad();
        return new Uint8Array(await new Response(raw.stream().pipeThrough(new DecompressionStream("deflate-raw"))).arrayBuffer());
      });
      at += 46 + nl + d.getUint16(at + 30, true) + d.getUint16(at + 32, true);
    }
    return out;
  }
  const live = s => Object.entries(s || {}).filter(([, v]) => plain(v) && v.value != null);
  async function counts() {
    const b = await everything(), own = await owns();
    return {notes: live(b.notes).length, photos: live(b.photos).length, own: Object.keys(own).length, finished: live(b.finished).length, going: live(b.progress).filter(([, v]) => (v.value.done || []).length).length, saved: live(b.saved).length};
  }
  async function backup(version) {
    const bench = await everything(), own = await owns(), ids = new Set([...live(bench.photos).map(([k]) => k), ...Object.values(own).flatMap(r => [...photosIn(r.guide)])]), pics = [], have = [];
    for (const id of [...ids].sort()) { const p = await picture(id); if (p) { pics.push(["photos/" + id + ".jpg", p]); have.push(id); } }
    const t = new Date(), two = n => String(n).padStart(2, "0"), name = t.getFullYear() + "-" + two(t.getMonth() + 1) + "-" + two(t.getDate()) + "_" + two(t.getHours()) + two(t.getMinutes()) + two(t.getSeconds());
    const js = x => new TextEncoder().encode(JSON.stringify(x));
    const about = {made: t.getTime() / 1000, version, why: "from the phone", photos: have, counts: {...await counts(), photos: have.length}};
    return {name: "RepairBench phone " + name + ".zip", counts: about.counts, blob: await zip([[name + "/bench.json", js(bench)], [name + "/own.json", js(own)], [name + "/about.json", js(about)], ...pics])};
  }
  // Brings in a copy: a file saved by this page, or a zip of the computer's backup folder (its newest copy is used).
  // Where something changed in both, the newest change stays. The pages pick it up the next time they sync.
  async function bringIn(file) {
    const files = await unzip(file), names = [...files.keys()].filter(n => /(^|\/)bench\.json$/.test(n)).sort((a, b) => { const k = s => s.split("/").slice(-2)[0]; return k(a) < k(b) ? 1 : -1; });
    if (!names.length) throw new Told("That file isn't a RepairBench backup. It should hold a file named bench.json.");
    const where = names[0].slice(0, -"bench.json".length), read = async n => { try { return JSON.parse(new TextDecoder().decode(await files.get(n)())); } catch (e) { throw new Told("That backup can't be read. Try another copy."); } };
    const bench = await read(where + "bench.json"), own = files.has(where + "own.json") ? tidy(await read(where + "own.json")) : {}, items = [];
    if (!plain(bench)) throw new Told("That backup can't be read. Try another copy.");
    for (const kind of KINDS) for (const [key, it] of Object.entries(plain(bench[kind]) ? bench[kind] : {}))
      if (plain(it) && Number.isInteger(it.at) && it.at > 0 && key && key.length <= 600 && (kind !== "photos" || ID.test(key)) && JSON.stringify(it.value ?? null).length <= MAX_VALUE) items.push({kind, key, value: it.value ?? null, at: it.at});
    const want = new Set([...live(bench.photos).map(([k]) => k).filter(k => ID.test(k)), ...Object.values(own).flatMap(r => [...photosIn(r.guide)])]), pics = new Map([...files.keys()].map(n => [n.split("/").slice(-2).join("/"), n]));
    let photos = 0, missing = 0;
    for (const id of want) {
      if (await picture(id)) continue;
      const n = pics.get("photos/" + id + ".jpg"); if (!n) { missing++; continue; }
      const b = await files.get(n)(); if (b[0] !== 0xff || b[1] !== 0xd8) { missing++; continue; }
      await set(id, new Blob([b], {type: "image/jpeg"}), "pictures"); photos++;
    }
    let changed = 0;
    for (let i = 0; i < items.length; i += 200) changed += await put(items.slice(i, i + 200));
    changed += await turn(async () => { const all = await owns(); let n = 0; for (const [id, r] of Object.entries(own)) if (!Object.hasOwn(all, id) || all[id].changed < r.changed) { all[id] = r; n++; } if (n) await set("own", all); return n; });
    return {changed, photos, missing};
  }
  // Photos that came in with a copy and are now with your other photos too: one copy is enough.
  async function spare() {
    const own = await owns(), used = new Set(Object.values(own).flatMap(r => [...photosIn(r.guide)])), ids = await tx("pictures", "readonly", s => s.getAllKeys());
    for (const id of ids || []) if (!used.has(id)) { const r = await mine(s => s.get(id)); if (r && r.blob) await drop(id, "pictures"); }
  }
  return {CREDIT, Told, get, set, drop, tx, everything, put, picture, savePicture, isOwn, photoId, ownGuide, ownCards, ownSearch, ownSave, ownDelete, counts, backup, bringIn, spare};
})();
if (typeof module !== "undefined") module.exports = MyBench;
