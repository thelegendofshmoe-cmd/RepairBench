// Photo zoom for the guide page. A click or tap on a step photo opens it full screen; from there:
// tap or click to zoom in at that spot (and again to zoom back out), pinch or scroll the wheel to zoom by hand,
// drag to look around, and close with the X, the Escape key, or a tap on the dark area around the photo.
const Zoom = (() => {
  const MAX = 6, TAP_ZOOM = 2.5;
  let box = null, img = null, scale = 1, x = 0, y = 0;
  let pointers = new Map(), start = null, moved = false;

  function apply() {
    img.style.transform = "translate(" + x + "px, " + y + "px) scale(" + scale + ")";
    box.classList.toggle("zoomed", scale > 1.01);
  }
  // keep the photo from being dragged off the screen
  function clamp() {
    if (scale <= 1) { scale = 1; x = 0; y = 0; return; }
    const w = img.offsetWidth * scale, h = img.offsetHeight * scale;
    const mx = Math.max(0, (w - window.innerWidth) / 2), my = Math.max(0, (h - window.innerHeight) / 2);
    x = Math.max(-mx, Math.min(mx, x)); y = Math.max(-my, Math.min(my, y));
  }
  // zoom to `s`, keeping the point (cx, cy) on the screen where it is
  function zoomAt(s, cx, cy) {
    s = Math.max(1, Math.min(MAX, s));
    const ox = cx - window.innerWidth / 2, oy = cy - window.innerHeight / 2;
    x = ox - (ox - x) * s / scale; y = oy - (oy - y) * s / scale; scale = s;
    clamp(); apply();
  }
  function reset() { scale = 1; x = 0; y = 0; apply(); }
  // the first view fills the screen (most step photos are smaller than it); zooming goes on from there
  function fit() {
    if (!img.naturalWidth) return;
    const r = Math.min(window.innerWidth * 0.96 / img.naturalWidth, window.innerHeight * 0.92 / img.naturalHeight);
    img.style.width = Math.round(img.naturalWidth * r) + "px"; img.style.height = Math.round(img.naturalHeight * r) + "px";
  }
  function onImg(cx, cy) {
    const r = img.getBoundingClientRect();
    return cx >= r.left && cx <= r.right && cy >= r.top && cy <= r.bottom;
  }

  function open(src) {
    init();
    img.style.width = img.style.height = "";
    img.src = src; reset();
    if (img.complete) fit();
    box.classList.add("on");
  }
  function close() { if (box) { box.classList.remove("on"); reset(); } }
  const isOpen = () => !!box && box.classList.contains("on");

  function init() {
    if (box) return;
    box = document.getElementById("zoom"); img = document.getElementById("zimg");
    box.onclick = null;
    box.querySelector(".zclose").addEventListener("click", e => { e.stopPropagation(); close(); });
    box.addEventListener("pointerdown", e => {
      if (e.target.closest(".zclose")) return;
      pointers.set(e.pointerId, {x: e.clientX, y: e.clientY});
      if (pointers.size === 1) { start = {px: e.clientX, py: e.clientY, x, y}; moved = false; }
      if (pointers.size === 2) {
        const [a, b] = [...pointers.values()];
        start = {dist: Math.hypot(a.x - b.x, a.y - b.y), scale, mx: (a.x + b.x) / 2, my: (a.y + b.y) / 2}; moved = true;
      }
      box.setPointerCapture(e.pointerId);
    });
    box.addEventListener("pointermove", e => {
      if (!pointers.has(e.pointerId) || !start) return;
      pointers.set(e.pointerId, {x: e.clientX, y: e.clientY});
      if (pointers.size === 2 && start.dist) {
        const [a, b] = [...pointers.values()];
        zoomAt(start.scale * Math.hypot(a.x - b.x, a.y - b.y) / start.dist, start.mx, start.my);
      } else if (pointers.size === 1 && start.px !== undefined) {
        const dx = e.clientX - start.px, dy = e.clientY - start.py;
        if (Math.abs(dx) + Math.abs(dy) > 6) moved = true;
        if (scale > 1) { x = start.x + dx; y = start.y + dy; clamp(); apply(); }
      }
    });
    const up = e => {
      if (!pointers.has(e.pointerId)) return;
      pointers.delete(e.pointerId);
      if (pointers.size) { const p = [...pointers.values()][0]; start = {px: p.x, py: p.y, x, y}; return; }
      start = null;
      if (moved || e.type === "pointercancel") return;
      // a plain tap or click
      if (onImg(e.clientX, e.clientY)) { if (scale > 1.01) reset(); else zoomAt(TAP_ZOOM, e.clientX, e.clientY); }
      else if (scale > 1.01) reset();
      else close();
    };
    box.addEventListener("pointerup", up);
    box.addEventListener("pointercancel", up);
    box.addEventListener("wheel", e => { e.preventDefault(); zoomAt(scale * (e.deltaY < 0 ? 1.2 : 1 / 1.2), e.clientX, e.clientY); }, {passive: false});
    img.addEventListener("load", fit);
    img.addEventListener("dragstart", e => e.preventDefault());
    document.addEventListener("keydown", e => { if (e.key === "Escape" && isOpen()) close(); });
    window.addEventListener("resize", () => { if (isOpen()) { fit(); clamp(); apply(); } });
  }

  return {open, close, isOpen};
})();
