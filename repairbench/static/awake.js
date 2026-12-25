// Keeps the screen on while a guide is open (phones dim and lock mid-repair). Used by the guide page and by putting it back together.
const Awake = (() => {
  let lock = null;
  const supported = "wakeLock" in navigator && window.isSecureContext;
  const wanted = () => localStorage.getItem("rb-awake") !== "0";
  async function on() { if (!supported || !wanted() || document.hidden || lock) return; try { lock = await navigator.wakeLock.request("screen"); lock.addEventListener("release", () => { lock = null; }); } catch (e) { lock = null; } }
  function off() { if (lock) { lock.release().catch(() => {}); lock = null; } }
  document.addEventListener("visibilitychange", () => { if (!document.hidden) on(); });
  return {supported, wanted, on, set(v) { localStorage.setItem("rb-awake", v ? "1" : "0"); v ? on() : off(); }};
})();
