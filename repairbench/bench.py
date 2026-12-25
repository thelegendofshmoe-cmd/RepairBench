"""bench.py - your progress, saved guides, notes and photos, kept on the workbench computer so every device sees them.

Each device keeps its own copy too (so a phone works with no signal) and sends its changes here when it can reach this
computer. Every item has the time it was changed on the device that changed it, and the newest change wins. A deleted
item stays as a "deleted at" mark, so a device that was away doesn't bring it back.

Everything lives in data/bench/ (bench.json and photos/), which RepairBench's own updates never touch. Any device that
can open RepairBench can change these, the same way it can use the Photo button. Settings still change only on this
computer.
"""
import base64
import json
import os
import re
import threading
import time

KINDS = ("progress", "saved", "recent", "finished", "checks", "notes", "photos")
MAX_KEY = 600                   # a guide's path, or a photo's id
MAX_VALUE = 32 * 1024           # one item, as JSON
MAX_ITEMS = 3000                # per kind
MAX_BATCH = 200
MAX_PHOTO = 5 * 1024 * 1024     # one photo, as the page sends it (a data URL)
PHOTO_ID = re.compile(r"[a-z0-9]{6,24}")
_JPEG = re.compile(r"data:image/jpeg;base64,([A-Za-z0-9+/=]+)")


class BenchError(ValueError):
    """Something to show on the page, in words."""


class Bench:
    def __init__(self, data_dir):
        self.dir = os.path.join(data_dir, "bench")
        self.photos = os.path.join(self.dir, "photos")
        self.file = os.path.join(self.dir, "bench.json")
        self._lock = threading.Lock()
        self._data = self._load()

    def _load(self):
        try:
            with open(self.file, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        return {k: data.get(k) if isinstance(data.get(k), dict) else {} for k in KINDS}

    def _save(self):
        os.makedirs(self.dir, exist_ok=True)
        tmp = self.file + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self._data, f, separators=(",", ":"))
        os.replace(tmp, self.file)

    def everything(self):
        """-> {kind: {key: {"value": ..., "at": ms}}}; a deleted item has "value": None."""
        with self._lock:
            return json.loads(json.dumps(self._data))

    def put(self, items):
        """items: [{"kind", "key", "value" (None deletes), "at" (ms on the device)}]. -> how many were newer and kept."""
        if not isinstance(items, list) or len(items) > MAX_BATCH:
            raise BenchError("bad request")
        took, gone = 0, []
        now = int(time.time() * 1000)
        with self._lock:
            for it in items:
                if not isinstance(it, dict):
                    raise BenchError("bad request")
                kind, key, value, at = it.get("kind"), it.get("key"), it.get("value"), it.get("at")
                if kind not in KINDS or not isinstance(key, str) or not 0 < len(key) <= MAX_KEY:
                    raise BenchError("bad request")
                if kind == "photos" and not PHOTO_ID.fullmatch(key):
                    raise BenchError("bad photo")
                if not isinstance(at, int) or isinstance(at, bool) or at <= 0:
                    raise BenchError("bad request")
                at = min(at, now + 24 * 3600 * 1000)        # a clock far in the future can't win forever
                if value is not None and len(json.dumps(value)) > MAX_VALUE:
                    raise BenchError("That note is too long to keep.")
                shelf = self._data[kind]
                if key in shelf and shelf[key].get("at", 0) >= at:
                    continue
                if key not in shelf and len(shelf) >= MAX_ITEMS:
                    self._drop_oldest(shelf)
                shelf[key] = {"value": value, "at": at}
                took += 1
                if kind == "photos" and value is None:
                    gone.append(key)
            if took:
                self._save()
        for pid in gone:
            try:
                os.remove(self._photo_path(pid))
            except OSError:
                pass
        return took

    @staticmethod
    def _drop_oldest(shelf):
        dead = sorted((v.get("at", 0), k) for k, v in shelf.items() if v.get("value") is None)
        victim = dead[0][1] if dead else min(shelf, key=lambda k: shelf[k].get("at", 0))
        shelf.pop(victim, None)

    # -- the photos themselves --
    def _photo_path(self, pid):
        if not PHOTO_ID.fullmatch(str(pid or "")):
            raise BenchError("bad photo")
        return os.path.join(self.photos, pid + ".jpg")

    def save_photo(self, pid, image):
        path = self._photo_path(pid)
        m = _JPEG.fullmatch(str(image or ""))
        if not m or len(image) > MAX_PHOTO:
            raise BenchError("That didn't arrive as a photo.")
        raw = base64.b64decode(m.group(1), validate=True)
        if raw[:2] != b"\xff\xd8":
            raise BenchError("That didn't arrive as a photo.")
        with self._lock:
            gone = self._data["photos"].get(pid)
            if gone is not None and gone.get("value") is None:
                return False                      # deleted on another device already
            os.makedirs(self.photos, exist_ok=True)
            tmp = path + ".tmp"
            with open(tmp, "wb") as f:
                f.write(raw)
            os.replace(tmp, path)
        return True

    def drop_picture(self, pid):
        """Removes a picture nothing shows any more (own.py), unless it's one of the photos on a guide's steps."""
        with self._lock:
            kept = self._data["photos"].get(pid)
            if kept is not None and kept.get("value") is not None:
                return
            try:
                os.remove(self._photo_path(pid))
            except (OSError, BenchError):
                pass

    def restore(self, data):
        """Puts what a backup holds back over what's here now (backup.py), as a change made this moment, so every device
        takes it. Things added since the backup stay. -> how many items changed."""
        took, now = 0, int(time.time() * 1000)
        with self._lock:
            for kind in KINDS:
                old = data.get(kind) if isinstance(data, dict) else None
                for key, it in (old.items() if isinstance(old, dict) else ()):
                    value = it.get("value") if isinstance(it, dict) else None
                    if value is None or not 0 < len(key) <= MAX_KEY or len(json.dumps(value)) > MAX_VALUE:
                        continue
                    if kind == "photos" and not PHOTO_ID.fullmatch(key):
                        continue
                    shelf = self._data[kind]
                    cur = shelf.get(key) or {}
                    if cur.get("value") == value:
                        continue
                    if key not in shelf and len(shelf) >= MAX_ITEMS:
                        self._drop_oldest(shelf)
                    shelf[key] = {"value": value, "at": max(now, cur.get("at", 0) + 1)}
                    took += 1
            if took:
                self._save()
        return took

    def photo(self, pid):
        """-> the JPEG bytes, or None."""
        try:
            with open(self._photo_path(pid), "rb") as f:
                return f.read()
        except (OSError, BenchError):
            return None

    def has_photo(self, pid):
        try:
            return os.path.isfile(self._photo_path(pid))
        except BenchError:
            return False
