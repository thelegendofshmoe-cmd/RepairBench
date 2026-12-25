"""own.py - guides you write yourself, for repairs iFixit doesn't cover.

A guide of yours has the same shape as one read from the offline file (see guide_parse.py), so the guide page, kid mode,
Ask Buddy and the text Buddy reads all work on it. Its path is "Own/<id>" and its photos are "Own-photo/<photo id>",
kept with your other photos in data/bench/photos/.

They live in data/bench/own.json, next to your progress and notes, which RepairBench's own updates never touch. They
have a file of their own because an older RepairBench (put back after a bad update) drops kinds of things it doesn't
know from bench.json.
"""
import json
import os
import re
import secrets
import threading
import time

from .library import _WORD, expand

PREFIX, PHOTO_PREFIX = "Own/", "Own-photo/"
CREDIT = "This is your own guide, written in RepairBench. It's kept on the workbench computer."
MAX_GUIDES, MAX_STEPS, MAX_LINES, MAX_LIST, MAX_PHOTOS = 500, 150, 40, 80, 12
MAX_TITLE, MAX_ITEM, MAX_LINE, MAX_INTRO = 160, 200, 2000, 8000
MAX_BODY = 1024 * 1024                  # one guide, as the page sends it (its photos go up on their own)
KINDS = ("", "caution", "note", "reminder")
DIFFICULTIES = ("", "Very easy", "Easy", "Moderate", "Difficult", "Very difficult")
_ID = re.compile(r"[a-z0-9]{6,24}")
_SKIP = {"a", "an", "the", "to", "of", "for", "my", "on", "in", "and", "or", "how", "do", "i", "is", "with", "it"}


class OwnError(ValueError):
    """Something to show on the page, in words."""


class Changed(OwnError):
    """The guide was changed on another device since this one opened it."""


def is_own(path):
    return str(path or "").lstrip("/").startswith(PREFIX)


def _text(v, most, what):
    if v is None:
        return ""
    if not isinstance(v, str):
        raise OwnError("bad request")
    v = "\n".join(re.sub(r"[ \t\x00-\x08\x0b-\x1f]+", " ", ln).strip() for ln in v.replace("\r\n", "\n").split("\n")).strip()
    if len(v) > most:
        raise OwnError(f"{what} is too long. Keep it under {most} characters.")
    return v


def _line(v, most, what):
    return re.sub(r"\s+", " ", _text(v, most * 2, what))[:most]


def _list(v, what, most):
    if v is None:
        return []
    if not isinstance(v, list):
        raise OwnError("bad request")
    if len(v) > most:
        raise OwnError(f"That's too many {what}. The most is {most}.")
    return v


def photo_id(path):
    """"Own-photo/abc123" -> "abc123"; "" when it isn't one of yours."""
    path = str(path or "")
    pid = path[len(PHOTO_PREFIX):] if path.startswith(PHOTO_PREFIX) else ""
    return pid if _ID.fullmatch(pid) else ""


def clean(guide):
    """What a page sent -> a tidy guide with only the fields RepairBench uses. OwnError says what's wrong, in words."""
    if not isinstance(guide, dict):
        raise OwnError("bad request")
    title = _line(guide.get("title"), MAX_TITLE, "The title")
    if not title:
        raise OwnError("Give the guide a title first.")
    difficulty = guide.get("difficulty") or ""
    if difficulty not in DIFFICULTIES:
        raise OwnError("bad request")

    def names(key):
        got = [_line(x, MAX_ITEM, "That name") for x in _list(guide.get(key), key, MAX_LIST)]
        return list(dict.fromkeys(x for x in got if x))

    def photos(v):
        out = []
        for p in _list(v, "photos on one step", MAX_PHOTOS):
            if not photo_id(p):
                raise OwnError("bad photo")
            if p not in out:
                out.append(p)
        return out

    steps = []
    for s in _list(guide.get("steps"), "steps", MAX_STEPS):
        if not isinstance(s, dict):
            raise OwnError("bad request")
        lines = []
        for ln in _list(s.get("lines"), "lines in one step", MAX_LINES):
            if not isinstance(ln, dict) or (ln.get("kind") or "") not in KINDS:
                raise OwnError("bad request")
            text = _line(ln.get("text"), MAX_LINE, "A line")
            if text:
                lines.append({"text": text, "level": 1 if ln.get("level") else 0, "kind": ln.get("kind") or ""})
        images = photos(s.get("images"))
        if lines or images:
            steps.append({"number": len(steps) + 1, "lines": lines, "images": images})
    cover = photos([guide["image"]])[0] if guide.get("image") else ""
    if not cover:                                   # no cover picked: the first photo in it
        cover = next((s["images"][0] for s in steps if s["images"]), "")
    return {"title": title, "difficulty": difficulty, "time_required": _line(guide.get("time_required"), 60, "The time"),
            "introduction": _text(guide.get("introduction"), MAX_INTRO, "The introduction"),
            "conclusion": _text(guide.get("conclusion"), MAX_INTRO, "The ending"),
            "tools": names("tools"), "parts": names("parts"), "steps": steps, "image": cover}


def photos_in(guide):
    """The ids of every photo a guide uses."""
    paths = [guide.get("image")] + [p for s in guide.get("steps") or [] for p in s.get("images") or []]
    return {photo_id(p) for p in paths} - {""}


class OwnGuides:
    def __init__(self, data_dir, bench):
        self.bench = bench                          # its photo folder is where these photos are too
        self.file = os.path.join(data_dir, "bench", "own.json")
        self._lock = threading.RLock()
        self._data = self._load()                   # id -> {"guide", "made", "changed"}

    def _load(self):
        try:
            with open(self.file, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return {}
        return tidy(data)

    def _save(self):
        os.makedirs(os.path.dirname(self.file), exist_ok=True)
        tmp = self.file + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self._data, f, separators=(",", ":"))
        os.replace(tmp, self.file)

    def everything(self):
        with self._lock:
            return json.loads(json.dumps(self._data))

    # -- reading, in the same shapes as library.py --
    def _shape(self, gid, rec):
        g = json.loads(json.dumps(rec["guide"]))
        g.update(path=PREFIX + gid, id=gid, kind="own", ifixit_url="", made=rec["made"], changed=rec["changed"])
        g["image"] = g["image"] or None
        return g

    def guide(self, path):
        gid = str(path or "").lstrip("/")[len(PREFIX):]
        with self._lock:
            rec = self._data.get(gid) if is_own(path) else None
            if rec is None:
                raise KeyError(path)
            return self._shape(gid, rec)

    def _card(self, g):
        intro = " ".join(g["introduction"].split())
        return {"path": g["path"], "kind": "own", "title": g["title"], "ifixit_url": "", "difficulty": g["difficulty"],
                "time_required": g["time_required"], "steps": len(g["steps"]), "image": g["image"],
                "summary": intro[:220] + "..." if len(intro) > 220 else intro, "changed": g["changed"]}

    def cards(self):
        """All of them, newest change first."""
        with self._lock:
            return [self._card(self._shape(k, r)) for k, r in sorted(self._data.items(), key=lambda kr: -kr[1]["changed"])]

    def search(self, query, limit=20):
        """Yours that match, best first: every word is somewhere in it, or most of them are in its title."""
        words = {w.lower() for w in _WORD.findall(query or "")} - _SKIP
        full = {w.lower() for w in _WORD.findall(expand(query or ""))} - _SKIP
        found = []
        with self._lock:
            for gid, rec in self._data.items():
                g = rec["guide"]
                title = _tokens(g["title"])
                body = title | _tokens(" ".join([g["introduction"], g["conclusion"], *g["tools"], *g["parts"],
                                                 *(ln["text"] for s in g["steps"] for ln in s["lines"])]))
                best = 0
                for ws in (words, full):
                    if not ws:
                        continue
                    in_title, anywhere = (sum(1 for w in ws if _hit(w, t)) for t in (title, body))
                    if anywhere == len(ws) or in_title * 2 > len(ws):
                        best = max(best, 2 * in_title + anywhere)
                if best:
                    found.append((-best, -rec["changed"], gid))
            return [self._card(self._shape(gid, self._data[gid])) for *_, gid in sorted(found)[:limit]]

    # -- writing (from any of your devices, like your notes) --
    def save(self, guide, path="", was=0):
        """Keeps a new guide (path "") or a changed one. `was` is the "changed" time the page started from, so two
        devices can't silently overwrite each other. -> the guide as kept."""
        g = clean(guide)
        missing = [p for p in photos_in(g) if not self.bench.has_photo(p)]
        if missing:
            raise OwnError("A photo hasn't reached the workbench computer yet. Take it off the guide and add it again.")
        now = int(time.time() * 1000)
        with self._lock:
            if path:
                gid = str(path)[len(PREFIX):]
                rec = self._data.get(gid) if is_own(path) else None
                if rec is None:
                    raise OwnError("That guide was deleted on another device.")
                if was != rec["changed"]:
                    raise Changed("This guide was changed on another device since you opened it.")
                before, now = photos_in(rec["guide"]), max(now, rec["changed"] + 1)
                self._data[gid] = {"guide": g, "made": rec["made"], "changed": now}
            else:
                if len(self._data) >= MAX_GUIDES:
                    raise OwnError(f"That's {MAX_GUIDES} guides already, the most RepairBench keeps.")
                gid, before = secrets.token_hex(6), set()
                self._data[gid] = {"guide": g, "made": now, "changed": now}
            self._save()
            self._drop_photos(before)
            return self._shape(gid, self._data[gid])

    def delete(self, path):
        with self._lock:
            rec = self._data.pop(str(path or "")[len(PREFIX):], None) if is_own(path) else None
            if rec is None:
                raise OwnError("That guide isn't here any more.")
            self._save()
            self._drop_photos(photos_in(rec["guide"]))

    def _drop_photos(self, pids):
        used = set().union(*(photos_in(r["guide"]) for r in self._data.values())) if self._data else set()
        for pid in pids - used:
            self.bench.drop_picture(pid)

    def restore(self, data):
        """Puts guides from a backup back (backup.py). Guides written since stay. -> how many changed."""
        took = 0
        with self._lock:
            for gid, rec in tidy(data).items():
                now = self._data.get(gid)
                if now and now["guide"] == rec["guide"]:
                    continue
                self._data[gid] = {**rec, "changed": max(int(time.time() * 1000), now["changed"] + 1 if now else 0)}
                took += 1
            if took:
                self._save()
        return took


def tidy(data):
    """own.json's contents with anything damaged left out."""
    out = {}
    for gid, rec in (data.items() if isinstance(data, dict) else ()):
        try:
            if _ID.fullmatch(gid):
                out[gid] = {"guide": clean(rec["guide"]), "made": int(rec["made"]), "changed": int(rec["changed"])}
        except (KeyError, TypeError, ValueError):
            continue
    return out


def _tokens(text):
    return {w.lower() for w in _WORD.findall(text)}


def _hit(word, tokens):
    """The word itself, or the start of one: "screw" finds "screws", and "openers" finds "opener"."""
    return word in tokens or (len(word) > 2 and any(t.startswith(word) or (len(t) > 3 and word.startswith(t)) for t in tokens))


class AllGuides:
    """Your own guides and the offline iFixit file, searched and read as one."""

    def __init__(self, own, library):
        self.own, self.library = own, library

    def guide(self, path):
        if is_own(path):
            return self.own.guide(path)
        if self.library is None:
            raise KeyError(path)
        return self.library.guide(path)

    def search(self, query, limit=20):
        mine = self.own.search(query, limit)
        rest = self.library.search(query, limit) if self.library is not None else []
        guides = [r for r in rest if r["kind"] != "device"][:limit - len(mine)]
        return mine + guides + [r for r in rest if r["kind"] == "device"]
