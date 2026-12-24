// Ask Buddy about the step you're on. RepairBench passes the question to Buddy on the workbench computer, with the
// guide's tools, parts and that step's text, and shows his answer here as he writes it.
const Ask = (() => {
  let linked = false, busy = false, turn = 0;
  const said = {};      // step -> [{q, a, bad}] for this visit, so you can scroll back through what you asked
  const IDEAS = {0: ["Do I really need all these tools?", "How hard is this for a first try?", "What should I buy before I start?"],
                 step: ["Which screwdriver do I need here?", "Any tips for this step?", "What if it won't come loose?", "Can I skip this step?"]};
  const sleep = ms => new Promise(r => setTimeout(r, ms));

  async function check() {
    try { const s = await api("/api/status"); linked = !!(s.ready && s.photo && s.photo.linked); } catch (e) { linked = false; }
    return linked;
  }
  const fmt = t => esc(t).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/\n/g, "<br>");

  function sheet() {
    let el = document.getElementById("asksheet");
    if (el) return el;
    el = document.createElement("div");
    el.className = "sheet"; el.id = "asksheet"; el.setAttribute("role", "dialog"); el.setAttribute("aria-label", "Ask Buddy");
    el.innerHTML = '<div class="panel askpanel"><div class="ph">' + ICON("chat") + '<span id="askwhere">Ask Buddy</span><button class="iconbtn" data-close aria-label="Close">' + ICON("x") + '</button></div>' +
      '<div class="askbody"><div id="asklog"></div><div class="quick" id="askideas"></div>' +
      '<form id="askform"><textarea id="askq" rows="2" maxlength="500" placeholder="Ask about this step..." aria-label="Your question"></textarea>' +
      '<button id="askgo">Ask</button></form><p class="small muted">Buddy answers on the workbench computer. He can be wrong, so go by the guide when they differ.</p></div></div>';
    document.body.appendChild(el);
    el.addEventListener("click", e => { if (e.target === el) el.classList.remove("on"); });
    el.querySelector("[data-close]").onclick = () => el.classList.remove("on");
    return el;
  }
  function drawLog(step) {
    const log = document.getElementById("asklog");
    log.innerHTML = (said[step] || []).map(x => '<div class="qa"><p class="q">' + esc(x.q) + '</p><div class="a' + (x.bad ? " bad" : "") + (x.wait ? " wait" : "") + '">' + (x.a ? fmt(x.a) : "") + '</div></div>').join("");
    log.scrollTop = log.scrollHeight;
    const last = log.lastElementChild; if (last && last.scrollIntoView) last.scrollIntoView({block: "end"});
  }

  async function send(g, step, q) {
    if (busy || !q.trim()) return;
    busy = true; const mine = ++turn;
    const box = document.getElementById("askgo"); box.disabled = true;
    const item = {q: q.trim(), a: "Sending to Buddy...", wait: true};
    (said[step] = said[step] || []).push(item); drawLog(step);
    document.getElementById("askq").value = "";
    try {
      let r = await post("/api/ask-buddy", {path: g.path, step, question: item.q});
      const id = r.id, end = Date.now() + 10 * 60 * 1000;
      while (Date.now() < end && mine === turn) {
        if (r.state === "done") { item.a = r.answer; item.wait = false; break; }
        if (["failed", "stopped", "unknown"].includes(r.state)) throw new Error(r.error || "Buddy couldn't answer that.");
        item.a = r.state === "waiting" ? (r.place > 1 ? "Waiting for Buddy: " + r.place + " things ahead of you..." : "Waiting for Buddy to finish what he's doing...")
               : (r.so_far || "Buddy is thinking...");
        drawLog(step);
        await sleep(1200);
        r = await post("/api/ask-result", {id});
      }
      if (item.wait) throw new Error("Buddy is taking a long time. Ask again in a bit.");
    } catch (e) { item.a = e.message; item.bad = true; item.wait = false; }
    busy = false; box.disabled = false;
    drawLog(step);
  }

  function open(g, step) {
    const el = sheet();
    document.getElementById("askwhere").textContent = step > 0 ? "Ask Buddy about step " + step : "Ask Buddy about this guide";
    const ideas = step > 0 ? IDEAS.step : IDEAS[0];
    document.getElementById("askideas").innerHTML = (said[step] || []).length ? "" : ideas.map(t => '<a href="#" data-t="' + esc(t) + '">' + esc(t) + '</a>').join("");
    document.getElementById("askideas").querySelectorAll("a").forEach(a => a.onclick = e => { e.preventDefault(); document.getElementById("askideas").innerHTML = ""; send(g, step, a.dataset.t); });
    document.getElementById("askform").onsubmit = e => { e.preventDefault(); document.getElementById("askideas").innerHTML = ""; send(g, step, document.getElementById("askq").value); };
    document.getElementById("askq").onkeydown = e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); document.getElementById("askform").requestSubmit(); } };
    drawLog(step);
    el.classList.add("on");
    if (window.matchMedia("(min-width: 900px)").matches) document.getElementById("askq").focus();
  }
  return {check, open, isLinked: () => linked};
})();
