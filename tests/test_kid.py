"""Tests for kid mode's hints (repairbench/kid.py)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from repairbench import kid  # noqa: E402


def step(*lines):
    out = []
    for ln in lines:
        level = len(ln) - len(ln.lstrip(">"))
        text = ln.lstrip(">")
        kind = ""
        if text.startswith("!"):
            kind, text = "caution", text[1:]
        out.append({"text": text, "level": level, "kind": kind})
    return {"lines": out, "images": []}


class ScrewCountTests(unittest.TestCase):
    def test_counts(self):
        cases = {
            "Remove the two Phillips screws from the back cover.": 2,
            "Remove the four 6.5 mm Torx T5 screws securing the board.": 4,
            "Remove the screw.": 1,
            "Remove the screws holding the plate.": 0,
            "One 6 mm screw": 1,
            "Remove 12 screws": 12,
            "Remove both screws": 2,
            "Remove the 3 mm screw": 1,
            "Reinstall the four screws": 0,
            "Do not remove the two screws": 0,
            "Use a Phillips screwdriver": 0,
        }
        for text, n in cases.items():
            self.assertEqual(kid.screws_in_step(step(text)), n, text)

    def test_sub_points_win(self):
        s = step("Remove the following screws:", ">Two 3.4 mm Phillips screws", ">One 6.1 mm screw")
        self.assertEqual(kid.screws_in_step(s), 3)


class HintTests(unittest.TestCase):
    def ids(self, cards):
        return [c["id"] for c in cards]

    def test_actions(self):
        h = kid.step_hints(step("Use an opening pick to pry up the panel.", "Disconnect the display cable."))
        self.assertEqual([a["id"] for a in h["actions"]][:2], ["pry", "unplug"])
        self.assertLessEqual(len(h["actions"]), 3)

    def test_grownup_cards(self):
        self.assertIn("battery", self.ids(kid.step_hints(step("Pry the battery off its adhesive."))["grownup"]))
        self.assertNotIn("battery", self.ids(kid.step_hints(step("The battery sits under this cover."))["grownup"]))
        self.assertIn("mains", self.ids(kid.step_hints(step("Remove the power supply."))["grownup"]))
        self.assertIn("charge", self.ids(kid.step_hints(step("Discharge the high-voltage capacitor."))["grownup"]))
        self.assertIn("heat", self.ids(kid.step_hints(step("Desolder the old joystick."))["grownup"]))
        self.assertIn("sharp", self.ids(kid.step_hints(step("Pick out the cracked glass."))["grownup"]))
        self.assertEqual(kid.step_hints(step("Remove the two screws."))["grownup"], [])

    def test_ifixit_cautions_shown(self):
        h = kid.step_hints(step("Lift the board.", "!Don't touch the coil."))
        self.assertEqual(h["careful"], ["Don't touch the coil."])

    def test_get_ready_cards(self):
        g = {"title": "Microwave Magnetron Replacement", "tools": [], "steps": [step("Remove the four screws.")]}
        a = kid.annotate(g)
        self.assertEqual(self.ids(a["ready"]), ["charge"])
        self.assertEqual(a["screws_total"], 4)
        g = {"title": "PS5 Controller Joystick", "tools": ["Soldering Iron"], "steps": [step("Pry the battery out.")]}
        ready = kid.annotate(g)["ready"]
        self.assertEqual(self.ids(ready), ["heads-up"])
        self.assertIn("a battery and heat", ready[0]["text"])
        self.assertEqual(kid.annotate({"title": "Toaster Element", "steps": []})["ready"][0]["id"], "mains")
        self.assertEqual(kid.annotate({"title": "Keyboard Keycap", "steps": [step("Pull off the key.")]})["ready"], [])


if __name__ == "__main__":
    unittest.main()
