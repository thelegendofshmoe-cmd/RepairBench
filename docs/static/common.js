// Phone version: sw.js answers for the workbench computer. This starts it, and holds the pages' questions until it's up.
const PhoneReady = (async () => {
  if (!("serviceWorker" in navigator)) throw new Error("This browser can't run RepairBench on the phone. Open it in Chrome.");
  const sw = navigator.serviceWorker, reg = await sw.register("sw.js", {updateViaCache: "none"});
  await sw.ready;
  if (sw.controller) return;
  await new Promise((ok, no) => {
    sw.addEventListener("controllerchange", () => ok(), {once: true});
    reg.active.postMessage("claim");
    setTimeout(() => sw.controller ? ok() : no(new Error("RepairBench didn't start. Close it and open it again.")), 8000);
  });
})();
PhoneReady.catch(() => {});
{ const ask = window.fetch.bind(window); window.fetch = async (u, o) => { if (typeof u === "string" && /^(api|zim)\//.test(u)) await PhoneReady; return ask(u, o); }; }

// Shared bits for RepairBench's pages.
function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c])); }
function zimUrl(path) { return "zim/" + path.split("/").map(encodeURIComponent).join("/"); }
async function api(url, opts) {
  let r;
  try { r = await fetch(url, opts); }
  catch (e) { throw new Error("RepairBench didn't answer. Close it and open it again."); }
  let data = {};
  try { data = await r.json(); } catch (e) {}
  if (!r.ok) throw new Error(data.error || ("Error " + r.status));
  return data;
}
function post(url, body) {
  return api(url, { method: "POST", headers: { "Content-Type": "application/json", "X-RepairBench": "1" }, body: JSON.stringify(body || {}) });
}
function gb(bytes) { return (bytes / 1e9).toFixed(1) + " GB"; }

// Small line icons (24 x 24, drawn with the text colour).
const ICON = (() => {
  const p = {
    logo: '<path d="M14.7 6.3a4 4 0 0 0-5.4 5.2L3.6 17.2a1.6 1.6 0 0 0 2.2 2.2l5.7-5.7a4 4 0 0 0 5.2-5.4l-2.5 2.5-2.1-.4-.4-2.1z"/>',
    search: '<circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/>',
    camera: '<path d="M4 8h3l2-3h6l2 3h3v11H4z"/><circle cx="12" cy="13" r="3.5"/>',
    star: '<path d="M12 3.5l2.6 5.3 5.9.9-4.3 4.1 1 5.8-5.2-2.7-5.2 2.7 1-5.8-4.3-4.1 5.9-.9z"/>',
    gear: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/>',
    kid: '<circle cx="12" cy="7" r="3.2"/><path d="M6 21v-5a6 6 0 0 1 12 0v5"/>',
    back: '<path d="M15 5l-7 7 7 7"/>',
    more: '<circle cx="12" cy="5" r="1.4"/><circle cx="12" cy="12" r="1.4"/><circle cx="12" cy="19" r="1.4"/>',
    check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    list: '<path d="M9 6h11M9 12h11M9 18h11"/><path d="M4.5 6h.01M4.5 12h.01M4.5 18h.01"/>',
    clock: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
    gauge: '<path d="M4 17a8 8 0 1 1 16 0"/><path d="M12 17l4-5"/>',
    steps: '<path d="M4 19h5v-5h5V9h5V4"/>',
    tool: '<path d="M14.7 6.3a4 4 0 0 0-5.4 5.2L3.6 17.2a1.6 1.6 0 0 0 2.2 2.2l5.7-5.7a4 4 0 0 0 5.2-5.4l-2.5 2.5-2.1-.4-.4-2.1z"/>',
    part: '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/><path d="M4 7.5l8 4.5 8-4.5M12 12v9"/>',
    alert: '<path d="M12 4l9 16H3z"/><path d="M12 10v4M12 17h.01"/>',
    info: '<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5M12 8h.01"/>',
    note: '<path d="M5 4h10l4 4v12H5z"/><path d="M14 4v5h5M8 13h8M8 17h5"/>',
    sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4"/>',
    text: '<path d="M4 19l5-14 5 14M5.8 14h6.4"/><path d="M15 19l3-8 3 8M15.9 16.5h4.2"/>',
    link: '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
    page: '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4"/>',
    history: '<path d="M3.5 12a8.5 8.5 0 1 0 2.5-6"/><path d="M3 4v4h4M12 8v4l3 2"/>',
    play: '<path d="M8 5l11 7-11 7z"/>',
    trophy: '<path d="M8 4h8v5a4 4 0 0 1-8 0z"/><path d="M8 6H5a3 3 0 0 0 3 4M16 6h3a3 3 0 0 1-3 4M12 13v4M8.5 20h7"/>',
    x: '<path d="M6 6l12 12M18 6L6 18"/>',
    mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21M8.5 21h7"/>',
    speaker: '<path d="M4 9.5h3.5L12 5.5v13l-4.5-4H4z"/><path d="M15.5 9a4 4 0 0 1 0 6M18 6.5a7.5 7.5 0 0 1 0 11"/>',
    cloud: '<path d="M7 18.5h10a4 4 0 0 0 .6-7.95A5.5 5.5 0 0 0 7 9.5a4.5 4.5 0 0 0 0 9z"/><path d="M12 11v5M9.8 13.8L12 16l2.2-2.2"/>',
    offline: '<path d="M3 3l18 18"/><path d="M8.5 8.6A5.5 5.5 0 0 1 17.6 10.55 4 4 0 0 1 19.4 17.7M16 18.5H7a4.5 4.5 0 0 1-1.6-8.7"/>',
    pin: '<path d="M12 21s-6.5-6-6.5-11a6.5 6.5 0 0 1 13 0c0 5-6.5 11-6.5 11z"/><circle cx="12" cy="10" r="2.3"/>',
    chat: '<path d="M4.5 5.5h15a1.5 1.5 0 0 1 1.5 1.5v9a1.5 1.5 0 0 1-1.5 1.5H10l-4.5 3.5V17.5h-1A1.5 1.5 0 0 1 3 16V7a1.5 1.5 0 0 1 1.5-1.5z"/><path d="M8 10.5h8M8 13.5h5"/>',
    download: '<path d="M12 4v11M7.5 10.5L12 15l4.5-4.5M5 19.5h14"/>',
    trash: '<path d="M4.5 7h15M10 7V4.5h4V7M6.5 7l1 13h9l1-13M10 11v6M14 11v6"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    cart: '<path d="M3 4h2.5l2 11h10l2-8H6.3"/><circle cx="9" cy="19.5" r="1.4"/><circle cx="16.5" cy="19.5" r="1.4"/>',
    undo: '<path d="M8.5 5L4 9.5 8.5 14"/><path d="M4 9.5h10a5.5 5.5 0 0 1 0 11h-3"/>',
    edit: '<path d="M4 20l1-4.5L16.5 4a2.1 2.1 0 0 1 3 3L8 18.8z"/><path d="M14.5 6l3.5 3.5"/>',
    copy: '<rect x="8.5" y="8.5" width="11.5" height="11.5" rx="2"/><path d="M15.5 5.5V5a1.5 1.5 0 0 0-1.5-1.5H5A1.5 1.5 0 0 0 3.5 5v9A1.5 1.5 0 0 0 5 15.5h.5"/>',
    up: '<path d="M6 14.5l6-6 6 6"/>',
    down: '<path d="M6 9.5l6 6 6-6"/>',
    shield: '<path d="M12 3l7.5 3v5.5c0 4.5-3 8-7.5 9.5-4.5-1.5-7.5-5-7.5-9.5V6z"/><path d="M8.8 12l2.3 2.3 4.1-4.4"/>',
    folder: '<path d="M3.5 6.5A1.5 1.5 0 0 1 5 5h4l2 2.5h8A1.5 1.5 0 0 1 20.5 9v9a1.5 1.5 0 0 1-1.5 1.5H5A1.5 1.5 0 0 1 3.5 18z"/>',
    device: '<rect x="6" y="3" width="12" height="18" rx="2"/><path d="M11 18h2"/>',
  };
  const fill = {play: true};
  return (name, cls) => '<svg class="ico i-' + name + (cls ? " " + cls : "") + '" viewBox="0 0 24 24" aria-hidden="true"' +
    (fill[name] ? ' data-fill="1"' : "") + '>' + (p[name] || "") + '</svg>';
})();

// What this device remembers: guides in progress, saved guides, recently opened ones, checklists and notes.
// It stays in this browser (the phone and the workbench computer each keep their own).
const Store = (() => {
  const read = (k, d) => { try { const v = JSON.parse(localStorage.getItem(k)); return v == null ? d : v; } catch (e) { return d; } };
  const write = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} };
  const card = g => ({path: g.path, title: g.title, image: g.image || null, kind: g.kind || "", difficulty: g.difficulty || "",
                      time_required: g.time_required || "", steps: Array.isArray(g.steps) ? g.steps.length : (g.steps || 0)});
  const sortNew = obj => Object.values(obj).sort((a, b) => (b.at || 0) - (a.at || 0));
  // One guide's entry in one of the shelves below changed: keep it, and send it to the workbench computer (Sync).
  const shelf = (kind, key, path, value) => {
    const all = read(key, {});
    if (value == null) delete all[path]; else all[path] = value;
    write(key, all);
    Sync.mark(kind, path, value == null ? null : value);
  };
  return {
    progress: path => read("rb-progress", {})[path] || null,
    setProgress(g, step, done) {
      const back = (read("rb-progress", {})[g.path] || {}).back;
      shelf("progress", "rb-progress", g.path, {...card(g), step, done, at: Date.now(), ...(back ? {back} : {})});
    },
    // Putting it back together (back.html): {of: the steps to undo, last first, at: how many are undone, in: pins ticked}
    setBack(g, back) {
      const was = read("rb-progress", {})[g.path] || {step: -1, done: []}, now = {...card(g), step: was.step, done: was.done || [], at: Date.now()};
      if (back) now.back = back;
      shelf("progress", "rb-progress", g.path, now);
    },
    goingBack: () => sortNew(read("rb-progress", {})).filter(p => p.back && Array.isArray(p.back.of)),
    clearProgress(path) { shelf("progress", "rb-progress", path, null); },
    inProgress: () => sortNew(read("rb-progress", {})).filter(p => p.done && p.done.length && p.done.length < p.steps && !p.back),
    isSaved: path => !!read("rb-saved", {})[path],
    toggleSaved(g) {
      const on = !read("rb-saved", {})[g.path];
      shelf("saved", "rb-saved", g.path, on ? {...card(g), at: Date.now()} : null);
      return on;
    },
    saved: () => sortNew(read("rb-saved", {})),
    addRecent(g) {
      const item = {...card(g), at: Date.now()};
      write("rb-recent", [item, ...read("rb-recent", []).filter(r => r.path !== g.path)].slice(0, 12));
      Sync.mark("recent", g.path, item);
    },
    recent: () => read("rb-recent", []),
    clearRecent() { const was = read("rb-recent", []); write("rb-recent", []); was.forEach(r => Sync.mark("recent", r.path, null)); },
    finished(g) {
      const was = read("rb-finished", {})[g.path];
      shelf("finished", "rb-finished", g.path, {...card(g), at: Date.now(), times: ((was || {}).times || 0) + 1});
    },
    finishedList: () => sortNew(read("rb-finished", {})),
    checks: path => read("rb-checks", {})[path] || {tools: [], parts: []},
    setChecks(path, c) { shelf("checks", "rb-checks", path, c); },
    // A guide of yours was deleted: off every shelf. Its notes, finished marks and photos stay in the repair log.
    forget(path) {
      for (const [kind, key] of [["progress", "rb-progress"], ["saved", "rb-saved"], ["checks", "rb-checks"]]) if (read(key, {})[path]) shelf(kind, key, path, null);
      if (read("rb-recent", []).some(r => r.path === path)) { write("rb-recent", read("rb-recent", []).filter(r => r.path !== path)); Sync.mark("recent", path, null); }
    },
    note: path => read("rb-notes", {})[path] || "",
    setNote(path, text) { shelf("notes", "rb-notes", path, text || null); },
    get: read, set: write,
  };
})();

// Keeps your progress, saved guides, notes and photos on the workbench computer, so the phone, the laptop and the
// tower all see the same. Each device keeps its own copy too, so it works with no signal, and sends what changed
// once it can reach the workbench computer again. The newest change wins; deletions count as changes.
const Sync = (() => {
  const SHELF = {progress: "rb-progress", saved: "rb-saved", finished: "rb-finished", checks: "rb-checks", notes: "rb-notes"};
  const KINDS = [...Object.keys(SHELF), "recent", "photos"];
  const read = (k, d) => Store.get(k, d), write = (k, v) => Store.set(k, v);
  const state = () => read("rb-sync", null) || {at: {}, out: {}, up: []};   // at: "kind|key" -> ms; out: waiting to send
  let timer = 0, running = null, lastOk = 0, failed = false, firstDone;
  const ready = new Promise(r => { firstDone = r; });

  function mark(kind, key, value, at) {
    const st = state(), k = kind + "|" + key;
    at = Math.max(at || Date.now(), (st.at[k] || 0) + 1);
    st.at[k] = at;
    st.out[k] = {kind, key, value: value === undefined ? null : value, at};
    write("rb-sync", st);
    soon(1500);
  }
  function upload(id) { const st = state(); if (!st.up.includes(id)) st.up.push(id); write("rb-sync", st); soon(1500); }
  function soon(ms) { clearTimeout(timer); timer = setTimeout(run, ms); }

  // The first time this device syncs, everything it already has goes up, so nothing kept before is lost.
  function seed(st) {
    for (const [kind, key] of Object.entries(SHELF))
      for (const [path, v] of Object.entries(read(key, {})))
        st.out[kind + "|" + path] = {kind, key: path, value: v, at: (v && v.at) || 1};
    for (const r of read("rb-recent", [])) st.out["recent|" + r.path] = {kind: "recent", key: r.path, value: r, at: r.at || 1};
    for (const o of Object.values(st.out)) st.at[o.kind + "|" + o.key] = o.at;
    st.seeded = true;
  }
  async function seedPhotos(st) {
    if (typeof Mine === "undefined" || !Mine.ok || st.photosSeeded) return;
    for (const r of await Mine.all()) {
      const m = {...r}; delete m.blob;
      const k = "photos|" + r.id, at = r.changed || r.at || 1;
      st.out[k] = {kind: "photos", key: r.id, value: m, at}; st.at[k] = at;
      if (!st.up.includes(r.id)) st.up.push(r.id);
    }
    st.photosSeeded = true;
  }

  async function apply(kind, key, value) {
    if (SHELF[kind]) {
      const all = read(SHELF[kind], {});
      if (value == null) delete all[key]; else all[key] = value;
      write(SHELF[kind], all);
    } else if (kind === "recent") {
      const list = read("rb-recent", []).filter(r => r.path !== key);
      if (value) list.push(value);
      write("rb-recent", list.sort((a, b) => (b.at || 0) - (a.at || 0)).slice(0, 12));
    } else if (kind === "photos") {
      await Mine.fromBench(key, value);
    }
  }
  const asDataUrl = blob => new Promise((ok, no) => { const f = new FileReader(); f.onload = () => ok(f.result); f.onerror = no; f.readAsDataURL(blob); });

  async function once() {
    let st = state();
    if (!st.seeded) seed(st);
    await seedPhotos(st);
    write("rb-sync", st);
    // 1. what the workbench computer has that's newer than here
    const bench = await api("api/bench");
    st = state();
    let changed = false;
    for (const kind of KINDS) {
      if (kind === "photos" && !(typeof Mine !== "undefined" && Mine.ok)) continue;    // this page can't keep photos; the next one will
      for (const [key, it] of Object.entries(bench[kind] || {})) {
        const k = kind + "|" + key;
        if ((st.at[k] || 0) >= it.at) continue;
        await apply(kind, key, it.value);
        st.at[k] = it.at; delete st.out[k]; changed = true;
      }
    }
    write("rb-sync", st);
    // 2. what changed here, newest first in case the connection drops
    const out = Object.values(st.out).sort((a, b) => b.at - a.at);
    for (let i = 0; i < out.length; i += 100) {
      const batch = out.slice(i, i + 100);
      await post("api/bench", {items: batch});
      const now = state();
      for (const o of batch) { const k = o.kind + "|" + o.key; if (now.out[k] && now.out[k].at === o.at) delete now.out[k]; }
      write("rb-sync", now);
    }
    // 3. photos taken here that the workbench computer doesn't have yet
    if (typeof Mine !== "undefined" && Mine.ok) {
      for (const id of [...state().up]) {
        const blob = await Mine.blobOf(id);
        if (blob) await post("api/bench-photo", {id, image: await asDataUrl(blob)});
        const now = state(); now.up = now.up.filter(x => x !== id); write("rb-sync", now);
      }
    }
    lastOk = Date.now(); failed = false;
    if (changed) window.dispatchEvent(new CustomEvent("rb-synced"));
  }
  function run() {
    clearTimeout(timer);
    if (!running) running = once().catch(() => { failed = true; }).finally(() => { running = null; firstDone(); soon(60000); });
    return running;
  }
  document.addEventListener("visibilitychange", () => { if (!document.hidden) run(); });
  window.addEventListener("online", () => run());
  setTimeout(run, 50);
  return {mark, upload, run,
          ready: (ms = 2500) => Promise.race([ready, new Promise(r => setTimeout(r, ms))]),
          waiting: () => Object.keys(state().out).length + state().up.length,
          status: () => ({lastOk, failed, waiting: Object.keys(state().out).length + state().up.length})};
})();

// The phone's or computer's own share sheet for some text, or a copy of it. -> what happened, for a toast.
async function shareText(title, text) {
  if (navigator.share && matchMedia("(pointer: coarse)").matches) {
    try { await navigator.share({title, text}); return ""; }
    catch (e) { if (e.name === "AbortError") return ""; }
  }
  try { await navigator.clipboard.writeText(text); return "Copied"; }
  catch (e) {                              // plain http pages have no clipboard to write to: the old way still works
    const t = document.createElement("textarea");
    t.value = text; t.style.position = "fixed"; t.style.opacity = "0";
    document.body.appendChild(t); t.select();
    let ok = false; try { ok = document.execCommand("copy"); } catch (e2) {}
    t.remove();
    return ok ? "Copied" : "Couldn't copy it in this browser";
  }
}

// Colour group for a difficulty, for the little coloured pill.
function diffClass(d) {
  d = (d || "").toLowerCase();
  if (!d) return "";
  if (d.includes("difficult") || d.includes("hard")) return "d-hard";
  if (d.includes("moderate")) return "d-mid";
  return "d-easy";
}
function metaPills(r) {
  const out = [];
  if (r.kind === "own") out.push('<span class="pill p-own">' + ICON("edit") + 'My guide</span>');
  if (r.kind === "teardown") out.push('<span class="pill p-tear">Teardown</span>');
  if (r.difficulty) out.push('<span class="pill ' + diffClass(r.difficulty) + '">' + ICON("gauge") + esc(r.difficulty) + '</span>');
  if (r.time_required) out.push('<span class="pill">' + ICON("clock") + esc(r.time_required) + '</span>');
  const n = Array.isArray(r.steps) ? r.steps.length : r.steps;
  if (n) out.push('<span class="pill">' + ICON("steps") + n + ' step' + (n === 1 ? "" : "s") + '</span>');
  return out.join("");
}
function ago(ms) {
  const s = (Date.now() - ms) / 1000;
  if (s < 90) return "just now";
  if (s < 3600) return Math.round(s / 60) + " min ago";
  if (s < 86400) return Math.round(s / 3600) + " h ago";
  const d = Math.round(s / 86400);
  return d === 1 ? "yesterday" : d + " days ago";
}

// Shrinks a phone photo (often 5 MB or more) to a JPEG no bigger than `max` pixels on its long side.
// -> a data URL, or a Blob when asBlob is true.
function shrinkPhoto(file, max, asBlob) {
  max = max || 1600;
  return new Promise((done, fail) => {
    const img = new Image(), url = URL.createObjectURL(file);
    img.onload = () => {
      const k = Math.min(1, max / Math.max(img.naturalWidth, img.naturalHeight));
      const c = document.createElement("canvas");
      c.width = Math.round(img.naturalWidth * k); c.height = Math.round(img.naturalHeight * k);
      c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
      URL.revokeObjectURL(url);
      if (!asBlob) return done(c.toDataURL("image/jpeg", 0.88));
      c.toBlob(b => b ? done({blob: b, w: c.width, h: c.height}) : fail(new Error("Couldn't save that photo.")), "image/jpeg", 0.86);
    };
    img.onerror = () => { URL.revokeObjectURL(url); fail(new Error("That file isn't a photo this browser can open.")); };
    img.src = url;
  });
}
function toast(text) { const t = document.createElement("div"); t.className = "toast"; t.textContent = text; document.body.appendChild(t); setTimeout(() => t.remove(), 2300); }
