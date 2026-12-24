"""Progress, notes and photos kept on the workbench computer (bench.py), Ask Buddy, the offline helper and the log page."""
import base64
import http.server
import json
import os
import shutil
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

from repairbench import bench, photo  # noqa: E402

KEY = "k" * 43
JPEG = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff\xe0 my photo").decode()
GUIDE = "Guide/PlayStation+5+DualSense+Controller+Joystick+Replacement/150000"
NOW = int(time.time() * 1000)


class BenchStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.b = bench.Bench(self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_newest_wins_and_survives_a_restart(self):
        self.assertEqual(self.b.put([{"kind": "notes", "key": GUIDE, "value": "first", "at": NOW}]), 1)
        self.assertEqual(self.b.put([{"kind": "notes", "key": GUIDE, "value": "older", "at": NOW - 5}]), 0)
        self.assertEqual(self.b.put([{"kind": "notes", "key": GUIDE, "value": "newer", "at": NOW + 5}]), 1)
        again = bench.Bench(self.tmp).everything()
        self.assertEqual(again["notes"][GUIDE], {"value": "newer", "at": NOW + 5})
        self.assertTrue(os.path.isfile(os.path.join(self.tmp, "bench", "bench.json")))

    def test_delete_is_kept_so_it_doesnt_come_back(self):
        self.b.put([{"kind": "saved", "key": GUIDE, "value": {"path": GUIDE}, "at": NOW}])
        self.b.put([{"kind": "saved", "key": GUIDE, "value": None, "at": NOW + 1}])
        self.assertEqual(self.b.put([{"kind": "saved", "key": GUIDE, "value": {"path": GUIDE}, "at": NOW}]), 0)
        self.assertIsNone(self.b.everything()["saved"][GUIDE]["value"])

    def test_bad_items_are_refused(self):
        for bad in ([{"kind": "settings", "key": "x", "value": 1, "at": NOW}],       # only your own things, never settings
                    [{"kind": "notes", "key": "", "value": 1, "at": NOW}],
                    [{"kind": "notes", "key": "x", "value": 1, "at": "soon"}],
                    [{"kind": "notes", "key": "x", "value": 1, "at": True}],
                    [{"kind": "photos", "key": "../../etc", "value": {}, "at": NOW}],
                    [{"kind": "notes", "key": "x", "value": "y" * (bench.MAX_VALUE + 1), "at": NOW}],
                    "not a list", [{"kind": "notes"}] * (bench.MAX_BATCH + 1)):
            with self.assertRaises(bench.BenchError, msg=str(bad)[:80]):
                self.b.put(bad)

    def test_a_clock_in_the_future_cant_win_forever(self):
        self.b.put([{"kind": "notes", "key": "x", "value": "far", "at": NOW + 10 ** 12}])
        self.assertLess(self.b.everything()["notes"]["x"]["at"], NOW + 2 * 24 * 3600 * 1000)

    def test_photos(self):
        self.assertTrue(self.b.save_photo("abc123def", JPEG))
        self.assertTrue(self.b.photo("abc123def").startswith(b"\xff\xd8"))
        self.assertIsNone(self.b.photo("nothere1"))
        with self.assertRaises(bench.BenchError):
            self.b.save_photo("abc123def", "data:image/png;base64,iVBORw0KGgo=")
        with self.assertRaises(bench.BenchError):
            self.b.save_photo("../x", JPEG)
        # deleted on another device: its picture goes, and a late upload doesn't bring it back
        self.b.put([{"kind": "photos", "key": "abc123def", "value": None, "at": NOW}])
        self.assertIsNone(self.b.photo("abc123def"))
        self.assertFalse(self.b.save_photo("abc123def", JPEG))
        self.assertIsNone(self.b.photo("abc123def"))

    def test_too_many_drops_the_oldest(self):
        items = [{"kind": "recent", "key": f"g{i}", "value": {"i": i}, "at": NOW + i} for i in range(bench.MAX_BATCH)]
        for start in range(0, bench.MAX_ITEMS + 50, bench.MAX_BATCH):
            self.b.put([{**it, "key": f"g{start + k}", "at": NOW + start + k} for k, it in enumerate(items)])
        shelf = self.b.everything()["recent"]
        self.assertLessEqual(len(shelf), bench.MAX_ITEMS)
        self.assertNotIn("g0", shelf)


class FakeBuddy(http.server.BaseHTTPRequestHandler):
    seen = []

    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeBuddy.seen.append((self.path, body))
        if body.get("key") != KEY or self.headers.get("X-Buddy") != "1":
            return self._send(403, {"error": "refused"})
        if self.path == "/api/bench_ask":
            return self._send(200, {"ok": True, "id": "abc123def456", "state": "waiting", "place": 1})
        if self.path == "/api/bench_answer":
            return self._send(200, {"ok": True, "state": "done", "answer": "Use the **PH00** screwdriver.", "secret": "dropped"})
        self._send(404, {"error": "not found"})

    def _send(self, code, body):
        raw = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


class ServerTests(unittest.TestCase):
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

    PHONE = {"X-Forwarded-For": "100.101.102.103", "Host": "tower.tailnet.ts.net"}     # through Tailscale Serve

    def post(self, path, body=None, header=True, phone=False):
        req = urllib.request.Request(self.base + path, data=json.dumps(body or {}).encode(), method="POST",
                                     headers={"Content-Type": "application/json", **({"X-RepairBench": "1"} if header else {}),
                                              **(self.PHONE if phone else {})})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def get(self, path):
        try:
            with urllib.request.urlopen(self.base + path) as r:
                return r.status, r.headers, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read()

    def test_phone_can_save_its_progress_but_not_settings(self):
        item = {"kind": "progress", "key": GUIDE, "value": {"path": GUIDE, "step": 2, "done": [0, 1], "steps": 5}, "at": NOW}
        self.assertEqual(self.post("/api/bench", {"items": [item]}, phone=True), (200, {"took": 1}))
        code, _, raw = self.get("/api/bench")
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(raw)["progress"][GUIDE]["value"]["done"], [0, 1])
        self.assertEqual(self.post("/api/settings", {"share_on_network": True}, phone=True)[0], 403)
        self.assertEqual(self.post("/api/bench", {"items": [item]}, header=False, phone=True)[0], 403)
        self.assertEqual(self.post("/api/bench", {"items": [{**item, "kind": "settings"}]}, phone=True)[0], 400)

    def test_photo_round_trip(self):
        self.assertEqual(self.post("/api/bench-photo", {"id": "zz11yy22", "image": JPEG}, phone=True), (200, {"kept": True}))
        code, headers, raw = self.get("/api/bench-photo?id=zz11yy22")
        self.assertEqual((code, headers["Content-Type"]), (200, "image/jpeg"))
        self.assertTrue(raw.startswith(b"\xff\xd8"))
        self.assertEqual(self.get("/api/bench-photo?id=nope1234")[0], 404)
        self.assertEqual(self.get("/api/bench-photo?id=../../x")[0], 404)
        self.assertEqual(self.post("/api/bench-photo", {"id": "zz11yy23", "image": "hello"}, phone=True)[0], 400)

    def test_ask_buddy(self):
        self.app.settings.update(buddy_url=self.fake_url, buddy_key=KEY)
        code, got = self.post("/api/ask-buddy", {"path": GUIDE, "step": 1, "question": "  Which   screwdriver?  "}, phone=True)
        self.assertEqual((code, got), (200, {"id": "abc123def456", "state": "waiting", "place": 1}))
        sent = [b for p, b in FakeBuddy.seen if p == "/api/bench_ask"][-1]
        self.assertEqual(sent["question"], "Which screwdriver?")
        self.assertEqual(sent["step"], 1)
        self.assertIn("Step 1:", sent["context"])
        self.assertIn("Tools:", sent["context"])
        code, got = self.post("/api/ask-result", {"id": "abc123def456"}, phone=True)
        self.assertEqual((code, got), (200, {"state": "done", "answer": "Use the **PH00** screwdriver."}))
        # the overview: step 0 sends the introduction and the list of steps
        self.post("/api/ask-buddy", {"path": GUIDE, "step": 0, "question": "How hard is it?"})
        self.assertIn("Steps:", [b for p, b in FakeBuddy.seen if p == "/api/bench_ask"][-1]["context"])

    def test_ask_buddy_refuses(self):
        self.app.settings.update(buddy_url=self.fake_url, buddy_key=KEY)
        self.assertEqual(self.post("/api/ask-buddy", {"path": GUIDE, "step": 1, "question": "   "})[1], {"error": "Type a question first."})
        self.assertEqual(self.post("/api/ask-buddy", {"path": GUIDE, "step": 1, "question": "x" * 501})[0], 502)
        self.assertIn("isn't in the offline file", self.post("/api/ask-buddy", {"path": "Guide/Nope/1", "question": "hi"})[1]["error"])
        self.assertEqual(self.post("/api/ask-result", {"id": "../x"})[1], {"error": "That question isn't known."})
        self.assertEqual(self.post("/api/ask-buddy", {"path": GUIDE, "question": "hi"}, header=False)[0], 403)

    def test_old_buddy_says_so(self):
        self.app.settings.update(buddy_url=self.fake_url, buddy_key=KEY)
        b = photo.Buddy(self.app.settings)
        with self.assertRaises(photo.PhotoError) as e:
            b._call("/api/not_here", {}, photo.ASK_MISSING)
        self.assertIn("can't answer questions yet", str(e.exception))

    def test_pages_and_offline_helper(self):
        code, headers, raw = self.get("/sw.js")
        self.assertEqual(code, 200)
        self.assertIn("javascript", headers["Content-Type"])
        self.assertIn(b"rb-offline", raw)
        code, _, raw = self.get("/log")
        self.assertEqual(code, 200)
        self.assertIn(b"Repair log", raw)


if __name__ == "__main__":
    unittest.main()
