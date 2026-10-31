# Game engines for Typing Coach. Pure logic, no wx: the UI drives timers and
# plays sounds; these classes hold state and score. All games work with an
# English or a Hindi letter/word pool and announce everything by speech.

import random

from .drills import position_hint

EN_LETTERS = "abcdefghijklmnopqrstuvwxyz"
HI_LETTERS = "कखगघचछजझटठडढतथदधनपफबभमयरलवशषसहअआइईउऊएऐओऔ"


class PromptGame:
    """'Press क / press A within N seconds'. The deadline starts at
    `start_secs` (8 by default) and shrinks as the player improves. Score is
    the total time saved. Urgency stage rises as the deadline nears so the UI
    can play low-to-high beeps."""

    def __init__(self, pool, start_secs=8.0, min_secs=3.0, step=0.5, rng=None):
        self.pool = list(pool)
        self.rng = rng or random.Random()
        self.start_secs = start_secs
        self.min_secs = min_secs
        self.step = step
        self.deadline = start_secs
        self.score = 0.0
        self.round = 0
        self.hits = 0
        self.misses = 0
        self.letter = None
        self.over = False

    def next_letter(self):
        self.round += 1
        self.letter = self.rng.choice(self.pool)
        return self.letter

    def answer(self, char, elapsed):
        """Correct -> (True, saved_secs); wrong letter or too late -> miss."""
        if self.over:
            return None
        if char == self.letter and elapsed <= self.deadline:
            saved = max(0.0, self.deadline - elapsed)
            self.score += saved
            self.hits += 1
            if self.hits % 3 == 0 and self.deadline > self.min_secs:
                self.deadline = max(self.min_secs, self.deadline - self.step)
            return (True, round(saved, 2))
        self.misses += 1
        return (False, 0.0)

    def timeout(self):
        self.misses += 1
        return self.letter

    def urgency(self, elapsed):
        """0 none, 1 low beep, 2 mid, 3 high - rises as time runs out."""
        if self.deadline <= 0:
            return 0
        left = self.deadline - elapsed
        frac = left / self.deadline
        if frac > 0.6:
            return 0
        if frac > 0.4:
            return 1
        if frac > 0.2:
            return 2
        return 3


class FallingGame:
    """Letters fall one at a time; type the spoken letter before it lands.
    Landing = miss. Speed ramps up with saves."""

    def __init__(self, pool, start_secs=6.0, min_secs=2.0, rng=None):
        self.pool = list(pool)
        self.rng = rng or random.Random()
        self.fall_secs = start_secs
        self.min_secs = min_secs
        self.saved = 0
        self.lost = 0
        self.letter = None
        self.over = False

    def drop_next(self):
        self.letter = self.rng.choice(self.pool)
        return self.letter

    def answer(self, char):
        if self.letter is None:
            return None
        if char == self.letter:
            self.saved += 1
            hit = self.letter
            self.letter = None
            if self.saved % 4 == 0 and self.fall_secs > self.min_secs:
                self.fall_secs = max(self.min_secs, self.fall_secs - 0.4)
            return ("catch", hit)
        return ("wrong", self.letter)

    def landed(self):
        lost = self.letter
        if lost is not None:
            self.lost += 1
        self.letter = None
        return lost


class BeatTheClock:
    """60 seconds, type as many words as you can."""

    def __init__(self, words, secs=60, rng=None):
        self.words = list(words)
        self.secs = secs
        self.rng = rng or random.Random()
        self.rng.shuffle(self.words)
        self.idx = 0
        self.done = 0
        self.errors = 0

    def current(self):
        if self.idx >= len(self.words):
            self.rng.shuffle(self.words)
            self.idx = 0
        return self.words[self.idx]

    def submitted(self, text):
        ok = text.strip() == self.current()
        if ok:
            self.done += 1
            self.idx += 1
        else:
            self.errors += 1
        return ok


class SurvivalGame:
    """Prompts keep coming, faster each round. Three strikes and it is over."""

    def __init__(self, pool, start_secs=7.0, min_secs=2.5, strikes=3, rng=None):
        self.pool = list(pool)
        self.rng = rng or random.Random()
        self.deadline = start_secs
        self.min_secs = min_secs
        self.strikes_left = strikes
        self.score = 0
        self.letter = None
        self.over = False

    def next_letter(self):
        self.letter = self.rng.choice(self.pool)
        return self.letter

    def answer(self, char, elapsed):
        if self.over:
            return None
        if char == self.letter and elapsed <= self.deadline:
            self.score += 1
            self.deadline = max(self.min_secs, self.deadline - 0.3)
            return (True, self.strikes_left)
        return self.strike()

    def strike(self):
        self.strikes_left -= 1
        if self.strikes_left <= 0:
            self.over = True
        return (False, self.strikes_left)


class LetterHunt:
    """Find a letter from spoken position hints (uses the finger database)."""

    def __init__(self, letters, rng=None):
        self.letters = [c for c in letters if position_hint(c)]
        self.rng = rng or random.Random()
        self.target = None
        self.found = 0
        self.tries = 0

    def next_target(self):
        self.target = self.rng.choice(self.letters)
        return self.target

    def hint(self):
        return position_hint(self.target)

    def answer(self, char):
        self.tries += 1
        if char.lower() == (self.target or "").lower():
            self.found += 1
            return True
        return False


class RaceGame:
    """Type a fixed word list against the clock; result is compared with the
    stored best so the player races their own record."""

    def __init__(self, words, rng=None):
        self.words = list(words)
        self.rng = rng or random.Random()
        self.rng.shuffle(self.words)
        self.words = self.words[:12]
        self.idx = 0
        self.errors = 0

    def current(self):
        return self.words[self.idx] if self.idx < len(self.words) else None

    def submitted(self, text):
        cur = self.current()
        if cur is None:
            return None
        ok = text.strip() == cur
        if ok:
            self.idx += 1
        else:
            self.errors += 1
        return ok

    def finished(self):
        return self.idx >= len(self.words)


def pool_for(course, kind="letters"):
    if course == "hi":
        return HI_LETTERS if kind == "letters" else []
    return EN_LETTERS


SPEED_LEVELS_MS = [5000, 4000, 3000, 2000, 1000, 900, 700, 500]
SPEED_PER_LEVEL = 20
SPEED_PASS = 0.80


class SpeedPress:
    """Shrinking-clock press game. One letter at a time; the clock starts
    when the announcement ends (the UI gives `elapsed` in milliseconds from
    that moment). Twenty letters per level; eighty percent or better advances
    to the next, shorter level; otherwise the level repeats. Pure logic:
    the UI owns timers, ticks and sounds."""

    def __init__(self, pool, level=1, rng=None):
        self.pool = [c for c in pool if c and not c.isspace()] or ["a"]
        self.rng = rng or random.Random()
        self.level = max(1, min(level, len(SPEED_LEVELS_MS)))
        self.target = None
        self.hits = 0
        self.misses = 0
        self.round_hits = 0
        self.round_tries = 0
        self.over = False
        self.passed = False

    def limit_ms(self):
        return SPEED_LEVELS_MS[self.level - 1]

    def tick_ms(self):
        """Gap between tick sounds: one second on long levels, quicker on
        the sub-second levels so the clock stays audible."""
        return min(1000, max(150, self.limit_ms() // 3))

    def next_letter(self):
        if self.round_tries >= SPEED_PER_LEVEL:
            self.finish_round()
            return None
        if not getattr(self, "draw_bag", None):
            self.draw_bag = list(dict.fromkeys(self.pool))
            self.rng.shuffle(self.draw_bag)
        self.target = self.draw_bag.pop()
        return self.target

    def answer(self, char, elapsed_ms):
        """True hit when the right key lands inside the limit."""
        if self.over or self.target is None:
            return None
        self.round_tries += 1
        if char == self.target and elapsed_ms <= self.limit_ms():
            self.hits += 1
            self.round_hits += 1
            return True
        self.misses += 1
        return False

    def timeout(self):
        if self.over or self.target is None:
            return None
        self.round_tries += 1
        self.misses += 1
        return self.target

    def finish_round(self):
        """Close the level: advance at the pass mark, repeat below it."""
        if self.over:
            return self.passed
        total = self.round_hits + (self.round_tries - self.round_hits)
        acc = self.round_hits / self.round_tries if self.round_tries else 0.0
        self.passed = acc >= SPEED_PASS
        if self.passed and self.level < len(SPEED_LEVELS_MS):
            self.level += 1
        return self.passed

    def stop(self):
        self.over = True
