"""Short, cancellable lesson speech using the user's NVDA voice.

Speech completion callbacks, backed by a duration-estimate guard, separate
feedback from the next target. A generation token drops obsolete announcements after
new input, Escape, a new lesson, or a repeat request.
"""

import random
import re
import time
import wx
import speech
from speech.commands import CallbackCommand, BreakCommand, PitchCommand, BeepCommand
from . import drills, learn

PAUSE_MS = 400
PART_BREAK_MS = 250
# v15 pacing (user feedback): framing phrases, the target, and its spelling
# were spoken in one rush. These named silences separate them. END_PAD_MS
# keeps the terminal callback - which arms the response clock - behind the
# final phoneme instead of at its onset.
GAP_FRAMING_MS = 1000
GAP_WORD_SPELLING_MS = 900
GAP_SPELL_LETTER_MS = 450
GAP_SPELL_HEADER_MS = 400
END_PAD_MS = 600
# Conservative TTS pace used only to DELAY clock arming, never to speed it
# up: about 180 wpm. The guard exists because a speech CallbackCommand
# means "the sequence was fully processed/dispatched", which NVDA does not
# guarantee equals "the synth finished sounding the last phoneme".
EST_MS_PER_CHAR = 55
# If a synth drops the completion callback (observed Windows symptom:
# lessons/games freeze mid-run until something else is touched), the
# watchdog completes the flow anyway. Generous slack so a slow synth's
# real audio is not cut: the watchdog only fires when the callback never
# arrived, and estimates only ever make arming LATER, never earlier.
WATCHDOG_SLACK_MS = 3000


_INDEX_SEED = [900000]


def _next_index():
    _INDEX_SEED[0] += 1
    return _INDEX_SEED[0]


def estimateSpeechMs(parts):
    """Lower-bound-ish duration estimate for a prompt: explicit gaps and
    default piece breaks plus a per-character allowance. Used only to push
    clock arming later when the speech callback fires at dispatch time."""
    ms = 0
    spoken = 0
    gapped = False
    for item in parts:
        if isinstance(item, Gap):
            ms += item.ms
            gapped = True
            continue
        piece = item.text if isinstance(item, Verbatim) else str(item)
        if not piece:
            continue
        if spoken and not gapped:
            ms += PART_BREAK_MS
        gapped = False
        ms += len(piece) * EST_MS_PER_CHAR
        spoken += 1
    return ms + END_PAD_MS


class Gap:
    """An explicit silence marker inside lesson speech parts."""

    __slots__ = ("ms",)

    def __init__(self, ms):
        self.ms = int(ms)

    def __repr__(self):
        return "Gap(%d)" % self.ms


class Verbatim:
    """A part spoken exactly as given: actual symbol targets keep their
    characters (a danda the learner must type must still be heard). Only
    narrative is ornament-sanitized, never target text."""

    __slots__ = ("text",)

    def __init__(self, text):
        self.text = text

    def __repr__(self):
        return "Verbatim(%r)" % (self.text,)


_ORNAMENT_RUN = re.compile("[.,!?;:\u0964\u0965\u2026]+")


def narrativeFragments(text):
    """Split narrative on ornament punctuation into clean fragments; real
    breaks between fragments preserve prosody without any symbol name ever
    being read aloud. A period between two digits (45.3 seconds) is a
    decimal, not an ornament, and survives."""
    out = []
    last = 0
    for m in _ORNAMENT_RUN.finditer(text):
        a, b = m.start(), m.end()
        if (
            m.group(0) == "."
            and a > 0
            and b < len(text)
            and text[a - 1].isdigit()
            and text[b].isdigit()
        ):
            continue
        frag = text[last:a].strip()
        if frag:
            out.append(frag)
        last = b
    tail = text[last:].strip()
    if tail:
        out.append(tail)
    return out


PHRASES = {
    "good": {
        "en": ["Good.", "Nice.", "Very good.", "Well done."],
        "hi": ["सही।", "बहुत अच्छा।", "शाबाश।", "अच्छा किया।"],
    },
    "retry": {
        "en": ["Try again.", "Once more.", "Not yet. Try again.", "One more try."],
        "hi": [
            "फिर कोशिश करो।",
            "एक बार और।",
            "दोबारा कोशिश करो।",
            "अभी नहीं। फिर कोशिश करो।",
        ],
    },
}
EXAMPLES = {
    "अ": "अनार",
    "आ": "आम",
    "इ": "इमली",
    "ई": "ईख",
    "उ": "उल्लू",
    "ऊ": "ऊन",
    "ए": "एक",
    "ऐ": "ऐनक",
    "ओ": "ओस",
    "औ": "औरत",
    "ऋ": "ऋषि",
}


class LessonSpeechMixin:
    def lessonPhrase(self, kind, lang):
        bags = getattr(self, "_lesson_phrase_bags", None)
        if bags is None:
            bags = self._lesson_phrase_bags = {}
        key = (kind, lang)
        bag = bags.setdefault(key, [])
        if not bag:
            bag.extend(PHRASES[kind][lang])
            random.shuffle(bag)
            last = bags.get(("last",) + key)
            if len(bag) > 1 and bag[-1] == last:
                bag[0], bag[-1] = bag[-1], bag[0]
        value = bag.pop()
        bags[("last",) + key] = value
        name = self.occasionalName(lang)
        if name:
            value = value.rstrip(".।") + ", " + name + ("।" if lang == "hi" else ".")
        return value

    def cancelLessonSpeech(self):
        self._lesson_speech_gen = getattr(self, "_lesson_speech_gen", 0) + 1
        self._lesson_speech_busy = False

    def registerSynthHooks(self):
        """Subscribe to NVDA's synth progress extension points (real audio
        completion signals) when the runtime provides them. Per instance:
        each dialog needs its own handler registration."""
        if getattr(self, "_synth_hook_registered", False):
            return
        try:
            import synthDriverHandler

            synthDriverHandler.synthIndexReached.register(self.onSynthIndexReached)
            self._synth_hook_registered = True
        except Exception:
            pass

    def unregisterSynthHooks(self):
        if not getattr(self, "_synth_hook_registered", False):
            return
        try:
            import synthDriverHandler

            synthDriverHandler.synthIndexReached.unregister(self.onSynthIndexReached)
        except Exception:
            pass
        self._synth_hook_registered = False

    def onSynthIndexReached(self, synth, index):
        """NVDA synthIndexReached hook: the audio stream really reached our
        terminal marker - ground truth that the last phoneme has sounded."""
        if index == getattr(self, "_lesson_terminal_index", None):
            self._lesson_terminal_seen = True
            speak_started = getattr(self, "_lesson_speak_started", None)
            if speak_started is not None:
                # Audio has genuinely finished; only the trailing pad and
                # the usual feedback pause remain before arming.
                self._lesson_audio_end_at = time.monotonic() + END_PAD_MS / 1000.0

    def lessonSpeak(self, parts, after=None, delay=PAUSE_MS, initial_delay=0):
        """Speak one idea at a time; call after only for this live lesson."""
        self.registerSynthHooks()
        st = self.learnState
        self.cancelLessonSpeech()
        generation = self._lesson_speech_gen
        self.cancelSpelling()
        speech.cancelSpeech()
        self._lesson_speech_busy = True
        self._lesson_resume = (list(parts), after, delay)

        def valid():
            return (
                self.learnState is st
                and st is not None
                and generation == self._lesson_speech_gen
            )

        est_ms = estimateSpeechMs(parts)
        speak_started = [None]
        completed = [False]

        def finished():
            if completed[0] or not valid():
                return
            completed[0] = True
            self._lesson_speech_busy = False

            def next_step():
                if valid() and after:
                    after()

            # The callback proves the sequence was processed, not that the
            # last phoneme has sounded. When the synth reported our terminal
            # index, audio completion is grounded and only the trailing pad
            # remains; otherwise fall back to the conservative estimate so
            # arming is never EARLY. Estimates only ever delay, never hurry.
            audio_end = getattr(self, "_lesson_audio_end_at", None)
            if audio_end is not None and getattr(self, "_lesson_terminal_seen", False):
                wait = max(delay, int((audio_end - time.monotonic()) * 1000))
            elif speak_started[0] is not None:
                elapsed = (time.monotonic() - speak_started[0]) * 1000
                wait = max(delay, int(est_ms - elapsed))
            else:
                wait = delay
            wx.CallLater(wait, next_step)

        sequence = []
        try:
            from synthDriverHandler import getSynth

            supported = PitchCommand in getSynth().supportedCommands
        except Exception:
            supported = False
        if supported:
            sequence.append(PitchCommand())
        pitched = (
            supported
            and self.store.data["ui"].get("vary_pitch", False)
            and getattr(self, "_pitch_feedback", False)
        )
        if pitched:
            sequence.append(PitchCommand(multiplier=random.choice((0.95, 1.0, 1.05))))
        spoken_any = False
        gapped = False
        for item in parts:
            if isinstance(item, Gap):
                sequence.append(BreakCommand(item.ms))
                gapped = True
                continue
            if isinstance(item, Verbatim):
                fragments = [item.text] if item.text else []
            else:
                # Narrative: ornament punctuation becomes real pauses and is
                # never read aloud as a symbol name ("dot dot" device report).
                fragments = narrativeFragments(str(item))
            for piece in fragments:
                if not piece:
                    continue
                if spoken_any and not gapped:
                    sequence.append(BreakCommand(PART_BREAK_MS))
                gapped = False
                sequence.extend(self.caseSequence(piece))
                if not spoken_any and pitched:
                    # Reset pitch after the first (feedback) piece, as before.
                    sequence.append(PitchCommand())
                spoken_any = True
        if supported:
            sequence.append(PitchCommand())
        self._pitch_feedback = False
        # The callback must fire after the final phoneme completes; without
        # this trailing silence it can fire as the last letter starts.
        # Real audio-progress signal: NVDA synths that support indexes
        # report when the audio stream reaches this terminal marker, i.e.
        # the last text has actually been spoken. The completion callback
        # and the estimate guard remain as fallback for synths without
        # index support; the watchdog only breaks a total callback loss.
        terminal_index = _next_index()
        try:
            from speech.commands import IndexCommand

            sequence.append(IndexCommand(terminal_index))
        except Exception:
            terminal_index = None
        sequence.append(BreakCommand(END_PAD_MS))
        sequence.append(
            CallbackCommand(finished, name="Typing Coach lesson speech finished")
        )
        self._lesson_terminal_index = terminal_index
        self._lesson_terminal_seen = False

        def speak_now():
            if valid():
                speak_started[0] = time.monotonic()
                self._lesson_speak_started = speak_started[0]
                self._lesson_audio_end_at = None
                self._lesson_terminal_seen = False
                speech.speak(sequence)

        def watchdog():
            # The callback normally wins; this fires only when it never came.
            if not completed[0] and valid():
                finished()

        wx.CallLater(initial_delay + est_ms + WATCHDOG_SLACK_MS, watchdog)

        remaining = max(
            0, int((getattr(self, "_lesson_audio_until", 0) - time.monotonic()) * 1000)
        )
        initial_delay = max(initial_delay, remaining)
        if initial_delay:
            wx.CallLater(initial_delay, speak_now)
        else:
            speak_now()

    def lessonFeedback(self, correct, after=None, suffix=None):
        st = self.learnState
        if not st:
            return
        lang = st["lang"]
        parts = []
        if not correct or self.funFeedback():
            parts.append(self.lessonPhrase("good" if correct else "retry", lang))
        if suffix:
            parts.append(suffix)
        if parts:
            self._pitch_feedback = True
            self.lessonSpeak(parts, after, initial_delay=0 if correct else 150)
        else:
            self.cancelLessonSpeech()
            generation = self._lesson_speech_gen
            wx.CallLater(
                PAUSE_MS,
                lambda: (
                    after()
                    if after
                    and self.learnState is st
                    and generation == self._lesson_speech_gen
                    else None
                ),
            )

    def targetParts(self, unit, lang, variant=0):
        if len(unit) == 1 and unit.isdigit():
            digit = int(unit)
            return [
                ("अंक।" if lang == "hi" else "Number."),
                (
                    (
                        "शून्य",
                        "एक",
                        "दो",
                        "तीन",
                        "चार",
                        "पाँच",
                        "छह",
                        "सात",
                        "आठ",
                        "नौ",
                    )[digit]
                    + " लिखो।"
                    if lang == "hi"
                    else drills.say_key(unit) + "."
                ),
            ]
        if lang != "hi":
            name = (
                "￰" + drills.say_key(unit.lower())
                if len(unit) == 1 and unit.isupper()
                else drills.say_key(unit)
            )
            return [("Press " if variant % 2 == 0 else "Type ") + name + "."]
        if unit in drills.SWAR_NAMES:
            name = drills.SWAR_NAMES[unit]
            if variant % 4 == 2 and unit in EXAMPLES:
                return [EXAMPLES[unit] + " वाला स्वर।", name + " लिखो।"]
            if variant % 4 == 1:
                return ["स्वर।", name + " लिखो।", "मात्रा नहीं।"]
            return ["स्वर।", name + " लिखो।"]
        if unit in drills.MATRA_TO_SWAR:
            return ["मात्रा।", drills.hindi_char_name(unit) + " लिखो।"]
        return [drills.hindi_prompt(unit) + "।"]

    def firstIntroduction(self, unit, lang):
        st = self.learnState
        seen = st.setdefault("introduced_targets", set())
        if unit in seen:
            return []
        seen.add(unit)
        if lang != "hi":
            return []
        key = learn.HI_REVERSE.get(unit)
        key_part = []
        if key and key.isalpha():
            key_part = [
                ("Shift के साथ " if key.isupper() else "बिना Shift के ")
                + drills.say_key(key.lower())
                + " दबाओ।"
            ]
        if unit in drills.SWAR_NAMES:
            return ["यह स्वतंत्र स्वर है। मात्रा नहीं।"] + key_part
        if unit in drills.MATRA_TO_SWAR:
            return [
                "यह मात्रा व्यंजन के बाद लिखते हैं।",
                "जैसे " + "क" + unit + " में पहले क, फिर मात्रा।",
            ] + key_part
        return []

    def lessonTarget(self):
        st = self.learnState
        if not st:
            return ""
        if st.get("game"):
            return st["game"].get("target") or ""
        if st.get("guide"):
            g = st["guide"]
            return g["seq"][g["i"]] if g["i"] < len(g["seq"]) else ""
        return self.learnCurrentWord()

    def lessonHint(self, e=None):
        """Alt+H: the finger hint for the NEXT outstanding letter only.

        Never dumps the whole word, never names already-typed letters,
        never reveals letters ahead. Missing Letter refuses: its next
        letter IS the puzzle answer."""
        st = self.learnState
        if not st or st.get("awaiting"):
            return
        from . import fingermap

        lang = st["lang"]
        game = st.get("game")
        if game and game.get("kind") == "missing":
            self.repeatGameTarget(
                [
                    (
                        "इस खेल में मदद से उत्तर खुल जाएगा। शब्द फिर सुनने के लिए Alt R दबाओ।"
                        if lang == "hi"
                        else "A hint would reveal the answer here. Alt R repeats the word."
                    )
                ]
            )
            return
        unit = self.lessonTarget()
        if not unit:
            instructions = st.get("lesson", {}).get("instructions", "")
            if instructions:
                self.lessonSpeak([instructions])
            return
        # Locate the next outstanding character.
        pos = 0
        if game and game.get("target"):
            unit = game["target"]
            pos = game.get("pos", 0)
        elif st.get("guide") is not None:
            g = st["guide"]
            unit = g["seq"][g["i"]]
            pos = g.get("pos", 0)
        elif st.get("drill"):
            d = st["drill"]
            word = drills.current_word(d.expected, d.pos)
            if word:
                start = d.expected.rfind(" ", 0, d.pos) + 1
                unit = word
                pos = d.pos - start
        if pos >= len(unit):
            pos = len(unit) - 1
        ch = unit[pos]
        if lang == "hi":
            parts = [drills.hindi_char_name(ch) + "।"]
            key = learn.HI_REVERSE.get(ch)
            if key:
                shifted = key.isupper() or key in '~!@#$%^&*()_+{}|:"<>?'
                bases = {
                    "<": ",",
                    ">": ".",
                    "?": "/",
                    ":": ";",
                    "_": "-",
                    "{": "[",
                    "}": "]",
                    "&": "7",
                    "*": "8",
                    "%": "5",
                    "^": "6",
                    "$": "4",
                    "#": "3",
                }
                bases['"'] = "'"
                base = bases.get(key, key.lower())
                parts.append(
                    ("Shift के साथ " if shifted else "बिना Shift के ")
                    + drills.say_key(base)
                    + " दबाओ।"
                )
            hint = fingermap.finger_hint(ch, "hi")
            if hint:
                parts.append(hint)
        else:
            parts = [drills.say_key(ch) + "."]
            hint = fingermap.finger_hint(ch, "en")
            if hint:
                parts.append(hint)
        if game and game.get("kind") != "alphabet":
            self.repeatGameTarget(parts)
        else:
            self.lessonSpeak(parts)

