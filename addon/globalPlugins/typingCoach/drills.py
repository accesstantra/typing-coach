"""Typing-drill generation and checking for Learn Typing and games.

Pure logic, no wx and no NVDA imports, so the core test suite covers it.
A drill is an expected string the learner types; the checker compares each
new committed character and reports correct/wrong events plus accuracy.
"""

import random

ROWS = [
    "`1234567890-=",
    "qwertyuiop[]\\",
    "asdfghjkl;'",
    "zxcvbnm,./",
]

# finger: little, ring, middle, index; hand: left/right
FINGERS = {}
for ch in "`1qaz":
    FINGERS[ch] = ("little", "left")
for ch in "2wsx":
    FINGERS[ch] = ("ring", "left")
for ch in "3edc":
    FINGERS[ch] = ("middle", "left")
for ch in "45rtfgvb":
    FINGERS[ch] = ("index", "left")
for ch in "67yuhjnm":
    FINGERS[ch] = ("index", "right")
for ch in "8ik,":
    FINGERS[ch] = ("middle", "right")
for ch in "9ol.":
    FINGERS[ch] = ("ring", "right")
for ch in "0p;/-=[]'\\":
    FINGERS[ch] = ("little", "right")


def key_info(ch):
    """(row index, column index, finger, hand) for a base QWERTY character."""
    c = ch.lower()
    for row, keys in enumerate(ROWS):
        if c in keys:
            finger, hand = FINGERS.get(c, ("index", "right"))
            return row, keys.index(c), finger, hand
    return None


KEY_NAMES = {
    " ": "space",
    ";": "semicolon",
    ",": "comma",
    ".": "full stop",
    "/": "slash",
    "\\": "backslash",
    "'": "apostrophe",
    "[": "open bracket",
    "]": "close bracket",
    "-": "dash",
    "=": "equals",
    "`": "backtick",
    "!": "exclamation mark",
    "?": "question mark",
    ":": "colon",
}


def say_key(ch):
    """Spoken name of one key. Never contains a punctuation character, so
    nothing can be read aloud as 'comma' or 'full stop' by accident."""
    if not ch:
        return ""
    if len(ch) == 1 and ch.isascii() and ch.isdigit():
        return (
            "number "
            + (
                "zero",
                "one",
                "two",
                "three",
                "four",
                "five",
                "six",
                "seven",
                "eight",
                "nine",
            )[int(ch)]
        )
    if ch in KEY_NAMES:
        return KEY_NAMES[ch]
    if len(ch) == 1 and ch.isascii() and ch.isalpha():
        return ch.upper()
    return ch


def position_hint(ch):
    """Spoken position such as 'left of G home row right index finger'.
    Punctuation-free: every part is spoken aloud during lessons."""
    info = key_info(ch)
    if not info:
        return ""
    row, col, finger, hand = info
    keys = ROWS[row]
    parts = []
    if col:
        parts.append("right of " + say_key(keys[col - 1]))
    if col < len(keys) - 1:
        parts.append("left of " + say_key(keys[col + 1]))
    row_name = ("number row", "upper row", "home row", "lower row")[row]
    place = " ".join(parts + [row_name]) if parts else row_name
    return place + " " + hand + " " + finger + " finger"


def relative_hint(target, learned, keymap=None):
    """'U is above J' style hint: the target key described against a key
    the learner already knows. Same column (above/below) wins, then same
    row (left of/right of). `keymap` maps an akshara to its base keyboard
    character for non-English targets; spoken names still name the target
    itself. Punctuation-free; "" when no anchor is available."""

    def base(ch):
        if keymap and ch in keymap:
            return keymap[ch]
        return ch

    t = base(target)
    ti = key_info(t)
    if not ti:
        return ""
    trow, tcol = ti[0], ti[1]
    name_self = hindi_char_name(target) if keymap else say_key(target)
    # the shifted form of a known key: say so instead of a position
    for c in learned:
        b = base(c)
        if key_info(b) and b.lower() == t.lower() and c != target:
            other = hindi_char_name(c) if keymap else say_key(c)
            return "%s is Shift plus %s" % (name_self, other)
    anchors = {}
    for c in learned:
        b = base(c)
        info = key_info(b)
        if info and b.lower() != t.lower():
            anchors[b.lower()] = (info[0], info[1], c)
    if not anchors:
        return ""
    best = None
    for b, (row, col, orig) in anchors.items():
        if col == tcol and row != trow:
            dist = abs(row - trow)
            if best is None or dist < best[0]:
                best = (dist, "above" if row > trow else "below", orig)
    if best is None:
        for b, (row, col, orig) in anchors.items():
            if row == trow:
                dist = abs(col - tcol)
                if best is None or dist < best[0]:
                    best = (dist, "right of" if col < tcol else "left of", orig)
    if best is None:
        return ""
    name = hindi_char_name(target) if keymap else say_key(target)
    anchor_name = hindi_char_name(best[2]) if keymap else say_key(best[2])
    return "%s is %s %s" % (name, best[1], anchor_name)


# Hindi independent vowels (swar) and their signs (matra). Used to explain
# the classic mistake of typing the matra when the swar was asked for.
SWAR_NAMES = {
    "\u0905": "\u0905",
    "\u0906": "\u0906",
    "\u0907": "\u091b\u094b\u091f\u0940 \u0907",
    "\u0908": "\u092c\u0921\u093c\u0940 \u0908",
    "\u0909": "\u091b\u094b\u091f\u093e \u0909",
    "\u090a": "\u092c\u0921\u093c\u093e \u090a",
    "\u090f": "\u090f",
    "\u0910": "\u0910",
    "\u0913": "\u0913",
    "\u0914": "\u0914",
    "\u090b": "\u090b",
}
MATRA_TO_SWAR = {
    "\u093e": "\u0906",
    "\u093f": "\u0907",
    "\u0940": "\u0908",
    "\u0941": "\u0909",
    "\u0942": "\u090a",
    "\u0947": "\u090f",
    "\u0948": "\u0910",
    "\u094b": "\u0913",
    "\u094c": "\u0914",
    "\u0943": "\u090b",
}
SWAR_TO_MATRA = dict((v, k) for k, v in MATRA_TO_SWAR.items())


def matra_swar_message(typed, expected):
    """Hindi hint when the learner types a matra for an independent vowel
    (swar) or the other way round. Punctuation-free Devanagari.
    Returns None when the pair is not a matra/swar mix-up."""
    if expected in SWAR_NAMES and typed in MATRA_TO_SWAR:
        return (
            "\u0906\u092a\u0928\u0947 "
            + SWAR_NAMES[MATRA_TO_SWAR[typed]]
            .replace("\u091b\u094b\u091f\u093e", "\u091b\u094b\u091f\u0940")
            .replace("\u092c\u0921\u093c\u093e", "\u092c\u0921\u093c\u0940")
            + " \u0915\u0940 \u092e\u093e\u0924\u094d\u0930\u093e \u0932\u093f\u0916\u0940 \u0939\u0948\u0964 "
            + "\u0906\u092a\u0915\u094b \u0938\u094d\u0935\u0930 \u0935\u093e\u0932\u093e "
            + SWAR_NAMES[expected]
            + " \u0932\u093f\u0916\u0928\u093e \u0939\u0948\u0964"
        )
    if expected in MATRA_TO_SWAR and typed in SWAR_NAMES:
        return (
            "\u0906\u092a\u0928\u0947 \u0938\u094d\u0935\u0930 \u0935\u093e\u0932\u093e "
            + SWAR_NAMES[typed]
            + " \u0932\u093f\u0916\u093e \u0939\u0948\u0964 "
            + "\u0906\u092a\u0915\u094b "
            + SWAR_NAMES[MATRA_TO_SWAR[expected]]
            .replace("\u091b\u094b\u091f\u093e", "\u091b\u094b\u091f\u0940")
            .replace("\u092c\u0921\u093c\u093e", "\u092c\u0921\u093c\u0940")
            + " \u0915\u0940 \u092e\u093e\u0924\u094d\u0930\u093e \u0932\u093f\u0916\u0928\u0940 \u0939\u0948\u0964"
        )
    return None


def shift_for(ch):
    """Which Shift to hold for a capital/symbol: opposite hand."""
    info = key_info(ch)
    if not info:
        return None
    hand = info[3]
    return "left Shift" if hand == "right" else "right Shift"


def make_rng():
    return random.Random()


def _space_every(text, n):
    """Group characters into space-separated chunks of n."""
    return " ".join(text[i : i + n] for i in range(0, len(text), n))


def pairs(keys, count, rng, group=4):
    """JFJF JFJF style: alternating pairs in small groups."""
    out = []
    for _ in range(count):
        k = rng.choice(keys)
        partner = rng.choice([x for x in keys if x != k] or keys)
        out.append((k + partner) * max(1, group // 2))
    return " ".join(out)


def key_groups(keys, count, rng, size=3):
    """Random groups of size letters from keys, no immediate repeats."""
    out = []
    for _ in range(count):
        g = []
        while len(g) < size:
            k = rng.choice(keys)
            if not g or g[-1] != k:
                g.append(k)
        out.append("".join(g))
    return " ".join(out)


def runs(sequence, rng):
    """Full ordered runs of a row, forward and backward, spaced in fours."""
    fwd = _space_every(sequence, 4)
    back = _space_every(sequence[::-1], 4)
    return rng.choice([fwd, back, fwd + " " + back])


def words_from(pool, letters, count, rng, allow_space=False):
    """Pick words whose characters all belong to letters."""
    allowed = set(letters)
    choices = [w for w in pool if w and set(w.lower()) <= allowed]
    if not choices:
        return ""
    rng.shuffle(choices)
    return " ".join(choices[:count])


def sentences_from(pool, letters, count, rng):
    allowed = set(letters)
    choices = [s for s in pool if set(s.lower()) <= allowed]
    rng.shuffle(choices)
    return " ".join(choices[:count])


class Drill:
    """One drill round: expected text plus live checking state."""

    def __init__(self, expected):
        self.expected = expected
        self.pos = 0
        self.errors = 0
        self.first_try_errors = set()
        self.consecutive_wrong = 0
        self.wrong_tail = 0
        self.done = False

    def remaining(self):
        return self.expected[self.pos :]

    def next_char(self):
        return self.expected[self.pos] if self.pos < len(self.expected) else ""

    def feed(self, text):
        """Feed newly committed characters. Returns a list of events:
        ("correct", char), ("wrong", typed, expected), ("done",)."""
        events = []
        for ch in text:
            if self.done:
                break
            want = self.next_char()
            if ch == want:
                self.pos += 1
                events.append(("correct", ch))
                self.consecutive_wrong = 0
            else:
                self.errors += 1
                self.consecutive_wrong += 1
                self.wrong_tail += 1
                self.first_try_errors.add(self.pos)
                events.append(("wrong", ch, want))
            if self.pos >= len(self.expected):
                self.done = True
                events.append(("done",))
        return events

    def backspace(self):
        """Rewind one character: first the wrong tail (chars that never
        advanced the position), then already-correct characters."""
        if self.done:
            self.done = False
        if self.wrong_tail:
            self.wrong_tail -= 1
        elif self.pos > 0:
            self.pos -= 1
            self.first_try_errors.discard(self.pos)
        self.consecutive_wrong = 0

    def accuracy(self):
        total = len(self.expected)
        if not total:
            return 1.0
        return max(0.0, (total - len(self.first_try_errors)) / total)

    def passed(self, mark=0.90):
        return self.done and self.accuracy() >= mark


def caps_groups(keys, count, rng, size=3):
    """Letter groups with random capitals, for Shift practice."""
    out = []
    for _ in range(count):
        g = []
        while len(g) < size:
            k = rng.choice(keys)
            if rng.random() < 0.4:
                k = k.upper()
            if not g or g[-1].lower() != k.lower():
                g.append(k)
        out.append("".join(g))
    return " ".join(out)


def unit_groups(units, count, rng, size=2):
    """Groups sampled from ready-made units (Hindi syllables/chars)."""
    out = []
    for _ in range(count):
        g = [rng.choice(units) for _ in range(size)]
        out.append(" ".join(g))
    return "  ".join(out)


def ordered_run(units, rng):
    """The full unit list in order, then shuffled once."""
    seq = list(units)
    first = " ".join(seq)
    rng.shuffle(seq)
    return first + "  " + " ".join(seq)


def build_drill(lesson, spec, rng, pool=None):
    """Build one drill round from one gen spec, e.g. ("pairs", 6)."""
    spec = list(spec or [])
    if not spec:
        return ""
    kind = spec.pop(0)
    args = spec
    letters = lesson.get("letters", "")
    if kind == "pairs":
        return pairs(letters.replace(" ", ""), args[0], rng)
    if kind == "groups":
        return key_groups(letters.replace(" ", ""), args[0], rng, args[1])
    if kind == "runs":
        return runs(letters.replace(" ", ""), rng)
    if kind == "caps":
        return caps_groups(letters.replace(" ", ""), args[0], rng)
    if kind == "pool":
        return words_from(
            pool if pool is not None else lesson.get("words") or _easy_words(),
            letters + " ",
            args[0],
            rng,
        )
    if kind == "words":
        return " ".join(rng.sample(lesson["words"], min(args[0], len(lesson["words"]))))
    if kind == "sentences":
        return " ".join(
            rng.sample(lesson["sentences"], min(args[0], len(lesson["sentences"])))
        )
    if kind == "units":
        return unit_groups(
            lesson["units"], args[0], rng, args[1] if len(args) > 1 else 2
        )
    if kind == "ordered":
        return ordered_run(lesson["units"], rng)
    return ""


_EASY_CACHE = None


def _easy_words():
    """Fallback word pool: the shipped easy English list."""
    global _EASY_CACHE
    if _EASY_CACHE is None:
        import os

        path = os.path.join(
            os.path.dirname(__file__), "data", "spelling", "en", "level_easy.txt"
        )
        words = []
        try:
            with open(path, encoding="utf-8") as f:
                words = [w.strip() for w in f if w.strip() and not w.startswith("#")]
        except OSError:
            words = []
        _EASY_CACHE = words
    return _EASY_CACHE


def current_word(expected, pos):
    """The whole word being typed at pos (spaces are the boundaries)."""
    end = expected.find(" ", pos)
    if end == -1:
        end = len(expected)
    start = expected.rfind(" ", 0, pos) + 1
    return expected[start:end]


def word_remainder(expected, pos):
    """The not-yet-typed rest of the current word from pos."""
    end = expected.find(" ", pos)
    if end == -1:
        end = len(expected)
    return expected[pos:end]


def hindi_char_name(ch):
    """Plain Hindi name of one Devanagari character, punctuation-free."""
    if ch in SWAR_NAMES:
        # "स्वर आ" fuses into "स्वरा" in TTS; "स्वर वाला आ" stays distinct.
        return "\u0938\u094d\u0935\u0930 \u0935\u093e\u0932\u093e " + SWAR_NAMES[ch]
    if ch in MATRA_TO_SWAR:
        return (
            SWAR_NAMES[MATRA_TO_SWAR[ch]]
            .replace("छोटा", "छोटी")
            .replace("बड़ा", "बड़ी")
            + " \u0915\u0940 \u092e\u093e\u0924\u094d\u0930\u093e"
        )
    if ch == "\u094d":
        return "\u0939\u0932\u0902\u0924"
    if ch == "\u0902":
        return "\u0905\u0928\u0941\u0938\u094d\u0935\u093e\u0930"
    if ch == "\u0901":
        return "\u091a\u0902\u0926\u094d\u0930\u092c\u093f\u0902\u0926\u0941"
    if ch == "\u0903":
        return "\u0935\u093f\u0938\u0930\u094d\u0917"
    if ch == "\u093c":
        return "\u0928\u0941\u0915\u094d\u0924\u093e"
    if ch == "\u0936":
        return "\u0936\u0947\u0930 \u0935\u093e\u0932\u093e \u0936"
    if ch == "\u0937":
        return "\u0937\u091f\u094d\u0915\u094b\u0923 \u0935\u093e\u0932\u093e \u0937"
    if ch == "\u0938":
        return "\u0938\u0930\u094d\u092a \u0935\u093e\u0932\u093e \u0938"
    if ch == " ":
        return "space"
    if ch == "\u0964":
        return "\u092a\u0942\u0930\u094d\u0923 \u0935\u093f\u0930\u093e\u092e"
    if ch in ",.;:!?":
        return say_key(ch)
    return ch


def hindi_prompt(unit):
    """Short initial prompt, with explicit names for signs and vowels."""
    if len(unit) == 1:
        return hindi_char_name(unit) + " लिखो"
    if unit == "अः":
        return "स्वर अ और विसर्ग लिखो"
    return unit + " लिखो"


def hindi_explanation(unit):
    """Error-only decomposition. No punctuation read by the synthesizer."""
    if not unit:
        return ""
    names = [hindi_char_name(ch) for ch in unit]
    if len(unit) == 1:
        return names[0] + " लिखो"
    return " और ".join(names) + ", " + unit + " लिखो"


def wrong_char_message(typed, expected, lang):
    """Name the wrong key then the right one, in plain words.
    Hindi: 'halant nahi aa likho' style. English: 'Not h type a'."""
    if lang == "hi":
        msg = matra_swar_message(typed, expected)
        if msg:
            return msg
        right = hindi_char_name(expected)
        return (
            hindi_char_name(typed)
            + " \u0928\u0939\u0940\u0902 "
            + right
            + " \u0932\u093f\u0916\u094b"
        )
    return "Not " + say_key(typed) + " type " + say_key(expected)
