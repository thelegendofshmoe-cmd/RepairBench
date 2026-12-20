"""kid.py - extra hints for RepairBench's kid mode, worked out from a guide's own words.

For each step: what kind of action it is (for the little moving icons), about how many screws come out, and whether
it needs a grown-up (lithium batteries, wall power, stored charge, heat, sharp things). It only reads the guide's
text, so it can miss things or flag a step that turns out fine: the cards say "get a grown-up", they never hide a step.
Standard library only.
"""
import re

_NUM = {"a": 1, "an": 1, "one": 1, "the": 1, "single": 1, "two": 2, "both": 2, "pair": 2, "three": 3, "four": 4,
        "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
        "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "twenty": 20}

# (id, label, pattern). A step shows at most three, in this order.
ACTIONS = [
    ("unscrew", "Unscrew", r"\b(unscrew|screws?|torx|phillips|pentalobe|tri-?point|standoffs?|bolts?)\b"),
    ("pry", "Pry gently", r"\b(pry|prying|spudger|opening (pick|tool)|wedge|halberd|separate the|pop (it|the) )"),
    ("unplug", "Unplug", r"\b(disconnect|connectors?|unplug|ribbon cable|flex cable|zif|cable)\b"),
    ("peel", "Peel", r"\b(peel|adhesive|tape|glue|sticker)"),
    ("heat", "Warm it up", r"\b(heat|iopener|hair ?dryer|warm)"),
    ("solder", "Solder", r"\b(solder|desolder)"),
    ("lift", "Lift out", r"\b(lift|remove|take out|pull (out|off|away)|slide (out|off)|swing (open|up))"),
    ("clean", "Clean", r"\b(clean|isopropyl|alcohol|wipe|brush|dust)"),
    ("putback", "Put back", r"\b(reassembl|reinstall|re-?attach|put (it )?back|replace the|install the new)"),
]

# (id, label, message, step pattern)
GROWNUP = [
    ("charge", "Grown-up only",
     "Parts in here can hold a deadly charge even after unplugging. This step is for a grown-up only.",
     r"\b(capacitors?|microwave|magnetron|crt|flyback|high[- ]voltage)\b"),
    ("mains", "Wall power",
     "This part runs on wall power. Make sure it's unplugged, and have a grown-up check before touching it.",
     r"\b(power supply|psu|mains|outlet|wall socket|ac (power|adapter|cord|line)|power cord|line voltage|"
     r"1[12]0 ?v|2[234]0 ?v)\b"),
    ("battery", "Battery",
     "Lithium batteries can catch fire if they're bent, poked or pried hard. Get a grown-up for this one.",
     r"\b(lithium|li-?ion|li-?po|batter(y|ies))\b"),
    ("heat", "Hot tool",
     "This step uses heat. A grown-up should handle the hot tool.",
     r"\b((de)?solder(ing)?|heat gun|iopener|hot air|hair ?dryer|hot plate|heat(ed|ing)?|hot)\b"),
    ("sharp", "Sharp",
     "Picks, blades and glass can cut. Go slowly, with a grown-up next to you.",
     r"\b(blades?|razor|knife|x-?acto|scalpel|opening picks?|glass|shards?|shatter(ed)?|cracked|sharp)\b"),
]
_BATTERY_RISK = re.compile(r"\b(pry|prying|remov|adhesive|peel|bend|bent|punctur|lift|swell|swollen|pull|"
                           r"disconnect|unplug)", re.I)

# Devices that plug into the wall or hold a charge: a card on the "get ready" screen.
_WALL_DEVICE = re.compile(r"\b(tv|television|monitor|microwave|power supply|psu|refrigerator|fridge|freezer|washer|"
                          r"washing machine|dryer|dishwasher|oven|stove|range hood|toaster|coffee maker|espresso|"
                          r"kettle|blender|mixer|vacuum|air conditioner|space heater|heater|printer|amplifier|"
                          r"speaker|lamp|fan)\b", re.I)
_CHARGE_DEVICE = re.compile(r"\b(microwave|crt)\b", re.I)

_ACTIONS = [(i, label, re.compile(p, re.I)) for i, label, p in ACTIONS]
_GROWNUP = [(i, label, msg, re.compile(p, re.I)) for i, label, msg, p in GROWNUP]
# a count: a word like "two", or a whole number that isn't a size ("6 mm", "3.4 mm" and "T5" aren't counts)
_COUNT = (r"(?:(?<![\w.])\d{1,2}(?![\w.])(?!\s*(?:(?:mm|cm|in|inch)\b|\"|\u2033))|\b(?:" + "|".join(_NUM) + r")\b)")
_SCREW_COUNT = re.compile("(" + _COUNT + r")\s+(?:(?!" + _COUNT + r")\S+\s+){0,5}?(screws?)\b", re.I)
_NOT_OUT = re.compile(r"\b(don'?t|do not|never|reassembl|reinstall|tighten|replace the|put back|re-?attach)", re.I)


def _screws_in(text):
    if _NOT_OUT.search(text):
        return 0
    n = 0
    for m in _SCREW_COUNT.finditer(text):
        w, noun = m.group(1).lower(), m.group(2).lower()
        if w in ("a", "an", "the") and noun == "screws":
            continue                    # "the screws": how many isn't said
        n += int(w) if w.isdigit() else _NUM[w]
    return min(n, 40)


def screws_in_step(step):
    """About how many screws a step takes out. Sub-points that list screws win over the main line."""
    lines = step.get("lines") or []
    sub = sum(_screws_in(ln["text"]) for ln in lines if ln.get("level"))
    if sub:
        return sub
    return sum(_screws_in(ln["text"]) for ln in lines if not ln.get("level"))


def step_hints(step):
    text = " ".join(ln.get("text", "") for ln in step.get("lines") or [])
    actions = []
    for i, label, rx in _ACTIONS:
        if rx.search(text) and len(actions) < 3:
            actions.append({"id": i, "label": label})
    grownup = []
    for i, label, msg, rx in _GROWNUP:
        if rx.search(text) and (i != "battery" or _BATTERY_RISK.search(text)):
            grownup.append({"id": i, "label": label, "text": msg})
    # iFixit's own cautions and warnings always count as a "be careful" card
    careful = [ln["text"] for ln in step.get("lines") or [] if ln.get("kind") in ("caution", "warning") and ln.get("text")]
    return {"actions": actions, "screws": screws_in_step(step), "grownup": grownup, "careful": careful}


def annotate(guide):
    """-> {"steps": [hints per step], "ready": [cards for the get-ready screen], "screws_total": n}"""
    steps = [step_hints(s) for s in guide.get("steps") or []]
    title = guide.get("title") or ""
    ready = []
    if _CHARGE_DEVICE.search(title):
        ready.append({"id": "charge", "label": "Grown-up only",
                      "text": "This kind of device can hold a deadly charge even unplugged. A grown-up should do "
                              "the inside steps."})
    elif _WALL_DEVICE.search(title):
        ready.append({"id": "mains", "label": "Wall power",
                      "text": "This plugs into the wall. Unplug it before you start, and have a grown-up check."})
    flagged = {c["id"] for s in steps for c in s["grownup"]}
    tools = " ".join(guide.get("tools") or [])
    for i, label, msg, rx in _GROWNUP:
        if i in ("heat", "sharp") and rx.search(tools):
            flagged.add(i)              # a soldering iron or a blade in the tools list
    flagged = sorted(flagged - {c["id"] for c in ready}, key=lambda f: [c[0] for c in GROWNUP].index(f))
    if flagged:
        names = {"charge": "stored charge", "mains": "wall power", "battery": "a battery", "heat": "heat",
                 "sharp": "sharp things"}
        ready.append({"id": "heads-up", "label": "Heads-up",
                      "text": "Some steps have " + _join([names[f] for f in flagged]) + ". They're marked with a "
                              "grown-up card when you get there."})
    return {"steps": steps, "ready": ready, "screws_total": sum(s["screws"] for s in steps)}


def _join(items):
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]
