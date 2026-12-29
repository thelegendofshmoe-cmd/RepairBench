// zim.js - reads Kiwix's offline iFixit file (a "ZIM" file) right on the phone, without libzim.
//
// It only ever reads the small pieces it needs, through read(offset, length), so a 4 GB file is no problem.
// The layout is openZIM's public file format: a header, a list of entries sorted by path, and "clusters" that hold the
// pages (squeezed with zstd) and the pictures (as they are).
"use strict";
const Zim = (() => {
  const MAGIC = 0x44D495A, REDIRECT = 0xffff, BLOCK = 16384, utf8 = new TextDecoder();
  const u64 = (v, o) => v.getUint32(o, true) + v.getUint32(o + 4, true) * 4294967296;

  class ZimError extends Error {}

  // Unpacks one cluster only as far as it's needed, since a page near its start doesn't need the rest.
  class Unpacker {
    constructor(packed, wide) {
      this.packed = packed; this.wide = wide; this.at = 0; this.out = new Uint8Array(256 * 1024); this.len = 0;
      this.z = new fzstd.Decompress(b => {
        if (this.len + b.length > this.out.length) { const more = new Uint8Array(Math.max(this.out.length * 2, this.len + b.length)); more.set(this.out.subarray(0, this.len)); this.out = more; }
        this.out.set(b, this.len); this.len += b.length;
      });
    }
    upTo(n) {
      while (this.len < n) {
        if (this.at >= this.packed.length) throw new ZimError("The guides file is damaged.");
        const to = Math.min(this.packed.length, this.at + 4096);
        this.z.push(this.packed.subarray(this.at, to), to === this.packed.length); this.at = to;
      }
    }
    offset(i) { this.upTo((i + 1) * this.wide); const v = new DataView(this.out.buffer); return this.wide === 8 ? u64(v, 8 * i) : v.getUint32(4 * i, true); }
    blob(i) { const from = this.offset(i), to = this.offset(i + 1); this.upTo(to); return this.out.slice(from, to); }
  }

  class ZimFile {
    // read(offset, length) -> Promise<Uint8Array>
    constructor(read, size) { this.raw = read; this.size = size; this.clusters = new Map(); this.blocks = new Map(); this.seen = new Map(); }

    // Small reads go through a few MB of kept blocks, since looking something up reads the same places over and over.
    async read(off, len) {
      if (len > 4096) return this.raw(off, len);
      const first = Math.floor(off / BLOCK), last = Math.floor((off + len - 1) / BLOCK);
      const got = await Promise.all((first === last ? [first] : [first, last]).map(n => this.block(n)));
      const from = off - first * BLOCK;
      if (got.length === 1) return got[0].slice(from, from + len);
      const out = new Uint8Array(len), a = got[0].subarray(from); out.set(a); out.set(got[1].subarray(0, len - a.length), a.length);
      return out;
    }
    block(n) {
      let b = this.blocks.get(n);
      if (b) { this.blocks.delete(n); this.blocks.set(n, b); return b; }
      b = this.raw(n * BLOCK, Math.min(BLOCK, this.size - n * BLOCK));
      this.blocks.set(n, b);
      b.catch(() => this.blocks.delete(n));
      if (this.blocks.size > 300) this.blocks.delete(this.blocks.keys().next().value);
      return b;
    }

    async view(off, len) { const b = await this.read(off, len); if (b.length < len) throw new ZimError("The guides file is cut short."); return new DataView(b.buffer, b.byteOffset, b.byteLength); }

    async open() {
      const h = await this.view(0, 80);
      if (h.getUint32(0, true) !== MAGIC) throw new ZimError("That isn't a Kiwix guides file.");
      this.minor = h.getUint16(6, true);
      this.count = h.getUint32(24, true); this.clusterCount = h.getUint32(28, true);
      this.pathPtr = u64(h, 32); this.clusterPtr = u64(h, 48); this.mimePtr = u64(h, 56); this.checksumAt = u64(h, 72);
      if (this.checksumAt + 16 !== this.size) throw new ZimError("The guides file isn't complete.");
      if (this.minor < 1) throw new ZimError("That guides file is from an older Kiwix. Get a newer one.");
      const m = await this.read(this.mimePtr, Math.min(4096, this.size - this.mimePtr)), list = [];
      for (let i = 0; i < m.length && m[i];) { const e = m.indexOf(0, i); list.push(utf8.decode(m.subarray(i, e))); i = e + 1; }
      this.mimes = list;
      this.edges = [this.pathPtr, u64(h, 40), this.clusterPtr, this.checksumAt, u64(await this.view(this.pathPtr, 8), 0)];    // what can come after the last cluster
      return this;
    }

    // One directory entry out of a buffer. -> {entry, end}, or null when the buffer stops before the entry does.
    static parse(b, at, index) {
      if (at + 16 > b.length) return null;
      const v = new DataView(b.buffer, b.byteOffset), mime = v.getUint16(at, true), re = mime === REDIRECT;
      const p0 = at + (re ? 12 : 16), p1 = b.indexOf(0, p0); if (p1 < 0) return null;
      const t1 = b.indexOf(0, p1 + 1); if (t1 < 0) return null;
      const path = utf8.decode(b.subarray(p0, p1)), title = utf8.decode(b.subarray(p1 + 1, t1)) || path;
      const e = {index, ns: String.fromCharCode(b[at + 3]), path, title};
      if (re) e.to = v.getUint32(at + 8, true); else { e.mime = mime; e.cluster = v.getUint32(at + 8, true); e.blob = v.getUint32(at + 12, true); }
      return {entry: e, end: t1 + 1 + b[at + 2]};
    }
    async entryAt(index) {
      if (index >= this.count) throw new ZimError("The guides file is damaged.");
      const had = this.seen.get(index); if (had) return had;
      const off = u64(await this.view(this.pathPtr + 8 * index, 8), 0);
      for (let len = 512; ; len *= 8) {
        const got = ZimFile.parse(await this.read(off, Math.min(len, this.size - off)), 0, index);
        if (got) { if (this.seen.size > 20000) this.seen.clear(); this.seen.set(index, got.entry); return got.entry; }
        if (len > 1e6) throw new ZimError("The guides file is damaged.");
      }
    }
    // Entries are sorted by namespace and path, compared byte by byte. -> the first index that isn't before it.
    async lowerBound(ns, path) {
      const want = new TextEncoder().encode(ns + path), enc = new TextEncoder();
      const before = e => { const g = enc.encode(e.ns + e.path); for (let i = 0; i < Math.min(g.length, want.length); i++) if (g[i] !== want[i]) return g[i] < want[i]; return g.length < want.length; };
      let lo = 0, hi = this.count;
      while (lo < hi) { const mid = (lo + hi) >> 1; if (before(await this.entryAt(mid))) lo = mid + 1; else hi = mid; }
      return lo;
    }
    async find(path, ns = "C") {
      const i = await this.lowerBound(ns, path);
      if (i >= this.count) return null;
      const e = await this.entryAt(i);
      return e.ns === ns && e.path === path ? e : null;
    }
    // Every entry whose path starts with `prefix`, in order. onEntries gets them a batch at a time.
    async eachWith(prefix, onEntries, ns = "C") {
      const from = await this.lowerBound(ns, prefix), to = await this.lowerBound(ns, prefix.slice(0, -1) + String.fromCharCode(prefix.charCodeAt(prefix.length - 1) + 1));
      for (let i = from; i < to;) {
        const n = Math.min(4096, to - i), ptr = await this.view(this.pathPtr + 8 * i, 8 * n), offs = [];
        for (let k = 0; k < n; k++) offs.push(u64(ptr, 8 * k));
        const lo = Math.min(...offs), span = Math.max(...offs) - lo + 4096, out = [];
        const block = span < 16e6 ? await this.read(lo, Math.min(span, this.size - lo)) : null;    // they sit together, so one read gets them all
        for (let k = 0; k < n; k++) {
          const got = block && ZimFile.parse(block, offs[k] - lo, i + k);
          out.push(got ? got.entry : await this.entryAt(i + k));
        }
        await onEntries(out, i + n - from, to - from);
        i += n;
      }
      return to - from;
    }

    async clusterAt(n) {
      if (n >= this.clusterCount) throw new ZimError("The guides file is damaged.");
      const last = n + 1 >= this.clusterCount, v = await this.view(this.clusterPtr + 8 * n, last ? 8 : 16), start = u64(v, 0);
      const end = Math.min(...[last ? 0 : u64(v, 8), ...this.edges].filter(x => x > start));
      const info = (await this.read(start, 1))[0];
      return {start: start + 1, end, squeezed: info & 15, wide: info & 16 ? 8 : 4};
    }
    // Where an uncompressed item sits in the file: pictures and the word index. -> {off, len}, or null if it's squeezed.
    async place(e) {
      const c = await this.clusterAt(e.cluster);
      if (c.squeezed > 1) return null;
      const v = await this.view(c.start + c.wide * e.blob, 2 * c.wide), at = o => c.wide === 8 ? u64(v, o) : v.getUint32(o, true);
      return {off: c.start + at(0), len: at(c.wide) - at(0)};
    }
    async squeezedBlob(e) {
      let c = this.clusters.get(e.cluster);
      if (c) this.clusters.delete(e.cluster);
      else c = (async () => {
        const c = await this.clusterAt(e.cluster);
        if (c.squeezed !== 5) throw new ZimError("This guides file is packed in a way RepairBench can't read.");
        return new Unpacker(await this.read(c.start, c.end - c.start), c.wide);
      })();
      this.clusters.set(e.cluster, c);
      c.catch(() => this.clusters.delete(e.cluster));
      if (this.clusters.size > 8) this.clusters.delete(this.clusters.keys().next().value);       // a few MB at most
      return (await c).blob(e.blob);
    }
    async bytes(e) { const p = await this.place(e); return p ? this.read(p.off, p.len) : this.squeezedBlob(e); }
    async follow(e) { for (let hops = 0; e && e.to !== undefined; hops++) { if (hops > 8) throw new ZimError("The guides file is damaged."); e = await this.entryAt(e.to); } return e; }
    // -> {bytes, mime, path} after following redirects, or null when it isn't in the file.
    async get(path, ns = "C") {
      const e = await this.follow(await this.find(path.replace(/^\/+/, ""), ns));
      return e && {bytes: await this.bytes(e), mime: this.mimes[e.mime] || "application/octet-stream", path: e.path};
    }
    async meta(name) { const e = await this.find(name, "M"); return e ? utf8.decode(await this.bytes(e)) : ""; }
  }
  return {ZimFile, ZimError, open: (read, size) => new ZimFile(read, size).open()};
})();
if (typeof module !== "undefined") module.exports = Zim;
