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
  const NAMED = {"AElig":198,"Aacute":193,"Acirc":194,"Agrave":192,"Alpha":913,"Aring":197,"Atilde":195,"Auml":196,"Beta":914,"Ccedil":199,"Chi":935,"Dagger":8225,"Delta":916,"ETH":208,"Eacute":201,"Ecirc":202,"Egrave":200,"Epsilon":917,"Eta":919,"Euml":203,"Gamma":915,"Iacute":205,"Icirc":206,"Igrave":204,"Iota":921,"Iuml":207,"Kappa":922,"Lambda":923,"Mu":924,"Ntilde":209,"Nu":925,"OElig":338,"Oacute":211,"Ocirc":212,"Ograve":210,"Omega":937,"Omicron":927,"Oslash":216,"Otilde":213,"Ouml":214,"Phi":934,"Pi":928,"Prime":8243,"Psi":936,"Rho":929,"Scaron":352,"Sigma":931,"THORN":222,"Tau":932,"Theta":920,"Uacute":218,"Ucirc":219,"Ugrave":217,"Upsilon":933,"Uuml":220,"Xi":926,"Yacute":221,"Yuml":376,"Zeta":918,"aacute":225,"acirc":226,"acute":180,"aelig":230,"agrave":224,"alefsym":8501,"alpha":945,"amp":38,"and":8743,"ang":8736,"aring":229,"asymp":8776,"atilde":227,"auml":228,"bdquo":8222,"beta":946,"brvbar":166,"bull":8226,"cap":8745,"ccedil":231,"cedil":184,"cent":162,"chi":967,"circ":710,"clubs":9827,"cong":8773,"copy":169,"crarr":8629,"cup":8746,"curren":164,"dArr":8659,"dagger":8224,"darr":8595,"deg":176,"delta":948,"diams":9830,"divide":247,"eacute":233,"ecirc":234,"egrave":232,"empty":8709,"emsp":8195,"ensp":8194,"epsilon":949,"equiv":8801,"eta":951,"eth":240,"euml":235,"euro":8364,"exist":8707,"fnof":402,"forall":8704,"frac12":189,"frac14":188,"frac34":190,"frasl":8260,"gamma":947,"ge":8805,"gt":62,"hArr":8660,"harr":8596,"hearts":9829,"hellip":8230,"iacute":237,"icirc":238,"iexcl":161,"igrave":236,"image":8465,"infin":8734,"int":8747,"iota":953,"iquest":191,"isin":8712,"iuml":239,"kappa":954,"lArr":8656,"lambda":955,"lang":9001,"laquo":171,"larr":8592,"lceil":8968,"ldquo":8220,"le":8804,"lfloor":8970,"lowast":8727,"loz":9674,"lrm":8206,"lsaquo":8249,"lsquo":8216,"lt":60,"macr":175,"mdash":8212,"micro":181,"middot":183,"minus":8722,"mu":956,"nabla":8711,"nbsp":160,"ndash":8211,"ne":8800,"ni":8715,"not":172,"notin":8713,"nsub":8836,"ntilde":241,"nu":957,"oacute":243,"ocirc":244,"oelig":339,"ograve":242,"oline":8254,"omega":969,"omicron":959,"oplus":8853,"or":8744,"ordf":170,"ordm":186,"oslash":248,"otilde":245,"otimes":8855,"ouml":246,"para":182,"part":8706,"permil":8240,"perp":8869,"phi":966,"pi":960,"piv":982,"plusmn":177,"pound":163,"prime":8242,"prod":8719,"prop":8733,"psi":968,"quot":34,"rArr":8658,"radic":8730,"rang":9002,"raquo":187,"rarr":8594,"rceil":8969,"rdquo":8221,"real":8476,"reg":174,"rfloor":8971,"rho":961,"rlm":8207,"rsaquo":8250,"rsquo":8217,"sbquo":8218,"scaron":353,"sdot":8901,"sect":167,"shy":173,"sigma":963,"sigmaf":962,"sim":8764,"spades":9824,"sub":8834,"sube":8838,"sum":8721,"sup":8835,"sup1":185,"sup2":178,"sup3":179,"supe":8839,"szlig":223,"tau":964,"there4":8756,"theta":952,"thetasym":977,"thinsp":8201,"thorn":254,"tilde":732,"times":215,"trade":8482,"uArr":8657,"uacute":250,"uarr":8593,"ucirc":251,"ugrave":249,"uml":168,"upsih":978,"upsilon":965,"uuml":252,"weierp":8472,"xi":958,"yacute":253,"yen":165,"yuml":255,"zeta":950,"zwj":8205,"zwnj":8204,"apos":39};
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
  const ACTIONS = [["unscrew","Unscrew","\\b(unscrew|screws?|torx|phillips|pentalobe|tri-?point|standoffs?|bolts?)\\b"],["pry","Pry gently","\\b(pry|prying|spudger|opening (pick|tool)|wedge|halberd|separate the|pop (it|the) )"],["unplug","Unplug","\\b(disconnect|connectors?|unplug|ribbon cable|flex cable|zif|cable)\\b"],["peel","Peel","\\b(peel|adhesive|tape|glue|sticker)"],["heat","Warm it up","\\b(heat|iopener|hair ?dryer|warm)"],["solder","Solder","\\b(solder|desolder)"],["lift","Lift out","\\b(lift|remove|take out|pull (out|off|away)|slide (out|off)|swing (open|up))"],["clean","Clean","\\b(clean|isopropyl|alcohol|wipe|brush|dust)"],["putback","Put back","\\b(reassembl|reinstall|re-?attach|put (it )?back|replace the|install the new)"]], GROWNUP = [["charge","Grown-up only","Parts in here can hold a deadly charge even after unplugging. This step is for a grown-up only.","\\b(capacitors?|microwave|magnetron|crt|flyback|high[- ]voltage)\\b"],["mains","Wall power","This part runs on wall power. Make sure it's unplugged, and have a grown-up check before touching it.","\\b(power supply|psu|mains|outlet|wall socket|ac (power|adapter|cord|line)|power cord|line voltage|1[12]0 ?v|2[234]0 ?v)\\b"],["battery","Battery","Lithium batteries can catch fire if they're bent, poked or pried hard. Get a grown-up for this one.","\\b(lithium|li-?ion|li-?po|batter(y|ies))\\b"],["heat","Hot tool","This step uses heat. A grown-up should handle the hot tool.","\\b((de)?solder(ing)?|heat gun|iopener|hot air|hair ?dryer|hot plate|heat(ed|ing)?|hot)\\b"],["sharp","Sharp","Picks, blades and glass can cut. Go slowly, with a grown-up next to you.","\\b(blades?|razor|knife|x-?acto|scalpel|opening picks?|glass|shards?|shatter(ed)?|cracked|sharp)\\b"]];
  const RX = p => new RegExp(p, "i");
  const actions = ACTIONS.map(([id, label, p]) => ({id, label, rx: RX(p)})), grown = GROWNUP.map(([id, label, text, p]) => ({id, label, text, rx: RX(p)}));
  const RISK = RX("\\b(pry|prying|remov|adhesive|peel|bend|bent|punctur|lift|swell|swollen|pull|disconnect|unplug)"), WALL = RX("\\b(tv|television|monitor|microwave|power supply|psu|refrigerator|fridge|freezer|washer|washing machine|dryer|dishwasher|oven|stove|range hood|toaster|coffee maker|espresso|kettle|blender|mixer|vacuum|air conditioner|space heater|heater|printer|amplifier|speaker|lamp|fan)\\b"), CHARGE = RX("\\b(microwave|crt)\\b"), NOT_OUT = RX("\\b(don'?t|do not|never|reassembl|reinstall|tighten|replace the|put back|re-?attach)");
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
