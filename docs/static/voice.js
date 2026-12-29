// Hands-free at the bench: read each step aloud, and move with your voice ("next", "back", "repeat", "stop").
// Reading aloud uses the voices built into the phone or computer. Listening uses the browser's speech recognition:
// it needs the secure https address (or the workbench computer itself), permission to use the microphone, and on
// most Android phones an internet connection, since Chrome sends the sound to Google to turn it into words.
const Voice = (() => {
  const canSpeak = "speechSynthesis" in window && "SpeechSynthesisUtterance" in window;
  const Rec = window.SpeechRecognition || window.webkitSpeechRecognition;
  const canListen = !!Rec && window.isSecureContext;
  let rec = null, listening = false, handlers = {}, onState = () => {};

  const reading = () => localStorage.getItem("rb-read") === "1";
  const setReading = v => { localStorage.setItem("rb-read", v ? "1" : "0"); if (!v) quiet(); };
  const handsWanted = () => localStorage.getItem("rb-hands") === "1";

  function say(text) {
    if (!canSpeak || !text) return;
    speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    u.rate = 0.95;
    speechSynthesis.speak(u);
  }
  function quiet() { if (canSpeak) speechSynthesis.cancel(); }
  function stepText(s, total) {
    const lines = (s.lines || []).map(ln => (ln.kind ? ln.kind[0].toUpperCase() + ln.kind.slice(1) + ": " : "") + ln.text);
    return "Step " + s.number + (total ? " of " + total : "") + ". " + lines.join(". ");
  }

  // The same step while putting it back together (back.html): the words describe taking it apart, so say that first.
  function backText(s) {
    return "Undo step " + s.number + ". Do this in reverse. The step said: " + stepText(s).replace(/^Step \d+\. /, "");
  }

  // Only short phrases count as commands, so a long sentence (or the step being read out) doesn't move you on.
  const WORDS = [
    ["stop", /\b(stop|quiet|be quiet|pause|shush|hush)\b/],
    ["repeat", /\b(repeat|again|read( it| that| this)?|say (it|that) again|what was that)\b/],
    ["back", /\b(back|previous|go back|last step)\b/],
    ["next", /\b(next|forward|go on|continue|done|ok next|okay next)\b/],
  ];
  function heard(text) {
    const t = String(text || "").toLowerCase().trim();
    if (!t || t.split(/\s+/).length > 4) return;
    for (const [cmd, re] of WORDS) if (re.test(t)) { if (handlers[cmd]) handlers[cmd](); onState("heard", cmd); return; }
  }
  function start() {
    if (!listening || rec || document.hidden) return;
    rec = new Rec();
    rec.lang = navigator.language || "en-US";
    rec.continuous = true;
    rec.interimResults = false;
    rec.onresult = e => { for (let i = e.resultIndex; i < e.results.length; i++) if (e.results[i].isFinal) heard(e.results[i][0].transcript); };
    rec.onerror = e => {
      if (["not-allowed", "service-not-allowed", "audio-capture"].includes(e.error)) { listening = false; onState("denied"); }
      else if (e.error === "network") { listening = false; onState("network"); }
    };
    rec.onend = () => { rec = null; if (listening) setTimeout(start, 250); };
    try { rec.start(); onState("on"); } catch (e) { rec = null; }
  }
  function listen(h, stateFn) {
    handlers = h || {}; onState = stateFn || (() => {});
    if (!canListen) return false;
    localStorage.setItem("rb-hands", "1");
    listening = true; start();
    return true;
  }
  function stopListening() {
    localStorage.setItem("rb-hands", "0");
    listening = false;
    if (rec) { try { rec.abort(); } catch (e) {} rec = null; }
    onState("off");
  }
  document.addEventListener("visibilitychange", () => { if (!document.hidden) start(); else if (rec) { try { rec.abort(); } catch (e) {} } });
  return {canSpeak, canListen, reading, setReading, handsWanted, say, quiet, stepText, backText, listen, stopListening,
          isListening: () => listening, _heard: heard};
})();
