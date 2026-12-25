// Saved guides on the phone, for when it can't reach the workbench computer (see sw.js).
// A saved guide is copied with all its photos into this browser. That needs a secure address: the https Tailscale
// one, or localhost on the workbench computer. On a plain http address saving still works, just not offline.
const Offline = (() => {
  const KEY = "rb-offline", CACHE = "rb-offline";
  const can = "serviceWorker" in navigator && "caches" in window && window.isSecureContext;
  if (can) navigator.serviceWorker.register("/sw.js").catch(() => {});
  const list = () => Store.get(KEY, {});
  const has = path => !!list()[path];

  // the guide's own data and every photo in it, the way the pages ask for them
  function urls(g) {
    const out = ["/api/guide?path=" + encodeURIComponent(g.path)], seen = new Set();
    [g.image, ...(g.steps || []).flatMap(s => s.images || [])].forEach(p => { if (p && !seen.has(p)) { seen.add(p); out.push(zimUrl(p)); } });
    return out;
  }
  // -> true when the guide is on this phone now. onProgress(done, total) as the photos come in.
  async function keep(g, onProgress) {
    if (!can) return false;
    const c = await caches.open(CACHE), all = urls(g);
    let next = 0, finished = 0, failed = 0;
    async function worker() {
      while (next < all.length) {
        const u = all[next++];
        try { const r = await fetch(u, {cache: "no-store"}); if (!r.ok) throw new Error(r.status); await c.put(u, r); }
        catch (e) { failed++; }
        finished++;
        if (onProgress) onProgress(finished, all.length);
      }
    }
    await Promise.all([worker(), worker(), worker(), worker()]);
    if (failed === all.length) return false;
    const l = list(); l[g.path] = {urls: all, at: Date.now(), missing: failed}; Store.set(KEY, l);
    return true;
  }
  // An own guide that was edited since it was kept: its photos may not all be here.
  const stale = g => { const l = list()[g.path]; return !!l && JSON.stringify(l.urls) !== JSON.stringify(urls(g)); };
  async function drop(path) {
    const l = list(), was = l[path];
    delete l[path]; Store.set(KEY, l);
    if (!can || !was) return;
    const c = await caches.open(CACHE), still = new Set(Object.values(l).flatMap(x => x.urls));   // photos two guides share stay
    await Promise.all(was.urls.filter(u => !still.has(u)).map(u => c.delete(u)));
  }
  return {can, has, stale, keep, drop, list};
})();
