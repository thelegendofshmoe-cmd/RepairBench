"""updater.py - RepairBench keeps its own code up to date from GitHub.

If the repo is public it needs nothing. If it's private, it needs a GitHub token that can read it: you paste it once on
the Setup page and it is kept in .updates/token.json next to the code (never in data/, never sent anywhere but
api.github.com).

Every few hours (and once a minute after start) it asks GitHub for the newest commit on main. If that differs from
what's installed:
  1. it downloads that commit as a zip into .updates/, and unpacks it in a separate folder;
  2. it runs RepairBench's own tests on the new copy with this computer's Python. If they fail, nothing is changed;
  3. it backs up the files it will replace (.updates/backup/), then copies the new code in. It never writes to data/
     (your guides file and settings), .venv/ or .updates/token.json, and it leaves the .bat start files alone while
     they run (a changed one is reported instead);
  4. it asks for a restart. run.py restarts RepairBench, and if the new version can't start, puts the backup back.
"""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import zipfile

OWNER, REPO, BRANCH = "thelegendofshmoe-cmd", "RepairBench", "main"
API = "https://api.github.com"
CHECK_EVERY_S = 6 * 3600
FIRST_CHECK_S = 60
TEST_TIMEOUT_S = 600
MAX_ZIP_BYTES = 50_000_000
UPDATES_DIR = ".updates"
NEVER_TOUCH = ("data/", ".venv/", UPDATES_DIR + "/", ".git/")
LEAVE_WHILE_RUNNING = (".bat",)          # Windows reads a running .bat as it goes, so it is never rewritten under it
RESTART_CODE = 3


class UpdateError(Exception):
    pass


def _safe_rel(name, prefix):
    """A zip entry's path inside the repo, or None if it's a folder or tries to leave the repo."""
    if not name.startswith(prefix) or name.endswith("/"):
        return None
    rel = name[len(prefix):]
    parts = rel.replace("\\", "/").split("/")
    if not rel or rel.startswith("/") or any(p in ("", ".", "..") for p in parts) or ":" in rel:
        return None
    return "/".join(parts)


class Updater:
    def __init__(self, root, opener=None, python=None):
        self.root = os.path.abspath(root)
        self.dir = os.path.join(self.root, UPDATES_DIR)
        self._open = opener or urllib.request.urlopen
        self.python = python or sys.executable
        self.lock = threading.Lock()
        self.state = self._load("state.json") or {}
        self.busy = ""

    # -- small files in .updates/ --
    def _path(self, name):
        return os.path.join(self.dir, name)

    def _load(self, name):
        try:
            with open(self._path(name), encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else None
        except (OSError, ValueError):
            return None

    def _save(self, name, data):
        os.makedirs(self.dir, exist_ok=True)
        tmp = self._path(name + ".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, self._path(name))

    def _set(self, **kw):
        self.state.update(kw)
        self._save("state.json", self.state)

    # -- the token --
    def token(self):
        return str((self._load("token.json") or {}).get("token") or "").strip()

    def save_token(self, token):
        token = str(token or "").strip()
        if token and (len(token) < 20 or len(token) > 400 or any(c.isspace() for c in token)):
            raise ValueError("That doesn't look like a GitHub token. Copy the whole token GitHub showed you.")
        if not token:
            try:
                os.remove(self._path("token.json"))
            except OSError:
                pass
            self._set(last_result="Token removed. RepairBench now checks without one, which works if its repo is public.")
            return
        self._save("token.json", {"token": token})
        self._set(last_result="Token saved. Checking for updates...")

    def configured(self):
        """Whether a token is saved. Updates also run without one, as long as the repo is public."""
        return bool(self.token())

    # -- GitHub --
    def _get(self, path, accept="application/vnd.github+json", limit=1_000_000):
        token = self.token()
        headers = {"Accept": accept, "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "RepairBench-updater"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(API + path, headers=headers)
        try:
            with self._open(req, timeout=60) as r:
                data = r.read(limit + 1)
        except urllib.error.HTTPError as e:
            if not token and e.code in (403, 429):
                raise UpdateError("GitHub is limiting update checks right now. It will try again later.") from None
            if e.code in (401, 403):
                raise UpdateError("GitHub didn't accept the token. It may have expired: make a new one and paste it "
                                  "on Setup, or remove it if the RepairBench repo is public.") from None
            if e.code == 404 and not token:
                raise UpdateError("GitHub couldn't find RepairBench. If its repo is private, save a GitHub token on "
                                  "Setup.") from None
            if e.code == 404:
                raise UpdateError("GitHub couldn't find RepairBench with this token. Check that the token can read "
                                  "the RepairBench repo.") from None
            raise UpdateError(f"GitHub answered with error {e.code}.") from None
        except (urllib.error.URLError, OSError):
            raise UpdateError("Couldn't reach GitHub. Check the internet connection.") from None
        if len(data) > limit:
            raise UpdateError("GitHub sent more than expected.")
        return data

    def newest_sha(self):
        sha = self._get(f"/repos/{OWNER}/{REPO}/commits/{BRANCH}", accept="application/vnd.github.sha").decode().strip()
        if len(sha) != 40 or any(c not in "0123456789abcdef" for c in sha):
            raise UpdateError("GitHub's answer didn't look like a version.")
        return sha

    # -- status for the Setup page --
    def status(self):
        s = self.state
        return {"configured": self.configured(), "busy": self.busy,
                "installed": (s.get("installed") or "")[:7], "last_check": s.get("last_check", 0),
                "last_result": s.get("last_result", ""), "restart_needed": bool(s.get("restart_needed")),
                "start_file_changed": bool(s.get("start_file_changed"))}

    # -- the update --
    def check_and_update(self):
        """-> a sentence for the Setup page. Never raises."""
        if not self.lock.acquire(blocking=False):
            return "An update check is already running."
        try:
            self.busy = "Checking GitHub..."
            sha = self.newest_sha()
            self._set(last_check=time.time())
            if sha == self.state.get("installed"):
                self._set(last_result="RepairBench is up to date.")
                return self.state["last_result"]
            if sha == self.state.get("refused"):
                return self.state.get("last_result", "")
            self.busy = "Downloading the new version..."
            result = self._install(sha)
            self._set(last_result=result)
            return result
        except UpdateError as e:
            self._set(last_check=time.time(), last_result=str(e))
            return str(e)
        except Exception as e:                      # an updater bug must never stop RepairBench
            self._set(last_check=time.time(), last_result=f"Update failed: {type(e).__name__}: {e}")
            return self.state["last_result"]
        finally:
            self.busy = ""
            self.lock.release()

    def _install(self, sha):
        data = self._get(f"/repos/{OWNER}/{REPO}/zipball/{sha}", accept="application/vnd.github+json",
                         limit=MAX_ZIP_BYTES)
        try:
            zf = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile:
            raise UpdateError("The download from GitHub was damaged. It will try again later.") from None
        names = zf.namelist()
        prefix = names[0].split("/")[0] + "/" if names else ""
        files = {}
        for info in zf.infolist():
            rel = _safe_rel(info.filename, prefix)
            if rel and not rel.startswith(NEVER_TOUCH):
                files[rel] = info
        if "run.py" not in files or "repairbench/server.py" not in files:
            raise UpdateError("The download from GitHub didn't look like RepairBench.")

        os.makedirs(self.dir, exist_ok=True)
        staging = tempfile.mkdtemp(prefix="new_", dir=self.dir)
        try:
            for rel, info in files.items():
                dest = os.path.join(staging, *rel.split("/"))
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                with zf.open(info) as src, open(dest, "wb") as out:
                    shutil.copyfileobj(src, out)

            self.busy = "Testing the new version..."
            ok, out = self._run_tests(staging)
            if not ok:
                self._set(refused=sha)
                return ("A new version is on GitHub, but its tests failed on this computer, so it wasn't installed. "
                        "Last lines: " + out[-300:])

            self.busy = "Installing..."
            changed, bat_changed = [], []
            for rel in files:
                new = os.path.join(staging, *rel.split("/"))
                cur = os.path.join(self.root, *rel.split("/"))
                if os.path.exists(cur) and _same(new, cur):
                    continue
                if rel.endswith(LEAVE_WHILE_RUNNING) and os.path.exists(cur):
                    bat_changed.append(rel)
                    continue
                changed.append(rel)
            old_manifest = (self._load("manifest.json") or {}).get("files") or []
            removed = [r for r in old_manifest if r not in files and not r.startswith(NEVER_TOUCH)
                       and not r.endswith(LEAVE_WHILE_RUNNING) and os.path.exists(os.path.join(self.root, *r.split("/")))]
            self._backup(changed + removed)
            for rel in changed:
                cur = os.path.join(self.root, *rel.split("/"))
                os.makedirs(os.path.dirname(cur), exist_ok=True)
                tmp = cur + ".rbnew"
                shutil.copyfile(os.path.join(staging, *rel.split("/")), tmp)
                os.replace(tmp, cur)
            for rel in removed:
                os.remove(os.path.join(self.root, *rel.split("/")))
            self._save("manifest.json", {"files": sorted(files)})
            self._set(installed=sha, refused="", restart_needed=bool(changed or removed),
                      start_file_changed=bool(bat_changed), just_updated=time.time())
        finally:
            shutil.rmtree(staging, ignore_errors=True)
        if not changed and not removed:
            return "RepairBench is up to date." + (" A start file changed: download the zip once to get it."
                                                   if bat_changed else "")
        msg = f"Updated to version {sha[:7]}. Restart RepairBench to use it."
        if bat_changed:
            msg += " A start file changed too: download the zip once to get that."
        return msg

    def _run_tests(self, folder):
        tests = os.path.join(folder, "tests")
        if not os.path.isdir(tests):
            return True, ""
        try:
            r = subprocess.run([self.python, "-m", "unittest", "discover", "-s", "tests"], cwd=folder,
                               capture_output=True, text=True, timeout=TEST_TIMEOUT_S,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.SubprocessError) as e:
            return False, str(e)
        return r.returncode == 0, (r.stdout + r.stderr).strip()

    def _backup(self, rels):
        backup = self._path("backup")
        shutil.rmtree(backup, ignore_errors=True)
        os.makedirs(backup)
        saved = []
        for rel in rels:
            cur = os.path.join(self.root, *rel.split("/"))
            if os.path.exists(cur):
                dest = os.path.join(backup, *rel.split("/"))
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                shutil.copy2(cur, dest)
                saved.append(rel)
        self._save("backup.json", {"saved": saved, "added": [r for r in rels if r not in saved],
                                   "before": self.state.get("installed", "")})

    def roll_back(self):
        """Puts the files from before the last update back. -> True if there was anything to put back."""
        info = self._load("backup.json")
        if not info:
            return False
        backup = self._path("backup")
        for rel in info.get("saved") or []:
            src = os.path.join(backup, *rel.split("/"))
            if os.path.exists(src):
                dest = os.path.join(self.root, *rel.split("/"))
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                shutil.copy2(src, dest)
        for rel in info.get("added") or []:
            try:
                os.remove(os.path.join(self.root, *rel.split("/")))
            except OSError:
                pass
        bad = self.state.get("installed", "")
        self._set(installed=info.get("before", ""), refused=bad, restart_needed=False, just_updated=0,
                  last_result=f"Version {bad[:7]} couldn't start on this computer, so the previous version was put back.")
        os.remove(self._path("backup.json"))
        return True

    def recently_updated(self, within_s=600):
        return time.time() - float(self.state.get("just_updated") or 0) < within_s

    def started_ok(self):
        if self.state.get("just_updated") or self.state.get("restart_needed"):
            self._set(just_updated=0, restart_needed=False)

    def loop(self, stop=None):
        """Background thread: a check shortly after start, then every CHECK_EVERY_S."""
        stop = stop or threading.Event()
        if stop.wait(FIRST_CHECK_S):
            return
        while True:
            self.check_and_update()
            if stop.wait(CHECK_EVERY_S):
                return


def _same(a, b):
    try:
        if os.path.getsize(a) != os.path.getsize(b):
            return False
        with open(a, "rb") as fa, open(b, "rb") as fb:
            return fa.read() == fb.read()
    except OSError:
        return False
