"""Read-only spelling help, dictation speech expansion and Practice mistake tracking."""

import unicodedata
from .engine import canonical, words

SIGN_NAMES = {
    "ा": "आ की मात्रा",
    "ि": "छोटी इ की मात्रा",
    "ी": "बड़ी ई की मात्रा",
    "ु": "छोटे उ की मात्रा",
    "ू": "बड़े ऊ की मात्रा",
    "ृ": "ऋ की मात्रा",
    "ॄ": "दीर्घ ऋ की मात्रा",
    "ॢ": "लृ की मात्रा",
    "ॣ": "दीर्घ लृ की मात्रा",
    "े": "ए की मात्रा",
    "ै": "ऐ की मात्रा",
    "ो": "ओ की मात्रा",
    "ौ": "औ की मात्रा",
    "ॅ": "चंद्र ए की मात्रा",
    "ॉ": "चंद्र ओ की मात्रा",
    "ॆ": "छोटे ए की मात्रा",
    "ॊ": "छोटे ओ की मात्रा",
    "ं": "अनुस्वार",
    "ँ": "चंद्रबिंदु",
    "ः": "विसर्ग",
    "्": "हलंत",
    "़": "नुक्ता",
    "ऽ": "अवग्रह",
    "।": "पूर्ण विराम",
    "॥": "दोहरा दंड",
    " ": "space",
    "\n": "new line",
    "\t": "tab",
    "‌": "zero width non joiner",
    "‍": "zero width joiner",
}
VOWELS = set("अआइईउऊऋॠऌॡऍऎएऐऑऒओऔ")
# Short contrast descriptors approved for the three sibilants (Alt+S and Alt+L).
HINDI_DESCRIPTORS = {
    "श": "तालव्य श",
    "ष": "मूर्धन्य ष",
    "स": "दंत स",
}
# Example words used by detailed spelling (Alt+;) and escalated Practice hints.
HINDI_EXAMPLES = {
    "क": "कबूतर",
    "ख": "खरगोश",
    "ग": "गाय",
    "घ": "घोड़ा",
    "च": "चिड़िया",
    "छ": "छतरी",
    "ज": "जहाज",
    "झ": "झंडा",
    "ट": "टमाटर",
    "ठ": "ठंडा",
    "ड": "डमरू",
    "ढ": "ढोल",
    "त": "तितली",
    "थ": "थाली",
    "द": "दीपक",
    "ध": "धनुष",
    "न": "नाव",
    "प": "पतंग",
    "फ": "फूल",
    "ब": "बकरी",
    "भ": "भालू",
    "म": "मछली",
    "य": "यात्रा",
    "र": "रथ",
    "ल": "लता",
    "व": "वन",
    "श": "शेर",
    "ष": "षट्कोण",
    "स": "सर्प",
    "ह": "हाथी",
}
NATO = {
    "a": "Alpha",
    "b": "Bravo",
    "c": "Charlie",
    "d": "Delta",
    "e": "Echo",
    "f": "Foxtrot",
    "g": "Golf",
    "h": "Hotel",
    "i": "India",
    "j": "Juliett",
    "k": "Kilo",
    "l": "Lima",
    "m": "Mike",
    "n": "November",
    "o": "Oscar",
    "p": "Papa",
    "q": "Quebec",
    "r": "Romeo",
    "s": "Sierra",
    "t": "Tango",
    "u": "Uniform",
    "v": "Victor",
    "w": "Whiskey",
    "x": "X-ray",
    "y": "Yankee",
    "z": "Zulu",
}
SYMBOL_NAMES = {
    ".": "full stop",
    ",": "comma",
    "?": "question mark",
    "!": "exclamation mark",
    ":": "colon",
    ";": "semicolon",
    "-": "dash",
    "‐": "dash",
    "‑": "dash",
    "–": "en dash",
    "—": "em dash",
    "_": "underscore",
    "'": "apostrophe",
    "’": "apostrophe",
    "‘": "left single quote",
    '"': "quotation mark",
    "“": "left double quote",
    "”": "right double quote",
    "(": "bracket open",
    ")": "bracket close",
    "[": "square bracket open",
    "]": "square bracket close",
    "{": "curly bracket open",
    "}": "curly bracket close",
    "/": "slash",
    "\\": "backslash",
    "@": "at sign",
    "#": "hash sign",
    "&": "ampersand",
    "*": "star",
    "+": "plus sign",
    "=": "equals sign",
    "<": "less than",
    ">": "greater than",
    "%": "percent sign",
    "$": "dollar sign",
    "₹": "rupee sign",
    "€": "euro sign",
    "£": "pound sign",
    "^": "caret",
    "~": "tilde",
    "`": "grave accent",
    "|": "vertical bar",
    "…": "ellipsis",
    "•": "bullet",
    "°": "degree sign",
    "©": "copyright sign",
    "®": "registered sign",
    "™": "trademark sign",
}
# Old table name kept for compatibility with earlier imports/tests.
PUNCTUATION_NAMES = SYMBOL_NAMES


def spelling_text(text):
    """Expand canonical nukta forms for speech, without changing answer text."""
    return "".join(
        unicodedata.normalize("NFD", c) if "ऀ" <= c <= "ॿ" else c
        for c in canonical(text)
    )


def unit_name(char, detailed=False):
    """Spoken name for one logical character. English capitals are named."""
    if char in SIGN_NAMES:
        return SIGN_NAMES[char]
    if char in VOWELS:
        return "स्वर " + char
    if char in SYMBOL_NAMES:
        return SYMBOL_NAMES[char]
    if "a" <= char <= "z":
        return char + " for " + NATO[char] if detailed else char
    if "A" <= char <= "Z":
        base = "capital " + char
        return base + " for " + NATO[char.lower()] if detailed else base
    if char in HINDI_EXAMPLES:
        if detailed:
            name = HINDI_DESCRIPTORS.get(char, char)
            return name + " " + HINDI_EXAMPLES[char] + " वाला"
        return HINDI_DESCRIPTORS.get(char, char)
    return char


def spell_units(text, detailed=False):
    """(spoken text, spell-character flag) per logical unit."""
    units = []
    for c in spelling_text(text):
        name = unit_name(c, detailed)
        spell = (
            name == c
            and c not in SIGN_NAMES
            and c not in VOWELS
            and c not in SYMBOL_NAMES
        )
        units.append((name, spell))
    return units


def dictation_speech(text, capitals=False):
    """Expand punctuation to spoken names for chunk dictation. Text is unchanged.

    With capitals=True, capital letters are announced: a word with a single
    leading capital is spoken as "capital Word"; a word with more than one
    capital (all-caps or mixed case) is spelled with "capital" before each
    capital letter.
    """
    names = dict(SYMBOL_NAMES)
    names["।"] = SIGN_NAMES["।"]
    names["॥"] = SIGN_NAMES["॥"]

    def expand(word):
        return "".join(" " + names[c] + " " if c in names else c for c in word)

    out_words = []
    for word in canonical(text).split():
        if capitals:
            ups = [c for c in word if c.isalpha() and c.isupper()]
            if len(ups) == 1 and word[0].isupper():
                out_words.append("capital " + expand(word))
                continue
            if len(ups) > 1:
                parts = [
                    ("capital " + c) if (c.isalpha() and c.isupper()) else expand(c)
                    for c in word
                ]
                out_words.append(", ".join(p for p in parts if p.strip()))
                continue
        out_words.append(expand(word))
    return " ".join(" ".join(out_words).split())


# Spoken names for the live Devanagari diagnosis, in the author's phrasing.
DIAG_NAMES = {
    "ा": "आ की मात्रा",
    "ि": "छोटी इ की मात्रा",
    "ी": "बड़ी ई की मात्रा",
    "ु": "छोटी उ की मात्रा",
    "ू": "बड़ी ऊ की मात्रा",
    "ृ": "ऋ की मात्रा",
    "ॄ": "दीर्घ ऋ की मात्रा",
    "े": "ए की मात्रा",
    "ै": "ऐ की मात्रा",
    "ो": "ओ की मात्रा",
    "ौ": "औ की मात्रा",
    "ॅ": "चंद्र ए की मात्रा",
    "ॉ": "चंद्र ओ की मात्रा",
    "ं": "बिंदु",
    "ँ": "चंद्रबिंदु",
    "ः": "विसर्ग",
    "्": "हलंत",
    "़": "नुक़्ता",
    "ऽ": "अवग्रह",
    "।": "पूर्ण विराम",
    "॥": "दोहरा दंड",
    "इ": "छोटी इ",
    "ई": "बड़ी ई",
    "उ": "छोटा उ",
    "ऊ": "बड़ा ऊ",
}


def diag_name(char):
    """Spoken name for one character in the live Devanagari diagnosis."""
    if char == " ":
        return "स्पेस"
    if char in DIAG_NAMES:
        return DIAG_NAMES[char]
    if char in SIGN_NAMES:
        return SIGN_NAMES[char]
    if char in HINDI_DESCRIPTORS:
        return HINDI_DESCRIPTORS[char]
    if "A" <= char <= "Z":
        return "capital " + char
    return char


def premature_space(expected, text, hindi=False, detailed=False):
    """Message when Space was typed where another character was due.

    Covers a space pressed mid-word and an extra space where the next word
    is due. Returns None when the divergence is not a premature space.
    """
    target = spelling_text(" ".join(words(expected))) + " "
    # Raw typed text keeps repeated spaces; word-joining would hide an extra one.
    actual = spelling_text(text)
    pos = next((i for i, (a, b) in enumerate(zip(target, actual)) if a != b), None)
    if pos is None or pos >= len(actual) or actual[pos] != " " or pos >= len(target):
        return None
    if hindi:
        return "स्पेस नहीं स्पेस मिटाओ अभी " + diag_name(target[pos]) + " लिखो"
    return "Delete the space Type " + unit_name(target[pos], detailed)


class DevanagariCoach:
    """Immediate Hindi diagnosis of the first wrong committed character.

    Fires only on pure additions (the IME did not rewrite earlier text), so
    in-flight composition never causes a false alarm. First wrong character
    at a position: "X नहीं Y लिखो" Typing on past the mistake:
    one reminder to delete back to it. Deleting back re-arms.
    """

    def __init__(self):
        self.position = None
        self.warned = False

    def observe(self, expected, old, text):
        target = spelling_text(" ".join(words(expected))) + " "
        actual = spelling_text(" ".join(words(text)))
        if text and text[-1].isspace():
            actual += " "
        pos = next((i for i, (a, b) in enumerate(zip(target, actual)) if a != b), None)
        if pos is None and len(actual) > len(target):
            pos = len(target)
        if pos is None:
            self.__init__()
            return None, False
        if len(actual) <= pos:
            # Deleted back to the mistake: re-arm silently.
            self.__init__()
            return None, False
        if not (len(text) > len(old) and text.startswith(old)):
            # Not a pure addition (deletion or IME rewrite): stay silent.
            return None, False
        if self.position != pos:
            self.position, self.warned = pos, False
            typed = actual[pos]
            if pos >= len(target):
                return "आगे कुछ नहीं अतिरिक्त अक्षर मिटाओ", True
            return (
                diag_name(typed) + " नहीं " + diag_name(target[pos]) + " लिखो",
                True,
            )
        if not self.warned and len(actual) > pos + 1:
            self.warned = True
            return (
                "पहले गलती ठीक करो. "
                + str(len(actual) - pos)
                + " अक्षर पीछे से मिटाओ.",
                True,
            )
        return None, True


def remaining_word(expected, current_start, announced, typed, boundary=0):
    """Return (status, suffix) for Alt+L help, aligned to the current chunk.

    boundary is the number of complete typed words recorded when the current
    chunk was announced. Words before it (old errors, skipped words) are
    ignored. Tail alignment tolerates extra words typed for earlier chunks.
    Ambiguous alignments and unannounced words are refused, never guessed.
    """
    tokens = words(typed)
    separated = bool(typed and typed[-1].isspace())
    complete = tokens if separated else tokens[:-1]
    partial = "" if separated else (tokens[-1] if tokens else "")
    chunk = expected[current_start:announced]
    if not chunk or boundary > len(complete):
        return "unmatched", ""
    window = complete[boundary:]
    candidates = set()
    if len(window) <= len(chunk) and window == chunk[: len(window)]:
        candidates.add(len(window))
    for k in range(1, min(len(window), len(chunk)) + 1):
        if window[-k:] == chunk[:k]:
            candidates.add(k)
    if len(candidates) != 1:
        return "unmatched", ""
    k = candidates.pop()
    if k >= len(chunk):
        return ("complete", "") if separated else ("unmatched", "")
    if separated:
        return "remaining", spelling_text(chunk[k])
    target = spelling_text(chunk[k])
    part = spelling_text(partial)
    if not target.startswith(part):
        return "unmatched", ""
    suffix = target[len(part) :]
    return ("remaining", suffix) if suffix else ("separator", "")


class HintTracker:
    """Speak a correction on the first wrong insertion; escalate on repeats."""

    def __init__(self):
        self.position = None
        self.count = 0
        self.armed = True

    def observe(self, expected, old, text, submitted=False, repeated=False):
        target = spelling_text(" ".join(words(expected))) + " "
        actual = spelling_text(" ".join(words(text)))
        if text and text[-1].isspace():
            actual += " "
        # Live comparison counts case: capitals are dictated (optionally) and
        # always named in hints, and final scoring counts case too.
        pos = next(
            (i for i, (a, b) in enumerate(zip(target, actual)) if a != b),
            None,
        )
        if pos is None and len(actual) > len(target):
            pos = len(target)
        if pos is None:
            # A correct prefix rearms the same location after deletion.
            if self.position is not None and len(actual) > self.position:
                self.__init__()
            else:
                self.armed = True
            return None
        if self.position != pos:
            self.position, self.count, self.armed = pos, 0, True
        if repeated or len(text) <= len(old):
            return None
        if any("ऀ" <= c <= "ॿ" for c in text) and not submitted:
            return None
        if not self.armed:
            return None
        self.count += 1
        self.armed = False
        detailed = self.count >= 2
        expected_char = target[pos] if pos < len(target) else ""
        if not expected_char:
            return "Delete the extra character"
        if expected_char == " ":
            return "Delete Press Space"
        typed_char = actual[pos] if pos < len(actual) else ""
        if typed_char == " ":
            return "Delete the space Type " + unit_name(expected_char, detailed)
        return "Delete Type " + unit_name(expected_char, detailed)
