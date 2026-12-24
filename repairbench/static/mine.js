// Your own photos on a guide's steps, and the screw map on them.
// Photos are kept in this browser (IndexedDB), so they show with no signal, and a copy goes to the workbench computer
// (common.js Sync), so your other devices see them too.
// Each one: {id, path, title, step (0 = before you start, else the step number), blob, w, h, at, changed, pins: [{x, y, label}]}.
// A photo that came from another device has no blob until its picture has been fetched from the workbench computer.
// A pin's x and y are fractions of the photo's width and height, so they land in the same place at any size.
const Mine = (() => {
  const ok = "indexedDB" in window;
  let dbp = null;
  const urls = new Map();       // photo id -> object URL for its picture

  function db() {
    if (!dbp) dbp = new Promise((res, rej) => {
      const r = indexedDB.open("repairbench", 1);
      r.onupgradeneeded = () => { r.result.createObjectStore("photos", {keyPath: "id"}).createIndex("path", "path"); };
      r.onsuccess = () => res(r.result);
      r.onerror = () => rej(r.error || new Error("This browser won't keep photos."));
    });
    return dbp;
  }
  async function run(mode, fn) {
    const d = await db();
    return new Promise((res, rej) => {
      const t = d.transaction("photos", mode), r = fn(t.objectStore("photos"));
      let out;
      if (r) r.onsuccess = () => { out = r.result; };
      t.oncomplete = () => res(out);
      t.onerror = () => rej(t.error || new Error("Couldn't keep that photo."));
      t.onabort = () => rej(t.error || new Error("The phone's storage for RepairBench is full."));
    });
  }
  const byTime = a => (a || []).sort((x, y) => x.at - y.at);
  const forGuide = path => ok ? run("readonly", s => s.index("path").getAll(path)).then(byTime) : Promise.resolve([]);
  const all = () => ok ? run("readonly", s => s.getAll()).then(byTime) : Promise.resolve([]);
  const keep = rec => run("readwrite", s => s.put(rec));
  const meta = rec => { const m = {...rec}; delete m.blob; return m; };
  // You changed it here (pins, labels): keep it and tell the workbench computer.
  async function put(rec) { rec.changed = Date.now(); await keep(rec); Sync.mark("photos", rec.id, meta(rec), rec.changed); }
  async function drop(id) { await run("readwrite", s => s.delete(id)); if (urls.has(id)) { URL.revokeObjectURL(urls.get(id)); urls.delete(id); } }
  async function remove(id) { await drop(id); Sync.mark("photos", id, null); }
  // Another device changed it (from Sync): keep its words and pins here, and fetch its picture if this device lacks it.
  async function fromBench(id, m) {
    if (!ok) return;
    if (m == null) return drop(id);
    const had = await run("readonly", s => s.get(id));
    const rec = {...m, id, blob: had ? had.blob : null};
    await keep(rec);
    if (!rec.blob) fetchPicture(rec);
  }
  async function fetchPicture(rec) {
    try {
      const r = await fetch("/api/bench-photo?id=" + encodeURIComponent(rec.id), {cache: "no-store"});
      if (!r.ok) return;
      const blob = await r.blob();
      const now = await run("readonly", s => s.get(rec.id));
      if (now && !now.blob) { now.blob = blob; await keep(now); }
    } catch (e) {}
  }
  const blobOf = id => ok ? run("readonly", s => s.get(id)).then(r => r && r.blob) : Promise.resolve(null);
  async function add(g, step, file) {
    const {blob, w, h} = await shrinkPhoto(file, 2000, true);
    const rec = {id: Date.now().toString(36) + Math.random().toString(36).slice(2, 8), path: g.path, title: g.title, image: g.image || null,
                 step, blob, w, h, at: Date.now(), pins: []};
    await put(rec);
    Sync.upload(rec.id);
    return rec;
  }
  function src(rec) {
    if (!rec.blob) return "/api/bench-photo?id=" + encodeURIComponent(rec.id);      // not on this device yet
    if (!urls.has(rec.id)) urls.set(rec.id, URL.createObjectURL(rec.blob));
    return urls.get(rec.id);
  }
  const pinsHtml = rec => (rec.pins || []).map((p, k) => '<span class="pin" style="left:' + (100 * p.x).toFixed(2) + '%;top:' + (100 * p.y).toFixed(2) + '%">' + (k + 1) + '</span>').join("");

  // A row of your photos for one step, with the button to add one.
  function strip(recs, step) {
    return recs.map(r => '<button type="button" class="mshot" data-id="' + esc(r.id) + '" aria-label="Your photo' + (r.pins.length ? ", " + r.pins.length + " pins" : "") + '">' +
      '<span class="mframe"><img src="' + src(r) + '" alt="">' + pinsHtml(r) + '</span></button>').join("") +
      '<label class="addshot" title="Add your own photo">' + ICON("camera") + '<span>Add photo</span><input type="file" accept="image/*" data-step="' + step + '" hidden></label>';
  }

  // The photo full screen, where you drop numbered pins (where each screw came out) and write what each one is.
  function open(rec, label, onChange) {
    const box = document.createElement("div");
    box.className = "pinview"; box.setAttribute("role", "dialog"); box.setAttribute("aria-label", "Your photo");
    box.innerHTML = '<div class="pvbar"><button class="iconbtn" data-x aria-label="Close">' + ICON("x") + '</button><span class="pvt">' + esc(label) + '</span>' +
      '<a class="iconbtn" data-dl download="repairbench-' + esc(rec.id) + '.jpg" href="' + src(rec) + '" title="Save to this device" aria-label="Save to this device">' + ICON("download") + '</a>' +
      '<button class="iconbtn" data-del title="Delete this photo" aria-label="Delete this photo">' + ICON("trash") + '</button></div>' +
      '<div class="pvwrap"><div class="pvimg"><img src="' + src(rec) + '" alt=""><div class="pvpins"></div></div></div>' +
      '<div class="pvfoot"><p class="pvhint">' + ICON("pin") + '<span>Tap where a screw came out to drop a numbered pin, then write its size. Pins stay on this photo.</span></p><ol class="pvlist"></ol></div>';
    document.body.appendChild(box);
    document.body.classList.add("pv-open");
    const pins = box.querySelector(".pvpins"), list = box.querySelector(".pvlist"), area = box.querySelector(".pvimg");
    let t = null, dirty = false;
    const keep = () => { dirty = true; clearTimeout(t); t = setTimeout(() => { dirty = false; put(rec).catch(e => toast(e.message)); }, 350); };
    function draw(focus) {
      pins.innerHTML = pinsHtml(rec);
      list.innerHTML = rec.pins.map((p, k) => '<li><span class="pin">' + (k + 1) + '</span><input type="text" data-k="' + k + '" maxlength="80" value="' + esc(p.label) +
        '" placeholder="e.g. 4 mm Phillips, black" aria-label="Pin ' + (k + 1) + '"><button class="iconbtn" data-rm="' + k + '" aria-label="Remove pin ' + (k + 1) + '">' + ICON("x") + '</button></li>').join("");
      list.querySelectorAll("input").forEach(i => i.oninput = () => { rec.pins[+i.dataset.k].label = i.value; keep(); });
      list.querySelectorAll("[data-rm]").forEach(b => b.onclick = () => { rec.pins.splice(+b.dataset.rm, 1); keep(); draw(); });
      pins.querySelectorAll(".pin").forEach((p, k) => p.onclick = e => { e.stopPropagation(); const i = list.querySelector('input[data-k="' + k + '"]'); if (i) i.focus(); });
      if (focus != null) { const i = list.querySelector('input[data-k="' + focus + '"]'); if (i) i.focus({preventScroll: true}); }
    }
    area.addEventListener("click", e => {
      const r = area.querySelector("img").getBoundingClientRect();
      const x = (e.clientX - r.left) / r.width, y = (e.clientY - r.top) / r.height;
      if (x < 0 || x > 1 || y < 0 || y > 1) return;
      rec.pins.push({x: Math.round(x * 1000) / 1000, y: Math.round(y * 1000) / 1000, label: ""});
      keep(); draw(rec.pins.length - 1);
    });
    function close() { clearTimeout(t); if (dirty) put(rec).catch(() => {}); box.remove(); document.body.classList.remove("pv-open"); document.removeEventListener("keydown", esc_); if (onChange) onChange(); }
    function esc_(e) { if (e.key === "Escape") close(); }
    document.addEventListener("keydown", esc_);
    box.querySelector("[data-x]").onclick = close;
    box.querySelector("[data-del]").onclick = async () => {
      if (!confirm("Delete this photo" + (rec.pins.length ? " and its " + rec.pins.length + " pins" : "") + "?")) return;
      clearTimeout(t); await remove(rec.id); box.remove(); document.body.classList.remove("pv-open"); document.removeEventListener("keydown", esc_); if (onChange) onChange();
    };
    draw();
    return box;
  }
  return {ok, forGuide, all, add, put, remove, fromBench, blobOf, src, strip, open, pinsHtml, isOpen: () => !!document.querySelector(".pinview")};
})();
