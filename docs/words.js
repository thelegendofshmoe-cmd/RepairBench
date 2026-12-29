// words.js - searches the word index inside Kiwix's guides file (the words in every step, not just titles).
//
// Kiwix builds that index with Xapian and stores it as one read-only database in the file. This reads just enough of
// Xapian's published "glass" layout to look up a few words and rank what matches the way the computer version does.
"use strict";
const Words = (() => {
  // -- English word endings (Snowball's "English" rules), so "screws" finds "screw" --
  const V = "aeiouy", isV = c => V.includes(c), DOUBLE = /(bb|dd|ff|gg|mm|nn|pp|rr|tt)$/, LI = /[cdeghkmnrt]li$/;
  const ODD = {skis: "ski", skies: "sky", dying: "die", lying: "lie", tying: "tie", idly: "idl", gently: "gentl", ugly: "ugli", early: "earli", only: "onli", singly: "singl",
    sky: "sky", news: "news", howe: "howe", atlas: "atlas", cosmos: "cosmos", bias: "bias", andes: "andes"};
  const KEEP = new Set(["inning", "outing", "canning", "herring", "earring", "proceed", "exceed", "succeed"]);
  const has = (w, s) => w.length >= s.length && w.endsWith(s), cut = (w, n) => w.slice(0, w.length - n);
  const anyV = s => /[aeiouy]/.test(s);
  function region(w, from) { for (let i = from + 1; i < w.length; i++) if (!isV(w[i]) && isV(w[i - 1])) return i + 1; return w.length; }
  const shortEnd = w => w.length === 2 ? isV(w[0]) && !isV(w[1]) : w.length > 2 && !/[aeiouywxY]/.test(w[w.length - 1]) && isV(w[w.length - 2]) && !isV(w[w.length - 3]);
  function stem(w) {
    if (w.length <= 2) return w;
    if (Object.hasOwn(ODD, w)) return ODD[w];
    if (w[0] === "'") w = w.slice(1);
    w = w.replace(/^y/, "Y").replace(/([aeiouy])y/g, "$1Y");
    const pre = /^(gener|commun|arsen)/.exec(w), r1 = pre ? pre[0].length : region(w, 0), r2 = region(w, r1);
    const in1 = s => w.length - s.length >= r1, in2 = s => w.length - s.length >= r2;
    w = w.replace(/('s'|'s|')$/, "");
    if (has(w, "sses")) w = cut(w, 2);
    else if (/(ied|ies)$/.test(w)) w = cut(w, w.length > 4 ? 2 : 1);
    else if (/s$/.test(w) && !/(us|ss)$/.test(w) && anyV(cut(w, 2))) w = cut(w, 1);
    if (KEEP.has(w)) return w;
    let m;
    if ((m = /(eedly|eed)$/.exec(w))) { if (in1(m[0])) w = cut(w, m[0].length) + "ee"; }
    else if ((m = /(ingly|edly|ing|ed)$/.exec(w)) && anyV(cut(w, m[0].length))) {
      w = cut(w, m[0].length);
      if (/(at|bl|iz)$/.test(w)) w += "e"; else if (DOUBLE.test(w)) w = cut(w, 1); else if (shortEnd(w) && r1 >= w.length) w += "e";
    }
    if (/[^aeiouy][yY]$/.test(w) && w.length > 2) w = cut(w, 1) + "i";
    const two = [["ization", "ize"], ["ational", "ate"], ["fulness", "ful"], ["ousness", "ous"], ["iveness", "ive"], ["tional", "tion"], ["biliti", "ble"], ["lessli", "less"], ["entli", "ent"], ["ation", "ate"],
      ["alism", "al"], ["aliti", "al"], ["ousli", "ous"], ["iviti", "ive"], ["fulli", "ful"], ["enci", "ence"], ["anci", "ance"], ["abli", "able"], ["izer", "ize"], ["ator", "ate"], ["alli", "al"], ["bli", "ble"], ["ogi", "og"], ["li", ""]];
    for (const [a, b] of two) if (has(w, a)) { if (in1(a) && (a !== "ogi" || has(w, "logi")) && (a !== "li" || LI.test(w))) w = cut(w, a.length) + b; break; }
    const three = [["ational", "ate"], ["tional", "tion"], ["alize", "al"], ["icate", "ic"], ["iciti", "ic"], ["ative", ""], ["ical", "ic"], ["ness", ""], ["ful", ""]];
    for (const [a, b] of three) if (has(w, a)) { if (in1(a) && (a !== "ative" || in2(a))) w = cut(w, a.length) + b; break; }
    for (const a of ["ement", "ance", "ence", "able", "ible", "ment", "ant", "ent", "ism", "ate", "iti", "ous", "ive", "ize", "ion", "al", "er", "ic"])
      if (has(w, a)) { if (in2(a) && (a !== "ion" || /[st]ion$/.test(w))) w = cut(w, a.length); break; }
    if (has(w, "e")) { if (in2("e") || in1("e") && !shortEnd(cut(w, 1))) w = cut(w, 1); }
    else if (has(w, "ll") && in2("l")) w = cut(w, 1);
    return w.replace(/Y/g, "y");
  }

  const text = new TextEncoder();
  const cmp = (a, b) => { const n = Math.min(a.length, b.length); for (let i = 0; i < n; i++) if (a[i] !== b[i]) return a[i] - b[i]; return a.length - b.length; };
  class Cur {                                   // walks through packed numbers
    constructor(b, at = 0) { this.b = b; this.at = at; }
    num() { let n = 0, m = 1, c; do { c = this.b[this.at++]; if (c === undefined) throw new Error("The word index is damaged."); n += (c & 127) * m; m *= 128; } while (c & 128); return n; }
    skip(n) { this.at += n; }
    get more() { return this.at < this.b.length; }
  }
  // Document numbers inside keys are packed so that they sort: two bytes, or a leading 1 bit for each byte more than that.
  function sortable(b, at) {
    let more = 1, mask = 0x80, first = b[at];
    while (first & mask) { more++; first &= ~mask; mask >>= 1; }
    let n = first;
    for (let i = 1; i <= more; i++) n = n * 256 + b[at + i];
    return n;
  }
  function packSortable(n) {
    let more = 1; while (n >= 2 ** (8 * more + 8 - more)) more++;
    const out = [];
    for (let i = 0; i < more; i++) { out.unshift(n % 256); n = Math.floor(n / 256); }
    out.unshift((0xff << (9 - more)) & 255 | n);
    return out;
  }
  async function inflate(b) { return new Uint8Array(await new Response(new Blob([b]).stream().pipeThrough(new DecompressionStream("deflate-raw"))).arrayBuffer()); }

  class Index {
    // read(offset, length) -> Promise<Uint8Array>, with offset 0 at the start of the index
    constructor(read) { this.read = read; this.blocks = new Map(); this.lengths = null; }
    async open() {
      const h = await this.read(0, 2048);
      if (String.fromCharCode(...h.subarray(2, 14)) !== "Xapian Glass") throw new Error("The word index is in a layout RepairBench doesn't know.");
      const c = new Cur(h, 32); c.num();
      this.tables = [];
      for (let i = 0; i < 6; i++) {
        const root = c.num(), v = c.num(), entries = c.num(), size = c.num() * 2048; c.num();
        c.skip(c.num());
        this.tables.push({root, level: v >> 2, fake: v & 1, entries, size});
      }
      this.docs = c.num(); c.num(); c.num(); c.num(); c.num(); c.num(); this.total = c.num();
      this.mean = this.total / Math.max(1, this.docs);
      return this;
    }
    block(t, n) {
      const key = t.size + ":" + n;
      let b = this.blocks.get(key);
      if (!b) {
        b = this.read(n * t.size, t.size);
        this.blocks.set(key, b); b.catch(() => this.blocks.delete(key));
        if (this.blocks.size > 200) this.blocks.delete(this.blocks.keys().next().value);
      }
      return b;
    }
    static items(b) { const out = []; for (let i = 11, end = b[9] * 256 + b[10]; i < end; i += 2) out.push(b[i] * 256 + b[i + 1]); return out; }
    static key(b, at) { return b.subarray(at + 1, at + 1 + b[at]); }

    // Walks the entries of a table in key order, starting at the last one that isn't after `key`.
    async *from(t, key) {
      if (t.fake || !t.entries) return;
      const path = [];
      let n = t.root;
      for (let level = t.level; ; level--) {
        const b = await this.block(t, n), items = Index.items(b), skip = level ? 4 : 2;
        let lo = 0, hi = items.length - 1;
        while (lo < hi) { const mid = (lo + hi + 1) >> 1; if (cmp(Index.key(b, items[mid] + skip), key) <= 0) lo = mid; else hi = mid - 1; }
        path.push({b, items, i: lo});
        if (!level) break;
        n = new DataView(b.buffer, b.byteOffset).getUint32(items[lo]);
      }
      for (;;) {
        const leaf = path[path.length - 1];
        for (; leaf.i < leaf.items.length; leaf.i++) {
          const at = leaf.items[leaf.i], w = leaf.b[at] * 256 + leaf.b[at + 1], k = Index.key(leaf.b, at + 2), end = at + (w & 0x1fff) + 3;
          const first = !!(w & 0x2000), start = at + 3 + k.length + (first ? 0 : 2);
          yield {key: k, first, last: !!(w & 0x4000), squeezed: !!(w & 0x8000), data: leaf.b.subarray(start, end)};
        }
        let d = path.length - 2;
        while (d >= 0 && path[d].i + 1 >= path[d].items.length) d--;
        if (d < 0) return;
        path[d].i++;
        for (; d < path.length - 1; d++) {
          const up = path[d], b = await this.block(t, new DataView(up.b.buffer, up.b.byteOffset).getUint32(up.items[up.i]));
          path[d + 1] = {b, items: Index.items(b), i: 0};
        }
      }
    }
    // Whole entries (long ones are kept in pieces) whose key starts with `prefix`; `at` is where to start.
    async *entries(t, prefix, at) {
      let parts = null;
      for await (const e of this.from(t, at || prefix)) {
        if (cmp(e.key, at || prefix) < 0) continue;
        if (cmp(e.key.subarray(0, prefix.length), prefix) !== 0) return;
        if (e.first) parts = [];
        if (!parts) continue;
        parts.push(e.data);
        if (!e.last) continue;
        let data = parts.length === 1 ? parts[0] : await new Response(new Blob(parts)).arrayBuffer().then(x => new Uint8Array(x));
        if (e.squeezed) data = await inflate(data);
        yield {key: e.key, data};
        parts = null;
      }
    }

    // Every document a word is in: {ids, counts}. "" gives every document's length instead.
    async posts(word) {
      const k = word ? text.encode(word) : new Uint8Array([0, 0xe0]), ids = [], counts = [];
      let n = 0;
      for await (const e of this.entries(this.tables[0], k)) {
        let c, id;
        if (e.key.length === k.length) { c = new Cur(e.data); c.num(); c.num(); id = c.num() + 1; }
        else if (word ? e.key[k.length] === 0 && e.key[k.length + 1] !== 0xff : true) { c = new Cur(e.data); id = sortable(e.key, k.length + (word ? 1 : 0)); }
        else { if (n) break; continue; }                       // a longer word that starts the same
        n++;
        const lastPiece = c.b[c.at] === 49; c.skip(1); c.num();
        for (;;) { ids.push(id); counts.push(c.num()); if (!c.more) break; id += c.num() + 1; }
        if (lastPiece) break;
      }
      return n ? {ids, counts} : null;
    }
    // Every document with a word that starts like this one ("batt" finds "battery"), as one list.
    async startingWith(word) {
      const k = text.encode(word), all = new Map();
      let terms = 0, id = 0;
      for await (const e of this.entries(this.tables[0], k)) {
        const z = e.key.indexOf(0), c = new Cur(e.data);
        if (z < 0) { if (++terms > 300) break; c.num(); c.num(); id = c.num() + 1; } else id = sortable(e.key, z + 1);
        c.skip(1); c.num();
        for (;;) { const n = c.num(); all.set(id, Math.max(n, all.get(id) || 0)); if (!c.more) break; id += c.num() + 1; }
      }
      if (!all.size) return null;
      const ids = [...all.keys()].sort((a, b) => a - b);
      return {ids, counts: ids.map(i => all.get(i))};
    }
    async dataOf(id) {
      const k = new Uint8Array(packSortable(id));
      for await (const e of this.entries(this.tables[1], k)) return new TextDecoder().decode(e.data).replace(/^C\//, "");       // "C/" is Kiwix's shelf for pages
      return "";
    }

    // Pages with every word, best first (Xapian's usual BM25 ranking). -> their paths
    // partial: the last word may be the start of one, for searching titles. want(path) -> whether to keep it.
    async search(query, limit, partial, want) {
      const words = [...new Set(split(query))];
      if (!words.length) return [];
      const lists = [];
      for (const [i, w] of words.entries()) {
        const p = partial && i === words.length - 1 ? await this.startingWith(w)
          : await this.posts("Z" + stem(w)) || await this.posts(stem(w)) || await this.posts(w);
        if (!p) return [];
        lists.push(p);
      }
      if (!this.lengths) this.lengths = this.posts("").then(p => {
        const at = new Uint32Array(p ? p.ids[p.ids.length - 1] + 1 : 0);
        if (p) p.ids.forEach((id, i) => { at[id] = p.counts[i]; });
        return at;
      }).catch(e => { this.lengths = null; throw e; });
      const len = await this.lengths;
      lists.sort((a, b) => a.ids.length - b.ids.length);
      let hits = null;
      for (const p of lists) {
        const tf = p.ids.length; let w = (this.docs - tf + 0.5) / (tf + 0.5); if (w < 2) w = w * 0.5 + 1;
        const idf = Math.log(w) * 2, next = new Map();
        for (let i = 0; i < p.ids.length; i++) {
          const id = p.ids[i], had = hits ? hits.get(id) : 0;
          if (had === undefined) continue;
          const norm = Math.max((len[id] || this.mean) / this.mean, 0.5), c = p.counts[i];
          next.set(id, had + idf * c / (0.5 * norm + 0.5 + c));
        }
        hits = next;
      }
      const best = [...hits].sort((a, b) => b[1] - a[1] || a[0] - b[0]), out = [];
      for (let i = 0; i < best.length && i < limit * 20 && out.length < limit; i++) { const d = await this.dataOf(best[i][0]); if (d && (!want || want(d))) out.push(d); }
      return out;
    }
  }
  // Text -> the words Xapian would index: lower case, no accents, and "3.5" or "don't" kept whole.
  function split(s) {
    return (String(s || "").toLowerCase().normalize("NFD").replace(/\p{M}+/gu, "").normalize("NFC")
      .match(/[\p{L}\p{N}_]+(?:(?:['\u2019&](?=[\p{L}\p{N}_])|[.,;](?=\p{N})(?<=\p{N}.))[\p{L}\p{N}_]+)*(?:\+{1,2}(?![\p{L}\p{N}_])|#(?![\p{L}\p{N}_]))?/gu) || []).map(w => w.replace(/\u2019/g, "'"));
  }
  return {Index, stem, split, open: read => new Index(read).open()};
})();
if (typeof module !== "undefined") module.exports = Words;
