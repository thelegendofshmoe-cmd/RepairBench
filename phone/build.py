"""build.py - makes the phone version of RepairBench: the docs/ folder, which GitHub Pages serves.

    python phone/build.py

The pages are the computer version's own (repairbench/static), so the two stay the same. This changes their addresses to
fit GitHub Pages and the few sentences that talk about the workbench computer, and adds the scripts in this folder that
do the computer's work on the phone. Run it after changing anything in repairbench/static or phone, and commit docs/
with it: tests/test_phone.py fails in a git checkout if docs/ is out of date.
"""
import hashlib
import html.entities
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
STATIC = os.path.join(ROOT, "repairbench", "static")
OUT = os.path.join(ROOT, "docs")
sys.path.insert(0, ROOT)

PAGES = ["index.html", "guide.html", "back.html", "write.html", "parts.html", "log.html"]
SCRIPTS = ["common.js", "zoom.js", "kid.js", "awake.js", "mine.js", "voice.js", "ask.js"]
ASSETS = ["style.css", "kid.css", "icon-192.png", "icon-512.png"]
WORKERS = ["fzstd.js", "zim.js", "words.js", "guides.js", "mybench.js", "getguides.js"]

# Sentences about the workbench computer -> what's true on the phone. Each one has to be found, so a reworded page
# can't slip through with the old words.
WORDS = {
    "common.js": [
        ("Can't reach RepairBench on the workbench computer. Check that it's on, and that Tailscale is connected if you're away from home.",
         "RepairBench didn't answer. Close it and open it again."),
    ],
    "index.html": [
        ("Can&#8217;t reach the workbench computer right now. ", "RepairBench didn&#8217;t start all the way. Close it and open it again. "),
        ("Anything you change goes over once it&#8217;s back.", ""),
        ("to download the iFixit guides file (about 4 GB).", "to put the iFixit guides on this phone (about 4.3 GB, one time)."),
    ],
    "guide.html": [
        ("Kept on this device and on the workbench computer, so your other devices see it too.", "Kept on this phone."),
        ("Works on the secure https address, or on the workbench computer", "This browser can&#8217;t keep the screen on"),
    ],
    "back.html": [
        ("Works on the secure https address, or on the workbench computer", "This browser can&#8217;t keep the screen on"),
    ],
    "log.html": [
        ("It's kept on the workbench computer, so your phone, laptop and tower all show the same log.", "It's kept on this phone."),
        ("\"Can't reach the workbench computer right now. \" + (st.waiting ? \"Your changes here go over once it's back.\" : \"\")", '""'),
        ("\"Up to date with the workbench computer.\" + (st.waiting ? \" Sending \" + st.waiting + \" changes...\" : \"\")", '""'),
    ],
    "write.html": [
        ("Kept on this device. Not saved to the workbench computer yet.", "Kept on this phone. Not saved as a guide yet."),
        ("\"Sending \" + (files.length === 1 ? \"the photo\" : files.length + \" photos\") + \" to the workbench computer...\"",
         "\"Adding \" + (files.length === 1 ? \"the photo\" : files.length + \" photos\") + \"...\""),
        ("Can't reach the workbench computer. What you wrote is kept on this device, so try again when it's back.",
         "That didn't save. What you wrote is kept on this phone, so try again."),
        ("Not saved: it was changed on another device.", "Not saved: it was changed in another window."),
    ],
}
# Where the computer's addresses go on GitHub Pages, where the app sits in a folder of its own.
ADDRESSES = [
    (r'"/(static|api|zim)/', r'"\1/'),
    (r'"/(guide|back|write|parts|log|setup)(?=["?#])', r'"\1.html'),
    (r"'/(guide|back|write|parts|log|setup)(?=['?#])", r"'\1.html"),
    (r'"/\?q=', '"./?q='),
    (r'(?<!split\()(?<!join\()"/"', '"./"'),        # home, but not where a path is taken apart
]
LEFT_OVER = re.compile(r"""(?<!split\()(?<!join\()["'(=]/(?:static|api|zim|guide|back|write|parts|log|setup|\?|["'])""")


def _read(folder, name):
    with open(os.path.join(folder, name), encoding="utf-8", newline="") as f:
        return f.read().replace("\r\n", "\n")


def _page(name):
    text = _read(STATIC, name)
    for old, new in WORDS.get(name, []):
        if old not in text:
            raise SystemExit(f"{name} no longer says: {old}\nUpdate WORDS in phone/build.py.")
        text = text.replace(old, new)
    for pat, rep in ADDRESSES:
        text = re.sub(pat, rep, text)
    code = "\n".join(ln for ln in text.split("\n") if not ln.lstrip().startswith("//"))
    if LEFT_OVER.search(code):
        raise SystemExit(f"{name} still has an address from the computer version: {LEFT_OVER.search(code).group(0)}")
    shown = re.sub(r"(?m)(?<![:\"'])//.*$", "", code)
    if re.search(r"workbench computer", shown) and name != "ask.js":          # Ask Buddy never shows on the phone
        raise SystemExit(f"{name} still talks about the workbench computer. Add the sentence to WORDS in phone/build.py.")
    return text


def _fill(text, values):
    for key, value in values.items():
        mark = re.compile(r"/\*" + key + r"\*/(\{\}|\[\]|\"\")?")
        if not mark.search(text):
            raise SystemExit(f"/*{key}*/ is missing")
        text = mark.sub(lambda m: value, text, count=1)
    return text


def build():
    """-> {path under docs/: bytes}"""
    from repairbench import __version__, kid, library
    js = lambda x: json.dumps(x, ensure_ascii=True, separators=(",", ":"))
    out = {"static/" + n: _page(n).encode() for n in SCRIPTS}
    out.update({n: _page(n).encode() for n in PAGES})
    out["static/common.js"] = _read(HERE, "ready.js").encode() + out["static/common.js"]
    out["static/offline.js"] = _read(HERE, "offline.js").encode()
    out["setup.html"] = _read(HERE, "setup.html").encode()
    for n in ASSETS:
        if n.endswith(".css"):
            out["static/" + n] = _read(STATIC, n).encode()
        else:
            with open(os.path.join(STATIC, n), "rb") as f:
                out["static/" + n] = f.read()
    man = json.loads(_read(STATIC, "manifest.webmanifest"))
    man.update(start_url="../", scope="../", description="iFixit repair guides, kept on this phone")
    for i in man["icons"]:
        i["src"] = i["src"].rsplit("/", 1)[1]
    out["static/manifest.webmanifest"] = (json.dumps(man, indent=2) + "\n").encode()
    for n in WORKERS:
        out[n] = _read(HERE, n).encode()
    names = {k: v for k, v in sorted(html.entities.name2codepoint.items())}
    names["apos"] = 39
    out["guides.js"] = _fill(out["guides.js"].decode(), {
        "ENTITIES": js(names),
        "ACTIONS": js([[i, label, p] for i, label, p in kid.ACTIONS]),
        "GROWNUP": js([[i, label, msg, p] for i, label, msg, p in kid.GROWNUP]),
        "RISK": js(kid._BATTERY_RISK.pattern), "WALL": js(kid._WALL_DEVICE.pattern),
        "CHARGE": js(kid._CHARGE_DEVICE.pattern), "NOT_OUT": js(kid._NOT_OUT.pattern)}).encode()
    aliases = [[p, re.sub(r"\\(\d)", r"$\1", r)] for p, r in library.ALIASES.items()]
    files = sorted(out)
    sw = _fill(_read(HERE, "sw.js"), {"VERSION": __version__, "FILES": js(files)[1:-1], "ALIASES": js(aliases)[1:-1]})
    mark = hashlib.sha256(sw.encode())
    for n in files:
        mark.update(n.encode() + b"\0" + out[n] + b"\0")
    out["sw.js"] = sw.replace("/*BUILD*/", mark.hexdigest()[:12]).encode()
    out[".nojekyll"] = b""
    return out


def main():
    made = build()
    for folder, _, names in os.walk(OUT):
        for n in names:
            rel = os.path.relpath(os.path.join(folder, n), OUT).replace(os.sep, "/")
            if rel not in made:
                os.remove(os.path.join(folder, n))
    for rel, data in made.items():
        path = os.path.join(OUT, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
    print(f"docs/ is ready: {len(made)} files, {sum(map(len, made.values())) // 1024} KB")


if __name__ == "__main__":
    main()
