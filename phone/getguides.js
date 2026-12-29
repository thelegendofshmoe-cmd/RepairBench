// getguides.js - puts the guides file on the phone: from Kiwix, or from a copy already on it. Runs as a worker of Setup.
//
// The file goes into the browser's private storage for RepairBench, a few MB at a time. If the phone locks, the signal
// drops or the page closes, it carries on from the last piece. At the end it checks the file's own fingerprint.
"use strict";
importScripts("fzstd.js", "zim.js", "mybench.js");
const LIST = "https://download.kiwix.org/zim/ifixit/", FOLDER = "repairbench", MB = 1024 * 1024, SAVE_EVERY = 32 * MB, STALL_MS = 45000;
let stop = false, busy = false;
const say = (type, more) => postMessage({type, ...more}), wait = ms => new Promise(r => setTimeout(r, ms));
class Told extends Error {}

// MD5, the fingerprint Kiwix puts in the file's last 16 bytes. Its state is saved with the progress.
const K = Int32Array.from({length: 64}, (_, i) => Math.floor(Math.abs(Math.sin(i + 1)) * 4294967296) | 0);
class Md5 {
  constructor(s) { this.s = Int32Array.from(s ? s.s : [0x67452301, 0xefcdab89, 0x98badcfe, 0x10325476]); this.n = s ? s.n : 0; this.tail = new Uint8Array(64); this.has = 0; if (s) { this.tail.set(s.tail); this.has = s.tail.length; } }
  save() { return {s: [...this.s], n: this.n, tail: [...this.tail.subarray(0, this.has)]}; }
  update(b) {
    this.n += b.length; let i = 0;
    if (this.has) { const k = Math.min(64 - this.has, b.length); this.tail.set(b.subarray(0, k), this.has); this.has += k; i = k; if (this.has < 64) return; this.run(this.tail, 0, 64); this.has = 0; }
    const end = i + ((b.length - i) & ~63); this.run(b, i, end);
    this.tail.set(b.subarray(end)); this.has = b.length - end;
  }
  run(b, from, to) {
    const s = this.s, M = new Int32Array(16); let [a0, b0, c0, d0] = s;
    for (let p = from; p < to; p += 64) {
      for (let j = 0, q = p; j < 16; j++, q += 4) M[j] = b[q] | b[q + 1] << 8 | b[q + 2] << 16 | b[q + 3] << 24;
      let A = a0, B = b0, C = c0, D = d0, F, t, i = 0;
      for (; i < 16; i++) { F = D ^ B & (C ^ D); t = A + F + K[i] + M[i] | 0; A = D; D = C; C = B; const r = 7 + 5 * (i & 3); B = B + (t << r | t >>> 32 - r) | 0; }
      for (; i < 32; i++) { F = C ^ D & (B ^ C); t = A + F + K[i] + M[5 * i + 1 & 15] | 0; A = D; D = C; C = B; const r = R2[i & 3]; B = B + (t << r | t >>> 32 - r) | 0; }
      for (; i < 48; i++) { F = B ^ C ^ D; t = A + F + K[i] + M[3 * i + 5 & 15] | 0; A = D; D = C; C = B; const r = R3[i & 3]; B = B + (t << r | t >>> 32 - r) | 0; }
      for (; i < 64; i++) { F = C ^ (B | ~D); t = A + F + K[i] + M[7 * i & 15] | 0; A = D; D = C; C = B; const r = R4[i & 3]; B = B + (t << r | t >>> 32 - r) | 0; }
      a0 = a0 + A | 0; b0 = b0 + B | 0; c0 = c0 + C | 0; d0 = d0 + D | 0;
    }
    s[0] = a0; s[1] = b0; s[2] = c0; s[3] = d0;
  }
  hex() {
    const n = this.n, pad = new Uint8Array((this.has < 56 ? 56 : 120) - this.has + 8); pad[0] = 0x80;
    const v = new DataView(pad.buffer); v.setUint32(pad.length - 8, n * 8 >>> 0, true); v.setUint32(pad.length - 4, Math.floor(n / 536870912), true);
    this.update(pad);
    return [...new Uint8Array(this.s.buffer)].map(x => x.toString(16).padStart(2, "0")).join("");
  }
}
const R2 = [5, 9, 14, 20], R3 = [4, 11, 16, 23], R4 = [6, 10, 15, 21];

const folder = async () => (await navigator.storage.getDirectory()).getDirectoryHandle(FOLDER, {create: true});
const full = e => e && e.name === "QuotaExceededError";
const FULL = "The phone doesn't have enough free space. The guides take about 4.3 GB. Free some space, then press the button again: it carries on where it stopped.";

async function newest() {
  const r = await fetch(LIST, {cache: "no-store"}); if (!r.ok) throw new Told("Kiwix's list didn't open (" + r.status + "). Try again later.");
  const v = [...(await r.text()).matchAll(/ifixit_en_all_(\d{4}-\d\d)\.zim/g)].map(m => m[1]).sort().pop();
  if (!v) throw new Told("Kiwix's list didn't show an iFixit file.");
  await MyBench.set("newest", {checked: Date.now(), version: v});
  return {version: v, from: "ifixit_en_all_" + v + ".zim"};
}

// The piece from `at` on, as chunks. Kiwix hands out mirrors, and any of them has to be sending the same file.
async function* fromKiwix(job, at) {
  const ctl = new AbortController(); let t = setTimeout(() => ctl.abort(), STALL_MS);
  try {
    const r = await fetch(LIST + job.from, {headers: {Range: "bytes=" + at + "-"}, signal: ctl.signal, cache: "no-store"});
    if (r.status === 404) throw new Told("Kiwix doesn't have that file any more. Press Start over to get the newest one.");
    const m = /^bytes (\d+)-\d+\/(\d+)$/.exec(r.headers.get("Content-Range") || "");
    if (r.status !== 206 || !m || +m[1] !== at) throw new Error("no resume from this mirror (" + r.status + ")");
    if (job.size && job.size !== +m[2]) throw new Error("this mirror has another copy");
    if (!job.size) { job.size = +m[2]; await room(job.size); }
    const rd = r.body.getReader();
    for (;;) { const {done, value} = await rd.read(); if (done) return; clearTimeout(t); t = setTimeout(() => ctl.abort(), STALL_MS); yield value; }
  } finally { clearTimeout(t); ctl.abort(); }
}
async function* fromFile(file, at) { for (; at < file.size; at += 4 * MB) yield new Uint8Array(await file.slice(at, Math.min(file.size, at + 4 * MB)).arrayBuffer()); }
async function room(size) {
  const e = await navigator.storage.estimate().catch(() => null);
  if (e && e.quota && e.quota - e.usage < size) throw new Told(FULL);
}

async function fill(job, source) {
  const dir = await folder(); let h;
  try { h = await (await dir.getFileHandle(job.name, {create: true})).createSyncAccessHandle(); }
  catch (e) { throw new Told("The guides are already being put on this phone in another window."); }
  let buf = new Uint8Array(4 * MB), n = 0, at = job.done || 0, since = 0, md5 = new Md5(job.md5), shown = 0, speed = [[Date.now(), at]], fails = 0;
  const flush = () => { if (!n) return; const b = buf.subarray(0, n); let w = 0; while (w < n) { const k = h.write(b.subarray(w), {at: at + w}); if (!k) throw new DOMException("full", "QuotaExceededError"); w += k; } const over = Math.max(0, at + n - (job.size - 16)); md5.update(b.subarray(0, Math.max(0, n - over))); at += n; since += n; n = 0; };
  const keep = async () => { h.flush(); job.done = at; job.md5 = md5.save(); since = 0; await MyBench.set("getting", job); };
  const show = force => { const now = Date.now(); if (!force && now - shown < 500) return; shown = now; speed.push([now, at + n]); while (speed.length > 20) speed.shift(); const [t0, a0] = speed[0]; say("progress", {done: at + n, size: job.size, speed: now > t0 ? (at + n - a0) * 1000 / (now - t0) : 0}); };
  try {
    if (h.getSize() < at) { at = 0; md5 = new Md5(); }
    while (!job.size || at + n < job.size) {
      const before = at + n;
      try {
        for await (let c of source(at + n)) {
          if (at + n + c.length > job.size) throw new Told("That file changed while it was coming in. Start over.");
          while (c.length) { const k = Math.min(c.length, buf.length - n); buf.set(c.subarray(0, k), n); n += k; c = c.subarray(k); if (n === buf.length) flush(); }
          if (since >= SAVE_EVERY) await keep();
          show();
          if (stop) break;
        }
        if (!stop && at + n === before) throw new Error("nothing came");
      } catch (e) {
        if (e instanceof Told || full(e) || job.kind === "copy") throw e;
        if (at + n > before) fails = 0;
        fails++;
        flush(); await keep();
        say("waiting", {done: at, size: job.size, why: navigator.onLine === false ? "The phone is offline. It carries on by itself when the signal is back." : "The connection dropped. Trying again...", fails});
        if (fails > 40) throw new Told("Kiwix can't be reached right now. What came in is kept. Press the button to carry on.");
        for (let i = 0, s = Math.min(30, 2 ** Math.min(fails, 5)); i < s && !stop; i++) await wait(1000);
        speed = [[Date.now(), at]];
      }
      if (stop) { flush(); await keep(); return false; }
    }
    flush(); await keep(); show(true);
    say("checking");
    const last = new Uint8Array(16); h.read(last, {at: job.size - 16});
    if (md5.hex() !== [...last].map(x => x.toString(16).padStart(2, "0")).join("")) { h.close(); h = null; await clear(job.name); throw new Told("The file didn't come through right, so it was thrown away. Press the button to get it again."); }
    return true;
  } catch (e) {
    if (h && !(e instanceof Told && /didn't come through/.test(e.message))) try { await keep(); } catch (x) {}
    throw e;
  } finally { if (h) h.close(); }
}
async function clear(name) {
  await MyBench.drop("getting");
  try { await (await folder()).removeEntry(name); } catch (e) {}
}
async function looksRight(file) {
  let z; try { z = await Zim.open(async (o, n) => new Uint8Array(await file.slice(o, o + n).arrayBuffer()), file.size); }
  catch (e) { throw new Told(e instanceof Zim.ZimError ? e.message : "That file can't be read."); }
  if (await z.lowerBound("C", "Guide/") === await z.lowerBound("C", "Guide0")) throw new Told("That's a Kiwix file, but not the iFixit guides.");
  return z.meta("Date").catch(() => "");
}
async function finish(job) {
  const dir = await folder(), file = await (await dir.getFileHandle(job.name)).getFile(), date = await looksRight(file);
  await MyBench.set("guides", {name: job.name, size: job.size, version: job.version || date.slice(0, 7), at: Date.now()});
  await MyBench.drop("getting");
  for await (const [n] of dir.entries()) if (n !== job.name) await dir.removeEntry(n).catch(() => {});      // the older file, now this one works
}

async function run(m) {
  const had = await MyBench.get("getting");
  let job, source;
  if (m.do === "copy") {
    const date = await looksRight(m.file), key = m.file.name + "|" + m.file.size + "|" + m.file.lastModified;
    if (had && had.key === key) job = had;
    else { if (had) await clear(had.name); await room(m.file.size); job = {kind: "copy", key, name: "guides_" + Date.now().toString(36) + ".zim", size: m.file.size, version: date.slice(0, 7), done: 0}; }
    source = at => fromFile(m.file, at);
  } else {
    if (had && had.kind === "kiwix" && !m.fresh) job = had;
    else { if (had) await clear(had.name); const {version, from} = await newest(); job = {kind: "kiwix", from, version, name: "guides_" + Date.now().toString(36) + ".zim", size: 0, done: 0}; }
    source = at => fromKiwix(job, at);
  }
  await MyBench.set("getting", job);
  if (!await fill(job, source)) return say("paused", {done: job.done, size: job.size});
  await finish(job);
  say("done");
}
onmessage = async e => {
  const m = e.data;
  if (m.do === "pause") { stop = true; return; }
  if (busy) return;
  busy = true; stop = false;
  try {
    if (m.do === "forget") { await MyBench.drop("guides"); await MyBench.drop("getting"); const dir = await folder(); for await (const [n] of dir.entries()) await dir.removeEntry(n); say("forgotten"); }
    else await run(m);
  } catch (x) { say("failed", {error: x instanceof Told ? x.message : full(x) ? FULL : navigator.onLine === false && m.do !== "copy" ? "The phone is offline. Connect to Wi-Fi, then press the button again." : "That didn't work: " + (x && x.message || x)}); }
  busy = false;
};
