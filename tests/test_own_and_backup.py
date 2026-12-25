"""Your own guides (own.py), the nightly backup and putting one back (backup.py), and their pages and calls."""
import base64
import http.server
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from repairbench import backup, bench, own, settings  # noqa: E402

JPEG = b"\xff\xd8\xff\xe0 my photo"
DATA_URL = "data:image/jpeg;base64," + base64.b64encode(JPEG).decode()
IFIXIT = "Guide/PlayStation+5+DualSense+Controller+Joystick+Replacement/150000"
STATIC = os.path.join(os.path.dirname(HERE), "repairbench", "static")


def read(name):
    with open(os.path.join(STATIC, name), encoding="utf-8") as f:
        return f.read()


def a_guide(title="Replace the shed door closer", photo="", **more):
    return {"title": title, "difficulty": "Easy", "time_required": "20 minutes", "introduction": "It slams.", "conclusion": "",
            "tools": ["Drill"], "parts": ["Door closer"], "image": "",
            "steps": [{"lines": [{"text": "It is under tension.", "level": 0, "kind": "caution"},
                                 {"text": "Undo the two screws on the arm.", "level": 0, "kind": ""}],
                       "images": ["Own-photo/" + photo] if photo else []},
                      {"lines": [{"text": "Take it off the door.", "level": 0, "kind": ""}], "images": []}], **more}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.data = os.path.join(self.tmp, "data")
        self.other = os.path.join(self.tmp, "usb stick")
        os.makedirs(self.data)
        os.makedirs(self.other)
        self.settings = settings.Settings(self.data)
        self.bench = bench.Bench(self.data)
        self.own = own.OwnGuides(self.data, self.bench)
        self.backups = backup.Backups(self.data, self.settings, self.bench, self.own)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def picture(self, pid):
        os.makedirs(self.bench.photos, exist_ok=True)
        with open(os.path.join(self.bench.photos, pid + ".jpg"), "wb") as f:
            f.write(JPEG)

    def note(self, text, key=IFIXIT, at=None):
        self.bench.put([{"kind": "notes", "key": key, "value": text, "at": at or int(time.time() * 1000)}])

    def notes(self, key=IFIXIT):
        return self.bench.everything()["notes"][key]["value"]


class OwnGuideTests(Base):
    def test_kept_with_its_photo_and_survives_a_restart(self):
        self.picture("photo001")
        g = self.own.save(a_guide(photo="photo001"))
        self.assertTrue(g["path"].startswith("Own/"))
        self.assertEqual((g["kind"], g["ifixit_url"], g["image"]), ("own", "", "Own-photo/photo001"))   # first photo is the cover
        self.assertEqual([s["number"] for s in g["steps"]], [1, 2])
        again = own.OwnGuides(self.data, self.bench).guide(g["path"])
        self.assertEqual(again["steps"], g["steps"])

    def test_two_devices_cant_overwrite_each_other_unseen(self):
        g = self.own.save(a_guide())
        newer = self.own.save(a_guide("From the laptop"), g["path"], g["changed"])
        with self.assertRaises(own.Changed):
            self.own.save(a_guide("From the phone"), g["path"], g["changed"])
        self.assertEqual(self.own.guide(g["path"])["title"], "From the laptop")
        self.assertGreater(newer["changed"], g["changed"])

    def test_bad_guides_are_refused(self):
        for bad in ({}, "x", a_guide(""), a_guide(difficulty="Impossible"), a_guide(photo="never-sent1"), a_guide(photo="../../etc"),
                    a_guide(image="images/x.png"), a_guide(steps="x"), a_guide(steps=[{"lines": [{"text": "x", "kind": "script"}]}]),
                    a_guide(steps=[{"lines": [{"text": "x"}]}] * (own.MAX_STEPS + 1))):
            with self.assertRaises(own.OwnError, msg=str(bad)[:80]):
                self.own.save(bad)
        self.assertEqual(self.own.cards(), [])
        for path in ("Own/../bench", "Own/nope", "Guide/x", ""):
            with self.assertRaises(own.OwnError):
                self.own.delete(path)

    def test_a_photo_goes_once_nothing_uses_it(self):
        for pid in ("photo001", "photo002", "stepshot"):
            self.picture(pid)
        self.bench.put([{"kind": "photos", "key": "stepshot", "value": {"path": IFIXIT, "step": 1}, "at": int(time.time() * 1000)}])
        g = self.own.save(a_guide(photo="photo001"))
        g = self.own.save(a_guide(photo="photo002"), g["path"], g["changed"])
        self.assertEqual((self.bench.has_photo("photo001"), self.bench.has_photo("photo002")), (False, True))
        g = self.own.save(a_guide(photo="stepshot"), g["path"], g["changed"])
        self.own.delete(g["path"])
        self.assertTrue(self.bench.has_photo("stepshot"))           # still one of your step photos

    def test_search(self):
        self.own.save(a_guide())
        self.own.save(a_guide("Swap the garage remote battery", tools=[], parts=["CR2032"]))
        titles = lambda q: [r["title"] for r in self.own.search(q)]             # noqa: E731
        self.assertEqual(titles("shed door"), ["Replace the shed door closer"])
        self.assertEqual(titles("door closers"), ["Replace the shed door closer"])
        self.assertEqual(titles("cr2032"), ["Swap the garage remote battery"])
        self.assertEqual(titles("iphone battery"), [])                          # one word in common isn't a match
        self.assertEqual(titles("the"), [])


class BackupTests(Base):
    def test_lost_things_come_back(self):
        self.picture("photo001")
        self.picture("stepshot")
        pins = {"path": IFIXIT, "step": 1, "pins": [{"x": .1, "y": .2, "label": "6.5 mm"}]}
        self.bench.put([{"kind": "photos", "key": "stepshot", "value": pins, "at": int(time.time() * 1000)}])
        self.note("Short screw goes top left")
        g = self.own.save(a_guide(photo="photo001"))
        name = self.backups.make()
        self.assertEqual(self.backups.copies()[0]["counts"], {"notes": 1, "photos": 2, "own": 1, "finished": 0, "going": 0, "saved": 0})
        # the whole folder is lost, as if it had been deleted
        shutil.rmtree(self.bench.dir)
        self.bench = bench.Bench(self.data)
        self.own = own.OwnGuides(self.data, self.bench)
        fresh = backup.Backups(self.data, self.settings, self.bench, self.own)
        self.assertEqual(self.own.cards(), [])
        self.assertEqual(fresh.restore(name), {"changed": 3, "photos": 2, "missing": 0})
        self.assertEqual(self.notes(), "Short screw goes top left")
        self.assertEqual(self.bench.everything()["photos"]["stepshot"]["value"], pins)
        self.assertEqual(self.own.guide(g["path"])["title"], "Replace the shed door closer")
        with open(os.path.join(self.bench.photos, "photo001.jpg"), "rb") as f:
            self.assertEqual(f.read(), JPEG)

    def test_putting_back_keeps_newer_things_and_can_be_undone(self):
        self.note("first")
        old = self.backups.make()
        self.note("changed since", at=int(time.time() * 1000) + 5)
        self.note("added since", key="Guide/Other/1")
        self.backups.restore(old)
        self.assertEqual((self.notes(), self.notes("Guide/Other/1")), ("first", "added since"))
        safety = next(c for c in self.backups.copies() if c["why"])
        self.backups.restore(safety["name"])
        self.assertEqual(self.notes(), "changed since")

    def test_other_devices_take_the_restored_one(self):
        self.note("right")
        name = self.backups.make()
        self.note("wrong", at=int(time.time() * 1000) + 60000)              # a phone with a fast clock
        wrong = self.bench.everything()["notes"][IFIXIT]["at"]
        self.backups.restore(name)
        self.assertGreater(self.bench.everything()["notes"][IFIXIT]["at"], wrong)

    def test_nothing_new_makes_no_new_copy(self):
        self.assertEqual(self.backups.make(), "")
        self.assertEqual(self.backups.copies(), [])
        self.note("one")
        name = self.backups.make()
        self.assertEqual(self.backups.make(), name)
        self.note("two", at=int(time.time() * 1000) + 5)
        self.assertNotEqual(self.backups.make(), name)
        self.assertEqual(len(self.backups.copies()), 2)

    def test_old_copies_go_but_one_a_month_stays(self):
        self.picture("oldphoto")
        self.bench.put([{"kind": "photos", "key": "oldphoto", "value": {"path": IFIXIT, "step": 1}, "at": 1000}])
        first = self.backups.make()
        root = self.backups.folder()
        for month in range(1, 9):
            for day in (1, 2, 3):
                shutil.copytree(os.path.join(root, first), os.path.join(root, f"2025-{month:02d}-{day:02d}_030000"))
        shutil.rmtree(os.path.join(root, first))
        self.bench.put([{"kind": "photos", "key": "oldphoto", "value": None, "at": int(time.time() * 1000)}])
        self.note("now")
        now = self.backups.make()
        names = [c["name"] for c in self.backups.copies()]
        self.assertEqual(names[0], now)
        self.assertEqual(names[1:14], [f"2025-{m:02d}-{d:02d}_030000" for m in (8, 7, 6, 5) for d in (3, 2, 1)] + ["2025-04-03_030000"])
        self.assertEqual(names[14:], [])                                    # this month, 8, 7, 6, 5 and 4: six months
        self.assertTrue(os.path.isfile(os.path.join(root, "photos", "oldphoto.jpg")))        # an old copy still uses it

    def test_putting_back_the_oldest_copy_still_finds_its_photos(self):
        self.picture("oldphoto")
        self.bench.put([{"kind": "photos", "key": "oldphoto", "value": {"path": IFIXIT, "step": 1}, "at": 1000}])
        first = self.backups.make()
        root, oldest = self.backups.folder(), "2026-01-01_030000"
        os.replace(os.path.join(root, first), os.path.join(root, oldest))
        self.bench.put([{"kind": "photos", "key": "oldphoto", "value": None, "at": int(time.time() * 1000)}])
        self.note("newer")
        name = self.backups.make()
        for day in range(2, 16):
            shutil.copytree(os.path.join(root, name), os.path.join(root, f"2026-01-{day:02d}_030000"))
        self.assertEqual(self.backups.restore(oldest)["photos"], 1)
        self.assertTrue(self.bench.has_photo("oldphoto"))

    def test_picking_a_folder(self):
        self.note("hello")
        self.assertFalse(self.backups.status()["chosen"])
        self.backups.set_folder('"' + self.other + '"')                     # Windows' Copy as path adds quotes
        self.assertEqual(self.backups.folder(), os.path.join(self.other, backup.FOLDER))
        name = self.backups.make()
        self.assertTrue(os.path.isfile(os.path.join(self.other, backup.FOLDER, name, "bench.json")))
        self.assertNotIn("folder", self.backups.status())                   # its address isn't for other devices
        self.assertEqual(self.backups.status(private=True)["folder"], self.backups.folder())
        for bad in ("backups", os.path.join(self.tmp, "nope"), self.bench.dir, self.bench.photos):
            os.makedirs(self.bench.photos, exist_ok=True)
            with self.assertRaises(backup.BackupError, msg=bad):
                self.backups.set_folder(bad)
        self.assertEqual(self.backups.folder(), os.path.join(self.other, backup.FOLDER))

    def test_drive_not_plugged_in(self):
        self.note("hello")
        self.backups.set_folder(self.other)
        shutil.rmtree(self.other)
        with self.assertRaises(backup.BackupError):
            self.backups.make()
        s = self.backups.status()
        self.assertIn("plugged in", s["error"])
        self.assertFalse(s["found"])
        self.assertFalse(os.path.exists(self.other))                        # nothing was made in its place
        self.assertFalse(self.backups.due(time.time()))                     # not again straight away
        self.assertTrue(self.backups.due(time.time() + backup.RETRY_S + 1))
        os.makedirs(os.path.join(self.other, backup.FOLDER))
        self.backups.make()
        self.assertEqual(self.backups.status()["error"], "")

    def test_every_night_and_after_being_off(self):
        noon = time.mktime((2026, 6, 10, 12, 0, 0, 0, 0, -1))
        three = time.mktime((2026, 6, 10, 3, 0, 0, 0, 0, -1))
        self.assertEqual(backup.last_due(noon), three)
        self.assertEqual(backup.last_due(three - 60), time.mktime((2026, 6, 9, 3, 0, 0, 0, 0, -1)))
        self.settings.update(backup_last=three + 5)
        self.assertFalse(self.backups.due(noon))
        self.assertTrue(self.backups.due(noon + 86400))
        self.settings.update(backup_last=three - 5 * 86400)                 # the computer was off for days
        self.assertTrue(self.backups.due(noon))

    def test_damaged_and_made_up_copies(self):
        self.note("hello")
        name = self.backups.make()
        for bad in ("", "../bench", "2020-01-01_030000", None):
            with self.assertRaises(backup.BackupError):
                self.backups.restore(bad)
        with open(os.path.join(self.backups.folder(), name, "bench.json"), "w", encoding="utf-8") as f:
            f.write("{oops")
        with self.assertRaises(backup.BackupError):
            self.backups.restore(name)
        self.assertEqual(self.notes(), "hello")


class ServerTests(unittest.TestCase):
    PHONE = {"X-Forwarded-For": "100.101.102.103", "Host": "tower.tailnet.ts.net"}     # through Tailscale Serve

    @classmethod
    def setUpClass(cls):
        import make_test_zim
        from repairbench import server
        from repairbench.updater import Updater
        cls.tmp, cls.code_dir = tempfile.mkdtemp(), tempfile.mkdtemp()
        make_test_zim.build(os.path.join(cls.tmp, "ifixit_en_all_2026-12.zim"))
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

    def call(self, path, body=None, phone=False, header=True):
        headers = {**(self.PHONE if phone else {}), **({"X-RepairBench": "1"} if header else {}), "Content-Type": "application/json"}
        req = urllib.request.Request(self.base + path, data=None if body is None else json.dumps(body).encode(), headers=headers)
        try:
            with urllib.request.urlopen(req) as r:
                raw, code = r.read(), r.status
        except urllib.error.HTTPError as e:
            raw, code = e.read(), e.code
        try:
            return code, json.loads(raw)
        except ValueError:
            return code, raw

    def test_write_find_read_change_and_delete_from_a_phone(self):
        self.assertEqual(self.call("/api/bench-photo", {"id": "cover001", "image": DATA_URL}, phone=True)[0], 200)
        code, g = self.call("/api/own", {"guide": a_guide("Fix the DualSense stand", photo="cover001"), "path": "", "was": 0}, phone=True)
        self.assertEqual((code, g["kind"]), (200, "own"))
        found = self.call("/api/search?q=dualsense")[1]["results"]
        self.assertEqual([found[0]["title"], found[0]["kind"]], ["Fix the DualSense stand", "own"])         # yours first, then iFixit's
        self.assertTrue(any(r["path"] == IFIXIT for r in found))
        q = urllib.parse.quote(g["path"], safe="")
        code, got = self.call("/api/guide?path=" + q)
        self.assertEqual((code, got["steps"][0]["lines"][0]["kind"], got["credit"]), (200, "caution", own.CREDIT))
        self.assertEqual(len(got["kid"]["steps"]), 2)
        text = self.call("/api/guide?format=text&path=" + q)[1]
        self.assertIn("Undo the two screws", text["text"])
        self.assertEqual(self.call("/zim/Own-photo/cover001"), (200, JPEG))
        self.assertEqual(self.call("/zim/Own-photo/nothere1")[0], 404)
        self.assertEqual([c["path"] for c in self.call("/api/own")[1]["guides"]], [g["path"]])
        self.assertEqual(self.call("/api/own", {"guide": a_guide("Mine"), "path": g["path"], "was": g["changed"]}, header=False)[0], 403)
        self.assertEqual(self.call("/api/own", {"guide": a_guide("Mine"), "path": g["path"], "was": g["changed"]}, phone=True)[0], 200)
        code, got = self.call("/api/own", {"guide": a_guide("Late"), "path": g["path"], "was": g["changed"]}, phone=True)
        self.assertEqual((code, got["changed"]), (409, True))
        self.assertEqual(self.call("/api/own", {"guide": a_guide("")}, phone=True)[0], 400)
        self.assertEqual(self.call("/api/own-delete", {"path": g["path"]}, phone=True)[0], 200)
        self.assertEqual(self.call("/api/guide?path=" + q)[0], 404)

    def test_only_this_computer_sets_up_or_puts_back_backups(self):
        self.call("/api/bench", {"items": [{"kind": "notes", "key": IFIXIT, "value": "hi", "at": int(time.time() * 1000)}]})
        for path, body in (("/api/backup/now", {}), ("/api/backup/folder", {"path": self.tmp}), ("/api/backup/restore", {"name": "x"})):
            self.assertEqual(self.call(path, body, phone=True)[0], 403, path)
            self.assertEqual(self.call(path, body, header=False)[0], 403, path)
        code, got = self.call("/api/backup/now", {})
        self.assertEqual(code, 200)
        here, phone = self.call("/api/backup")[1], self.call("/api/backup", phone=True)[1]
        self.assertEqual(here["folder"], os.path.join(os.path.abspath(self.tmp), "backups"))
        self.assertIn("places", here)
        self.assertNotIn("folder", phone)
        self.assertNotIn("places", phone)
        self.assertNotIn(os.path.basename(self.tmp), json.dumps(phone))
        self.assertEqual(phone["copies"][0]["counts"]["notes"], 1)
        self.call("/api/bench", {"items": [{"kind": "notes", "key": IFIXIT, "value": None, "at": int(time.time() * 1000) + 5}]})
        code, got = self.call("/api/backup/restore", {"name": here["copies"][0]["name"]})
        self.assertEqual((code, got["missing"]), (200, 0))
        self.assertEqual(self.call("/api/bench")[1]["notes"][IFIXIT]["value"], "hi")
        self.assertIn("error", self.call("/api/backup/restore", {"name": "../x"})[1])

    def test_pages_open(self):
        for page in ("/back", "/write", "/parts", "/setup", "/guide?path=" + urllib.parse.quote(IFIXIT, safe="")):
            code, raw = self.call(page)
            self.assertEqual(code, 200, page)
            self.assertIn(b"/static/common.js", raw, page)


class PageTests(unittest.TestCase):
    def test_back_together_says_the_words_are_for_taking_apart(self):
        html = read("back.html")
        self.assertIn("The words still describe <b>taking it apart</b>", html)
        self.assertIn("What the step said when you took it apart", html)
        self.assertLess(html.index("warn.length ?"), html.index("(chips ?"))                 # cautions stay on top
        self.assertIn('"/back?path=" + encodeURIComponent', read("guide.html"))

    def test_new_pages_open_with_no_signal(self):
        sw = read("sw.js")
        for page in ("/back", "/write", "/parts"):
            self.assertIn('"' + page + '"', sw)

    def test_every_page_says_its_own_guides_arent_ifixits(self):
        self.assertIn('kind === "own"', read("guide.html"))
        self.assertNotIn("ifixit", own.CREDIT.lower())

    def test_setup_says_where_backups_go(self):
        html = read("setup.html")
        for bit in ('id="backups"', "Backups are on the same drive as the originals.", "/api/backup/now", "/api/backup/folder",
                    "/api/backup/restore", "Two drive letters can still be two parts of one disk"):
            self.assertIn(bit, html)

    def test_scripts_pages_load_exist(self):
        for name in os.listdir(STATIC):
            if name.endswith(".html"):
                for src in re.findall(r'(?:src|href)="/static/([\w.-]+)"', read(name)):
                    self.assertTrue(os.path.isfile(os.path.join(STATIC, src)), f"{name}: {src}")


if __name__ == "__main__":
    unittest.main()
