"""Pure adaptive response clocks, independent of wx and scored typing.

Three clean quick targets promote one step; two slow/failed targets relax
one step. A single lucky hit never increases difficulty. Letter and word
progress are separate and saved per language, game and lesson.

v13: the game response ladder starts at 5 seconds and tightens 4/3/2/1, as
requested. Difficulty levels are a separate axis (game rules, pools); these
seconds are only the per-target response clock. Speech time is excluded:
the UI arms the clock when the prompt finishes. Word targets get one extra
second per additional character so a long word is not a trap.
"""

LIMITS = (5, 4, 3, 2, 1)
WORD_EXTRA_PER_CHAR = 1.0
WORD_EXTRA_CAP = 5.0


class Pace:
    def __init__(self, level=0):
        self.level = max(0, min(len(LIMITS) - 1, int(level)))
        self.quick = 0
        self.slow = 0

    @property
    def seconds(self):
        return LIMITS[self.level]

    def for_target(self, target):
        """Effective seconds for a specific target (longer for words)."""
        extra = max(0, len(target) - 1) * WORD_EXTRA_PER_CHAR
        return self.seconds + min(extra, WORD_EXTRA_CAP)

    def answer(self, clean, elapsed):
        if clean and elapsed <= self.seconds * 0.65:
            self.quick += 1
            self.slow = 0
            if self.quick >= 3:
                self.level = min(len(LIMITS) - 1, self.level + 1)
                self.quick = 0
        else:
            self.quick = 0
            self.slow += 1
            if self.slow >= 2:
                self.level = max(0, self.level - 1)
                self.slow = 0
        return self.level
