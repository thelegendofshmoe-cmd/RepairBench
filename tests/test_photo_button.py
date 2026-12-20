"""The Photo button: Buddy's link, sending a photo to him, and searching with what he saw. Buddy is faked here."""
import base64
import http.server
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from repairbench import photo  # noqa: E402
from repairbench.library import HAVE_LIBZIM  # noqa: E402
from repairbench.settings import Settings  # noqa: E402

KEY = "k" * 43
PHOTO = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8 a photo").decode()


class FakeBuddy(http.server.BaseHTTPRequestHandler):
    """Answers like Buddy's phone server: one look, waiting once, then done."""
    seen = []
    answer = {"what": "PS5 DualSense controller", "device": "PlayStation 5 DualSense Controller", "model_numbers": ["CFI-ZCT1W"],
              "search": "DualSense joystick", "other_searches": ["DualSense battery", "<b>x</b>"], "sure": "HIGH",
              "why": "The shape and the PS logo.", "note": "", "printed": ["Model CFI-ZCT1W"], "model": "main", "extra": "dropped"}

    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeBuddy.seen.append((self.path, dict(self.headers), body))
        if body.get("key") != KEY or self.headers.get("X-Buddy") != "1":
            return self._send(403, {"error": "refused"})
        if self.path == "/api/part_look":
            return self._send(200, {"ok": True, "id": "abc123def456", "state": "waiting", "place": 2})
        if self.path == "/api/part_result":
            polls = sum(1 for p, _, _ in FakeBuddy.seen if p == "/api/part_result")
            if polls == 1:
                return self._send(200, {"ok": True, "state": "looking"})
            return self._send(200, {"ok": True, "state": "done", "answer": FakeBuddy.answer})
        self._send(404, {"error": "not found"})

    def _send(self, code, body):
        raw = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


class LinkTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.buddy = photo.Buddy(Settings(self.tmp))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_only_an_address_on_this_computer(self):
        self.assertEqual(photo.local_url("http://localhost:8765"), "http://127.0.0.1:8765")
        self.assertEqual(photo.local_url("http://127.0.0.1:8765/"), "http://127.0.0.1:8765")
        for bad in ("http://192.168.1.50:8765", "https://127.0.0.1:8765", "http://127.0.0.1", "http://evil.com:80",
                    "http://127.0.0.1:8765/api", "http://user@127.0.0.1:8765", "file:///etc", "", None, "http://127.0.0.1:99999"):
            self.assertEqual(photo.local_url(bad), "", bad)

    def test_link_is_kept(self):
        self.assertFalse(self.buddy.linked())
        with self.assertRaises(ValueError):
            self.buddy.link("http://192.168.1.50:8765", KEY)
        with self.assertRaises(ValueError):
            self.buddy.link("http://127.0.0.1:8765", "short")
        self.buddy.link("http://localhost:8765", KEY)
        self.assertTrue(self.buddy.linked())
        again = Settings(self.tmp)
        self.assertEqual((again["buddy_url"], again["buddy_key"]), ("http://127.0.0.1:8765", KEY))

    def test_not_linked_says_so(self):
        with self.assertRaises(photo.PhotoError) as e:
            self.buddy.look(PHOTO)
        self.assertIn("isn't linked", str(e.exception))

    def test_queries(self):
        a = photo.clean_answer(FakeBuddy.answer)
        self.assertEqual(a["sure"], "high")
        self.assertNotIn("extra", a)
        self.assertEqual(photo.queries(a), ["DualSense joystick", "PlayStation 5 DualSense Controller", "CFI-ZCT1W", "DualSense battery"])
        self.assertEqual(photo.queries({"search": "fan", "device": "FAN", "model_numbers": [], "other_searches": []}), ["fan"])


@unittest.skipUnless(HAVE_LIBZIM, "libzim not installed")
class PhotoServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import make_test_zim
        from repairbench import server
        from repairbench.updater import Updater
        cls.tmp = tempfile.mkdtemp()
        make_test_zim.build(os.path.join(cls.tmp, "ifixit_en_all_2026-12.zim"))
        cls.code_dir = tempfile.mkdtemp()
        cls.app = server.App(cls.tmp, listing_url="http://127.0.0.1:9/none/", updater=Updater(cls.code_dir))
        cls.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(cls.app))
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"
        cls.fake = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeBuddy)
        threading.Thread(target=cls.fake.serve_forever, daemon=True).start()
        cls.fake_url = f"http://127.0.0.1:{cls.fake.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        for s in (cls.httpd, cls.fake):
            s.shutdown()
            s.server_close()
        shutil.rmtree(cls.tmp, ignore_errors=True)
        shutil.rmtree(cls.code_dir, ignore_errors=True)

    def post(self, path, body=None, header=True):
        req = urllib.request.Request(self.base + path, data=json.dumps(body or {}).encode(), method="POST",
                                     headers={"Content-Type": "application/json", **({"X-RepairBench": "1"} if header else {})})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def status(self):
        with urllib.request.urlopen(self.base + "/api/status") as r:
            return json.loads(r.read())

    def test_photo_through_buddy(self):
        self.app.settings.update(buddy_url="", buddy_key="")
        self.assertFalse(self.status()["photo"]["linked"])
        self.assertEqual(self.post("/api/photo-look", {"image": PHOTO})[0], 502)
        self.assertEqual(self.post("/api/buddy-link", {"url": self.fake_url, "key": KEY}, header=False)[0], 403)
        self.assertEqual(self.post("/api/buddy-link", {"url": "http://10.0.0.5:8765", "key": KEY})[0], 400)
        self.assertEqual(self.post("/api/buddy-link", {"url": self.fake_url, "key": KEY}), (200, {"ok": True}))
        self.assertTrue(self.status()["photo"]["linked"])

        self.assertEqual(self.post("/api/photo-look", {"image": PHOTO}, header=False)[0], 403)
        self.assertEqual(self.post("/api/photo-look", {"image": "not a photo"})[0], 502)
        FakeBuddy.seen.clear()
        code, got = self.post("/api/photo-look", {"image": PHOTO})
        self.assertEqual((code, got), (200, {"id": "abc123def456", "state": "waiting", "place": 2}))
        path, headers, body = FakeBuddy.seen[-1]
        self.assertEqual(path, "/api/part_look")
        self.assertEqual(body, {"image": PHOTO, "key": KEY})
        self.assertEqual(self.post("/api/photo-result", {"id": "../../etc"})[0], 502)
        self.assertEqual(self.post("/api/photo-result", {"id": "abc123def456"}), (200, {"state": "looking", "credit": self.app.status()["credit"]}))
        code, done = self.post("/api/photo-result", {"id": "abc123def456"})
        self.assertEqual(code, 200)
        self.assertEqual(done["answer"]["what"], "PS5 DualSense controller")
        self.assertEqual(done["searched"][0], "DualSense joystick")
        paths = [r["path"] for r in done["results"]]
        self.assertIn("Guide/PlayStation+5+DualSense+Controller+Joystick+Replacement/150000", paths)
        self.assertEqual(len(paths), len(set(paths)), "a guide showed twice")

    def test_too_big(self):
        req = urllib.request.Request(self.base + "/api/photo-look", data=b"{}", method="POST",
                                     headers={"Content-Type": "application/json", "X-RepairBench": "1",
                                              "Content-Length": str(photo.MAX_PHOTO_BYTES + 10_000)})
        try:
            urllib.request.urlopen(req)
            self.fail("a huge photo was read")
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 413)
        except (ConnectionError, urllib.error.URLError):
            pass            # the server answered 413 and closed before the rest was sent

    def test_buddy_gone(self):
        self.app.settings.update(buddy_url="http://127.0.0.1:9", buddy_key=KEY)
        code, got = self.post("/api/photo-look", {"image": PHOTO})
        self.assertEqual(code, 502)
        self.assertIn("Couldn't reach Buddy", got["error"])

    def test_page_has_the_button(self):
        with urllib.request.urlopen(self.base + "/") as r:
            page = r.read().decode()
        self.assertIn('id="photobtn"', page)
        self.assertIn('capture="environment"', page)


if __name__ == "__main__":
    unittest.main()
