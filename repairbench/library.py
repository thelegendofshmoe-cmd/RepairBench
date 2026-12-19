"""library.py - opens the offline iFixit file and searches it.

Search uses the file's own indexes: the title index (fast, good for "PS5 controller") and the full-text index
(finds words inside the steps, like "ribbon cable"). Results are guides first, then device pages.
"""
import functools
import os
import re
import threading

from . import guide_parse

try:
    from libzim.reader import Archive
    from libzim.search import Query, Searcher
    from libzim.suggestion import SuggestionSearcher
    HAVE_LIBZIM = True
except ImportError:                     # the app still starts and explains what's missing
    HAVE_LIBZIM = False

DEVICE_PREFIX = "Device/"
_WORD = re.compile(r"[\w'+.-]+", re.UNICODE)
# Short names people say at the bench that iFixit's titles spell out.
ALIASES = {
    r"\bps([1-5])\b": r"PlayStation \1", r"\bps vita\b": "PlayStation Vita", r"\bxsx\b": "Xbox Series X",
    r"\bxss\b": "Xbox Series S", r"\bmbp\b": "MacBook Pro", r"\bmba\b": "MacBook Air", r"\bjoycon\b": "Joy-Con",
    r"\bjoy cons?\b": "Joy-Con", r"\bdualsense\b": "DualSense", r"\bstick drift\b": "joystick",
}


def expand(query):
    out = query
    for pat, rep in ALIASES.items():
        out = re.sub(pat, rep, out, flags=re.I)
    return out


class Library:
    def __init__(self, zim_path):
        if not HAVE_LIBZIM:
            raise RuntimeError("The libzim package isn't installed. Run start_repairbench.bat again to install it.")
        self.path = zim_path
        self.archive = Archive(zim_path)
        self._lock = threading.Lock()
        self._searcher = Searcher(self.archive) if self.archive.has_fulltext_index else None
        self._suggester = SuggestionSearcher(self.archive) if self.archive.has_title_index else None
        self._guide_cache = functools.lru_cache(maxsize=256)(self._load_guide)

    # -- facts about the file --
    def info(self):
        a = self.archive
        meta = {}
        for key in ("Title", "Date", "Language", "Description"):
            try:
                meta[key.lower()] = bytes(a.get_metadata(key)).decode("utf-8", "replace")
            except Exception:
                meta[key.lower()] = ""
        return {"file": os.path.basename(self.path), "size_bytes": a.filesize, "articles": a.article_count,
                "full_text_search": bool(self._searcher), "title_search": bool(self._suggester), **meta}

    # -- reading entries --
    def get(self, path):
        """(bytes, mimetype) for a path in the file, following redirects. KeyError when it isn't there."""
        path = path.lstrip("/")
        with self._lock:
            entry = self.archive.get_entry_by_path(path)
            if entry.is_redirect:
                entry = entry.get_redirect_entry()
            item = entry.get_item()
            return bytes(item.content), item.mimetype, entry.path

    def title_of(self, path):
        with self._lock:
            try:
                entry = self.archive.get_entry_by_path(path)
                return entry.title
            except KeyError:
                return ""

    def _load_guide(self, path):
        content, mime, real_path = self.get(path)
        if "html" not in mime:
            raise KeyError(path)
        return guide_parse.parse_guide(content.decode("utf-8", "replace"), real_path)

    def guide(self, path):
        """A guide as plain data (see guide_parse). KeyError when the path isn't a guide in this file."""
        path = path.lstrip("/")
        if not guide_parse.is_guide_path(path):
            raise KeyError(path)
        return self._guide_cache(path)

    # -- search --
    def _paths(self, query, limit):
        seen, out = set(), []
        with self._lock:
            if self._suggester is not None:
                res = self._suggester.suggest(query).get_results(0, limit * 3)
                for r in res:
                    p = getattr(r, "path", r)
                    if p not in seen:
                        seen.add(p)
                        out.append(p)
            if self._searcher is not None:
                try:
                    res = self._searcher.search(Query().set_query(query)).get_results(0, limit * 3)
                    for r in res:
                        p = getattr(r, "path", r)       # libzim 4 gives result objects, 3 gives paths
                        if p not in seen:
                            seen.add(p)
                            out.append(p)
                except RuntimeError:
                    pass
        return out

    def search(self, query, limit=20, with_details=True):
        """Guides (and device pages) that match the query, best first."""
        query = " ".join(_WORD.findall(query or ""))[:200]
        if not query:
            return []
        words = [w.lower() for w in query.split()]
        guides, devices = [], []
        expanded = expand(query)
        if expanded != query:
            words += [w.lower() for w in expanded.split()]
        paths = self._paths(expanded, limit) if expanded != query else []
        paths += [p for p in self._paths(query, limit) if p not in paths]
        for p in paths:
            if guide_parse.is_guide_path(p):
                guides.append(p)
            elif p.startswith(DEVICE_PREFIX):
                devices.append(p)

        def title_score(p):
            t = (self.title_of(p) or p).lower()
            return -sum(1 for w in words if w in t)

        # keep the indexes' order but move results whose title has more of the words to the top
        order = {p: i for i, p in enumerate(guides)}
        guides.sort(key=lambda p: (title_score(p), order[p]))
        results = []
        for p in guides[:limit]:
            r = {"path": p, "kind": "teardown" if p.startswith("Teardown/") else "guide",
                 "title": self.title_of(p) or p.split("/")[1].replace("+", " "),
                 "ifixit_url": guide_parse.ifixit_url(p)}
            if with_details:
                try:
                    g = self.guide(p)
                    r.update({"difficulty": g["difficulty"], "time_required": g["time_required"],
                              "steps": len(g["steps"]), "image": g["image"],
                              "summary": (g["introduction"][:220] + "...") if len(g["introduction"]) > 220 else g["introduction"]})
                except Exception:
                    pass
            results.append(r)
        for p in devices[:max(3, limit // 4)]:
            results.append({"path": p, "kind": "device", "title": self.title_of(p) or p[len(DEVICE_PREFIX):]})
        return results
