// Kid mode for RepairBench's guide page: one step per screen, a tools checklist, little moving action icons,
// a screw cup counter, badges, and "get a grown-up" cards. Nothing is hidden or locked: it's a friendlier view.
const Kid = (() => {
  const KEY = "rb-kid", BADGES = "rb-badges";
  let g = null, k = null, i = -1, mainEl = null, barEl = null, lastPhoto = "", halfwayShown = false;

  const isOn = () => localStorage.getItem(KEY) === "1";
  const setOn = v => localStorage.setItem(KEY, v ? "1" : "0");
  const active = () => !!g;
  const n = () => g.steps.length;

  // -- little moving icons (plain SVG, animated with CSS in kid.css) --
  const S = '<svg viewBox="0 0 64 64" aria-hidden="true">', E = "</svg>";
  const ICONS = {
    unscrew: S + '<path class="k-base" d="M10 56h44"/><g class="k-unscrew"><rect x="22" y="12" width="20" height="8" rx="3"/>' +
      '<path d="M32 12v8"/><path d="M27 20h10v22l-5 6-5-6z"/><path class="k-thread" d="M27 27l10-3M27 33l10-3M27 39l10-3"/></g>' + E,
    pry: S + '<path class="k-base" d="M8 50h48"/><g class="k-lid"><rect x="10" y="38" width="44" height="7" rx="2"/></g>' +
      '<g class="k-pick"><path d="M2 49l20-6 2 4z"/></g>' + E,
    unplug: S + '<rect x="6" y="22" width="16" height="20" rx="3"/><path d="M22 28h4M22 36h4"/>' +
      '<g class="k-plug"><rect x="30" y="22" width="14" height="20" rx="3"/><path d="M44 32h14"/></g>' + E,
    peel: S + '<rect x="8" y="30" width="48" height="20" rx="3"/><g class="k-tape"><path d="M40 30h16v8z"/></g>' + E,
    heat: S + '<path d="M12 54h40"/><g class="k-wave"><path d="M20 46c-4-6 4-10 0-16s4-10 0-16"/>' +
      '<path d="M32 46c-4-6 4-10 0-16s4-10 0-16"/><path d="M44 46c-4-6 4-10 0-16s4-10 0-16"/></g>' + E,
    solder: S + '<path d="M54 10L24 40"/><path d="M24 40l-8 8"/><circle class="k-glow" cx="15" cy="49" r="4"/>' +
      '<path d="M10 58h44"/>' + E,
    lift: S + '<path class="k-base" d="M8 56h48"/><g class="k-lift"><rect x="14" y="34" width="36" height="12" rx="3"/>' +
      '<path d="M32 28V10M24 18l8-8 8 8"/></g>' + E,
    clean: S + '<g class="k-sparkle"><path d="M32 8v16M32 40v16M8 32h16M40 32h16"/><path d="M20 20l6 6M38 38l6 6M44 20l-6 6M20 44l6-6"/></g>' + E,
    putback: S + '<path class="k-base" d="M8 56h48"/><g class="k-down"><path d="M32 8v18M24 18l8 8 8-8"/>' +
      '<rect x="14" y="34" width="36" height="12" rx="3"/></g>' + E,
  };
  const SCREW = '<svg viewBox="0 0 64 64" aria-hidden="true"><rect x="22" y="10" width="20" height="8" rx="3"/>' +
    '<path d="M32 10v8M27 18h10v26l-5 8-5-8z"/></svg>';
  const MEDAL = '<svg viewBox="0 0 120 140" aria-hidden="true"><path class="ribbon" d="M38 4h18l12 40H50zM82 4H64L52 44h18z"/>' +
    '<circle class="disc" cx="60" cy="88" r="44"/><circle class="ring" cx="60" cy="88" r="34"/>' +
    '<path class="star" d="M60 64l7 15 16 2-12 11 3 16-14-8-14 8 3-16-12-11 16-2z"/></svg>';
  const GROWNUP_ICON = '<svg viewBox="0 0 64 64" aria-hidden="true"><circle cx="24" cy="16" r="7"/><path d="M14 54V34c0-6 4-10 10-10s10 4 10 10v20"/>' +
    '<circle cx="44" cy="30" r="5"/><path d="M37 54V44c0-5 3-8 7-8s7 3 7 8v10"/></svg>';

  function card(c) {
    return '<div class="k-card k-' + esc(c.id) + '"><div class="k-card-icon">' + GROWNUP_ICON + '</div><div><strong>Get a grown-up: ' +
      esc(c.label) + '</strong><p>' + esc(c.text) + '</p></div></div>';
  }

  function screwsUpTo(step) {
    let total = 0;
    for (let s = 0; s <= step && s < n(); s++) total += k.steps[s].screws;
    return total;
  }

  function badges() { try { return JSON.parse(localStorage.getItem(BADGES) || "[]"); } catch (e) { return []; } }

  // -- screens --
  function ready() {
    const chips = [g.difficulty, g.time_required, n() + " steps"].filter(Boolean).map(c => '<span class="chip">' + esc(c) + '</span>').join("");
    let html = '<section class="k-screen"><p class="k-kicker">Repair mission</p><h1>' + esc(g.title) + '</h1><div class="chips">' + chips + '</div>';
    if (g.image) html += '<img class="k-cover" src="' + zimUrl(g.image) + '" alt="">';
    html += k.ready.map(card).join("");
    if (g.tools.length) {
      html += '<h2>Tools checklist</h2><p class="muted">Tap each tool when you have it on the bench.</p><ul class="k-check">' +
        g.tools.map((t, j) => '<li><label><input type="checkbox" data-j="' + j + '"><span>' + esc(t) + '</span></label></li>').join("") +
        '</ul><p id="k-toolcount" class="k-count"></p>';
    }
    if (g.parts.length) html += '<h2>New parts</h2><ul class="k-parts">' + g.parts.map(p => '<li>' + esc(p) + '</li>').join("") + '</ul>';
    if (k.screws_total) html += '<p class="k-tip">' + SCREW + '<span>Grab a cup or tray for screws. This one has about ' + k.screws_total +
      ' to keep track of. Put them in order so they go back in the right holes.</span></p>';
    html += '<p class="k-big"><button id="k-go">Let&#8217;s start!</button></p></section>';
    mainEl.innerHTML = html;
    const boxes = [...mainEl.querySelectorAll(".k-check input")];
    const count = () => {
      const el = document.getElementById("k-toolcount");
      if (!el) return;
      const got = boxes.filter(b => b.checked).length;
      el.textContent = got === boxes.length ? "All tools ready!" : got + " of " + boxes.length + " tools ready";
      el.classList.toggle("k-done", got === boxes.length);
    };
    boxes.forEach(b => b.onchange = count);
    count();
    document.getElementById("k-go").onclick = () => go(0);
  }

  function stepScreen() {
    const s = g.steps[i], h = k.steps[i];
    const img = s.images[0] ? zimUrl(s.images[0]) : "";
    const photo = img ? '<div class="k-photo">' + '<img class="k-now main" src="' + img + '" alt="Step ' + s.number + ' photo">' +
      (lastPhoto && lastPhoto !== img ? '<img class="k-before" src="' + lastPhoto + '" alt="">' : "") + '</div>' +
      (s.images.length > 1 ? '<div class="thumbs">' + s.images.map((p, j) => '<img src="' + zimUrl(p) + '" class="' + (j ? "" : "on") + '" alt="">').join("") + '</div>' : "")
      : "";
    const icons = h.actions.map(a => '<div class="k-icon k-act-' + a.id + '">' + (ICONS[a.id] || "") + '<span>' + esc(a.label) + '</span></div>').join("");
    const careful = h.careful.length ? '<div class="k-careful"><strong>' + (g.kind === "own" ? "Be careful:" : "iFixit says be careful:") + '</strong><ul>' +
      h.careful.map(t => '<li>' + esc(t) + '</li>').join("") + '</ul></div>' : "";
    const lines = s.lines.filter(ln => !["caution", "warning"].includes(ln.kind));
    const text = '<ul class="k-lines">' + lines.map(ln => '<li class="lv' + Math.min(ln.level || 0, 2) + ' ' + (ln.kind || "") + '">' +
      (ln.kind ? '<strong>' + esc(ln.kind[0].toUpperCase() + ln.kind.slice(1)) + ':</strong> ' : "") + esc(ln.text) + '</li>').join("") + '</ul>';
    const cup = screwsUpTo(i), added = h.screws;
    const cupHtml = k.screws_total ? '<div class="k-cup' + (added ? " k-bump" : "") + '">' + SCREW + '<span>Screw cup: <b>' + cup + '</b>' +
      (added ? ' <em>+' + added + ' this step</em>' : "") + '</span></div>' : "";
    mainEl.innerHTML = '<section class="k-screen k-step">' +
      '<div class="k-progress"><div style="width:' + Math.round(100 * (i + 1) / n()) + '%"></div></div>' +
      '<h2>Step ' + (i + 1) + ' <span class="muted">of ' + n() + '</span></h2>' +
      h.grownup.map(card).join("") +
      '<div class="k-body"><div>' + photo + (icons ? '<div class="k-icons">' + icons + '</div>' : "") + '</div>' +
      '<div>' + careful + text + cupHtml + '</div></div></section>';
    lastPhoto = img || lastPhoto;
    const before = mainEl.querySelector(".k-before");
    if (before) requestAnimationFrame(() => requestAnimationFrame(() => before.classList.add("k-gone")));
    mainEl.querySelectorAll(".thumbs img").forEach(t => t.onclick = () => {
      mainEl.querySelector(".k-now").src = t.src;
      mainEl.querySelectorAll(".thumbs img").forEach(x => x.classList.toggle("on", x === t));
    });
    const now = mainEl.querySelector(".k-now");
    if (now) now.onclick = () => Zoom.open(now.src);
    if (!halfwayShown && n() >= 4 && i + 1 === Math.ceil(n() / 2)) { halfwayShown = true; toast("Halfway there! Keep going."); }
  }

  function finish() {
    const list = badges();
    if (!list.some(b => b.path === g.path)) {
      list.push({path: g.path, title: g.title, date: new Date().toISOString().slice(0, 10)});
      localStorage.setItem(BADGES, JSON.stringify(list));
    }
    mainEl.innerHTML = '<section class="k-screen k-finish"><div class="k-medal">' + MEDAL + '</div><h1>You did it!</h1>' +
      '<p class="k-badge-name">Fix-It badge: ' + esc(g.title) + '</p><p>Repair, don&#8217;t replace. Nice work!</p>' +
      (k.screws_total ? '<p class="k-tip">' + SCREW + '<span>Check the screw cup: every screw should be back in.</span></p>' : "") +
      '<p class="k-count">Badges earned: ' + list.length + '</p>' +
      '<details><summary>See all badges</summary><ul>' + list.map(b => '<li>' + esc(b.title) + ' <span class="muted">' + esc(b.date) + '</span></li>').join("") +
      '</ul></details><p class="k-big"><a class="btn" href="back.html?path=' + encodeURIComponent(g.path) + '">Put it back together</a> <a class="btn quiet" href="./">Find another fix</a> <button class="quiet" id="k-again">Start over</button></p></section>';
    document.getElementById("k-again").onclick = () => { lastPhoto = ""; go(-1); };
  }

  function toast(text) {
    const t = document.createElement("div");
    t.className = "k-toast";
    t.textContent = text;
    document.body.appendChild(t);
    setTimeout(() => t.remove(), 2600);
  }

  function go(to) {
    i = Math.max(-1, Math.min(n(), to));
    if (i === -1) ready(); else if (i === n()) finish(); else stepScreen();
    document.getElementById("k-where").textContent = i === -1 ? "Get ready" : i === n() ? "Finished!" : "Step " + (i + 1) + " of " + n();
    document.getElementById("k-prev").disabled = i === -1;
    document.getElementById("k-next").hidden = i === n();
    document.getElementById("k-next").textContent = i === -1 ? "Start \u2192" : i === n() - 1 ? "Finish \u2192" : "Next \u2192";
    history.replaceState(null, "", i >= 0 && i < n() ? "#s" + (i + 1) : location.pathname + location.search);
    window.scrollTo(0, 0);
  }

  function start(guide, main, bar) {
    g = guide; k = guide.kid; mainEl = main; barEl = bar;
    document.body.classList.add("kid");
    barEl.hidden = false;
    barEl.innerHTML = '<button class="quiet" id="k-prev">\u2190 Back</button><span id="k-where" class="muted"></span><button id="k-next">Next \u2192</button>';
    document.getElementById("k-prev").onclick = () => go(i - 1);
    document.getElementById("k-next").onclick = () => go(i + 1);
    document.addEventListener("keydown", e => {
      if (e.target.tagName === "INPUT" || Zoom.isOpen()) return;
      if (e.key === "ArrowRight" || e.key === "PageDown") { e.preventDefault(); go(i + 1); }
      if (e.key === "ArrowLeft" || e.key === "PageUp") { e.preventDefault(); go(i - 1); }
    });
    let x0 = null, y0 = null;
    document.addEventListener("touchstart", e => { if (e.touches.length === 1) { x0 = e.touches[0].clientX; y0 = e.touches[0].clientY; } else x0 = null; }, {passive: true});
    document.addEventListener("touchend", e => {
      if (x0 === null || Zoom.isOpen()) return;
      const dx = e.changedTouches[0].clientX - x0, dy = e.changedTouches[0].clientY - y0;
      x0 = null;
      if (Math.abs(dx) > 70 && Math.abs(dx) > 2 * Math.abs(dy)) go(i + (dx < 0 ? 1 : -1));
    }, {passive: true});
    const h = parseInt((location.hash || "").replace("#s", ""), 10);
    go(h > 0 ? h - 1 : -1);
  }

  return {isOn, setOn, active, start, badges, card};
})();
