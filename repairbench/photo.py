"""photo.py - the Photo button: what part is this, and which guides fit it?

RepairBench can't recognize parts by itself. Buddy, running on the same computer, can: his picture model looks at the
photo (and his label reader reads any printed model number), and he answers with a few search words. RepairBench then
searches its own offline guides with them, so the guides never go through a model (iFixit's terms don't allow training
on them, and nothing here learns from anything).

How the two find each other: Buddy tells RepairBench his address and a key at /api/buddy-link. That's only taken from
this computer, and only an address on this computer is kept. RepairBench sends photos to Buddy with that key, through
Buddy's line, so a photo waits its turn behind whatever else he's doing.
"""
import ipaddress
import json
import re
import threading
import urllib.error
import urllib.parse
import urllib.request

MAX_PHOTO_BYTES = 8 * 1024 * 1024       # a photo's data URL, as the page sends it
TIMEOUT_S = 10
MAX_SEARCHES = 4
MAX_RESULTS = 12
_PHOTO = re.compile(r"data:image/(jpeg|png|webp);base64,[A-Za-z0-9+/=]+")


class PhotoError(Exception):
    """Something to show on the page, in words."""


def local_url(url):
    """-> 'http://127.0.0.1:<port>' if url is an address on this computer, else ''."""
    try:
        parts = urllib.parse.urlsplit(str(url or ""))
        port = parts.port
        host = parts.hostname or ""
    except ValueError:
        return ""
    if parts.scheme != "http" or not port or parts.path not in ("", "/") or parts.query or parts.username or parts.password:
        return ""
    if host == "localhost":
        return f"http://127.0.0.1:{port}"
    try:
        if not ipaddress.ip_address(host).is_loopback:
            return ""
    except ValueError:
        return ""
    return f"http://{'[' + host + ']' if ':' in host else host}:{port}"


class Buddy:
    """RepairBench's side of the link. settings: the Settings object (buddy_url, buddy_key are kept there)."""

    def __init__(self, settings, opener=None):
        self.settings = settings
        self._open = opener or urllib.request.urlopen
        self._lock = threading.Lock()

    def linked(self):
        return bool(self.settings["buddy_url"] and self.settings["buddy_key"])

    def link(self, url, key):
        """Buddy saying where he is. Only called for a request from this computer."""
        where = local_url(url)
        key = str(key or "")
        if not where:
            raise ValueError("Buddy's address has to be on this computer.")
        if not 32 <= len(key) <= 200 or not re.fullmatch(r"[A-Za-z0-9_-]+", key):
            raise ValueError("That key doesn't look like Buddy's.")
        if (where, key) != (self.settings["buddy_url"], self.settings["buddy_key"]):
            self.settings.update(buddy_url=where, buddy_key=key)
        return {"ok": True}

    def _call(self, path, body, missing="This Buddy can't look at photos yet. He updates himself; try again later."):
        if not self.linked():
            raise PhotoError("Buddy isn't linked yet. Photos need Buddy running on this computer; he links up by himself "
                             "within a few minutes of starting.")
        data = json.dumps({**body, "key": self.settings["buddy_key"]}).encode()
        req = urllib.request.Request(self.settings["buddy_url"] + path, data=data, method="POST",
                                     headers={"Content-Type": "application/json", "X-Buddy": "1", "User-Agent": "RepairBench"})
        try:
            with self._open(req, timeout=TIMEOUT_S) as r:
                return json.loads(r.read(1_000_000) or b"{}")
        except urllib.error.HTTPError as e:
            try:
                said = json.loads(e.read(10_000) or b"{}").get("error") or ""
            except ValueError:
                said = ""
            if e.code == 403:
                raise PhotoError("Buddy didn't accept RepairBench's key. Restart Buddy so he links up again.") from None
            if e.code == 404:
                raise PhotoError(missing) from None
            raise PhotoError(said or f"Buddy answered with error {e.code}.") from None
        except (urllib.error.URLError, OSError, ValueError):
            raise PhotoError("Couldn't reach Buddy on this computer. Is he running?") from None

    def look(self, image):
        """Sends a photo to Buddy. -> {"id", "state", "place"?}."""
        image = str(image or "")
        if len(image) > MAX_PHOTO_BYTES or not _PHOTO.fullmatch(image):
            raise PhotoError("That didn't arrive as a photo. Try again, or pick a smaller one.")
        got = self._call("/api/part_look", {"image": image})
        return {k: got[k] for k in ("id", "state", "place", "error") if k in got}

    def result(self, pid, library=None):
        """-> Buddy's answer so far. When it's done, the guides that match it are added from the offline file."""
        pid = str(pid or "")
        if not re.fullmatch(r"[0-9a-f]{6,32}", pid):
            raise PhotoError("That photo isn't known.")
        got = self._call("/api/part_result", {"id": pid})
        out = {k: got[k] for k in ("state", "place", "error") if k in got}
        if got.get("state") == "done" and isinstance(got.get("answer"), dict):
            out["answer"] = clean_answer(got["answer"])
            out["searched"], out["results"] = search(library, out["answer"])
        return out


    # -- Ask Buddy: a question about the step you're on --
    def ask(self, question, path, step, library):
        """Sends a question about one step of a guide to Buddy, with that step's text. -> {"id", "state", "place"?}."""
        question = re.sub(r"\s+", " ", str(question or "")).strip()
        if not question:
            raise PhotoError("Type a question first.")
        if len(question) > MAX_QUESTION:
            raise PhotoError(f"Keep the question under {MAX_QUESTION} characters.")
        if library is None:
            raise PhotoError("No guides file yet.")
        try:
            g = library.guide(str(path or ""))
        except KeyError:
            raise PhotoError("That guide isn't in the offline file.") from None
        try:
            step = max(0, min(len(g["steps"]), int(step or 0)))
        except (TypeError, ValueError):
            step = 0
        got = self._call("/api/bench_ask", {"question": question, "guide": g.get("title") or g["path"], "step": step,
                                            "steps": len(g["steps"]), "context": step_context(g, step)}, ASK_MISSING)
        return {k: got[k] for k in ("id", "state", "place", "error") if k in got}

    def answer(self, aid):
        """-> Buddy's answer so far: {"state", "answer"?, "so_far"?, "place"?, "error"?}."""
        aid = str(aid or "")
        if not re.fullmatch(r"[0-9a-f]{6,32}", aid):
            raise PhotoError("That question isn't known.")
        got = self._call("/api/bench_answer", {"id": aid}, ASK_MISSING)
        out = {k: got[k] for k in ("state", "place", "error") if k in got}
        for k in ("answer", "so_far"):
            if isinstance(got.get(k), str):
                out[k] = got[k][:MAX_ANSWER]
        return out


MAX_QUESTION = 500
MAX_ANSWER = 4000
ASK_MISSING = "This Buddy can't answer questions yet. He updates himself; try again later."


def step_context(g, step):
    """What Buddy is told about the guide: its tools and parts, and the step you're on (or the introduction)."""
    out = []
    if g.get("tools"):
        out.append("Tools: " + ", ".join(g["tools"]))
    if g.get("parts"):
        out.append("Parts: " + ", ".join(g["parts"]))
    if step <= 0:
        if g.get("introduction"):
            out.append("Introduction: " + g["introduction"])
        out.append("Steps: " + "; ".join(f"{s['number']}. " + (s["lines"][0]["text"] if s["lines"] else "") for s in g["steps"][:30]))
    else:
        s = g["steps"][step - 1]
        out.append(f"Step {s['number']}:")
        for ln in s["lines"]:
            out.append("- " + (ln["kind"].capitalize() + ": " if ln.get("kind") else "") + ln["text"])
    return "\n".join(out)[:5000]


def clean_answer(a):
    """Buddy's answer, keeping only the fields the page shows, as short plain strings."""
    word = lambda v, n=120: re.sub(r"\s+", " ", str(v if v is not None else "")).strip()[:n]
    words = lambda v, many, n=60: [word(x, n) for x in (v if isinstance(v, list) else []) if isinstance(x, (str, int)) and word(x, n)][:many]
    sure = word(a.get("sure"), 10).lower()
    return {"what": word(a.get("what")), "device": word(a.get("device")), "model_numbers": words(a.get("model_numbers"), 6, 40),
            "search": word(a.get("search"), 60), "other_searches": words(a.get("other_searches"), 2),
            "sure": sure if sure in ("high", "medium", "low") else "low", "why": word(a.get("why"), 200),
            "note": word(a.get("note"), 160), "printed": words(a.get("printed"), 12, 80), "model": word(a.get("model"), 80)}


def queries(answer):
    """The searches to run, best first: the search words, then the device, model numbers, then the others."""
    out = []
    for q in [answer.get("search"), answer.get("device"), *answer.get("model_numbers", []), *answer.get("other_searches", [])]:
        q = " ".join(str(q or "").split())
        if q and q.lower() not in (x.lower() for x in out):
            out.append(q)
    return out[:MAX_SEARCHES]


def search(library, answer):
    """-> (queries searched, guides found, best first and no repeats)."""
    asked = queries(answer)
    if library is None:
        return asked, []
    seen, found = set(), []
    for q in asked:
        for hit in library.search(q, MAX_RESULTS):
            if hit.get("path") not in seen:
                seen.add(hit.get("path"))
                found.append(hit)
    guides = [h for h in found if h.get("kind") != "device"]
    devices = [h for h in found if h.get("kind") == "device"]
    return asked, (devices[:2] + guides)[:MAX_RESULTS]
