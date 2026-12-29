// guides.js - turns iFixit's pages into the steps, tools and parts RepairBench shows, and works out the kid mode hints.
//
// This is the phone's copy of repairbench/guide_parse.py and repairbench/kid.py. tests/test_phone.py runs both on the
// same guides and fails when their answers differ, so change them together.
"use strict";
const Guides = (() => {
  const IFIXIT = "https://www.ifixit.com/";
  const isGuide = p => p.startsWith("Guide/") || p.startsWith("Teardown/");
  // the way Python's quote(..., safe="/+-_.~") writes an address
  const quote = s => [...new TextEncoder().encode(s)].map(c => /[A-Za-z0-9\/+\-_.~]/.test(String.fromCharCode(c)) ? String.fromCharCode(c) : "%" + c.toString(16).toUpperCase().padStart(2, "0")).join("");
  const ifixitUrl = p => IFIXIT + quote(p.replace(/^\/+/, ""));
  const unquote = s => { try { return decodeURIComponent(s); } catch (e) { return s; } };
  const clean = s => (s || "").replace(/[\s\x1c-\x1f\x85]+/g, " ").trim();

  // A link inside a page, as a path in the guides file (null for outside links and page anchors).
  function resolve(page, src) {
    if (!src || /^(#|data:|javascript:|mailto:)/.test(src) || /^[a-z][a-z0-9+.-]*:/i.test(src) || src.startsWith("//")) return null;
    const out = page.split("/").slice(0, -1);
    const p = unquote(src.replace(/[?#].*$/, ""));
    if (p.startsWith("/")) out.length = 0;
    for (const bit of p.split("/")) {
      if (!bit || bit === ".") continue;
      if (bit === "..") { if (!out.length) return null; out.pop(); } else out.push(bit);
    }
    return out.join("/") || null;
  }

  // -- a small HTML reader: start tags, end tags and text, in order --
  const NAMED = /*ENTITIES*/{};
  const WIN = {128: 8364, 130: 8218, 131: 402, 132: 8222, 133: 8230, 134: 8224, 135: 8225, 136: 710, 137: 8240, 138: 352, 139: 8249, 140: 338, 142: 381, 145: 8216, 146: 8217, 147: 8220, 148: 8221, 149: 8226, 150: 8211, 151: 8212, 152: 732, 153: 8482, 154: 353, 155: 8250, 156: 339, 158: 382, 159: 376};
  const unescape = s => !s.includes("&") ? s : s.replace(/&(?:#(\d{1,8});?|#[xX]([0-9a-fA-F]{1,7});?|([A-Za-z][A-Za-z0-9]*);)/g, (all, d, x, name) => {
    if (name) return Object.hasOwn(NAMED, name) ? String.fromCodePoint(NAMED[name]) : all;
    const n = d ? parseInt(d, 10) : parseInt(x, 16);
    if (WIN[n]) return String.fromCodePoint(WIN[n]);
    return !n || n > 0x10ffff || n >= 0xd800 && n < 0xe000 ? "\ufffd" : String.fromCodePoint(n);
  });
  const TAG = /<(\/?)([a-zA-Z][^\s\/>]*)((?:"[^"]*"|'[^']*'|[^'">])*)>/y, ATTR = /([^\s=\/"'>][^\s=\/>]*)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+)))?/g;
  function walk(html, h) {
    let at = 0, text = 0;
    const flush = to => { if (to > text) h.text(unescape(html.slice(text, to))); };
    for (;;) {
      const lt = html.indexOf("<", at);
      if (lt < 0) break;
      if (html.startsWith("<!--", lt)) { flush(lt); const e = html.indexOf("-->", lt + 4); if (e < 0) return; at = text = e + 3; continue; }
      if (html[lt + 1] === "!" || html[lt + 1] === "?") { flush(lt); const e = html.indexOf(">", lt); if (e < 0) return; at = text = e + 1; continue; }
      TAG.lastIndex = lt;
      const m = TAG.exec(html);
      if (!m) { at = lt + 1; continue; }
      flush(lt); at = text = TAG.lastIndex;
      const tag = m[2].toLowerCase();
      if (m[1]) { h.end(tag); continue; }
      const attrs = {};
      for (const a of m[3].matchAll(ATTR)) { const k = a[1].toLowerCase(); attrs[k] = unescape(a[2] ?? a[3] ?? a[4] ?? ""); }
      h.start(tag, attrs);
      if (/\/\s*$/.test(m[3]) && !/=\s*[^\s"']*\/$/.test(m[3])) h.end(tag);
      else if (tag === "script" || tag === "style") {
        const e = html.toLowerCase().indexOf("</" + tag, at);
        if (e < 0) return;
        at = text = e;
      }
    }
    flush(html.length);
  }

  const VOID = new Set("area base br col embed hr img input link meta source track wbr".split(" "));
  function parse(html, page) {
    const out = {title: "", difficulty: "", time_required: "", introduction: "", conclusion: "", parts: [], tools: [], steps: [], image: null};
    let stack = [], text = null, step = null, line = null, list = null;
    const marked = m => stack.some(s => s.marks.has(m));
    function finish() {
      const kind = text.kind, t = clean(text.bits.join("")); text = null;
      if (kind === "title") out.title = out.title || t;
      else if (kind === "time") out.time_required = out.time_required || t;
      else if (kind === "difficulty") out.difficulty = out.difficulty || t.replace(/^difficulty\s*:?\s*/i, "");
      else if (kind === "item") { if (t && list && !out[list].includes(t)) out[list].push(t); }
      else if (kind === "line") { if (line) line.text = t; }
      else out[kind] = out[kind] || t;
    }
    walk(html, {
      start(tag, a) {
        const cls = new Set((a.class || "").split(/\s+/).filter(Boolean)), marks = new Set();
        if (tag === "h1" && cls.has("guide-title")) marks.add("title");
        if (cls.has("guide-time-required")) marks.add("time");
        if (cls.has("guide-difficulty")) marks.add("difficulty");
        if (tag === "ul" && (cls.has("item-list-parts") || cls.has("item-list-tools"))) { list = cls.has("item-list-parts") ? "parts" : "tools"; marks.add("list"); }
        if ("data-guide-introduction" in a) marks.add("introduction");
        if (cls.has("conclusionText")) marks.add("conclusion");
        if (tag === "li" && cls.has("step") && cls.has("step-wrapper")) { step = {number: out.steps.length + 1, lines: [], images: []}; out.steps.push(step); marks.add("step"); }
        if (tag === "li" && step && marked("step-lines")) {
          let level = 0, kind = "";
          for (const c of cls) { const m = /^level-(\d+)$/.exec(c); if (m) { level = +m[1]; break; } }
          for (const k of ["caution", "note", "reminder", "warning"]) if ([...cls].some(c => c.includes(k))) { kind = k; break; }
          line = {text: "", level, kind}; step.lines.push(line); marks.add("line");
        }
        if (tag === "ul" && cls.has("step-lines")) marks.add("step-lines");
        if (tag === "img") {
          const p = resolve(page, a.src);
          if (p) {
            if (step && cls.has("stepImage") && !step.images.includes(p)) step.images.push(p);
            else if (out.image === null && marked("guide-intro")) out.image = p;
          }
        }
        if (a.id === "guide-intro") marks.add("guide-intro");
        if (VOID.has(tag)) return;
        stack.push({tag, marks});
        if (text) return;
        const kind = ["title", "time", "difficulty", "introduction", "conclusion", "line"].find(k => marks.has(k)) || (tag === "a" && list && marked("list") ? "item" : "");
        if (kind) text = {kind, bits: [], depth: stack.length};
      },
      end(tag) {
        if (VOID.has(tag)) return;
        let i = stack.length - 1; while (i >= 0 && stack[i].tag !== tag) i--;
        if (i < 0) return;
        while (stack.length > i) {
          const {marks} = stack.pop();
          if (text && stack.length < text.depth) finish();
          if (marks.has("list")) list = null;
          if (marks.has("line")) line = null;
          if (marks.has("step")) step = null;
        }
      },
      text(t) { if (text) text.bits.push(t); },
    });
    for (const s of out.steps) s.lines = s.lines.filter(l => l.text);
    out.steps = out.steps.filter(s => s.lines.length || s.images.length);
    out.steps.forEach((s, i) => { s.number = i + 1; });
    const id = /\/(\d+)\/?$/.exec(page);
    return {...out, path: page, id: id ? +id[1] : null, ifixit_url: ifixitUrl(page), kind: page.startsWith("Teardown/") ? "teardown" : "guide"};
  }

  // -- kid mode hints (kid.py) --
  const NUM = {a: 1, an: 1, one: 1, the: 1, single: 1, two: 2, both: 2, pair: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10, eleven: 11, twelve: 12,
    thirteen: 13, fourteen: 14, fifteen: 15, sixteen: 16, twenty: 20};
  const ACTIONS = /*ACTIONS*/[], GROWNUP = /*GROWNUP*/[];
  const RX = p => new RegExp(p, "i");
  const actions = ACTIONS.map(([id, label, p]) => ({id, label, rx: RX(p)})), grown = GROWNUP.map(([id, label, text, p]) => ({id, label, text, rx: RX(p)}));
  const RISK = RX(/*RISK*/""), WALL = RX(/*WALL*/""), CHARGE = RX(/*CHARGE*/""), NOT_OUT = RX(/*NOT_OUT*/"");
  const COUNT = "(?:(?<![\\w.])\\d{1,2}(?![\\w.])(?!\\s*(?:(?:mm|cm|in|inch)\\b|\"|\\u2033))|\\b(?:" + Object.keys(NUM).join("|") + ")\\b)";
  const SCREWS = new RegExp("(" + COUNT + ")\\s+(?:(?!" + COUNT + ")\\S+\\s+){0,5}?(screws?)\\b", "gi");
  function screwsIn(t) {
    if (NOT_OUT.test(t)) return 0;
    let n = 0;
    for (const m of t.matchAll(SCREWS)) {
      const w = m[1].toLowerCase(), noun = m[2].toLowerCase();
      if (["a", "an", "the"].includes(w) && noun === "screws") continue;
      n += /^\d+$/.test(w) ? +w : NUM[w];
    }
    return Math.min(n, 40);
  }
  const sum = a => a.reduce((x, y) => x + y, 0);
  const screwsInStep = s => sum((s.lines || []).filter(l => l.level).map(l => screwsIn(l.text))) || sum((s.lines || []).filter(l => !l.level).map(l => screwsIn(l.text)));
  function hints(s) {
    const t = (s.lines || []).map(l => l.text || "").join(" ");
    return {actions: actions.filter(a => a.rx.test(t)).slice(0, 3).map(({id, label}) => ({id, label})), screws: screwsInStep(s),
      grownup: grown.filter(g => g.rx.test(t) && (g.id !== "battery" || RISK.test(t))).map(({id, label, text}) => ({id, label, text})),
      careful: (s.lines || []).filter(l => (l.kind === "caution" || l.kind === "warning") && l.text).map(l => l.text)};
  }
  function annotate(g) {
    const steps = (g.steps || []).map(hints), title = g.title || "", ready = [];
    if (CHARGE.test(title)) ready.push({id: "charge", label: "Grown-up only", text: "This kind of device can hold a deadly charge even unplugged. A grown-up should do the inside steps."});
    else if (WALL.test(title)) ready.push({id: "mains", label: "Wall power", text: "This plugs into the wall. Unplug it before you start, and have a grown-up check."});
    const flagged = new Set(steps.flatMap(s => s.grownup.map(c => c.id))), tools = (g.tools || []).join(" ");
    for (const c of grown) if ((c.id === "heat" || c.id === "sharp") && c.rx.test(tools)) flagged.add(c.id);
    for (const c of ready) flagged.delete(c.id);
    const names = {charge: "stored charge", mains: "wall power", battery: "a battery", heat: "heat", sharp: "sharp things"}, f = grown.map(c => c.id).filter(id => flagged.has(id)).map(id => names[id]);
    if (f.length) ready.push({id: "heads-up", label: "Heads-up", text: "Some steps have " + (f.length === 1 ? f[0] : f.slice(0, -1).join(", ") + " and " + f[f.length - 1]) + ". They're marked with a grown-up card when you get there."});
    return {steps, ready, screws_total: sum(steps.map(s => s.screws))};
  }
  return {parse, annotate, isGuide, ifixitUrl, resolve, unescape};
})();
if (typeof module !== "undefined") module.exports = Guides;
