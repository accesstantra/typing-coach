"""Typing Coach: local data, text scoring, timekeeping and passage selection."""

from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path
import json
import random
import re
import unicodedata
import os

MAX_CHARS = 60000


def canonical(text):
    return unicodedata.normalize("NFC", text)


def words(text):
    return re.findall(r"\S+", canonical(text))


def normalize(text):
    return " ".join(words(text))


@dataclass(frozen=True)
class Settings:
    mode: str = "Practice"
    wpm: int = 30
    minutes: int = 0
    chunk_size: int = 1
    corrections: bool = True
    alerts: bool = False
    source: str = "own"
    name: str = ""

    def __post_init__(self):
        if self.mode == "Practice":
            object.__setattr__(self, "corrections", True)
        if self.mode == "Exam":
            object.__setattr__(self, "corrections", False)
        if self.mode not in ("Practice", "Timed dictation", "Exam"):
            raise ValueError("Choose a mode.")
        if not 2 <= self.wpm <= 300:
            raise ValueError("Dictation speed must be from 2 to 300 words per minute.")
        if not 0 <= self.minutes <= 120:
            raise ValueError(
                "Time must be from 1 to 120 minutes, or no limit in Practice."
            )
        if self.mode == "Exam" and self.minutes == 0:
            raise ValueError("Choose an Exam length.")
        if len(self.name) > 120:
            raise ValueError("Use an examinee name of up to 120 characters.")
        if self.mode == "Exam" and not self.name.strip():
            raise ValueError("Enter the examinee name.")
        if self.chunk_size not in range(1, 6):
            raise ValueError("Choose one to five words at a time.")
        if self.mode == "Timed dictation" and self.minutes:
            raise ValueError("Timed dictation does not have a time limit.")


class PassageBank:
    """Built-in passages with a persistent no-repeat shuffle queue per group.

    The queue state lives in a caller-owned dict (saved with the app
    settings), so every passage in a group is used once before any repeat,
    across restarts. An immediate repeat across a reshuffle is also avoided.
    """

    def __init__(self, path, state=None):
        self.records = json.loads(Path(path).read_text(encoding="utf-8"))
        self.state = state if state is not None else {}

    def group(self, key):
        lang, level = key.split(":")
        return [
            r for r in self.records if r["language"] == lang and r["level"] == level
        ]

    def _entry(self, key):
        return self.state.setdefault(key, {"queue": [], "last": None})

    def pick(self, key):
        entry = self._entry(key)
        by_id = {r["id"]: r for r in self.group(key)}
        if not by_id:
            raise ValueError("No passages in this group.")
        queue = [i for i in entry.get("queue", []) if i in by_id]
        if not queue:
            queue = list(by_id)
            random.shuffle(queue)
            if len(queue) > 1 and queue[-1] == entry.get("last"):
                queue[0], queue[-1] = queue[-1], queue[0]
        rid = queue.pop()
        entry["queue"] = queue
        entry["last"] = rid
        return by_id[rid].copy()

    def mark_used(self, key, rid):
        """A list pick counts as a draw: remove it from the cycle, remember it."""
        entry = self._entry(key)
        queue = [i for i in entry.get("queue", []) if i != rid]
        if not queue:
            # No pending cycle: start one without the picked passage.
            queue = [r["id"] for r in self.group(key) if r["id"] != rid]
            random.shuffle(queue)
        entry["queue"] = queue
        entry["last"] = rid

    def pick_until(self, key, min_words, first=None):
        """Draw and join short passages until at least min_words words."""
        first = first if first is not None else self.pick(key)
        texts = [first["text"]]
        total = len(words(first["text"]))
        count = 1
        while total < min_words and count < 20:
            p = self.pick(key)
            texts.append(p["text"])
            total += len(words(p["text"]))
            count += 1
        if count == 1:
            return first
        return {
            "id": first["id"],
            "language": first["language"],
            "level": first["level"],
            "title": str(count) + " short passages",
            "text": "\n\n".join(texts),
        }


DEFAULTS = dict(
    mode="Practice",
    source="random",
    group="en:very_easy",
    wpm=30,
    practice_minutes=0,
    exam_minutes=10,
    corrections=True,
    alerts=False,
    name="",
    chunk=1,
    pace=0,
    hints=True,
    speech_correction=True,
    announce_capitals=False,
)
# No extra pause (0), then 1.0x to 5.0x in 0.5x steps, then wrap to no pause.
PACE_STEPS = (0, 100, 150, 200, 250, 300, 350, 400, 450, 500)
SOUND_DEFAULTS = dict(
    welcome=True,
    chunk=True,
    wrong=True,
    blocked=True,
    start=True,
    end=True,
    passage=True,
    returning=True,
    exit=True,
    time=True,
    learn_correct=True,
    lesson_pass=True,
    lesson_fail=True,
    levelup=True,
    praise=True,
    applause=True,
    quiz_right=True,
    quiz_wrong=True,
    spell_letters=True,
    word_done=True,
    daily_word=True,
    urg1=True,
    urg2=True,
    urg3=True,
    prompt_go=True,
    prompt_saved=True,
    prompt_timeout=True,
    fall_catch=True,
    fall_miss=True,
    fall_start=True,
    clock_win=True,
    clock_lose=True,
    clock_tick=True,
    surv_hit=True,
    surv_over=True,
    hunt_found=True,
    hunt_no=True,
    race_win=True,
    race_lose=True,
    race_record=True,
)
GROUP_KEYS = tuple(
    f"{lang}:{level}"
    for lang in ("en", "hi")
    for level in ("very_easy", "easy", "medium", "hard")
)


def _str_dict(value):
    return value if isinstance(value, dict) else {}


def validate_ui(value):
    d = dict(area="Learn Typing", fun_feedback=True, honorific="neutral", one_hand="both", name="", default_lang="en")
    if isinstance(value, dict):
        area = value.get("area")
        area = {
            "practice": "Practice",
            "learn": "Learn Typing",
            "spelling": "Spelling Practice",
            "games": "Games",
        }.get(area, area)
        if area in ("Spelling Practice", "Games"):
            area = "Learn Typing"
        if area in ("Practice", "Learn Typing"):
            d["area"] = area
        if isinstance(value.get("fun_feedback"), bool):
            d["fun_feedback"] = value["fun_feedback"]
        if value.get("honorific") in ("neutral", "bhai", "behen", "jee"):
            d["honorific"] = value["honorific"]
        if value.get("one_hand") in ("both", "left", "right"):
            d["one_hand"] = value["one_hand"]
        if isinstance(value.get("name"), str):
            d["name"] = value["name"][:60]
        if value.get("default_lang") in ("en", "hi"):
            d["default_lang"] = value["default_lang"]
        if value.get("colour_mode") in ("system", "dark", "contrast_light", "contrast_dark"):
            d["colour_mode"] = value["colour_mode"]
        if value.get("previous_colour_mode") in ("system", "contrast_light", "contrast_dark"):
            d["previous_colour_mode"] = value["previous_colour_mode"]
        if type(value.get("text_scale")) is int and value["text_scale"] in (100, 125, 150, 175, 200):
            d["text_scale"] = value["text_scale"]
    if isinstance(value, dict) and isinstance(value.get("letter_praise"), bool):
        d["letter_praise"] = value["letter_praise"]
    for key,default in (("vary_pitch",False),("use_name",True),("name_prompted",False),("game_sounds",True),("relaxed_games",False)):
        d[key]=value.get(key,default) if isinstance(value,dict) and isinstance(value.get(key,default),bool) else default
    paces=value.get("adaptive_paces",{}) if isinstance(value,dict) else {}
    d["adaptive_paces"]={k:v for k,v in paces.items() if isinstance(k,str) and type(v) is int and 0<=v<=8} if isinstance(paces,dict) else {}
    # Warm-up stage progress must survive close/reopen; dropping these keys
    # forces mastered stages to start over (real v15 device complaint).
    wd=value.get("warm_done") if isinstance(value,dict) else None
    if isinstance(wd,dict):
        d["warm_done"]={k:True for k,v in list(wd.items())[:5000] if isinstance(k,str) and v is True}
    wp=value.get("warm_progress") if isinstance(value,dict) else None
    if isinstance(wp,dict):
        prog={}
        for k,v in list(wp.items())[:5000]:
            if not isinstance(k,str) or not isinstance(v,dict):
                continue
            hits=v.get("hits"); missed=v.get("missed")
            if isinstance(hits,dict) and isinstance(missed,list):
                prog[k]={
                    "hits":{hk:hv for hk,hv in hits.items() if isinstance(hk,str) and type(hv) is int and hv>=0},
                    "missed":[m for m in missed if isinstance(m,str)],
                }
        d["warm_progress"]=prog
    d.setdefault("letter_praise", True)
    d.setdefault("colour_mode", "system")
    d.setdefault("previous_colour_mode", "system")
    d.setdefault("text_scale", 100)
    return d


def validate_wordlists(value):
    out = {"en": {}, "hi": {}}
    if isinstance(value, dict):
        for lang in ("en", "hi"):
            block = value.get(lang)
            if isinstance(block, dict):
                for title, words in block.items():
                    if isinstance(title, str) and title.strip() and isinstance(words, list):
                        ws = [
                            w.strip()
                            for w in words
                            if isinstance(w, str) and w.strip()
                        ][:5000]
                        if ws:
                            out[lang][title.strip()[:80]] = ws
    elif isinstance(value, list):  # legacy list shape from early builds
        for item in value:
            if (
                isinstance(item, dict)
                and isinstance(item.get("title"), str)
                and isinstance(item.get("words"), list)
                and item["title"].strip()
                and item["words"]
            ):
                lang = "hi" if item.get("language") == "hi" else "en"
                out[lang][item["title"].strip()[:80]] = [
                    w.strip() for w in item["words"] if isinstance(w, str) and w.strip()
                ][:5000]
    return out


def validate_defaults(value):
    d = dict(DEFAULTS)
    if not isinstance(value, dict):
        return d
    for k, v in value.items():
        if k not in d:
            continue
        if isinstance(d[k], bool):
            if isinstance(v, bool):
                d[k] = v
        elif isinstance(d[k], int):
            if isinstance(v, int) and not isinstance(v, bool):
                d[k] = v
        elif isinstance(v, str):
            d[k] = v
    if d["mode"] not in ("Practice", "Timed dictation", "Exam"):
        d["mode"] = "Practice"
    if d["source"] not in ("random", "own"):
        d["source"] = "random"
    if d["group"] not in GROUP_KEYS:
        d["group"] = "en:very_easy"
    for k, low, high in (
        ("wpm", 2, 300),
        ("practice_minutes", 0, 120),
        ("exam_minutes", 1, 120),
        ("chunk", 1, 5),
    ):
        if not low <= d[k] <= high:
            d[k] = DEFAULTS[k]
    if d["pace"] not in PACE_STEPS:
        d["pace"] = DEFAULTS["pace"]
    if "speech_correction" in d:
        d["speech_correction"] = bool(d["speech_correction"])
    d["name"] = d["name"].strip()[:120]
    return d


class Store:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.path = self.folder / "settings.json"
        self.data = {
            "hideWelcome": False,
            "passages": [],
            "defaults": dict(DEFAULTS),
            "sounds": dict(SOUND_DEFAULTS),
            "ui": dict(area="Learn Typing", fun_feedback=True, honorific="neutral", one_hand="both", name="", default_lang="en"),
            "learnProgress": {},
            "spellProgress": {},
            "weakWords": {"en": {}, "hi": {}},
            "wordlists": {"en": {}, "hi": {}},
            "bestScores": {},
        }
        if self.path.exists():
            loaded = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(loaded, dict) or not isinstance(
                loaded.get("passages"), list
            ):
                raise ValueError(
                    "Saved passage data is invalid. No data was overwritten."
                )
            if any(
                not isinstance(p, dict)
                or not all(isinstance(p.get(k), str) for k in ("id", "title", "text"))
                for p in loaded["passages"]
            ):
                raise ValueError(
                    "Saved passage data is invalid. No data was overwritten."
                )
            self.data.update(loaded)
        self.data["defaults"] = validate_defaults(self.data.get("defaults", {}))
        self.data.pop("voices", None)  # retired voice build key; ignore cleanly
        self.data["ui"] = validate_ui(self.data.get("ui", {}))
        self.data["learnProgress"] = _str_dict(self.data.get("learnProgress"))
        self.data["spellProgress"] = _str_dict(self.data.get("spellProgress"))
        ww = self.data.get("weakWords")
        self.data["weakWords"] = {
            lang: _str_dict(ww.get(lang)) if isinstance(ww, dict) else {}
            for lang in ("en", "hi")
        }
        self.data["wordlists"] = validate_wordlists(self.data.get("wordlists"))
        self.data["bestScores"] = _str_dict(self.data.get("bestScores"))
        self.data["sounds"] = {
            k: bool(self.data.get("sounds", {}).get(k, v))
            for k, v in SOUND_DEFAULTS.items()
        }
        try:
            volume = int(self.data.get("soundVolume", 100))
        except (TypeError, ValueError):
            volume = 100
        self.data["soundVolume"] = min(100, max(0, volume))

    def save(self):
        self.folder.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(".tmp")
        temp.write_text(
            json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        os.replace(str(temp), str(self.path))

    def add(self, name, text):
        if not name.strip():
            raise ValueError("Enter a passage name.")
        if not text.strip():
            raise ValueError("Paste a passage.")
        if len(text) > MAX_CHARS:
            raise ValueError("Use up to 60,000 characters.")
        import uuid

        item = {
            "id": uuid.uuid4().hex,
            "title": name.strip()[:120],
            "text": canonical(text),
        }
        self.data["passages"].append(item)
        try:
            self.save()
        except Exception:
            self.data["passages"].remove(item)
            raise
        return item

    def delete(self, id):
        old = self.data["passages"][:]
        self.data["passages"] = [p for p in old if p["id"] != id]
        try:
            self.save()
        except Exception:
            self.data["passages"] = old
            raise

    def edit(self, id, name, text):
        if not name.strip():
            raise ValueError("Enter a passage name.")
        if not text.strip():
            raise ValueError("Paste a passage.")
        if len(text) > MAX_CHARS:
            raise ValueError("Use up to 60,000 characters.")
        old = self.data["passages"][:]
        if not any(p["id"] == id for p in old):
            raise ValueError("Passage no longer exists.")
        self.data["passages"] = [
            (
                dict(p, title=name.strip()[:120], text=canonical(text))
                if p["id"] == id
                else p
            )
            for p in old
        ]
        try:
            self.save()
        except Exception:
            self.data["passages"] = old
            raise

    def delete_all(self):
        old = self.data["passages"]
        self.data["passages"] = []
        try:
            self.save()
        except Exception:
            self.data["passages"] = old
            raise


def word_alignment(expected, actual):
    """Minimum unit-cost word edits, substitution preferred on ties.

    Strip equal edges, then exact DP for bounded middle blocks. Oversize
    blocks use the previous alignment with an explicit result caveat.
    """
    a, b = expected, actual
    prefix = 0
    while prefix < min(len(a), len(b)) and a[prefix] == b[prefix]:
        prefix += 1
    suffix = 0
    while suffix < min(len(a), len(b)) - prefix and a[-suffix-1] == b[-suffix-1]:
        suffix += 1
    am = a[prefix:len(a)-suffix if suffix else len(a)]
    bm = b[prefix:len(b)-suffix if suffix else len(b)]
    n, m = len(am), len(bm)
    rows = [(i, i, a[i], b[i]) for i in range(prefix)]
    note = ""
    if n * m <= 2000000:
        trace = [bytearray(m + 1) for _ in range(n + 1)]
        previous = list(range(m + 1))
        for j in range(1, m + 1): trace[0][j] = 2
        for i in range(1, n + 1):
            current = [i] + [0] * m
            trace[i][0] = 1
            for j in range(1, m + 1):
                diagonal = previous[j-1] + (am[i-1] != bm[j-1])
                deletion, insertion = previous[j] + 1, current[j-1] + 1
                best = min(diagonal, deletion, insertion)
                current[j] = best
                trace[i][j] = 0 if diagonal == best else (1 if deletion == best else 2)
            previous = current
        middle = []
        i, j = n, m
        while i or j:
            step = trace[i][j]
            if i and j and step == 0:
                middle.append((prefix+i-1, prefix+j-1, am[i-1], bm[j-1])); i -= 1; j -= 1
            elif i and (j == 0 or step == 1):
                middle.append((prefix+i-1, None, am[i-1], "")); i -= 1
            else:
                middle.append((None, prefix+j-1, "", bm[j-1])); j -= 1
        rows.extend(reversed(middle))
    else:
        note = "Long comparison uses approximate word alignment Review repeated words carefully"
        for tag, x, y, u, v in SequenceMatcher(None, am, bm, autojunk=(len(am) + len(bm) > 12000)).get_opcodes():
            for k in range(max(y-x, v-u)):
                ai, bi = (x+k if x+k < y else None), (u+k if u+k < v else None)
                rows.append((prefix+ai if ai is not None else None,
                             prefix+bi if bi is not None else None,
                             am[ai] if ai is not None else "", bm[bi] if bi is not None else ""))
    for k in range(suffix):
        ai, bi = len(a)-suffix+k, len(b)-suffix+k
        rows.append((ai, bi, a[ai], b[bi]))
    return rows, note


def score(expected, actual, seconds):
    expected = words(expected) if isinstance(expected, str) else expected
    actual = words(actual) if isinstance(actual, str) else actual
    correct = wrong = missing = extra = 0
    review = []
    positions = []
    aligned, alignment_note = word_alignment(expected, actual)
    for ai, bi, e, t in aligned:
        if e == t:
            correct += 1
            continue
        kind = "Wrong" if e and t else ("Missing" if e else "Extra")
        if kind == "Wrong": wrong += 1
        elif kind == "Missing": missing += 1
        else: extra += 1
        review.append((e, t, kind))
        positions.append(("Expected " + str(ai+1) if ai is not None else "No expected word")
                         + " / " + ("Typed " + str(bi+1) if bi is not None else "No typed word"))
    mins = max(seconds, 0.01) / 60
    return dict(
        expected=len(expected),
        typed=len(actual),
        correct=correct,
        wrong=wrong,
        missing=missing,
        extra=extra,
        errors=wrong + missing + extra,
        accuracy=round(100 * correct / max(len(expected), len(actual), 1), 1),
        gross_wpm=round(len(" ".join(actual)) / 5 / mins, 1) if seconds >= 1 else 0.0,
        # Net speed: gross minus one word per error per minute, floored at 0.
        # A common competition formula; documented in Help.
        net_wpm=(
            round(max(0.0, len(" ".join(actual)) / 5 / mins - (wrong + missing + extra) / mins), 1)
            if seconds >= 1
            else 0.0
        ),
        word_rate=round(len(actual) / mins, 1) if seconds >= 1 else 0.0,
        seconds=round(seconds, 1),
        review=review,
        review_positions=positions,
        alignment_note=alignment_note,
    )


class Session:
    def __init__(self, passage, settings, next_passage=None, clock=None):
        import time

        if not passage.strip() or len(passage) > MAX_CHARS:
            raise ValueError("Choose a passage with 1 to 60,000 characters.")
        self.settings = settings
        self.tokens = words(passage)
        self.initial_length = len(self.tokens)
        self.next_passage = next_passage
        self.clock = clock or time.monotonic
        self.chunk_size = settings.chunk_size
        self.index = self.announced = self.completed = 0
        self.current = []
        self.started = None
        self.next_due = 0
        self.deadline = None
        self.text = ""
        self.snapshots = []
        self.alerted = set()
        # Live wrong-word checking re-syncs here after skipped words.
        self.expected_hint = 0
        # Complete typed words recorded when the current chunk was announced.
        self.chunk_input_boundary = 0

    def start(self):
        self.started = self.clock()
        self.next_due = self.started + 0.5
        self.deadline = (
            self.started + self.settings.minutes * 60 if self.settings.minutes else None
        )

    def elapsed(self, now=None):
        now = self.clock() if now is None else now
        return (
            max(0, min(now, self.deadline) - self.started)
            if self.deadline
            else max(0, now - self.started)
        )

    def expired(self):
        return self.deadline is not None and self.clock() >= self.deadline

    def next_chunk(self):
        if self.index >= len(self.tokens):
            chains = self.settings.source == "random" and self.next_passage and (
                self.settings.mode == "Exam"
                or (self.settings.mode == "Practice" and self.settings.minutes)
            )
            if chains:
                self.tokens.extend(words(self.next_passage()["text"]))
            else:
                return ""
        self.chunk_input_boundary = self.completed_count()
        self.current = self.tokens[self.index : self.index + self.chunk_size]
        self.index += len(self.current)
        self.announced = self.index
        return " ".join(self.current)

    def word_matches(self, word):
        """Live check for Timed dictation/Exam: re-sync after skipped words.

        The word is searched among announced tokens from the expected hint
        forward, never beyond what was dictated. A match advances the hint;
        a miss leaves it. Live checking counts case, as final scoring does;
        capitals can be announced in dictation (Settings) and are always
        named in spelling help.
        """
        for j in range(self.expected_hint, self.announced):
            if self.tokens[j] == word:
                self.expected_hint = j + 1
                return True
        return False

    def interval(self):
        return 60 * max(1, len(self.current)) / self.settings.wpm

    def practice_check(self, text):
        # Live checks count case: capitals can be announced in dictation
        # (Settings) and are always named in spelling help. Final scoring in
        # result() counts case too.
        expected = " ".join(self.tokens[: self.announced])
        value = normalize(text)
        complete = bool(text and text[-1].isspace() and value == expected)
        return complete, expected.startswith(value)

    def completed_count(self, text=None):
        text = self.text if text is None else text
        tokens = words(text)
        return len(tokens) if text and text[-1].isspace() else max(0, len(tokens) - 1)

    def snapshot(self, now=None):
        elapsed = self.elapsed(now)
        while len(self.snapshots) < int(elapsed // 60):
            minute = len(self.snapshots) + 1
            self.snapshots.append((minute * 60, self.completed_count()))

    def accept(self, text, now=None):
        # Deadline owns input: no late text is accepted, even if wx timer delivery is delayed.
        now = self.clock() if now is None else now
        if self.deadline is not None and now >= self.deadline:
            return False
        self.snapshot(now)
        self.text = canonical(text)
        return True

    def result(self, reason):
        seconds = self.elapsed()
        self.snapshot()
        result = score(self.tokens[: self.announced], words(self.text), seconds)
        result.update(
            reason=reason,
            passage_length=len(self.tokens),
            completed_words=self.completed_count(),
            partial=bool(self.text and not self.text[-1].isspace()),
            minutes=self.settings.minutes,
            mode=self.settings.mode,
            name=self.settings.name,
            source=self.settings.source,
            dictation_wpm=self.settings.wpm,
            corrections=self.settings.mode == "Practice" or self.settings.corrections,
            progress=self.progress_rows(seconds),
        )
        return result

    def progress_rows(self, seconds):
        rows = []
        previous = 0
        for end, total in self.snapshots:
            rows.append((f"Minute {end//60}", total - previous, total))
            previous = total
        total = self.completed_count()
        if seconds > len(self.snapshots) * 60 or total != previous:
            rows.append(
                (
                    f"Final {seconds-len(self.snapshots)*60:.1f} seconds",
                    total - previous,
                    total,
                )
            )
        return rows
