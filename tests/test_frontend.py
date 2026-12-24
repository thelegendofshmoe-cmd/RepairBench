"""Checks on the pages themselves: the parts the redesign added are wired up, and every script is valid."""
import os
import re
import shutil
import subprocess
import unittest

STATIC = os.path.join(os.path.dirname(__file__), "..", "repairbench", "static")


def read(name):
    with open(os.path.join(STATIC, name), encoding="utf-8") as f:
        return f.read()


class FrontEnd(unittest.TestCase):
    def test_store_keeps_progress_saved_checks_and_notes(self):
        js = read("common.js")
        for key in ("rb-progress", "rb-saved", "rb-recent", "rb-finished", "rb-checks", "rb-notes"):
            self.assertIn('"%s"' % key, js)
        self.assertIn("const Store", js)
        self.assertIn("const ICON", js)

    def test_guide_page_has_steps_sheet_options_and_wake_lock(self):
        html = read("guide.html")
        for bit in ('id="list"', 'id="menu"', 'id="save"', 'id="bar"', "openSteps", "openMenu",
                    "navigator.wakeLock.request", "Store.setChecks", "Store.setNote", "Store.finished"):
            self.assertIn(bit, html)
        # The common helpers load before the page's own script, and zoom before kid mode.
        self.assertLess(html.index("/static/common.js"), html.index("/static/kid.js"))
        self.assertLess(html.index("/static/zoom.js"), html.index("/static/kid.js"))

    def test_home_page_has_shelves_quick_picks_and_filters(self):
        html = read("index.html")
        for bit in ("Keep going", "Saved guides", "Opened lately", "Finished", "const QUICK", "const FILTERS",
                    'id="photobtn"'):
            self.assertIn(bit, html)

    def test_every_icon_used_exists(self):
        js = read("common.js")
        known = set(re.findall(r"^\s{4}(\w+): '", js, re.M))
        used = set()
        for name in ("index.html", "guide.html", "setup.html", "common.js"):
            text = read(name)
            used |= set(re.findall(r'ICON\("(\w+)"', text))
            used |= set(re.findall(r'data-ico="(\w+)"', text))
        self.assertTrue(used)
        self.assertEqual(used - known, set())

    @unittest.skipUnless(shutil.which("node"), "node isn't installed")
    def test_scripts_parse(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            files = []
            for name in os.listdir(STATIC):
                path = os.path.join(STATIC, name)
                if name.endswith(".js"):
                    files.append(path)
                elif name.endswith(".html"):
                    for i, block in enumerate(re.findall(r"<script>(.*?)</script>", read(name), re.S)):
                        out = os.path.join(tmp, "%s.%d.js" % (name, i))
                        with open(out, "w", encoding="utf-8") as f:
                            f.write(block)
                        files.append(out)
            for path in files:
                r = subprocess.run(["node", "--check", path], capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, path + "\n" + r.stderr)


if __name__ == "__main__":
    unittest.main()
