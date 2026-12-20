"""Tests for RepairBench. Run: python -m unittest discover tests  (from the repo folder)."""
import http.server
import json
import os
import shutil
import socket
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from repairbench import download, guide_parse  # noqa: E402
from repairbench.library import HAVE_LIBZIM  # noqa: E402

PS5 = "Guide/PlayStation+5+DualSense+Controller+Joystick+Replacement/150000"


@unittest.skipUnless(HAVE_LIBZIM, "libzim not installed")
class LibraryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import make_test_zim
        from repairbench.library import Library
        cls.tmp = tempfile.mkdtemp()
        cls.zim = make_test_zim.build(os.path.join(cls.tmp, "ifixit_en_all_2026-12.zim"))
        cls.lib = Library(cls.zim)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_guide_fields(self):
        g = self.lib.guide(PS5)
        self.assertEqual(g["title"], "PlayStation 5 DualSense Controller Joystick Replacement")
        self.assertEqual(g["difficulty"], "Difficult")
        self.assertEqual(g["time_required"], "1 - 2 hours")
        self.assertEqual(g["tools"], ["Phillips #00 Screwdriver", "Spudger", "Soldering Iron"])
        self.assertEqual(g["parts"], ["DualSense Joystick"])
        self.assertEqual(len(g["steps"]), 3)
        s1, s2, s3 = g["steps"]
        self.assertEqual(s1["images"], ["images/s1a.png", "images/s1b.png"])
        self.assertEqual([ln["text"] for ln in s1["lines"]],
                         ["Remove the two Phillips screws from the back cover.", "They are 6.5 mm long."])
        self.assertEqual(s1["lines"][1]["level"], 1)
        self.assertEqual(s2["lines"][1]["kind"], "caution")
        self.assertEqual(s3["images"], [])
        self.assertEqual(g["image"], "images/cover.png")
        self.assertEqual(g["introduction"], "Replace a drifting stick on the PS5 controller.")
        self.assertEqual(g["conclusion"], "Reassemble in reverse order.")
        self.assertEqual(g["ifixit_url"], "https://www.ifixit.com/" + PS5)
        self.assertEqual(g["id"], 150000)

    def test_text_for_buddy(self):
        t = guide_parse.guide_as_text(self.lib.guide(PS5))
        self.assertIn("Tools: Phillips #00 Screwdriver, Spudger, Soldering Iron", t)
        self.assertIn("Step 2:", t)
        self.assertIn("[caution] Unplug the battery", t)

    def test_search_titles_and_words(self):
        r = self.lib.search("ps5 stick drift")       # bench shorthand
        self.assertEqual(r[0]["path"], PS5)
        r = self.lib.search("DualSense joystick")
        self.assertEqual(r[0]["path"], PS5)
        self.assertEqual(r[0]["difficulty"], "Difficult")
        words = self.lib.search("ribbon cable")       # only inside a step
        self.assertIn("Guide/PlayStation+5+DualSense+Controller+Battery+Replacement/150001", [x["path"] for x in words])
        tear = self.lib.search("Nintendo Switch")
        self.assertEqual(tear[0]["kind"], "teardown")
        self.assertEqual(self.lib.search("   "), [])

    def test_redirect_and_missing(self):
        content, mime, real = self.lib.get("Guide/-/150001")
        self.assertTrue(real.endswith("/150001"))
        with self.assertRaises(KeyError):
            self.lib.guide("Guide/Nope/1")
        with self.assertRaises(KeyError):
            self.lib.guide("Device/PlayStation_5_DualSense_Controller")


class ParseTests(unittest.TestCase):
    def test_resolve(self):
        self.assertEqual(guide_parse.resolve("Guide/A/1", "../../images/x.jpg"), "images/x.jpg")
        self.assertIsNone(guide_parse.resolve("Guide/A/1", "https://example.com/x.jpg"))
        self.assertIsNone(guide_parse.resolve("Guide/A/1", "../../../../etc/passwd"))
        self.assertIsNone(guide_parse.resolve("Guide/A/1", "#s1"))

    def test_messy_html_does_not_raise(self):
        g = guide_parse.parse_guide("<html><body><h1 class='guide-title'>X<li class='step step-wrapper'><ul class='step-lines'><li>hi", "Guide/X/5")
        self.assertEqual(g["id"], 5)

    def test_listing(self):
        html = ('<a href="ifixit_en_all_2025-12.zim">a</a><a href="https://m.example/zim/ifixit/ifixit_en_all_2026-12.zim">b</a>'
                '<a href="ifixit_de_all_2027-03.zim">c</a>')
        name, version, url = download.newest_in_listing(html, "https://download.kiwix.org/zim/ifixit/")
        self.assertEqual((name, version), ("ifixit_en_all_2026-12.zim", "2026-12"))
        self.assertEqual(url, "https://m.example/zim/ifixit/ifixit_en_all_2026-12.zim")
        self.assertEqual(download.newest_in_listing('<a href="ifixit_en_all_2025-12.zim">', "https://x/y/")[2],
                         "https://x/y/ifixit_en_all_2025-12.zim")
        self.assertIsNone(download.newest_in_listing("nothing here"))
        self.assertEqual(download.version_of("ifixit_en_all_2026-12.zim"), "2026-12")


class _FileHandler(http.server.BaseHTTPRequestHandler):
    payload = b""
    drop_after = None      # bytes to send before cutting the connection, once

    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path.endswith("/"):
            body = b'<a href="ifixit_en_all_2026-12.zim">x</a>'
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        start = 0
        rng = self.headers.get("Range")
        if rng:
            start = int(rng.split("=")[1].split("-")[0])
            self.send_response(206)
        else:
            self.send_response(200)
        data = self.payload[start:]
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        cut = type(self).drop_after
        if cut is not None:
            type(self).drop_after = None
            self.wfile.write(data[:cut])
            return
        self.wfile.write(data)


class DownloadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        _FileHandler.payload = os.urandom(3 * 1024 * 1024 + 123)
        _FileHandler.drop_after = 1024 * 1024 + 7
        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _FileHandler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}/zim/ifixit/"

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_resumes_after_drop(self):
        name, version, url = download.fetch_newest(self.base)
        self.assertEqual(version, "2026-12")
        d = download.Downloader(self.tmp)
        done = []
        d.start(url, name, on_done=lambda p: (done.append(p), (True, ""))[1])
        orig_wait = d._stop.wait
        d._stop.wait = lambda s: orig_wait(0.05)         # don't sit out the retry pause in tests
        for _ in range(200):
            if d.progress()["status"] in ("done", "failed"):
                break
            time.sleep(0.05)
        self.assertEqual(d.progress()["status"], "done", d.progress())
        with open(os.path.join(self.tmp, name), "rb") as f:
            self.assertEqual(f.read(), _FileHandler.payload)
        self.assertEqual(done, [os.path.join(self.tmp, name)])
        self.assertFalse(os.path.exists(os.path.join(self.tmp, name + ".part")))

    def test_rejects_odd_names(self):
        with self.assertRaises(ValueError):
            download.Downloader(self.tmp).start("http://x/", "../evil.zim")


class PortTests(unittest.TestCase):
    def test_moves_to_the_next_port_when_one_is_taken(self):
        from repairbench import server
        busy = socket.socket()
        busy.bind(("127.0.0.1", 0))
        busy.listen(1)
        taken = busy.getsockname()[1]
        try:
            httpd, port = server.bind_server("127.0.0.1", taken, http.server.BaseHTTPRequestHandler)
            httpd.server_close()
        finally:
            busy.close()
        self.assertNotEqual(port, taken)
        self.assertGreater(port, 0)

    def test_candidates(self):
        from repairbench import server
        c = server.port_candidates(8765)
        self.assertEqual(c[:3], [8765, 8766, 8767])
        self.assertIn(8080, c)
        self.assertEqual(c[-1], 0)              # last resort: any free port
        self.assertEqual(len(c), len(set(c)))


class TailscaleTests(unittest.TestCase):
    def test_tailnet_range(self):
        from repairbench import server
        self.assertTrue(server._is_tailnet("100.101.102.103"))
        self.assertTrue(server._is_tailnet("100.64.0.1"))
        self.assertFalse(server._is_tailnet("100.128.0.1"))    # just past Tailscale's range
        self.assertFalse(server._is_tailnet("192.168.1.50"))
        self.assertFalse(server._is_tailnet("nonsense"))

    def test_finds_the_tailscale_card_from_the_host_list(self):
        from unittest import mock
        from repairbench import server
        fake = [(socket.AF_INET, 0, 0, "", ("192.168.1.50", 0)), (socket.AF_INET, 0, 0, "", ("100.88.1.2", 0))]
        with mock.patch.object(server.socket, "getaddrinfo", return_value=fake), \
             mock.patch.object(server.socket.socket, "connect", side_effect=OSError("no route")):
            self.assertEqual(server.tailscale_address(), "100.88.1.2")

    def test_empty_without_tailscale(self):
        from unittest import mock
        from repairbench import server
        with mock.patch.object(server.socket, "getaddrinfo", return_value=[]), \
             mock.patch.object(server.socket.socket, "connect", side_effect=OSError("no route")):
            self.assertEqual(server.tailscale_address(), "")

    def test_shared_server_answers_on_a_non_local_address(self):
        """With sharing on, pages load for a device that isn't this computer (Tailscale, home Wi-Fi alike)."""
        from repairbench import server
        ip = server.lan_address()
        if not ip:
            self.skipTest("no network card besides loopback")
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        from repairbench import updater as up
        app = server.App(tmp, updater=up.Updater(tmp))
        httpd, port = server.bind_server("0.0.0.0", 0, server.make_handler(app))
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f"http://{ip}:{port}/api/status", timeout=5) as r:
            st = json.loads(r.read())
        self.assertFalse(st["this_computer"])
        self.assertIn("tailscale_address", st)
        with opener.open(f"http://{ip}:{port}/static/manifest.webmanifest", timeout=5) as r:
            self.assertEqual(r.status, 200)


@unittest.skipUnless(HAVE_LIBZIM, "libzim not installed")
class LocalCheckTests(unittest.TestCase):
    def test_from_this_computer(self):
        from repairbench.server import from_this_computer as here
        self.assertTrue(here("127.0.0.1", {"Host": "127.0.0.1:8766"}))
        self.assertTrue(here("127.0.0.1", {"Host": "localhost:8766"}))
        self.assertTrue(here("::1", {"Host": "[::1]:8766"}))
        self.assertTrue(here("127.0.0.1", {"Host": "LOCALHOST"}))
        self.assertFalse(here("100.64.0.5", {"Host": "127.0.0.1:8766"}))
        self.assertFalse(here("127.0.0.1", {}))
        self.assertFalse(here("127.0.0.1", {"Host": "tower.tail1234.ts.net"}))
        self.assertFalse(here("127.0.0.1", {"Host": "127.0.0.1:8766", "Tailscale-User-Login": "a@b.c"}))
        self.assertFalse(here("127.0.0.1", {"Host": "127.0.0.1:8766", "Forwarded": "for=100.64.0.5"}))


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import make_test_zim
        from repairbench import server
        cls.tmp = tempfile.mkdtemp()
        make_test_zim.build(os.path.join(cls.tmp, "ifixit_en_all_2026-12.zim"))
        from repairbench.updater import Updater
        cls.code_dir = tempfile.mkdtemp()             # the updater's own files go here, not in the real folder
        cls.app = server.App(cls.tmp, listing_url="http://127.0.0.1:9/none/", updater=Updater(cls.code_dir))
        cls.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(cls.app))
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        shutil.rmtree(cls.tmp, ignore_errors=True)
        shutil.rmtree(cls.code_dir, ignore_errors=True)

    def get(self, path):
        with urllib.request.urlopen(self.base + path) as r:
            return r.status, r.headers.get("Content-Type"), r.read()

    def post(self, path, body=None, header=True):
        req = urllib.request.Request(self.base + path, data=json.dumps(body or {}).encode(), method="POST",
                                     headers={"Content-Type": "application/json", **({"X-RepairBench": "1"} if header else {})})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_pages_and_api(self):
        for page in ("/", "/guide", "/setup", "/static/style.css", "/static/common.js"):
            self.assertEqual(self.get(page)[0], 200, page)
        st = json.loads(self.get("/api/status")[2])
        self.assertTrue(st["ready"])
        self.assertEqual(st["file"]["file"], "ifixit_en_all_2026-12.zim")
        self.assertIn("lan_address", st)          # shown on Setup for Buddy's setting; may be empty
        self.assertIn("tailscale_address", st)
        res = json.loads(self.get("/api/search?q=DualSense+joystick&limit=5")[2])
        self.assertEqual(res["results"][0]["path"], PS5)
        self.assertIn("CC BY-NC-SA", res["credit"])
        g = json.loads(self.get("/api/guide?path=" + urllib.request.quote(PS5))[2])
        self.assertEqual(len(g["steps"]), 3)
        self.assertEqual(len(g["kid"]["steps"]), 3)              # kid mode's hints come with every guide
        for page in ("/static/kid.js", "/static/kid.css", "/static/zoom.js"):
            self.assertEqual(self.get(page)[0], 200, page)
        t = json.loads(self.get("/api/guide?format=text&path=" + urllib.request.quote(PS5))[2])
        self.assertIn("Step 1:", t["text"])

    def test_phone_install_files(self):
        code, ctype, body = self.get("/static/manifest.webmanifest")
        self.assertEqual(ctype.split(";")[0], "application/manifest+json")
        m = json.loads(body)
        self.assertEqual(m["start_url"], "/")
        for icon in m["icons"]:
            code, ctype, png = self.get(icon["src"])
            self.assertEqual(ctype, "image/png")
            self.assertTrue(png.startswith(b"\x89PNG"))
        for page in ("/", "/guide", "/setup"):
            self.assertIn(b'rel="manifest"', self.get(page)[2], page)
        self.assertTrue(json.loads(self.get("/api/status")[2])["this_computer"])

    def test_raw_pages_images_and_toolbar(self):
        code, ctype, body = self.get("/zim/" + PS5)
        self.assertIn("text/html", ctype)
        self.assertIn(b"RepairBench search", body)
        self.assertIn(b"Step view", body)
        code, ctype, body = self.get("/zim/images/s2.png")
        self.assertEqual(ctype, "image/png")
        code, ctype, body = self.get("/zim/Guide/-/150001")      # redirect followed
        self.assertIn(b"Battery Replacement", body)
        with self.assertRaises(urllib.error.HTTPError) as e:
            self.get("/zim/nope")
        self.assertEqual(e.exception.code, 404)
        with self.assertRaises(urllib.error.HTTPError) as e:
            self.get("/api/guide?path=Device/PlayStation_5_DualSense_Controller")
        self.assertEqual(e.exception.code, 404)

    def test_changes_need_the_header(self):
        code, body = self.post("/api/settings", {"share_on_network": True}, header=False)
        self.assertEqual(code, 403)
        code, body = self.post("/api/settings", {"share_on_network": True})
        self.assertEqual(code, 200)
        self.assertTrue(self.app.settings["share_on_network"])
        self.post("/api/settings", {"share_on_network": False})

    def test_delete_old_only_deletes_older_copies(self):
        code, body = self.post("/api/delete-old", {"name": "ifixit_en_all_2026-12.zim"})
        self.assertEqual(code, 400)
        code, body = self.post("/api/delete-old", {"name": "../settings.json"})
        self.assertEqual(code, 400)
        old = os.path.join(self.tmp, "ifixit_en_all_2025-12.zim")
        open(old, "wb").close()
        st = json.loads(self.get("/api/status")[2])
        self.assertEqual([o["name"] for o in st["older_files"]], ["ifixit_en_all_2025-12.zim"])
        code, body = self.post("/api/delete-old", {"name": "ifixit_en_all_2025-12.zim"})
        self.assertEqual(code, 200)
        self.assertFalse(os.path.exists(old))

    def test_app_update_routes(self):
        st = json.loads(self.get("/api/status")[2])
        self.assertFalse(st["app_update"]["configured"])
        self.app.updater._open = lambda req, timeout=None: (_ for _ in ()).throw(OSError("offline"))
        code, body = self.post("/api/app-update/check")
        self.assertEqual(code, 200)                     # a public repo needs no token
        code, body = self.post("/api/app-update/token", {"token": "github_pat_" + "y" * 30}, header=False)
        self.assertEqual(code, 403)
        self.app.updater._open = lambda req, timeout=None: (_ for _ in ()).throw(OSError("offline"))
        code, body = self.post("/api/app-update/token", {"token": "github_pat_" + "y" * 30})
        self.assertEqual(code, 200)
        self.assertTrue(body["app_update"]["configured"])
        raw = self.get("/api/status")[2]
        self.assertNotIn(b"github_pat_", raw)            # the token is never shown, not even to this computer
        code, body = self.post("/api/app-update/token", {"token": "nope"})
        self.assertEqual(code, 400)
        code, body = self.post("/api/app-update/token", {"token": ""})
        self.assertFalse(body["app_update"]["configured"])
        restarted = []
        self.app.restart = lambda: restarted.append(1)
        self.assertEqual(self.post("/api/restart")[0], 200)
        self.assertEqual(restarted, [1])
        self.assertEqual(self.post("/api/restart", header=False)[0], 403)

    def post_as(self, path, body, headers):
        req = urllib.request.Request(self.base + path, data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json", "X-RepairBench": "1", **headers})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_phone_through_tailscale_https_is_not_this_computer(self):
        # Tailscale Serve hands the phone's requests on from 127.0.0.1, with its own headers and the phone's host name.
        restarted = []
        self.app.restart = lambda: restarted.append(1)
        for headers in ({"Tailscale-User-Login": "someone@example.com"},
                        {"X-Forwarded-For": "100.64.0.5"},
                        {"X-Forwarded-Host": "tower.tail1234.ts.net:8443"},
                        {"Host": "tower.tail1234.ts.net:8443"}):
            code, body = self.post_as("/api/settings", {"share_on_network": True}, headers)
            self.assertEqual(code, 403, headers)
            self.assertEqual(self.post_as("/api/restart", {}, headers)[0], 403, headers)
            req = urllib.request.Request(self.base + "/api/status", headers=headers)
            with urllib.request.urlopen(req) as r:
                self.assertFalse(json.loads(r.read())["this_computer"], headers)
        self.assertFalse(self.app.settings["share_on_network"])
        self.assertEqual(restarted, [])
        # The Photo button still works from the phone that way.
        code, body = self.post_as("/api/photo-look", {"image": "x"}, {"Tailscale-User-Login": "someone@example.com"})
        self.assertNotEqual(code, 403)

    def test_update_check_failure_is_reported(self):
        code, body = self.post("/api/check-update")
        self.assertEqual(code, 200)
        self.assertIn("error", body)


if __name__ == "__main__":
    unittest.main()
