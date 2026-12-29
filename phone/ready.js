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

