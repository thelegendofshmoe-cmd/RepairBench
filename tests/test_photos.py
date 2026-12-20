"""Checks on the guide page's photo styles and zoom view (front end, read as text)."""
import os
import re
import unittest

STATIC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "repairbench", "static")


def read(name):
    with open(os.path.join(STATIC, name), encoding="utf-8") as f:
        return f.read()


def rules(css, selector):
    """The bodies of every CSS rule whose selector list is exactly `selector`."""
    return [m.group(1) for m in re.finditer(r"(?:^|\})\s*" + re.escape(selector) + r"\s*\{([^}]*)\}", css, re.M)]


class PhotoSizeTests(unittest.TestCase):
    """Step photos must never be stretched past their real size (the offline copies are small and go blurry)."""

    def assertNotStretched(self, css, selector):
        bodies = rules(css, selector)
        self.assertTrue(bodies, selector + " not found")
        for body in bodies:
            self.assertNotRegex(body, r"(?<![-\w])width:\s*100%", selector)
            self.assertNotRegex(body, r"object-fit:\s*(contain|cover|fill)", selector)

    def test_guide_photos(self):
        css = read("style.css")
        self.assertNotStretched(css, ".step .photos img.main")
        self.assertNotStretched(css, ".one-step .step .photos img.main")
        self.assertIn("max-width:100%", rules(css, ".step .photos img.main")[0])

    def test_kid_photos(self):
        css = read("kid.css")
        for sel in (".kid .k-photo img", ".kid .k-photo .k-now", ".kid .k-cover"):
            self.assertNotStretched(css, sel)
        self.assertIn("scale-down", rules(css, ".kid .k-photo .k-before")[0])   # the fading photo never grows either


class ZoomTests(unittest.TestCase):
    def test_zoom_view_is_wired_up(self):
        html = read("guide.html")
        self.assertIn('<script src="/static/zoom.js"></script>', html)
        self.assertLess(html.index("zoom.js"), html.index("kid.js"))          # kid mode uses it
        self.assertIn('class="zclose"', html)
        self.assertIn("Zoom.open(", html)
        self.assertIn("Zoom.open(", read("kid.js"))
        js = read("zoom.js")
        for bit in ("pointerdown", "wheel", "Escape", "return {open, close, isOpen}"):
            self.assertIn(bit, js)

    def test_swipe_waits_while_zoomed(self):
        # a pinch or drag on a zoomed photo must not also flip to another step
        self.assertIn("Zoom.isOpen()", read("guide.html"))
        self.assertIn("Zoom.isOpen()", read("kid.js"))


if __name__ == "__main__":
    unittest.main()
