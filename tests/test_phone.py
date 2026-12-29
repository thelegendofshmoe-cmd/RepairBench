"""The phone version (phone/, built into docs/): it's built from today's pages, and it answers like the computer version."""
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.parse

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.abspath(ROOT))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from phone import build  # noqa: E402
from repairbench import guide_parse, kid  # noqa: E402
from repairbench.library import HAVE_LIBZIM  # noqa: E402

NODE = shutil.which("node")


def _node_ok():
    try:
        return int(subprocess.run([NODE, "-p", "process.versions.node.split('.')[0]"], capture_output=True, text=True).stdout) >= 22
    except (TypeError, ValueError, OSError):
        return False


NODE_OK = bool(NODE) and _node_ok()


def ask(requests, zim=""):
    """Sends requests to the phone version's own answering script. -> its answers"""
    p = subprocess.run([NODE, os.path.join(ROOT, "tests", "phone_harness.js"), build.OUT, zim], input=json.dumps(requests),
                       capture_output=True, text=True, encoding="utf-8", timeout=120)
    if p.returncode:
        raise AssertionError(p.stderr)
    return json.loads(p.stdout)


class Built(unittest.TestCase):
    # Only where the code is worked on: a tower that updates itself shouldn't refuse a good update over the phone's files.
    @unittest.skipUnless(os.path.exists(os.path.join(ROOT, ".git")), "not a git checkout")
    def test_docs_is_up_to_date(self):
        made = build.build()
        for name, data in made.items():
            with open(os.path.join(build.OUT, *name.split("/")), "rb") as f:
                have = f.read()
            if not name.endswith(".png"):
                have = have.replace(b"\r\n", b"\n")
            self.assertEqual(have, data, f"docs/{name} is out of date. Run: python phone/build.py")

    def test_nothing_points_at_the_computer(self):
        made = build.build()
        for name in build.PAGES + ["setup.html"]:
            text = made[name].decode()
            self.assertNotRegex(text, r'(?:src|href)="/')
            self.assertNotIn("Tailscale", text)
        self.assertIn('return "zim/" + path.split("/").map(encodeURIComponent).join("/")', made["static/common.js"].decode())

    def test_every_file_a_page_loads_is_kept_for_no_signal(self):
        import re
        made = build.build()
        files = set(json.loads("[" + re.search(r"FILES = \[(.*?)\]", made["sw.js"].decode()).group(1) + "]"))
        for name in build.PAGES + ["setup.html"]:
            for ref in re.findall(r'(?:src|href)="([\w./-]+\.(?:js|css|png|webmanifest))"', made[name].decode()):
                self.assertIn(ref, files)


@unittest.skipUnless(NODE_OK, "Node 22 isn't installed")
class OwnThings(unittest.TestCase):
    def test_progress_newest_wins(self):
        key = "Guide/x/1"
        put = lambda v, at: {"url": "api/bench", "body": {"items": [{"kind": "notes", "key": key, "value": v, "at": at}]}}
        got = ask([put("old", 100), put("new", 200), put("late", 150), {"url": "api/bench"}, put(None, 300), {"url": "api/bench"},
                   {"url": "api/bench", "body": {"items": [{"kind": "nope", "key": "a", "value": 1, "at": 1}]}}])
        self.assertEqual([json.loads(g["text"]).get("took") for g in got[:3]], [1, 1, 0])
        self.assertEqual(json.loads(got[3]["text"])["notes"][key], {"value": "new", "at": 200})
        self.assertEqual(json.loads(got[5]["text"])["notes"][key], {"value": None, "at": 300})
        self.assertEqual(got[6]["status"], 400)

    def test_own_guides_like_the_computer(self):
        from repairbench import bench, own
        guide = {"title": "  Swap the  garage remote's battery ", "difficulty": "Easy", "time_required": "5 minutes", "introduction": "It's dead.\r\n\r\nTry  this.",
                 "conclusion": "", "image": "", "tools": ["Phillips #1", "Phillips #1", " "], "parts": ["CR2032 battery"],
                 "steps": [{"lines": [{"text": "Unplug it", "kind": "caution"}, {"text": "Remove the two screws.", "level": 1}, {"text": " "}], "images": []}, {"lines": [], "images": []}]}
        got = ask([{"url": "api/own", "body": {"guide": guide}}, {"url": "api/search?q=garage+battery"}, {"url": "api/own"}, {"url": "api/own", "body": {"guide": {"title": ""}}}])
        with tempfile.TemporaryDirectory() as d:
            mine = own.OwnGuides(d, bench.Bench(d))
            want = mine.save(guide)
            cards = mine.search("garage battery")
        drop = lambda g: {k: v for k, v in g.items() if k not in ("id", "path", "made", "changed")}
        self.assertEqual(drop(json.loads(got[0]["text"])), drop(want))
        self.assertEqual([drop(c) for c in json.loads(got[1]["text"])["results"]], [drop(c) for c in cards])
        self.assertEqual(len(json.loads(got[2]["text"])["guides"]), 1)
        self.assertEqual((got[3]["status"], json.loads(got[3]["text"])["error"]), (400, "Give the guide a title first."))

    def test_no_guides_yet(self):
        got = ask([{"url": "api/status"}, {"url": "api/search?q=ps5"}])
        self.assertFalse(json.loads(got[0]["text"])["ready"])
        self.assertEqual(got[1]["status"], 503)


@unittest.skipUnless(NODE_OK and HAVE_LIBZIM, "needs Node 22 and libzim")
class SameAnswers(unittest.TestCase):
    """The same guides file, asked both ways."""

    @classmethod
    def setUpClass(cls):
        import make_test_zim
        from repairbench.library import Library
        cls.tmp = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, cls.tmp, True)
        cls.zim = make_test_zim.build(os.path.join(cls.tmp, "ifixit_en_all_2026-12.zim"))
        cls.lib = Library(cls.zim)
        cls.paths = [g[0] for g in make_test_zim.GUIDES]

    def test_guides_and_kid_hints(self):
        got = ask([{"url": "api/guide?path=" + urllib.parse.quote(p, safe="")} for p in self.paths], self.zim)
        for p, a in zip(self.paths, got):
            g, want = json.loads(a["text"]), self.lib.guide(p)
            for k, v in want.items():
                self.assertEqual(g[k], v, (p, k))
            self.assertEqual(g["kid"], kid.annotate(want))

    def test_search(self):
        words = ["ps5 stick drift", "dualsense", "battery", "ribbon cables", "switch teardown", "screw", "soldering", "dualsense batt", "spudger grips", "zzz", "the"]
        got = ask([{"url": "api/search?limit=20&q=" + urllib.parse.quote(w)} for w in words], self.zim)
        for w, a in zip(words, got):
            have, want = json.loads(a["text"])["results"], self.lib.search(w)
            self.assertEqual({r["path"] for r in want} - {r["path"] for r in have}, set(), w)       # nothing the computer finds is missing
            by = {r["path"]: r for r in have}
            for r in want:
                self.assertEqual(by[r["path"]], r)

    def test_pages_and_photos(self):
        got = ask([{"url": "zim/images/s2.png"}, {"url": "zim/Guide/-/150001"}, {"url": "zim/" + urllib.parse.quote(self.paths[0], safe="/")}, {"url": "zim/nope"}, {"url": "api/status"}], self.zim)
        self.assertEqual((got[0]["type"], base64.b64decode(got[0]["base64"])), ("image/png", self.lib.get("images/s2.png")[0]))
        self.assertEqual(got[1]["status"], 302)
        self.assertTrue(urllib.parse.unquote(got[1]["location"]).endswith(self.paths[1]))
        self.assertIn("RepairBench search", got[2]["text"])
        self.assertIn("Step view", got[2]["text"])
        self.assertEqual(got[3]["status"], 404)
        self.assertEqual(json.loads(got[4]["text"])["file"]["articles"], self.lib.info()["articles"])


@unittest.skipUnless(NODE_OK, "Node 22 isn't installed")
class SameReading(unittest.TestCase):
    """The two copies of the guide reader (guide_parse.py and guides.js) on untidy pages."""

    def test_untidy_pages(self):
        pages = [
            '<div id=guide-intro><h1 class="guide-title">A &amp; B&nbsp;&#8482; &eacute;<br>x</h1><img src="../../images/a%20b.jpg"><span class="guide-difficulty">Difficulty: Easy</span></div>',
            '<ul class="item-list-tools"><li><a href="x">T5 <b>Torx</b></a><li><a>T5 Torx</a></ul><ul class="item-list-parts"><li><a>Fan</a></li></ul>',
            '<!-- <li class="step step-wrapper"> --><li class="step step-wrapper"><img class="stepImage" src="../../images/1.webp"/><ul class="step-lines"><li class="level-2 bullet-line-icon-caution"><p>Lift 1 < 2 the lithium battery &amp;c<li class="level-0"><p>Remove three 4 mm screws and the fan.</p></ul></li>',
            '<script>var x = "<li class=\'step step-wrapper\'>";</script><li class="step step-wrapper"><ul class="step-lines"><li>Take out six 3.4 mm Phillips screws, and don\'t bend it.</li></ul></li><div class="conclusionText">Done <i>now</i></div>',
            '<li class="step step-wrapper"><img class="stepImage" src="https://x.example/1.jpg"><img class="stepImage" src="../../../../up.jpg"><img class="stepImage" src="../../images/2.jpg?w=1"></li>',
            '<p>no guide here', '',
        ]
        path = "Guide/Some+Microwave+Fan/12"
        js = ("const G = require(process.argv[1] + '/guides.js'); let s = ''; process.stdin.on('data', d => s += d).on('end', () => "
              "console.log(JSON.stringify(JSON.parse(s).map(h => { const g = G.parse(h, %s); return [g, G.annotate(g)]; }))));" % json.dumps(path))
        p = subprocess.run([NODE, "-e", js, build.OUT], input=json.dumps(pages), capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(p.returncode, 0, p.stderr)
        for html, (g, k) in zip(pages, json.loads(p.stdout)):
            want = guide_parse.parse_guide(html, path)
            self.assertEqual(g, want, html)
            self.assertEqual(k, kid.annotate(want), html)


if __name__ == "__main__":
    unittest.main()
