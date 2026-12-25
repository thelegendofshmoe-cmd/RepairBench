"""server.py - RepairBench's local web app.

Open http://localhost:8765 on the workbench computer. Pages:
  /          search
  /guide     one guide, step by step, big photos
  /back      putting it back together: the guide in reverse, with your own photos and screw pins
  /write     writing a guide of your own, or changing one
  /parts     the parts you still need, from every guide you're working on
  /log       your repair log
  /setup     the offline file: download, newer-file check, sharing with other computers, backups

Read-only API (other computers can use it once "share on network" is on, e.g. Buddy):
  GET /api/status
  GET /api/search?q=ps5+controller&limit=5
  GET /api/guide?path=Guide/...&format=json|text
  POST /api/photo-look, /api/photo-result   the Photo button: Buddy says what a part is (photo.py), from any computer
  GET /api/own                              the guides you wrote yourself (own.py); any device can write them
Changes (download, settings, backups, deleting an old file, Buddy's link) are only accepted from this computer.
"""
import glob
import json
import mimetypes

mimetypes.add_type("application/manifest+json", ".webmanifest")
import os
import ipaddress
import socket
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import __version__, backup, bench, download, guide_parse, kid, own, photo, updater as app_updater
from .library import HAVE_LIBZIM, Library
from .settings import Settings

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
CHECK_EVERY_S = 30 * 24 * 3600
CREDIT = ("Repair guides from iFixit (ifixit.com), shared under CC BY-NC-SA 3.0. "
          "Offline copy made by Kiwix.")
_LOCAL = {"127.0.0.1", "::1", "::ffff:127.0.0.1"}
_LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
# Headers a proxy on this computer adds, like Tailscale Serve giving the phone a secure https address.
_PROXY_HEADERS = ("Tailscale-User-Login", "Tailscale-User-Name", "X-Forwarded-For", "X-Forwarded-Host", "Forwarded")


def from_this_computer(client_ip, headers):
    """True only for a browser or program on this computer itself.

    Tailscale Serve passes the phone's requests on from 127.0.0.1, so the address alone isn't enough:
    a request that came through a proxy, or that names another host, is from another device."""
    if client_ip not in _LOCAL:
        return False
    if any(headers.get(h) for h in _PROXY_HEADERS):
        return False
    host = (headers.get("Host") or "").strip().lower()
    if host.startswith("["):
        host = host[1:host.find("]")] if "]" in host else host[1:]
    elif host.count(":") == 1:
        host = host.split(":")[0]
    return host in _LOCAL_HOSTS
PHOTO_ROUTES = ("/api/photo-look", "/api/photo-result", "/api/ask-buddy", "/api/ask-result")
BENCH_ROUTES = ("/api/bench", "/api/bench-photo")        # your progress, notes and photos, from any of your devices
OWN_ROUTES = ("/api/own", "/api/own-delete")             # and the guides you write yourself
PAGES = {"/": "index.html", "/index.html": "index.html", "/guide": "guide.html", "/back": "back.html", "/write": "write.html",
         "/parts": "parts.html", "/log": "log.html", "/setup": "setup.html",
         "/sw.js": "sw.js"}              # from the top, so it can keep the pages for offline (see sw.js)

TOOLBAR = (
    '<div style="position:sticky;top:0;z-index:99999;background:#0f172a;color:#e5e7eb;font:600 15px system-ui,sans-serif;'
    'padding:8px 12px;display:flex;gap:8px;align-items:center;flex-wrap:wrap;box-shadow:0 2px 10px rgba(0,0,0,.2)">'
    '<a href="/" style="color:#fff;text-decoration:none;padding:8px 12px;border-radius:10px;background:rgba(255,255,255,.08)">'
    '&#8592; RepairBench search</a>{extra}'
    '<span style="margin-left:auto;opacity:.7;font-weight:400;font-size:12.5px">From iFixit, CC BY-NC-SA</span></div>'
)
_BAR_LINK = 'style="color:#fff;text-decoration:none;padding:8px 12px;border-radius:10px;background:rgba(255,255,255,.08)"'


class App:
    def __init__(self, data_dir, listing_url=download.LISTING_URL, updater=None):
        self.data_dir = data_dir
        self.updater = updater or app_updater.Updater(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        self.exit_code = 0
        self.restart = lambda: None             # set by serve(): stops the server so run.py starts the new version
        os.makedirs(data_dir, exist_ok=True)
        self.settings = Settings(data_dir)
        self.buddy = photo.Buddy(self.settings)     # the Photo button: Buddy says what a part is (photo.py)
        self.bench = bench.Bench(data_dir)           # progress, notes and photos every device shares (bench.py)
        self.own = own.OwnGuides(data_dir, self.bench)      # guides you wrote yourself (own.py)
        self.backups = backup.Backups(data_dir, self.settings, self.bench, self.own)    # the nightly copy of both
        self.listing_url = listing_url
        self.downloader = download.Downloader(data_dir)
        self.library = None
        self.load_error = ""
        self._open_lock = threading.Lock()
        self.open_file(self.settings["file"] or self._newest_local())

    @property
    def guides(self):
        """Your own guides and the offline file's, searched and read as one."""
        return own.AllGuides(self.own, self.library)

    # -- the offline file --
    def _local_files(self):
        lang = self.settings["language"]
        return sorted(os.path.basename(p) for p in glob.glob(os.path.join(self.data_dir, f"ifixit_{lang}_all_*.zim")))

    def _newest_local(self):
        files = self._local_files()
        return files[-1] if files else ""

    def open_file(self, name):
        if not name:
            return False
        path = os.path.join(self.data_dir, os.path.basename(name))
        if not os.path.exists(path):
            self.load_error = ""
            return False
        try:
            lib = Library(path)
        except Exception as e:
            self.load_error = f"Couldn't open {os.path.basename(path)}: {e}"
            return False
        with self._open_lock:
            self.library = lib
            self.load_error = ""
        self.settings.update(file=os.path.basename(path))
        return True

    def _after_download(self, final_path):
        """Runs when a download finishes: make sure the file opens, then switch to it."""
        if self.open_file(final_path):
            return True, ""
        return False, self.load_error or "The downloaded file didn't open."

    def check_for_update(self, force=False):
        if not force and time.time() - self.settings["last_update_check"] < CHECK_EVERY_S:
            return self.update_info()
        try:
            found = download.fetch_newest(self.listing_url, self.settings["language"])
        except Exception as e:
            return {**self.update_info(), "error": f"Couldn't reach Kiwix to check: {e}"}
        if found:
            name, version, url = found
            self.settings.update(last_update_check=time.time(), newest_seen=version, newest_url=url, newest_file=name)
        else:
            self.settings.update(last_update_check=time.time())
        return self.update_info()

    def update_info(self):
        have = download.version_of(self.settings["file"]) if self.library else None
        newest = self.settings["newest_seen"] or None
        return {"have": have, "newest": newest, "newest_file": self.settings["newest_file"],
                "newer_available": bool(newest and (have is None or newest > have)),
                "last_check": self.settings["last_update_check"]}

    def start_download(self):
        info = self.update_info()
        if not self.settings["newest_url"]:
            info = self.check_for_update(force=True)
            if info.get("error"):
                raise RuntimeError(info["error"])
        url, name = self.settings["newest_url"], self.settings["newest_file"]
        if not url or not name:
            raise RuntimeError("Kiwix's list didn't show an iFixit file to download.")
        return self.downloader.start(url, name, on_done=self._after_download)

    def status(self):
        lib = self.library
        older = [f for f in self._local_files() if lib and f != self.settings["file"]]
        return {"version": __version__, "libzim_installed": HAVE_LIBZIM, "ready": lib is not None,
                "file": lib.info() if lib else None, "load_error": self.load_error,
                "download": self.downloader.progress(), "update": self.update_info(),
                "share_on_network": self.settings["share_on_network"], "port": self.settings["port"],
                "lan_address": lan_address(), "tailscale_address": tailscale_address(),
                "app_update": self.updater.status(),
                "older_files": [{"name": f, "size_bytes": os.path.getsize(os.path.join(self.data_dir, f))} for f in older],
                "photo": {"linked": self.buddy.linked()}, "backup": self.backups.status(),
                "credit": CREDIT}

    def delete_old(self, name):
        name = os.path.basename(name)
        if name == self.settings["file"] or name not in self._local_files():
            raise ValueError("That file isn't an older copy.")
        os.remove(os.path.join(self.data_dir, name))


def make_handler(app):
    class Handler(BaseHTTPRequestHandler):
        server_version = "RepairBench/" + __version__

        def log_message(self, fmt, *args):     # keep the window quiet
            pass

        # -- replies --
        def _send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
            if isinstance(body, (dict, list)):
                body = json.dumps(body).encode("utf-8")
            elif isinstance(body, str):
                body = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _static(self, name):
            path = os.path.join(STATIC_DIR, name)
            if not os.path.isfile(path):
                return self._send(404, {"error": "not found"})
            with open(path, "rb") as f:
                data = f.read()
            ctype = mimetypes.guess_type(path)[0] or "application/octet-stream"
            if ctype.startswith("text/") or ctype.endswith("javascript"):
                ctype += "; charset=utf-8"
            self._send(200, data, ctype, {"Cache-Control": "no-cache"})

        def _need_library(self):
            if app.library is None:
                self._send(503, {"error": "No guides file yet. Open RepairBench's Setup page to download it."})
                return None
            return app.library

        # -- GET --
        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            url = urllib.parse.urlsplit(self.path)
            q = urllib.parse.parse_qs(url.query)
            route = url.path
            if route in PAGES:
                return self._static(PAGES[route])
            if route.startswith("/static/"):
                return self._static(os.path.basename(route))
            if route == "/api/bench":
                return self._send(200, app.bench.everything(), extra={"Cache-Control": "no-store"})
            if route == "/api/bench-photo":
                return self._picture((q.get("id") or [""])[0])
            local = from_this_computer(self.client_address[0], self.headers)
            if route == "/api/status":
                return self._send(200, {**app.status(), "this_computer": local})
            if route == "/api/own":
                return self._send(200, {"guides": app.own.cards()}, extra={"Cache-Control": "no-store"})
            if route == "/api/backup":
                got = {**app.backups.status(private=local), "copies": [{k: c[k] for k in ("name", "made", "counts", "why")} for c in app.backups.copies()]}
                if local:
                    got["places"] = app.backups.places()
                return self._send(200, got, extra={"Cache-Control": "no-store"})
            if route == "/api/search":
                limit = max(1, min(50, int((q.get("limit") or ["20"])[0] or 20)))
                query = (q.get("q") or [""])[0]
                results = app.guides.search(query, limit)
                if not results and self._need_library() is None:
                    return
                return self._send(200, {"query": query, "results": results, "credit": CREDIT})
            if route == "/api/guide":
                path = (q.get("path") or [""])[0]
                mine = own.is_own(path)
                if not mine and self._need_library() is None:
                    return
                try:
                    g = app.guides.guide(path)
                except KeyError:
                    return self._send(404, {"error": "That guide of yours isn't here any more. It may have been deleted on another device."
                                            if mine else "That guide isn't in the offline file."})
                credit = own.CREDIT if mine else CREDIT
                if (q.get("format") or ["json"])[0] == "text":
                    return self._send(200, {"path": g["path"], "title": g["title"], "ifixit_url": g["ifixit_url"],
                                            "text": guide_parse.guide_as_text(g), "credit": credit})
                return self._send(200, {**g, "kid": kid.annotate(g), "credit": credit}, extra={"Cache-Control": "no-store"} if mine else None)
            if route.startswith("/zim/"):
                return self._zim(urllib.parse.unquote(route[len("/zim/"):]))
            self._send(404, {"error": "not found"})

        def _picture(self, pid):
            jpg = app.bench.photo(pid)
            if jpg is None:
                return self._send(404, {"error": "That photo isn't on the workbench computer."})
            return self._send(200, jpg, "image/jpeg", {"Cache-Control": "private, max-age=31536000, immutable"})

        def _zim(self, path):
            if path.startswith(own.PHOTO_PREFIX):       # a photo in one of your own guides
                return self._picture(own.photo_id(path))
            lib = self._need_library()
            if lib is None:
                return
            try:
                content, mime, real = lib.get(path)
            except KeyError:
                return self._send(404, "That page isn't in the offline file.", "text/plain; charset=utf-8")
            if real != path.lstrip("/"):
                return self._send(302, b"", "text/plain", {"Location": "/zim/" + urllib.parse.quote(real)})
            if "html" in mime:
                extra = ""
                if guide_parse.is_guide_path(real):
                    extra = (f'<a href="/guide?path={urllib.parse.quote(real)}" {_BAR_LINK}>Step view</a>'
                             f'<a href="{guide_parse.ifixit_url(real)}" target="_blank" rel="noopener" {_BAR_LINK}>On iFixit</a>')
                html = content.decode("utf-8", "replace")
                bar = TOOLBAR.format(extra=extra)
                i = html.lower().find("<body")
                j = html.find(">", i) if i >= 0 else -1
                html = html[:j + 1] + bar + html[j + 1:] if j >= 0 else bar + html
                return self._send(200, html, "text/html; charset=utf-8")
            self._send(200, content, mime or "application/octet-stream", {"Cache-Control": "max-age=86400"})

        # -- POST (this computer only, except the Photo and Ask Buddy buttons) --
        def do_POST(self):
            local = from_this_computer(self.client_address[0], self.headers)
            route = urllib.parse.urlsplit(self.path).path
            # A page on another site can't send this header without the browser asking first, which we never allow.
            if self.headers.get("X-RepairBench") != "1":
                return self._send(403, {"error": "Changes can only be made on the workbench computer."})
            if route in PHOTO_ROUTES:               # a phone at the bench takes the photo or asks: it changes nothing here
                return self._photo(route)
            if route in BENCH_ROUTES:               # your own progress and notes, from any device; never settings
                return self._bench(route)
            if route in OWN_ROUTES:
                return self._own(route)
            if not local:
                return self._send(403, {"error": "Changes can only be made on the workbench computer."})
            length = int(self.headers.get("Content-Length") or 0)
            try:
                body = json.loads(self.rfile.read(length) or b"{}") if length else {}
            except ValueError:
                body = {}
            try:
                if route == "/api/buddy-link":           # Buddy on this computer saying where his photo look is
                    return self._send(200, app.buddy.link(body.get("url"), body.get("key")))
                if route == "/api/download":
                    started = app.start_download()
                    return self._send(200, {"started": started, "download": app.downloader.progress()})
                if route == "/api/download/stop":
                    app.downloader.stop()
                    return self._send(200, {"ok": True})
                if route == "/api/check-update":
                    return self._send(200, app.check_for_update(force=True))
                if route == "/api/settings":
                    if "share_on_network" in body:
                        app.settings.update(share_on_network=bool(body["share_on_network"]))
                    return self._send(200, {"ok": True, "restart_needed": True})
                if route == "/api/app-update/token":
                    app.updater.save_token(body.get("token", ""))
                    threading.Thread(target=app.updater.check_and_update, daemon=True).start()
                    return self._send(200, {"ok": True, "app_update": app.updater.status()})
                if route == "/api/app-update/check":
                    threading.Thread(target=app.updater.check_and_update, daemon=True).start()
                    return self._send(200, {"ok": True})
                if route == "/api/restart":
                    app.restart()
                    return self._send(200, {"ok": True})
                if route == "/api/backup/now":
                    return self._send(200, {"made": app.backups.make()})
                if route == "/api/backup/folder":
                    app.backups.set_folder(body.get("path"))
                    return self._send(200, {"made": app.backups.make()})
                if route == "/api/backup/restore":
                    return self._send(200, app.backups.restore(body.get("name")))
                if route == "/api/delete-old":
                    app.delete_old(str(body.get("name", "")))
                    return self._send(200, {"ok": True})
            except (RuntimeError, ValueError, OSError) as e:
                return self._send(400, {"error": str(e)})
            self._send(404, {"error": "not found"})

        def _photo(self, route):
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = -1
            if not 0 <= length <= photo.MAX_PHOTO_BYTES + 4096:
                return self._send(413, {"error": "That photo is too big. Try again; the page makes it smaller first."})
            try:
                body = json.loads(self.rfile.read(length) or b"{}")
                if not isinstance(body, dict):
                    raise ValueError("bad request")
                if route == "/api/photo-look":
                    return self._send(200, app.buddy.look(body.get("image")))
                if route == "/api/ask-buddy":
                    return self._send(200, app.buddy.ask(body.get("question"), body.get("path"), body.get("step"), app.guides))
                if route == "/api/ask-result":
                    return self._send(200, app.buddy.answer(body.get("id")))
                return self._send(200, {**app.buddy.result(body.get("id"), app.guides), "credit": CREDIT})
            except photo.PhotoError as e:
                return self._send(502, {"error": str(e)})
            except ValueError:
                return self._send(400, {"error": "bad request"})

        def _bench(self, route):
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = -1
            if not 0 <= length <= bench.MAX_PHOTO + 4096:
                return self._send(413, {"error": "That's too big to keep."})
            try:
                body = json.loads(self.rfile.read(length) or b"{}")
                if not isinstance(body, dict):
                    raise bench.BenchError("bad request")
                if route == "/api/bench":
                    return self._send(200, {"took": app.bench.put(body.get("items"))})
                return self._send(200, {"kept": app.bench.save_photo(body.get("id"), body.get("image"))})
            except (bench.BenchError, ValueError) as e:
                return self._send(400, {"error": str(e) or "bad request"})
            except OSError:
                return self._send(500, {"error": "The workbench computer couldn't save that. Is its disk full?"})

        def _own(self, route):
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = -1
            if not 0 <= length <= own.MAX_BODY:
                return self._send(413, {"error": "That guide is too long to keep."})
            try:
                body = json.loads(self.rfile.read(length) or b"{}")
                if not isinstance(body, dict):
                    raise own.OwnError("bad request")
                if route == "/api/own-delete":
                    app.own.delete(body.get("path"))
                    return self._send(200, {"ok": True})
                return self._send(200, app.own.save(body.get("guide"), body.get("path") or "", body.get("was") or 0))
            except own.Changed as e:
                return self._send(409, {"error": str(e), "changed": True})
            except ValueError as e:
                return self._send(400, {"error": str(e) if isinstance(e, own.OwnError) else "bad request"})
            except OSError:
                return self._send(500, {"error": "The workbench computer couldn't save that. Is its disk full?"})

    return Handler


def lan_address():
    """This computer's address on the home network (for Buddy's setting), or '' if it can't tell. Sends nothing."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.254.254.254", 1))       # picks the network card a LAN packet would use; no packet is sent
            ip = s.getsockname()[0]
    except OSError:
        return ""
    return "" if ip.startswith("127.") else ip


def _is_tailnet(ip):
    try:
        return ipaddress.ip_address(ip) in _TAILNET
    except ValueError:
        return False


_TAILNET = ipaddress.ip_network("100.64.0.0/10")    # the range Tailscale gives each device


def tailscale_address():
    """This computer's Tailscale address (100.x), or '' if Tailscale isn't running here. Sends nothing.
    RepairBench listens on every network card when sharing is on, so this address works as well as the home one."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("100.100.100.100", 1))      # Tailscale's own address; picks its network card if it's up
            ip = s.getsockname()[0]
        if _is_tailnet(ip):
            return ip
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            if _is_tailnet(info[4][0]):
                return info[4][0]
    except OSError:
        pass
    return ""


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows this flag lets a second program bind the same port without an error, so a clash would go unnoticed.
    allow_reuse_address = os.name != "nt"


def port_candidates(preferred):
    """The port asked for first, then the ones after it, then a few common ones, then any free port Windows gives."""
    seen, out = set(), []
    for p in [preferred, *range(preferred + 1, preferred + 20), 8080, 8000, 5000, 3000, 18765, 28765, 0]:
        if p not in seen and 0 <= p <= 65535:
            seen.add(p)
            out.append(p)
    return out


def bind_server(host, preferred, handler):
    """-> (server, port it got). Windows keeps some port ranges for itself (Hyper-V, WSL, Docker), and binding inside one
    fails with WinError 10013 even though nothing is using the port. A port another program has fails too. Either way,
    try the next one."""
    last = None
    for p in port_candidates(preferred):
        try:
            httpd = _Server((host, p), handler)
        except OSError as e:
            last = e
            continue
        return httpd, httpd.server_address[1]
    raise OSError(f"no port could be opened (last error: {last})")


def serve(data_dir, open_browser=True, port=None):
    app = App(data_dir)
    wanted = port or app.settings["port"]
    host = "0.0.0.0" if app.settings["share_on_network"] else "127.0.0.1"
    try:
        httpd, port = bind_server(host, wanted, make_handler(app))
    except OSError as e:
        print(f"RepairBench couldn't start: {e}")
        print("Restart the computer and try again. If it still happens, start it with another port, for example:")
        print("    start_repairbench.bat --port 8080")
        return 1
    if port != app.settings["port"]:
        app.settings.update(port=port)          # keep it, so Buddy's address stays the same next time
    app.updater.started_ok()                    # this version starts: an update that led here is kept

    def restart():
        app.exit_code = app_updater.RESTART_CODE
        threading.Timer(0.5, httpd.shutdown).start()     # after the answer has gone back to the page
    app.restart = restart
    threading.Thread(target=app.check_for_update, daemon=True).start()   # guides file: at most once a month
    threading.Thread(target=app.updater.loop, daemon=True).start()       # RepairBench's own code, from GitHub
    threading.Thread(target=app.backups.loop, daemon=True).start()       # your notes, photos and guides, every night
    url = f"http://localhost:{port}/" + ("" if app.library else "setup")
    if port != wanted:
        print(f"Port {wanted} isn't available on this computer, so RepairBench is using port {port} instead.")
        print(f"It will use port {port} from now on. If Buddy is set up already, change the port in his repairbench.json.")
    print(f"RepairBench {__version__} is running at {url}")
    if app.settings["share_on_network"]:
        ip = lan_address()
        print(f"Address for Buddy: http://{ip}:{port}" if ip else
              f"Other computers at home can reach it on port {port} at this computer's address.")
        ts = tailscale_address()
        if ts:
            print(f"Over Tailscale (laptop or phone anywhere): http://{ts}:{port}")
    print("Leave this window open while you use it. Close it to stop RepairBench.")
    if open_browser:
        import webbrowser
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return app.exit_code
