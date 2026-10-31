# Praise and correction lines for Typing Coach.
# Lines live in plain text files (data/praise_en.txt, data/praise_hi.txt) so
# they can be edited without touching code.  {name} is replaced with the
# learner's name (with honorific when one is chosen in Settings).

import random

SECTIONS = (
    "praise",      # generic warm praise after correct work
    "streak",      # long error-free streak
    "correct1",    # first mistake - gentle, affectionate
    "correct2",    # repeated mistakes - light teasing
    "correct3",    # more mistakes - mild scold, still playful
    "correct4",    # many mistakes - funnier heavier scold, never insulting
    "end_pass",    # lesson or game passed
    "end_fail",    # not passed - encouraging, never harsh
)


class PraiseBook:
    def __init__(self, lines_by_section, name="", honorific=""):
        self._lines = lines_by_section
        self._name = name
        self._honorific = honorific
        self._left = {}
        self._rng = random.Random()

    def _address(self):
        n = self._name.strip()
        h = self._honorific.strip()
        return (n + " " + h).strip() if h else n

    def _fill(self, line):
        if "{name}" in line:
            addr = self._address()
            line = line.replace("{name}", addr if addr else "")
        return " ".join(line.split())

    def say(self, section):
        """Pick a line from a section without repeating until all are used."""
        pool = self._lines.get(section) or []
        if not pool:
            return ""
        left = self._left.get(section)
        if not left:
            left = list(range(len(pool)))
            self._rng.shuffle(left)
        idx = left.pop()
        self._left[section] = left
        return self._fill(pool[idx])

    def correction(self, mistakes_in_row):
        """Escalating correction line based on how many mistakes in a row."""
        if mistakes_in_row <= 1:
            tier = "correct1"
        elif mistakes_in_row == 2:
            tier = "correct2"
        elif mistakes_in_row == 3:
            tier = "correct3"
        else:
            tier = "correct4"
        return self.say(tier)


def parse_praise_text(text):
    sections = {}
    current = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            current = line[1:-1].strip()
            sections.setdefault(current, [])
        elif current:
            sections[current].append(line)
    return {k: v for k, v in sections.items() if k in SECTIONS and v}


def load_book(path, name="", honorific=""):
    with open(path, encoding="utf-8") as f:
        return PraiseBook(parse_praise_text(f.read()), name, honorific)
