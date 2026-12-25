"""backup.py - a nightly copy of your progress, notes, photos, repair log and own guides, and putting one back.

Everything you add yourself is in data/bench/ on the workbench computer. Each night at 3 (or a few minutes after
RepairBench next starts, if the computer was off then) a copy goes into the backup folder:

    2026-12-25_030000/bench.json     progress, saved guides, finished repairs, ticks, notes, and your photos' pins
    2026-12-25_030000/own.json       guides you wrote
    2026-12-25_030000/about.json     when it was made and what's in it
    photos/<id>.jpg                  the pictures, shared by every copy (a picture never changes once it's taken)

The folder is data/backups until another one is picked on Setup. That's the same drive as the originals, so it helps
after a mistake but not after a dead drive; Setup says so. The guides file isn't copied: it can be downloaded again.

The newest 14 copies are kept, and the newest one of each of the last 6 months. A night when nothing changed makes no
new copy.
"""
import json
import os
import re
import secrets
import shutil
import threading
import time

from . import __version__, own as own_guides
from .bench import KINDS, PHOTO_ID

HOUR = 3                        # 3 in the morning, this computer's time
KEEP_NEWEST, KEEP_MONTHS = 14, 6
FIRST_CHECK_S, CHECK_EVERY_S = 120, 600
RETRY_S = 3600                  # after one that didn't work, like when the backup drive isn't plugged in
FOLDER = "RepairBench backup"   # made inside a folder you pick, so its files stay together
CLOUD = ("OneDrive", "Dropbox", "Google Drive", "My Drive", "iCloudDrive")      # folders an app copies off this computer
_NAME = re.compile(r"\d{4}-\d\d-\d\d_\d{6}(-\d+)?")
_MAX_FILE = 64 * 1024 * 1024


class BackupError(RuntimeError):
    """Something to show on Setup, in words."""


def last_due(now):
    """The most recent 3 in the morning before `now`."""
    t = time.localtime(now)
    at = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, HOUR, 0, 0, 0, 0, -1))
    if at > now:
        at = time.mktime((t.tm_year, t.tm_mon, t.tm_mday - 1, HOUR, 0, 0, 0, 0, -1))
    return at


def same_drive(a, b):
    """Whether two folders are on the same drive, as far as the computer says. (Two drive letters can still be two parts
    of one disk; Setup mentions that.)"""
    a, b = os.path.realpath(a), os.path.realpath(b)
    if os.path.splitdrive(a)[0].lower() != os.path.splitdrive(b)[0].lower():
        return False
    try:
        return os.stat(a).st_dev == os.stat(b).st_dev
    except OSError:
        return True


def _read(path):
    if os.path.getsize(path) > _MAX_FILE:
        raise ValueError("too big")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _write(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, separators=(",", ":"))
        f.flush()
        os.fsync(f.fileno())


def _live(shelf):
    return {k: v for k, v in (shelf or {}).items() if isinstance(v, dict) and v.get("value") is not None}


class Backups:
    def __init__(self, data_dir, settings, bench, own):
        self.data_dir, self.settings, self.bench, self.own = os.path.abspath(data_dir), settings, bench, own
        self._lock = threading.Lock()
        self._tried = 0

    # -- where they go --
    def folder(self):
        return self.settings["backup_dir"] or os.path.join(self.data_dir, "backups")

    def set_folder(self, path):
        """Picks another folder on this computer ("" goes back to data/backups), after making sure it can be written to.
        Copies already in the old one stay there."""
        path = str(path or "").strip().strip('"')
        if not path:
            self.settings.update(backup_dir="", backup_error="")
            return
        if not os.path.isabs(path):
            raise BackupError("Type the whole address of the folder, like E:\\Backups.")
        path = os.path.normpath(path)
        if not os.path.isdir(path):
            raise BackupError("That folder isn't there. Make it first, or check that the drive is plugged in.")
        real, bench = os.path.realpath(path), os.path.realpath(self.bench.dir)
        if os.path.commonprefix([real + os.sep, bench + os.sep]) == bench + os.sep:
            raise BackupError("That's where RepairBench keeps the originals. Pick another folder.")
        if os.path.basename(path) != FOLDER:
            path = os.path.join(path, FOLDER)
        probe = os.path.join(path, ".test_" + secrets.token_hex(4))
        try:
            os.makedirs(path, exist_ok=True)
            with open(probe, "w", encoding="utf-8") as f:
                f.write("RepairBench can write here.")
            os.remove(probe)
        except OSError:
            raise BackupError("RepairBench can't save files in that folder. Pick another one.") from None
        self.settings.update(backup_dir=path, backup_error="")

    def places(self):
        """Folders worth offering on Setup: other drives, and folders that a cloud app copies off this computer."""
        out, home = [], os.path.expanduser("~")
        if os.name == "nt":
            try:
                drives = os.listdrives()                       # Python 3.12 and newer
            except (AttributeError, OSError):
                drives = [f"{c}:\\" for c in "DEFGHIJKLMNOPQRSTUVWXYZ"]
            out += [(d, "Drive " + d[:2]) for d in drives]
        for name in CLOUD:
            out.append((os.path.join(home, name), name))
        found = []
        for path, label in out:
            try:
                if not os.path.isdir(path):
                    continue
                cloud, same = not label.startswith("Drive "), same_drive(path, self.data_dir)
                if cloud or not same:
                    found.append({"path": path, "label": label, "cloud": cloud, "same_drive": same,
                                  "free_bytes": shutil.disk_usage(path).free})
            except OSError:
                continue
        return found

    # -- looking --
    def copies(self):
        """The copies in the backup folder, newest first: [{"name", "made", "counts"}]."""
        try:
            names = [n for n in os.listdir(self.folder()) if _NAME.fullmatch(n)]
        except OSError:
            return []
        out = []
        for n in sorted(names, reverse=True):
            try:
                about = _read(os.path.join(self.folder(), n, "about.json"))
                out.append({"name": n, "made": float(about["made"]), "counts": {k: int(v) for k, v in about["counts"].items()},
                            "photos": [p for p in about["photos"] if PHOTO_ID.fullmatch(p)], "why": str(about.get("why") or "")})
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                continue
        return out

    def status(self, private=False):
        """For the pages. The folder's own address only goes to a browser on this computer."""
        folder, chosen = self.folder(), bool(self.settings["backup_dir"])
        there = os.path.isdir(folder)
        s = {"last": self.settings["backup_last"], "error": self.settings["backup_error"], "chosen": chosen, "found": there or not chosen,
             "cloud": chosen and any(part in CLOUD or part.startswith("OneDrive") for part in re.split(r"[\\/]", folder)),
             "same_drive": same_drive(folder if there else self.data_dir, self.data_dir) if there or not chosen else False}
        if private:
            s["folder"] = self.folder()
        return s

    # -- making one --
    def _now(self):
        bench, own = self.bench.everything(), self.own.everything()
        pids = set(_live(bench["photos"])) | {p for r in own.values() for p in own_guides.photos_in(r["guide"])}
        return bench, own, sorted(p for p in pids if self.bench.has_photo(p))

    @staticmethod
    def _counts(bench, own, pids):
        progress = [v["value"] for v in _live(bench["progress"]).values() if isinstance(v["value"], dict)]
        return {"notes": len(_live(bench["notes"])), "photos": len(pids), "own": len(own), "finished": len(_live(bench["finished"])),
                "going": sum(1 for p in progress if p.get("done")), "saved": len(_live(bench["saved"]))}

    def make(self, why="", always=False, spare=""):
        """Makes a copy now. -> its name, the newest one's name when nothing changed since, or "" with nothing to copy yet."""
        with self._lock:
            self._tried = time.time()
            try:
                name = self._make(why, always, spare)
            except BackupError as e:
                self.settings.update(backup_error=str(e))
                raise
            except OSError as e:
                full = getattr(e, "errno", 0) == 28 or getattr(e, "winerror", 0) in (39, 112)
                text = ("The backup drive is full." if full else "The backup couldn't be written. Check that the backup folder is "
                        "still there and its drive is plugged in.")
                self.settings.update(backup_error=text)
                raise BackupError(text) from None
            self.settings.update(backup_last=time.time(), backup_error="")
            return name

    def _make(self, why, always, spare):
        root = self.folder()
        if self.settings["backup_dir"] and not os.path.isdir(root):
            raise BackupError("The backup folder isn't there. Is its drive plugged in?")
        bench, own, pids = self._now()
        if not own and not any(_live(bench[k]) for k in KINDS):
            return ""
        photos = os.path.join(root, "photos")
        os.makedirs(photos, exist_ok=True)
        for pid in pids:                                # pictures first, so a copy never points at one that isn't there
            src, dest = os.path.join(self.bench.photos, pid + ".jpg"), os.path.join(photos, pid + ".jpg")
            try:
                size = os.path.getsize(src)
            except OSError:                             # deleted a moment ago
                continue
            if not os.path.isfile(dest) or os.path.getsize(dest) != size:
                shutil.copyfile(src, dest + ".tmp")
                os.replace(dest + ".tmp", dest)
        newest = next(iter(self.copies()), None)
        if newest and not always:
            try:
                if _read(os.path.join(root, newest["name"], "bench.json")) == bench and _read(os.path.join(root, newest["name"], "own.json")) == own:
                    return newest["name"]
            except (OSError, ValueError):
                pass
        made = time.time()
        name = base = time.strftime("%Y-%m-%d_%H%M%S", time.localtime(made))
        n = 1
        while os.path.exists(os.path.join(root, name)):
            n += 1
            name = f"{base}-{n}"
        tmp = os.path.join(root, "making_" + secrets.token_hex(4))
        os.makedirs(tmp)
        try:
            _write(os.path.join(tmp, "bench.json"), bench)
            _write(os.path.join(tmp, "own.json"), own)
            _write(os.path.join(tmp, "about.json"), {"made": made, "version": __version__, "why": why, "photos": pids,
                                                     "counts": self._counts(bench, own, pids)})
            if _read(os.path.join(tmp, "bench.json")) != bench or _read(os.path.join(tmp, "own.json")) != own:
                raise BackupError("The backup didn't read back the same. The backup drive may be failing.")
            os.replace(tmp, os.path.join(root, name))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        self._tidy(spare)
        return name

    def _tidy(self, spare=""):
        """Removes copies past the ones to keep, and pictures no kept copy uses. `spare` is one being put back right now."""
        every = self.copies()
        keep, months = {c["name"] for c in every[:KEEP_NEWEST]} | {spare}, []
        for c in every:
            month = c["name"][:7]
            if month not in months and len(months) < KEEP_MONTHS:
                months.append(month)
                keep.add(c["name"])
        gone = [c for c in every if c["name"] not in keep]
        if not gone:
            return
        for c in gone:
            shutil.rmtree(os.path.join(self.folder(), c["name"]), ignore_errors=True)
        used = {p for c in every if c["name"] in keep for p in c["photos"]}
        for pid in {p for c in gone for p in c["photos"]} - used:
            try:
                os.remove(os.path.join(self.folder(), "photos", pid + ".jpg"))
            except OSError:
                pass

    # -- putting one back --
    def restore(self, name):
        """Puts a copy's things back over what's here now. Things added since stay, and what's here now is copied first, so
        this can be undone the same way. -> {"changed": items, "photos": pictures put back, "missing": pictures not in it}."""
        name = str(name or "")
        if not _NAME.fullmatch(name):
            raise BackupError("That copy isn't in the backup folder.")
        where = os.path.join(self.folder(), name)
        try:
            bench, own = _read(os.path.join(where, "bench.json")), _read(os.path.join(where, "own.json"))
        except (OSError, ValueError):
            raise BackupError("That copy can't be read. Pick another one.") from None
        if not isinstance(bench, dict) or not isinstance(own, dict):
            raise BackupError("That copy is damaged. Pick another one.")
        self.make("before putting back " + name, always=True, spare=name)
        own = own_guides.tidy(own)
        pids = {p for p in _live(bench.get("photos")) if PHOTO_ID.fullmatch(p)}
        pids |= {p for r in own.values() for p in own_guides.photos_in(r["guide"])}
        back = missing = 0
        try:
            os.makedirs(self.bench.photos, exist_ok=True)
            for pid in pids:
                src, dest = os.path.join(self.folder(), "photos", pid + ".jpg"), os.path.join(self.bench.photos, pid + ".jpg")
                if os.path.isfile(dest):
                    continue
                if not os.path.isfile(src):
                    missing += 1
                    continue
                shutil.copyfile(src, dest + ".tmp")
                os.replace(dest + ".tmp", dest)
                back += 1
            changed = self.bench.restore(bench) + self.own.restore(own)
        except OSError:
            raise BackupError("The copy couldn't be put back all the way. Is this computer's disk full? Nothing you have now was removed.") from None
        return {"changed": changed, "photos": back, "missing": missing}

    # -- every night --
    def due(self, now):
        if self.settings["backup_error"] and now - self._tried < RETRY_S:
            return False
        return self.settings["backup_last"] < last_due(now)

    def loop(self, stop=None):
        """Background thread. Looks every few minutes, so a night the computer slept through is made up after it wakes."""
        stop = stop or threading.Event()
        wait = FIRST_CHECK_S
        while not stop.wait(wait):
            wait = CHECK_EVERY_S
            try:
                if self.due(time.time()):
                    self.make()
            except Exception:           # kept in the settings by make(); a backup bug must never stop RepairBench
                pass
