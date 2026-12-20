"""Tests for RepairBench's own updater. No network: GitHub is faked."""
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import urllib.error
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from repairbench import updater  # noqa: E402
from repairbench.updater import Updater, _safe_rel  # noqa: E402

SHA1 = "1" * 40
SHA2 = "2" * 40
TOKEN = "github_pat_" + "x" * 30
PASSING = "import unittest\n\nclass T(unittest.TestCase):\n    def test_ok(self):\n        pass\n"
FAILING = "import unittest\n\nclass T(unittest.TestCase):\n    def test_bad(self):\n        self.fail('no')\n"


def make_zip(files, sha):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(f"thelegendofshmoe-cmd-RepairBench-{sha[:7]}/", "")
        for name, text in files.items():
            z.writestr(f"thelegendofshmoe-cmd-RepairBench-{sha[:7]}/{name}", text)
    return buf.getvalue()


class _Resp:
    def __init__(self, data):
        self.data = data

    def read(self, n=-1):
        return self.data if n < 0 else self.data[:n]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeGitHub:
    def __init__(self):
        self.sha = SHA1
        self.zips = {}
        self.code = 0
        self.seen = []

    def __call__(self, req, timeout=None):
        self.seen.append(req)
        if self.code:
            raise urllib.error.HTTPError(req.full_url, self.code, "no", {}, None)
        url = req.full_url
        if url.endswith("/commits/main"):
            return _Resp(self.sha.encode())
        for sha, data in self.zips.items():
            if url.endswith("/zipball/" + sha):
                return _Resp(data)
        raise urllib.error.HTTPError(url, 404, "missing", {}, None)


def base_files(version, tests=PASSING, extra=None):
    files = {"run.py": f"# run {version}\n", "repairbench/server.py": f"# server {version}\n",
             "repairbench/__init__.py": "", "start_repairbench.bat": f"rem {version}\n",
             "tests/test_x.py": tests}
    files.update(extra or {})
    return files


class UpdaterTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        for rel, text in base_files("old").items():
            self._write(rel, text)
        self._write("data/settings.json", '{"port": 8765}')
        self._write("data/ifixit_en_all_2026-12.zim", "guides")
        self._write(".venv/marker", "venv")
        self.gh = FakeGitHub()
        self.up = Updater(self.root, opener=self.gh, python=sys.executable)
        self.up.save_token(TOKEN)

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def _write(self, rel, text):
        p = os.path.join(self.root, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)

    def _read(self, rel):
        with open(os.path.join(self.root, *rel.split("/")), encoding="utf-8") as f:
            return f.read()

    def _publish(self, sha, files):
        self.gh.sha = sha
        self.gh.zips[sha] = make_zip(files, sha)

    def test_works_without_a_token_when_public(self):
        self.up.save_token("")
        self.assertFalse(self.up.configured())
        self._publish(SHA2, base_files("new"))
        self.assertIn("Restart", self.up.check_and_update())
        self.assertEqual(self._read("run.py"), "# run new\n")
        for req in self.gh.seen:
            self.assertIsNone(req.get_header("Authorization"))

    def test_private_without_token_says_so(self):
        self.up.save_token("")
        self.gh.code = 404
        self.assertIn("save a GitHub token", self.up.check_and_update())
        self.gh.code = 403
        self.assertIn("limiting", self.up.check_and_update())

    def test_bad_token_text_refused(self):
        with self.assertRaises(ValueError):
            self.up.save_token("short")
        with self.assertRaises(ValueError):
            self.up.save_token("github_pat_ has spaces in it ok")

    def test_token_only_sent_to_github(self):
        self._publish(SHA1, base_files("old"))
        self.up.check_and_update()
        for req in self.gh.seen:
            self.assertTrue(req.full_url.startswith("https://api.github.com/repos/thelegendofshmoe-cmd/RepairBench/"))
            self.assertEqual(req.get_header("Authorization"), "Bearer " + TOKEN)
        self.assertNotIn(TOKEN, json.dumps(self.up.status()))

    def test_update_installs_and_keeps_data(self):
        new = base_files("new", extra={"repairbench/extra.py": "x = 1\n", "data/settings.json": "{}",
                                       ".venv/marker": "bad", ".updates/token.json": '{"token": "evil"}'})
        self._publish(SHA2, new)
        msg = self.up.check_and_update()
        self.assertIn("Restart", msg)
        self.assertEqual(self._read("run.py"), "# run new\n")
        self.assertEqual(self._read("repairbench/extra.py"), "x = 1\n")
        self.assertEqual(self._read("data/settings.json"), '{"port": 8765}')
        self.assertEqual(self._read("data/ifixit_en_all_2026-12.zim"), "guides")
        self.assertEqual(self._read(".venv/marker"), "venv")
        self.assertEqual(self.up.token(), TOKEN)
        self.assertEqual(self._read("start_repairbench.bat"), "rem old\n")      # never rewritten while running
        st = self.up.status()
        self.assertTrue(st["restart_needed"])
        self.assertTrue(st["start_file_changed"])
        self.assertEqual(st["installed"], SHA2[:7])
        self.assertIn("up to date", self.up.check_and_update())                # same version again: nothing to do

    def test_failing_tests_change_nothing(self):
        self._publish(SHA2, base_files("new", tests=FAILING))
        msg = self.up.check_and_update()
        self.assertIn("tests failed", msg)
        self.assertEqual(self._read("run.py"), "# run old\n")
        self.assertFalse(self.up.status()["restart_needed"])
        n = len(self.gh.seen)
        self.up.check_and_update()                                          # the refused version isn't downloaded again
        self.assertEqual(len(self.gh.seen), n + 1)

    def test_roll_back_restores_previous_files(self):
        self._publish(SHA2, base_files("new", extra={"repairbench/extra.py": "x = 1\n"}))
        self.up.check_and_update()
        self.assertTrue(self.up.recently_updated())
        up2 = Updater(self.root, opener=self.gh)                            # run.py makes a fresh one
        self.assertTrue(up2.roll_back())
        self.assertEqual(self._read("run.py"), "# run old\n")
        self.assertFalse(os.path.exists(os.path.join(self.root, "repairbench", "extra.py")))
        self.assertEqual(self._read("data/settings.json"), '{"port": 8765}')
        self.assertFalse(up2.recently_updated())
        self.assertIn("couldn't start", up2.status()["last_result"])
        self.assertFalse(up2.roll_back())                                   # nothing left to put back

    def test_files_dropped_upstream_are_removed(self):
        self._publish(SHA1, base_files("v1", extra={"repairbench/gone.py": "old\n"}))
        self.up.check_and_update()
        self.assertTrue(os.path.exists(os.path.join(self.root, "repairbench", "gone.py")))
        self._publish(SHA2, base_files("v2"))
        self.up.check_and_update()
        self.assertFalse(os.path.exists(os.path.join(self.root, "repairbench", "gone.py")))

    def test_started_ok_clears_restart(self):
        self._publish(SHA2, base_files("new"))
        self.up.check_and_update()
        self.up.started_ok()
        self.assertFalse(self.up.status()["restart_needed"])
        self.assertFalse(self.up.recently_updated())

    def test_github_errors_are_friendly(self):
        self.gh.code = 401
        self.assertIn("token", self.up.check_and_update())
        self.gh.code = 404
        self.assertIn("couldn't find", self.up.check_and_update())
        self.assertEqual(self._read("run.py"), "# run old\n")

    def test_not_repairbench_refused(self):
        self.gh.sha = SHA2
        self.gh.zips[SHA2] = make_zip({"README.md": "hi"}, SHA2)
        self.assertIn("didn't look like RepairBench", self.up.check_and_update())
        self.assertEqual(self._read("run.py"), "# run old\n")

    def test_unsafe_paths(self):
        p = "x-RepairBench-abc/"
        self.assertEqual(_safe_rel(p + "repairbench/server.py", p), "repairbench/server.py")
        for bad in ("../evil.py", "a/../../evil.py", "/abs.py", "C:/win.py", "a//b.py", "dir/"):
            self.assertIsNone(_safe_rel(p + bad, p), bad)
        self.assertIsNone(_safe_rel("other/run.py", p))

    def test_zip_slip_entry_ignored(self):
        files = base_files("new")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("top/", "")
            for name, text in files.items():
                z.writestr("top/" + name, text)
            z.writestr("top/../../escaped.py", "bad")
        self.gh.sha = SHA2
        self.gh.zips[SHA2] = buf.getvalue()
        self.up.check_and_update()
        self.assertEqual(self._read("run.py"), "# run new\n")
        self.assertFalse(os.path.exists(os.path.join(os.path.dirname(self.root), "escaped.py")))


class RoutesTests(unittest.TestCase):
    def test_restart_code_matches_run_py(self):
        with open(os.path.join(os.path.dirname(HERE), "run.py"), encoding="utf-8") as f:
            self.assertIn(f"RESTART_CODE = {updater.RESTART_CODE}", f.read())


if __name__ == "__main__":
    unittest.main()
