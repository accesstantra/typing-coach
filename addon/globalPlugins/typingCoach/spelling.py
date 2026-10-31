# Spelling Practice engine for Typing Coach. Pure logic, no wx. The UI
# speaks words, plays sounds and reads input; this module owns word lists,
# the practice flow, the wrong-word drill, weak-word tracking and the diff
# between a typed word and the target.

import datetime
import os
import random

DATA_DIR = os.path.join(os.path.dirname(__file__), "data", "spelling")

DIFF_LIMIT = 5  # wrong-word drill: type it right this many times
WEAK_EXIT_STREAK = 3  # leave the weak list after this many correct in a row


def _read_list(path):
    words = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#"):
                words.append(line)
    return words


def list_categories(lang):
    """[(slug, title, count)] for a language, levels first then topics."""
    d = os.path.join(DATA_DIR, lang)
    if not os.path.isdir(d):
        return []
    out = []
    for fn in sorted(os.listdir(d)):
        if not fn.endswith(".txt") or fn.startswith("hints"):
            continue
        slug = fn[:-4]
        words = _read_list(os.path.join(d, fn))
        title = slug.replace("level_", "").replace("_", " ").title()
        if slug == "confusables":
            title = "Confusables"
        elif slug.startswith("level_"):
            title = title + " Words"
        out.append((slug, title, len(words)))
    def key(item):
        order = {"level_easy": 0, "level_medium": 1, "level_hard": 2,
                 "confusables": 3}
        return (order.get(item[0], 10), item[0])
    out.sort(key=key)
    return out


def load_words(lang, slug):
    if slug == "mix":
        all_words = []
        for s, _t, _c in list_categories(lang):
            if s != "confusables":
                all_words += load_words(lang, s)
        seen, out = set(), []
        for w in all_words:
            if w not in seen:
                seen.add(w)
                out.append(w)
        return out
    if slug == "confusables":
        groups = []
        path = os.path.join(DATA_DIR, lang, "confusables.txt")
        if os.path.exists(path):
            for line in _read_list(path):
                groups += [w.strip() for w in line.split("|") if w.strip()]
        return groups
    path = os.path.join(DATA_DIR, lang, slug + ".txt")
    return _read_list(path) if os.path.exists(path) else []


def load_hints(lang):
    """word -> (definition, sentence) from hints_<lang>.txt (English)."""
    path = os.path.join(DATA_DIR, lang, "hints_%s.txt" % lang)
    hints = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.rstrip("\n")
                if not line.strip() or line.startswith("#"):
                    continue
                parts = [p.strip() for p in line.split("|")]
                if len(parts) >= 3:
                    hints[parts[0]] = (parts[1], parts[2])
    return hints


def load_glosses():
    """English word -> Hindi meaning, from hints_hi.txt (for review)."""
    path = os.path.join(DATA_DIR, "en", "hints_hi.txt")
    gloss = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.rstrip("\n")
                if not line.strip() or line.startswith("#"):
                    continue
                parts = [p.strip() for p in line.split("|")]
                if len(parts) >= 2:
                    gloss[parts[0]] = parts[1]
    return gloss


def load_confusables(lang):
    """list of confusable groups (each a list of words) from confusables.txt."""
    path = os.path.join(DATA_DIR, lang, "confusables.txt")
    groups = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                parts = [p.strip() for p in line.split("|") if p.strip()]
                if len(parts) >= 2:
                    groups.append(parts)
    return groups


def load_sentences(lang):
    """Practice sentences for Sentence spelling mode.

    English: the example sentences from hints_en.txt. Hindi: vakya.txt."""
    if lang == "hi":
        path = os.path.join(DATA_DIR, "hi", "vakya.txt")
        out = []
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#"):
                        out.append(line)
        return out
    seen = set()
    out = []
    for _word, (_definition, sent) in load_hints("en").items():
        if sent and sent not in seen:
            seen.add(sent)
            out.append(sent)
    return out


def daily_word(lang, slug, today=None):
    words = load_words(lang, slug)
    if not words:
        return None
    day = (today or datetime.date.today()).toordinal()
    return words[day % len(words)]


def first_diff(typed, target):
    """(position, typed_char, target_char) of the first difference, using
    1-based positions. None when identical; handles length mismatch."""
    n = min(len(typed), len(target))
    for i in range(n):
        if typed[i] != target[i]:
            return (i + 1, typed[i], target[i])
    if len(typed) != len(target):
        if len(typed) < len(target):
            return (len(typed) + 1, "", target[len(typed)])
        return (len(target) + 1, typed[len(target)], "")
    return None


class SpellingSession:
    """One practice run over a chosen word list.

    Flow per word: the word is spoken, the learner types it. Right -> next.
    Wrong -> the spelling is spoken, the first differing letter is named,
    and the word must be typed correctly DIFF_LIMIT times (the drill) before
    moving on. The end summary lists right, wrong and drilled words."""

    def __init__(self, words, length=10, drill=True, rng=None):
        rng = rng or random.Random()
        words = list(words)
        rng.shuffle(words)
        if length and length > 0:
            words = words[:length]
        self.words = words
        self.idx = 0
        self.drill_enabled = drill
        self.current = None
        self.drill_left = 0
        self.drill_errors = 0
        self.right_first = 0
        self.wrong_words = []
        self.drilled = []
        self.finished = False

    def next_word(self):
        if self.idx >= len(self.words):
            self.finished = True
            return None
        self.current = self.words[self.idx]
        self.drill_left = 0
        self.drill_errors = 0
        return self.current

    def in_drill(self):
        return self.drill_left > 0

    def check(self, text):
        """-> ('right'|'wrong'|'drill_right'|'drill_wrong'|'drill_done', diff)"""
        typed = text.strip()
        if self.current is None:
            return ("done", None)
        if self.in_drill():
            if typed == self.current:
                self.drill_left -= 1
                if self.drill_left <= 0:
                    self.idx += 1
                    cur, self.current = self.current, None
                    return ("drill_done", None)
                return ("drill_right", None)
            self.drill_errors += 1
            return ("drill_wrong", first_diff(typed, self.current))
        if typed == self.current:
            self.right_first += 1
            self.idx += 1
            cur, self.current = self.current, None
            return ("right", None)
        diff = first_diff(typed, self.current)
        if self.current not in self.wrong_words:
            self.wrong_words.append(self.current)
        if self.drill_enabled:
            self.drill_left = DIFF_LIMIT
            self.drilled.append(self.current)
        else:
            self.idx += 1
            cur, self.current = self.current, None
        return ("wrong", diff)

    def summary(self):
        return {
            "total": len(self.words),
            "right_first": self.right_first,
            "wrong": len(self.wrong_words),
            "wrong_words": list(self.wrong_words),
            "drilled": list(self.drilled),
            "finished": self.finished or self.idx >= len(self.words),
        }


class WeakWords:
    """Persistent weak-word tracker backed by a plain dict in the store.
    A word enters the list on a mistake and leaves after WEAK_EXIT_STREAK
    correct answers in a row."""

    def __init__(self, data=None):
        # data: {'en': {word: streak}, 'hi': {word: streak}}
        self.data = data if isinstance(data, dict) else {}
        for lang in ("en", "hi"):
            self.data.setdefault(lang, {})

    def add(self, lang, word):
        self.data.setdefault(lang, {})[word] = 0

    def remove(self, lang, word):
        self.data.get(lang, {}).pop(word, None)

    def correct(self, lang, word):
        """Record a correct answer. True when the word leaves the list."""
        bucket = self.data.setdefault(lang, {})
        if word not in bucket:
            return False
        bucket[word] += 1
        if bucket[word] >= WEAK_EXIT_STREAK:
            del bucket[word]
            return True
        return False

    def wrong(self, lang, word):
        bucket = self.data.setdefault(lang, {})
        bucket[word] = 0

    def words(self, lang):
        return sorted(self.data.get(lang, {}).keys())

    def count(self, lang):
        return len(self.data.get(lang, {}))


def export_weak(data, lang):
    """Weak words as plain text, one per line, for saving or sharing."""
    ww = WeakWords(data)
    return "\n".join(ww.words(lang)) + ("\n" if ww.count(lang) else "")
