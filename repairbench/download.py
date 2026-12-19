"""download.py - fetches the newest iFixit offline file from Kiwix, and checks for a newer one.

Kiwix (iFixit's partner for offline copies) lists the files at LISTING_URL. The English file is named like
ifixit_en_all_2026-12.zim. Downloads go to a .part file first and pick up where they stopped if the connection
drops or the app is closed, so a 4 GB file doesn't have to start over. Standard library only.
"""
import os
import re
import threading
import time
import urllib.parse
import urllib.request

LISTING_URL = "https://download.kiwix.org/zim/ifixit/"
USER_AGENT = "RepairBench/1.0 (personal offline repair guide reader)"
CHUNK = 1024 * 1024
_NAME = r"ifixit_{lang}_all_(\d{{4}})-(\d{{2}})\.zim"


def newest_in_listing(html, base_url=LISTING_URL, lang="en"):
    """(file name, version 'YYYY-MM', full url) of the newest file in a Kiwix folder listing, or None."""
    pat = re.compile(r'href="([^"]*?' + _NAME.format(lang=re.escape(lang)) + r')"')
    best = None
    for m in pat.finditer(html):
        href, year, month = m.group(1), m.group(2), m.group(3)
        version = f"{year}-{month}"
        url = urllib.parse.urljoin(base_url, href)
        name = url.rsplit("/", 1)[-1]
        if best is None or version > best[1]:
            best = (name, version, url)
    return best


def version_of(file_name):
    m = re.search(r"_(\d{4}-\d{2})\.zim$", file_name or "")
    return m.group(1) if m else None


def fetch_newest(listing_url=LISTING_URL, lang="en", timeout=20):
    req = urllib.request.Request(listing_url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        html = r.read().decode("utf-8", "replace")
    return newest_in_listing(html, r.geturl() or listing_url, lang)


class Downloader:
    """One download at a time, in a background thread. The web page polls progress()."""

    def __init__(self, data_dir):
        self.data_dir = data_dir
        self._lock = threading.Lock()
        self._thread = None
        self._stop = threading.Event()
        self.state = {"status": "idle", "file": None, "done_bytes": 0, "total_bytes": 0, "error": "", "speed_bps": 0}

    def progress(self):
        with self._lock:
            return dict(self.state)

    def _set(self, **kw):
        with self._lock:
            self.state.update(kw)

    def busy(self):
        return self._thread is not None and self._thread.is_alive()

    def start(self, url, file_name, on_done=None):
        if self.busy():
            return False
        if not re.fullmatch(_NAME.format(lang=r"[a-z]{2}"), file_name):
            raise ValueError("unexpected file name")
        self._stop.clear()
        self._set(status="downloading", file=file_name, done_bytes=0, total_bytes=0, error="", speed_bps=0)
        self._thread = threading.Thread(target=self._run, args=(url, file_name, on_done), daemon=True)
        self._thread.start()
        return True

    def stop(self):
        self._stop.set()

    def _run(self, url, file_name, on_done):
        os.makedirs(self.data_dir, exist_ok=True)
        final = os.path.join(self.data_dir, file_name)
        part = final + ".part"
        tries = 0
        while True:
            try:
                self._download_once(url, part)
                break
            except _Stopped:
                self._set(status="paused", error="")
                return
            except Exception as e:      # network hiccup: wait and pick up from where it stopped
                tries += 1
                if tries > 8:
                    self._set(status="failed", error=f"Download stopped: {e}. Press Download again to pick up where it left off.")
                    return
                self._set(error=f"Connection dropped ({e}); trying again...")
                if self._stop.wait(min(60, 5 * tries)):
                    self._set(status="paused", error="")
                    return
        self._set(status="checking", error="")
        try:
            os.replace(part, final)
        except OSError as e:
            self._set(status="failed", error=f"Couldn't save the file: {e}")
            return
        ok, why = True, ""
        if on_done:
            ok, why = on_done(final)
        self._set(status="done" if ok else "failed", error="" if ok else why)

    def _download_once(self, url, part):
        have = os.path.getsize(part) if os.path.exists(part) else 0
        headers = {"User-Agent": USER_AGENT}
        if have:
            headers["Range"] = f"bytes={have}-"
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=60) as r:
            status = getattr(r, "status", 200)
            if have and status != 206:           # server ignored the range: start over
                have = 0
            length = int(r.headers.get("Content-Length") or 0)
            total = have + length if length else 0
            self._set(done_bytes=have, total_bytes=total)
            mode = "ab" if have else "wb"
            t0, got0 = time.time(), have
            with open(part, mode) as f:
                while True:
                    if self._stop.is_set():
                        raise _Stopped()
                    chunk = r.read(CHUNK)
                    if not chunk:
                        break
                    f.write(chunk)
                    have += len(chunk)
                    dt = time.time() - t0
                    self._set(done_bytes=have, speed_bps=int((have - got0) / dt) if dt > 0.5 else 0)
            if total and have < total:
                raise IOError("the connection closed early")


class _Stopped(Exception):
    pass
