"""Builds a tiny offline file shaped like Kiwix's iFixit file, for the tests (needs libzim)."""
from libzim.writer import Creator, Hint, Item, StringProvider

PNG = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
       b"\x00\x00\x00\rIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82")


def guide_html(title, time, difficulty, tools, parts, steps, intro="", conclusion=""):
    tool_li = "".join(f'<li itemprop="supply"><div class="flex"><div class="flex-1"><a href="../../Item/{t.replace(" ", "_")}" class="text-gray-800">\n {t} </a></div></div></li>' for t in tools)
    part_li = "".join(f'<li><div><a href="../../Item/{p.replace(" ", "_")}">{p}</a></div></li>' for p in parts)
    step_html = ""
    for n, (lines, imgs) in enumerate(steps, 1):
        thumbs = ""
        if len(imgs) > 1:
            thumbs = '<div class="row step-thumbnails">' + "".join(
                f'<div class="column step-thumbnail"><div class="step-thumbnail-inner"><img class="stepImage js-step-main-image js-step-thumbnail fluid medium" src="../../{i}"></div></div>' for i in imgs) + "</div>"
        main = f'<img id="step{n}-mainImage" class="stepImage js-step-main-image hasMenu fluid medium visible" src="../../{imgs[0]}">' if imgs else ""
        li = "".join(
            f'<li class="level-{lv}{(" bullet-line-icon-" + kind) if kind else ""}"><div class="bullet"><svg><path d="M0"/></svg></div><p>{txt}</p><div class="clearer"></div></li>'
            for (txt, lv, kind) in lines)
        step_html += (f'<li id="s{n}0" class="step step-wrapper js-step"><div class="actionbar-portal"></div><div class="step">'
                      f'<div class="row"><div class="column four-fifths"><h2 class="step-title"><a href="#s1"><strong class="stepValue">Step {n}</strong></a></h2></div></div>'
                      f'<div class="row step-container"><div class="column stepMedia">{main}</div><div class="column step-content">{thumbs}'
                      f'<div class="row step-lines-container"><ul class="step-lines">{li}</ul></div></div></div>'
                      f'<div class="js-comment-container"><button>Add a comment</button></div></div></li>')
    return f"""<!DOCTYPE html><html><head><title>{title}</title><link href="../../assets/x.css" rel="stylesheet"></head><body>
<div id="page"><div id="guide-intro" class="component-GuideTopComponent guide-top">
<div class="guide-top-header"><a data-guide-image href="../../images/cover.png"><img src="../../images/cover.png" width="120"></a>
<div class="flex-1"><h1 class="guide-title text-2xl">
  {title}
</h1><div class="guide-author-section"><img src="../../images/author.png"><a class="guide-author">Someone</a></div></div></div>
<div class="flags-list"><div class="flex" title="Time required"><svg></svg><span class="sr-only">Time Required:</span><span class="guide-time-required">{time}</span></div>
<div class="flex guide-difficulty guide-difficulty-moderate" title="Difficulty rating: {difficulty}"><svg></svg><span class="sr-only">Difficulty:</span>
 {difficulty}
</div></div>
<div class="introduction-container prose-wiki"><h2>Introduction</h2><div data-guide-introduction class="x"><p>{intro}</p></div></div>
<div class="guide-products-panel"><h3 data-guide-listed="parts">Parts</h3><ul data-guide-listed="parts" class="item-list-parts flex">{part_li}</ul>
<h3 data-guide-listed="tools">Tools</h3><ul data-guide-listed="tools" class="item-list-tools flex">{tool_li}</ul></div></div>
<ol id="steps-container" class="steps-container container"><section>{step_html}</section></ol>
<div id="conclusion"><div class="conclusionText"><p>{conclusion}</p></div></div></div></body></html>"""


class _Item(Item):
    def __init__(self, path, title, mimetype, content, front=True):
        super().__init__()
        self._p, self._t, self._m, self._c, self._f = path, title, mimetype, content, front

    def get_path(self):
        return self._p

    def get_title(self):
        return self._t

    def get_mimetype(self):
        return self._m

    def get_contentprovider(self):
        return StringProvider(self._c)

    def get_hints(self):
        return {Hint.FRONT_ARTICLE: self._f, Hint.COMPRESS: self._m.startswith("text")}


GUIDES = [
    ("Guide/PlayStation+5+DualSense+Controller+Joystick+Replacement/150000",
     "PlayStation 5 DualSense Controller Joystick Replacement", "1 - 2 hours", "Difficult",
     ["Phillips #00 Screwdriver", "Spudger", "Soldering Iron"], ["DualSense Joystick"],
     [([("Remove the two Phillips screws from the back cover.", 0, ""), ("They are 6.5 mm long.", 1, "")], ["images/s1a.png", "images/s1b.png"]),
      ([("Pry the shell apart with the spudger, starting at the grips.", 0, ""),
        ("Unplug the battery before you go on.", 0, "caution")], ["images/s2.png"]),
      ([("Desolder the joystick module and lift it out.", 0, "")], [])],
     "Replace a drifting stick on the PS5 controller.", "Reassemble in reverse order."),
    ("Guide/PlayStation+5+DualSense+Controller+Battery+Replacement/150001",
     "PlayStation 5 DualSense Controller Battery Replacement", "15 - 30 minutes", "Moderate",
     ["Spudger"], ["DualSense Battery"],
     [([("Open the controller and disconnect the ribbon cable.", 0, "")], ["images/s2.png"])],
     "Swap the battery.", ""),
    ("Teardown/Nintendo+Switch+Teardown/78000", "Nintendo Switch Teardown", "", "", [], [],
     [([("Take off the Joy-Cons.", 0, "")], ["images/s1a.png"])], "", ""),
]


def build(path):
    c = Creator(path).config_indexing(True, "eng")
    with c:
        c.set_mainpath("home")
        c.add_metadata("Title", "iFixit test")
        c.add_metadata("Language", "eng")
        c.add_metadata("Date", "2026-12-14")
        c.add_item(_Item("home", "iFixit", "text/html", "<html><body><h1>Home</h1></body></html>"))
        for (p, title, time, diff, tools, parts, steps, intro, concl) in GUIDES:
            c.add_item(_Item(p, title, "text/html", guide_html(title, time, diff, tools, parts, steps, intro, concl)))
        c.add_item(_Item("Device/PlayStation_5_DualSense_Controller", "PlayStation 5 DualSense Controller", "text/html",
                         '<html><body><h1>DualSense</h1><a href="../Guide/PlayStation+5+DualSense+Controller+Battery+Replacement/150001">Battery</a></body></html>'))
        for img in ("images/cover.png", "images/author.png", "images/s1a.png", "images/s1b.png", "images/s2.png"):
            c.add_item(_Item(img, "", "image/png", PNG, front=False))
        c.add_item(_Item("assets/x.css", "", "text/css", "body{}", front=False))
        c.add_redirection("Guide/-/150001", "", "Guide/PlayStation+5+DualSense+Controller+Battery+Replacement/150001", {})
    return path
