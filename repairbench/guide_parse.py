"""guide_parse.py - turns an iFixit guide page from the offline file into plain data.

The offline file (made by Kiwix's ifixit2zim) stores each guide as an HTML page. This reads the parts that matter at
the workbench: title, difficulty, time, parts and tools, and each step's text and photos. Standard library only.
Older and newer files may lay pages out a little differently, so every field is optional and missing ones stay empty.
"""
from html.parser import HTMLParser
import posixpath
import re
import urllib.parse

GUIDE_PREFIXES = ("Guide/", "Teardown/")
IFIXIT_SITE = "https://www.ifixit.com/"

_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
_SPACES = re.compile(r"\s+")


def is_guide_path(path):
    return path.startswith(GUIDE_PREFIXES)


def ifixit_url(path):
    """The guide's own page on ifixit.com, for the credit link and for anyone who wants the newest version."""
    return IFIXIT_SITE + urllib.parse.quote(path.lstrip("/"), safe="/+-_.~")


def guide_id(path):
    m = re.search(r"/(\d+)/?$", path)
    return int(m.group(1)) if m else None


def _clean(text):
    return _SPACES.sub(" ", text or "").strip()


def resolve(page_path, src):
    """A link inside a page, as a path in the offline file (None for outside links and page anchors)."""
    if not src or src.startswith(("#", "data:", "javascript:", "mailto:")):
        return None
    parsed = urllib.parse.urlparse(src)
    if parsed.scheme or parsed.netloc:
        return None
    joined = posixpath.normpath(posixpath.join(posixpath.dirname(page_path), urllib.parse.unquote(parsed.path)))
    if joined.startswith("..") or joined in (".", ""):
        return None
    return joined.lstrip("/")


class _GuideParser(HTMLParser):
    def __init__(self, page_path):
        super().__init__(convert_charrefs=True)
        self.page_path = page_path
        self.stack = []                 # (tag, set of marks) for every open element
        self.out = {"title": "", "difficulty": "", "time_required": "", "introduction": "", "conclusion": "",
                    "parts": [], "tools": [], "steps": [], "image": None}
        self._text = None               # (kind, list of chunks) while collecting one piece of text
        self._step = None
        self._line = None
        self._list_kind = None          # "parts" / "tools" while inside one of those lists

    # -- helpers --
    def _marks(self):
        out = set()
        for _, m in self.stack:
            out |= m
        return out

    def _start_text(self, kind):
        self._text = (kind, [], len(self.stack))

    def _finish_text(self):
        kind, chunks, _ = self._text
        self._text = None
        text = _clean("".join(chunks))
        if kind == "title" and not self.out["title"]:
            self.out["title"] = text
        elif kind == "time" and not self.out["time_required"]:
            self.out["time_required"] = text
        elif kind == "difficulty" and not self.out["difficulty"]:
            self.out["difficulty"] = re.sub(r"(?i)^difficulty\s*:?\s*", "", text)
        elif kind == "item" and text and self._list_kind:
            if text not in self.out[self._list_kind]:
                self.out[self._list_kind].append(text)
        elif kind == "line" and self._line is not None:
            self._line["text"] = text
        elif kind in ("introduction", "conclusion") and not self.out[kind]:
            self.out[kind] = text

    # -- parser hooks --
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = set((a.get("class") or "").split())
        marks = set()
        if tag == "h1" and "guide-title" in cls:
            marks.add("title")
        if "guide-time-required" in cls:
            marks.add("time")
        if "guide-difficulty" in cls:
            marks.add("difficulty")
        if tag == "ul" and ("item-list-parts" in cls or "item-list-tools" in cls):
            self._list_kind = "parts" if "item-list-parts" in cls else "tools"
            marks.add("list")
        if "data-guide-introduction" in a:
            marks.add("introduction")
        if "conclusionText" in cls:
            marks.add("conclusion")
        if tag == "li" and "step" in cls and "step-wrapper" in cls:
            self._step = {"number": len(self.out["steps"]) + 1, "lines": [], "images": []}
            self.out["steps"].append(self._step)
            marks.add("step")
        if tag == "li" and self._step is not None and "step-lines" in self._marks():
            level = next((int(c[6:]) for c in cls if re.fullmatch(r"level-\d+", c)), 0)
            kind = next((k for k in ("caution", "note", "reminder", "warning") if any(k in c for c in cls)), "")
            self._line = {"text": "", "level": level, "kind": kind}
            self._step["lines"].append(self._line)
            marks.add("line")
        if tag == "ul" and "step-lines" in cls:
            marks.add("step-lines")
        if tag == "img":
            path = resolve(self.page_path, a.get("src"))
            if path:
                if self._step is not None and "stepImage" in cls and path not in self._step["images"]:
                    self._step["images"].append(path)
                elif self.out["image"] is None and "guide-intro" in self._marks():
                    self.out["image"] = path
        if a.get("id") == "guide-intro":
            marks.add("guide-intro")
        if tag in _VOID:
            return
        self.stack.append((tag, marks))
        if self._text is None:
            if "title" in marks:
                self._start_text("title")
            elif "time" in marks:
                self._start_text("time")
            elif "difficulty" in marks:
                self._start_text("difficulty")
            elif "introduction" in marks:
                self._start_text("introduction")
            elif "conclusion" in marks:
                self._start_text("conclusion")
            elif "line" in marks:
                self._start_text("line")
            elif tag == "a" and "list" in self._marks() and self._list_kind:
                self._start_text("item")

    def handle_endtag(self, tag):
        if tag in _VOID:
            return
        # close up to the matching open tag (pages are not always tidy)
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                while len(self.stack) > i:
                    _, marks = self.stack.pop()
                    if self._text is not None and len(self.stack) < self._text[2]:
                        self._finish_text()
                    if "list" in marks:
                        self._list_kind = None
                    if "line" in marks:
                        self._line = None
                    if "step" in marks:
                        self._step = None
                break

    def handle_data(self, data):
        if self._text is not None:
            self._text[1].append(data)


def parse_guide(html, page_path):
    """Guide page HTML -> dict. Never raises on odd markup; unknown parts come back empty."""
    p = _GuideParser(page_path)
    try:
        p.feed(html)
        p.close()
    except Exception:
        pass
    g = p.out
    for step in g["steps"]:
        step["lines"] = [ln for ln in step["lines"] if ln["text"]]
    g["steps"] = [s for s in g["steps"] if s["lines"] or s["images"]]
    for i, s in enumerate(g["steps"], 1):
        s["number"] = i
    g["path"] = page_path
    g["id"] = guide_id(page_path)
    g["ifixit_url"] = ifixit_url(page_path)
    g["kind"] = "teardown" if page_path.startswith("Teardown/") else "guide"
    return g


def guide_as_text(g, max_chars=6000):
    """A guide as plain text: what Buddy reads to answer a question about a removal."""
    out = [g.get("title") or g["path"]]
    meta = [x for x in (g.get("difficulty") and f"Difficulty: {g['difficulty']}",
                        g.get("time_required") and f"Time: {g['time_required']}") if x]
    if meta:
        out.append(" | ".join(meta))
    if g.get("tools"):
        out.append("Tools: " + ", ".join(g["tools"]))
    if g.get("parts"):
        out.append("Parts: " + ", ".join(g["parts"]))
    if g.get("introduction"):
        out.append("Intro: " + g["introduction"])
    for s in g.get("steps", []):
        lines = []
        for ln in s["lines"]:
            tag = f"[{ln['kind']}] " if ln.get("kind") else ""
            lines.append(("  " * ln.get("level", 0)) + "- " + tag + ln["text"])
        out.append(f"Step {s['number']}:\n" + "\n".join(lines))
    if g.get("conclusion"):
        out.append("End: " + g["conclusion"])
    text = "\n".join(out)
    if len(text) > max_chars:
        text = text[:max_chars].rsplit("\n", 1)[0] + "\n(... the guide goes on; open it in RepairBench for the rest)"
    return text
