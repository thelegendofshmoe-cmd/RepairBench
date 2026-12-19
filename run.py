"""Start RepairBench. Usually started by start_repairbench.bat."""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from repairbench.server import serve  # noqa: E402

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="RepairBench offline repair guide search")
    ap.add_argument("--data", default=os.path.join(HERE, "data"), help="folder for the guides file and settings")
    ap.add_argument("--port", type=int, default=None)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    sys.exit(serve(a.data, open_browser=not a.no_browser, port=a.port))
