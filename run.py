"""Start RepairBench. Usually started by start_repairbench.bat.

This first process only watches: it runs RepairBench itself as a second process, starts it again when an update asks
for a restart, and puts the previous version back if a just-installed update can't start.
"""
import argparse
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

CHILD_ENV = "REPAIRBENCH_CHILD"
RESTART_CODE = 3
EARLY_EXIT_S = 60          # an updated version that stops within this long counts as "couldn't start"


def parse():
    ap = argparse.ArgumentParser(description="RepairBench offline repair guide search")
    ap.add_argument("--data", default=os.path.join(HERE, "data"), help="folder for the guides file and settings")
    ap.add_argument("--port", type=int, default=None)
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--no-supervisor", action="store_true", help="run in this process, with no restart after updates")
    return ap.parse_args()


def run_here(a):
    from repairbench.server import serve
    return serve(a.data, open_browser=not a.no_browser, port=a.port)


def supervise(a):
    try:
        from repairbench.updater import Updater     # loaded now, from the version that's known to work
    except Exception:
        Updater = None
    args = [x for x in sys.argv[1:] if x != "--no-browser"]
    first = True
    while True:
        quiet = a.no_browser or not first          # the browser opens once, not again after a restart
        cmd = [sys.executable, os.path.abspath(__file__), *args] + (["--no-browser"] if quiet else [])
        started = time.time()
        try:
            code = subprocess.call(cmd, env={**os.environ, CHILD_ENV: "1"})
        except KeyboardInterrupt:
            return 0
        first = False
        if code == RESTART_CODE:
            print("\nRestarting RepairBench with the new version...\n")
            subprocess.call([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "-q", "-r",
                             os.path.join(HERE, "requirements.txt")])
            continue
        if code != 0 and time.time() - started < EARLY_EXIT_S:
            try:
                up = Updater(HERE) if Updater else None
                if up and up.recently_updated() and up.roll_back():
                    print("\nThe new version couldn't start, so the previous version was put back. Starting it...\n")
                    continue
            except Exception as e:      # the watcher must not crash over a rollback problem
                print(f"Couldn't put the previous version back: {e}")
        return code


if __name__ == "__main__":
    a = parse()
    if a.no_supervisor or os.environ.get(CHILD_ENV):
        sys.exit(run_here(a))
    sys.exit(supervise(a))
