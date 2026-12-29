// Runs the phone version's sw.js outside a browser, for test_phone.py.
//   node phone_harness.js <docs folder> <guides file or ""> < requests.json > answers.json
// requests: [{method, url, body}], with url like "api/search?q=ps5". Answers: [{status, type, location, text or base64}].
"use strict";
const fs = require("fs"), path = require("path"), vm = require("vm");
const [docs, zim] = process.argv.slice(2), BASE = "https://example.github.io/RepairBench/";

// a tiny stand-in for the browser's database
const dbs = {};
const later = (r, v) => { r.result = v; setImmediate(() => r.onsuccess && r.onsuccess({target: r})); return r; };
const indexedDB = {
  databases: async () => Object.keys(dbs).map(name => ({name})),
  open(name) {
    const fresh = !dbs[name], d = dbs[name] = dbs[name] || {};
    const db = {close() {}, objectStoreNames: {contains: s => !!d[s]}, createObjectStore: s => { d[s] = new Map(); return {createIndex() {}}; },
      transaction() { const t = {objectStore: s => ({get: k => later({}, d[s].get(k)), put: (v, k) => later({}, void d[s].set(k, v)), delete: k => later({}, void d[s].delete(k)), getAllKeys: () => later({}, [...d[s].keys()])})}; setTimeout(() => t.oncomplete && t.oncomplete(), 1); return t; }};
    const r = {result: db};
    setImmediate(() => { if (fresh && r.onupgradeneeded) r.onupgradeneeded(); r.onsuccess(); });
    return r;
  },
};
const file = zim && {size: fs.statSync(zim).size, fd: fs.openSync(zim, "r"), slice(a, b) { return {arrayBuffer: async () => { const n = Math.max(0, Math.min(b, this.size) - a), buf = new Uint8Array(n); fs.readSync(this.fd, buf, 0, n, a); return buf.buffer; }}; }};
const handlers = {};
const ctx = vm.createContext({indexedDB, console, URL, Response, Blob, TextDecoder, TextEncoder, DecompressionStream, crypto, structuredClone, setTimeout, clearTimeout, atob, fetch: async () => { throw new Error("the phone version went online"); },
  navigator: {onLine: false, storage: {getDirectory: async () => ({getDirectoryHandle: async () => ({getFileHandle: async () => ({getFile: async () => file})})})}},
  importScripts: (...names) => names.forEach(run)});
ctx.self = ctx;
ctx.registration = {scope: BASE}; ctx.location = new URL(BASE + "sw.js"); ctx.clients = {claim() {}}; ctx.skipWaiting = () => {};
ctx.addEventListener = (n, fn) => { handlers[n] = fn; };
function run(name) { vm.runInContext(fs.readFileSync(path.join(docs, name), "utf8"), ctx, {filename: name}); }

(async () => {
  run("sw.js");
  if (file) await vm.runInContext(`MyBench.set("guides", ${JSON.stringify({name: "x.zim", version: "2026-12"})})`, ctx);
  const out = [];
  for (const q of JSON.parse(fs.readFileSync(0, "utf8"))) {
    let got = null;
    const headers = {"Content-Type": "application/json"};
    handlers.fetch({request: new Request(BASE + q.url, q.body === undefined ? {} : {method: "POST", headers, body: JSON.stringify(q.body)}), waitUntil() {}, respondWith(p) { got = p; }});
    if (!got) { out.push({status: 0}); continue; }
    const r = await got, type = r.headers.get("Content-Type") || "", bytes = Buffer.from(await r.arrayBuffer());
    out.push({status: r.status, type, location: r.headers.get("Location"), ...(/json|text/.test(type) ? {text: bytes.toString("utf8")} : {base64: bytes.toString("base64")})});
  }
  process.stdout.write(JSON.stringify(out), () => process.exit(0));
})().catch(e => { console.error(e); process.exit(1); });
