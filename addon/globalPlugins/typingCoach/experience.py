"""Learn-only input, chapter flow and accessible adaptive games.

Scored Practice/Timed/Exam do not call these input handlers. All timing uses
monotonic clocks and identity/generation checks. Speech completion arms a
response clock; no old 60-second round runs in parallel.
"""

import random, time
import wx
from . import curriculum, learn, drills, hindiHints, fingermap
from .adaptive import Pace
from .lessonSpeech import (
    Gap,
    Verbatim,
    GAP_FRAMING_MS,
    GAP_WORD_SPELLING_MS,
    GAP_SPELL_LETTER_MS,
    GAP_SPELL_HEADER_MS,
)

GAME_KINDS = (
    "hunt",
    "rescue",
    "words",
    "missing",
    "speed",
    "sprint",
    "survival",
    "streak",
    "odd",
    "echo",
    "hands",
    "pairs",
    "chain",
    "perfect",
    "sentence",
    "reverse",
    "digits",
    "symbols",
    "mix",
)
GAME_NAMES_EN = (
    "Find and Type",
    "Save the Letters",
    "Word Rescue",
    "Missing Letter",
    "Beat Your Best",
    "One-Minute Sprint",
    "Survival",
    "Streak Builder",
    "Odd One Out",
    "Echo Pairs",
    "Hand to Hand",
    "Tell Them Apart",
    "Word Chain",
    "Perfect or Restart",
    "Sentence Dash",
    "Type It Back",
    "Digit Run",
    "Symbol Hunt",
    "Mixed Challenge",
)
GAME_NAMES_HI = (
    "खोजो और लिखो",
    "अक्षर बचाओ",
    "शब्द बचाओ",
    "छूटा अक्षर",
    "अपना रिकॉर्ड सुधारो",
    "एक मिनट की दौड़",
    "तीन जान बचाओ",
    "लगातार सही की लय",
    "अलग अक्षर पहचानो",
    "प्रतिध्वनि जोड़े",
    "दोनों हाथ की लय",
    "मिलते-जुलते पहचानो",
    "शब्द शृंखला",
    "बिना गलती पूरा शब्द",
    "वाक्य दौड़",
    "उल्टा लिखो",
    "अंक दौड़",
    "चिह्न खोज",
    "मिश्रण चुनौती",
)
# Round lengths: fixed-count games use these totals; sprint is one minute;
# survival ends on three lost lives.
GAME_TOTALS = {"hunt": 30, "echo": 12, "chain": 12, "perfect": 12, "sentence": 8, "reverse": 12, "digits": 15, "mix": 15, "symbols": 20}

# User-approved variety redesign (Oct 25): the nineteen games play as
# distinct experiences, not nineteen labels on one timed loop. Only the
# speed and pressure games run a response clock; listening, memory,
# accuracy, thinking and practice games have no per-target clock at all.
# Groups: ear (missing/odd/pairs), memory (echo/reverse/digits), accuracy
# (perfect/streak/hands), thinking (chain), practice (hunt/symbols),
# speed (speed/sprint/sentence), pressure (rescue/survival/words/mix).
UNTIMED_GAME_KINDS = frozenset((
    "hunt", "missing", "odd", "echo", "pairs", "reverse",
    "perfect", "streak", "hands", "digits", "symbols", "chain",
))
GAME_INTROS_EN = {
    "hunt": "Learning game. Letters first, then words. Find the right key and type it. No clock - learn at your own pace.",
    "rescue": "Pressure game. A letter is falling. Type it before time runs out; the meter shows how long is left.",
    "words": "Pressure game. Whole words, one at a time, each with its own clock. Three lives: a word that runs out of time costs one life.",
    "missing": "Listening game. A word is spoken. Type the one letter I ask for. No clock - Alt+R repeats the word.",
    "speed": "Speed game. Type each target as fast as you can and beat your best time.",
    "sprint": "Speed game. One minute. Type each target before its clock runs out. I will count your correct, wrong and timed-out answers.",
    "survival": "Pressure game. Three lives. A target that runs out of time costs one life. Prompts get quicker as you save more.",
    "streak": "Accuracy game. Type each target right the first time. Build the longest clean streak you can. No clock - only first-try-correct counts.",
    "odd": "Listening game. Three letters are spoken. Two are the same. Type the different one. No clock - Alt+R repeats.",
    "echo": "Memory game. A short sequence is spoken. Type it back in the same order. No clock - sequences grow as you succeed and shrink after a mistake.",
    "hands": "Accuracy game. Targets alternate between your left and right hand. Keep the rhythm going. No clock - only clean typing grows the rhythm.",
    "pairs": "Listening game. Two look-alike letters are spoken. Listen to both, then type the one I ask for. No clock - Alt+R repeats.",
    "chain": "Thinking game. Type each word. The next word begins with the last letter of the word you finished. No clock - think as long as you like.",
    "perfect": "Accuracy game. Type the whole word without a single mistake. One wrong key starts the word over. No clock - accuracy wins, not speed.",
    "sentence": "Speed game. Type the full sentence, spaces included. Longer sentences get more seconds.",
    "reverse": "Memory game. A short sequence is spoken. Type it back in reverse order. No clock - sequences grow as you succeed and shrink after a mistake.",
    "digits": "Memory game. Numbers, spoken one digit at a time. Type the digits you hear. No clock - strings grow as you succeed and shrink after a mistake.",
    "symbols": "Key-practice game. One symbol at a time. Type the symbol you hear. No clock - find each key at your own pace.",
    "mix": "Pressure game. A short mix of letters, numbers and symbols, spoken one character at a time. Type exactly what you hear before time runs out.",
}
GAME_INTROS_HI = {
    "hunt": "\u0938\u0940\u0916\u0928\u0947 \u0915\u093e \u0916\u0947\u0932\u0964 \u092a\u0939\u0932\u0947 \u0905\u0915\u094d\u0937\u0930, \u092b\u093f\u0930 \u0936\u092c\u094d\u0926\u0964 \u0938\u0939\u0940 \u0915\u0941\u0902\u091c\u0940 \u0922\u0942\u0901\u0922\u094b \u0914\u0930 \u0932\u093f\u0916\u094b\u0964 \u0907\u0938 \u0916\u0947\u0932 \u092e\u0947\u0902 \u0918\u0921\u093c\u0940 \u0928\u0939\u0940\u0902 - \u0905\u092a\u0928\u0940 \u0930\u092b\u093c\u094d\u0924\u093e\u0930 \u0938\u0947 \u0938\u0940\u0916\u094b\u0964",
    "rescue": "\u0926\u092c\u093e\u0935 \u0915\u093e \u0916\u0947\u0932\u0964 \u0905\u0915\u094d\u0937\u0930 \u0917\u093f\u0930 \u0930\u0939\u093e \u0939\u0948\u0964 \u0938\u092e\u092f \u092a\u0942\u0930\u093e \u0939\u094b\u0928\u0947 \u0938\u0947 \u092a\u0939\u0932\u0947 \u0932\u093f\u0916\u094b; \u092e\u0940\u091f\u0930 \u092c\u091a\u093e \u0938\u092e\u092f \u0926\u093f\u0916\u093e\u0924\u093e \u0939\u0948\u0964",
    "words": "\u0926\u092c\u093e\u0935 \u0915\u093e \u0916\u0947\u0932\u0964 \u092a\u0942\u0930\u0947 \u0936\u092c\u094d\u0926, \u090f\u0915-\u090f\u0915 \u0915\u0930\u0915\u0947, \u0939\u0930 \u0936\u092c\u094d\u0926 \u0915\u0940 \u0905\u092a\u0928\u0940 \u0918\u0921\u093c\u0940\u0964 \u0924\u0940\u0928 \u091c\u093e\u0928 - \u0938\u092e\u092f \u092a\u0942\u0930\u093e \u0939\u0941\u0906 \u0924\u094b \u090f\u0915 \u091c\u093e\u0928 \u091c\u093e\u090f\u0917\u0940\u0964",
    "missing": "\u0938\u0941\u0928\u0928\u0947 \u0915\u093e \u0916\u0947\u0932\u0964 \u090f\u0915 \u0936\u092c\u094d\u0926 \u0938\u0941\u0928\u093e\u092f\u093e \u091c\u093e\u090f\u0917\u093e\u0964 \u0909\u0938\u0915\u093e \u092a\u0942\u091b\u093e \u0917\u092f\u093e \u0905\u0915\u094d\u0937\u0930 \u0932\u093f\u0916\u094b\u0964 \u0918\u0921\u093c\u0940 \u0928\u0939\u0940\u0902 - Alt+R \u0938\u0947 \u0936\u092c\u094d\u0926 \u092b\u093f\u0930 \u0938\u0941\u0928\u094b\u0964",
    "speed": "\u0930\u092b\u093c\u094d\u0924\u093e\u0930 \u0915\u093e \u0916\u0947\u0932\u0964 \u0939\u0930 \u0932\u0915\u094d\u0937\u094d\u092f \u091c\u093f\u0924\u0928\u0940 \u091c\u0932\u094d\u0926\u0940 \u0939\u094b \u0938\u0915\u0947 \u0932\u093f\u0916\u094b \u0914\u0930 \u0905\u092a\u0928\u093e \u092c\u0947\u0938\u094d\u091f \u0938\u092e\u092f \u0924\u094b\u0921\u093c\u094b\u0964",
    "sprint": "\u0930\u092b\u093c\u094d\u0924\u093e\u0930 \u0915\u093e \u0916\u0947\u0932\u0964 \u090f\u0915 \u092e\u093f\u0928\u091f\u0964 \u0939\u0930 \u0932\u0915\u094d\u0937\u094d\u092f \u0938\u092e\u092f \u0938\u0947 \u092a\u0939\u0932\u0947 \u0932\u093f\u0916\u094b\u0964 \u0905\u0902\u0924 \u092e\u0947\u0902 \u0938\u0939\u0940, \u0917\u0932\u0924 \u0914\u0930 \u0938\u092e\u092f \u092a\u0942\u0930\u093e \u0939\u0941\u090f \u0915\u0940 \u0917\u093f\u0928\u0924\u0940 \u0938\u0941\u0928\u093e\u090a\u0901\u0917\u093e\u0964",
    "survival": "\u0926\u092c\u093e\u0935 \u0915\u093e \u0916\u0947\u0932\u0964 \u0924\u0940\u0928 \u091c\u093e\u0928\u0964 \u0938\u092e\u092f \u092a\u0942\u0930\u093e \u0939\u094b\u0928\u0947 \u092a\u0930 \u090f\u0915 \u091c\u093e\u0928 \u091c\u093e\u0924\u0940 \u0939\u0948\u0964 \u091c\u093f\u0924\u0928\u093e \u092c\u091a\u093e\u0913\u0917\u0947, \u0932\u0915\u094d\u0937\u094d\u092f \u0909\u0924\u0928\u0947 \u0924\u0947\u091c\u093c \u0906\u090f\u0901\u0917\u0947\u0964",
    "streak": "\u0936\u0941\u0926\u094d\u0927\u0924\u093e \u0915\u093e \u0916\u0947\u0932\u0964 \u0939\u0930 \u0932\u0915\u094d\u0937\u094d\u092f \u092a\u0939\u0932\u0940 \u092c\u093e\u0930 \u092e\u0947\u0902 \u0938\u0939\u0940 \u0932\u093f\u0916\u094b\u0964 \u0938\u092c\u0938\u0947 \u0932\u0902\u092c\u0940 \u0932\u0917\u093e\u0924\u093e\u0930 \u0938\u0939\u0940 \u0932\u092f \u092c\u0928\u093e\u0913\u0964 \u0918\u0921\u093c\u0940 \u0928\u0939\u0940\u0902 - \u0938\u093f\u0930\u094d\u092b \u092a\u0939\u0932\u0940 \u092c\u093e\u0930 \u0915\u093e \u0938\u0939\u0940 \u0917\u093f\u0928\u0924\u093e \u0939\u0948\u0964",
    "odd": "\u0938\u0941\u0928\u0928\u0947 \u0915\u093e \u0916\u0947\u0932\u0964 \u0924\u0940\u0928 \u0905\u0915\u094d\u0937\u0930 \u0938\u0941\u0928\u093e\u090f \u091c\u093e\u090f\u0901\u0917\u0947\u0964 \u0926\u094b \u090f\u0915 \u091c\u0948\u0938\u0947 \u0939\u0948\u0902\u0964 \u0905\u0932\u0917 \u0905\u0915\u094d\u0937\u0930 \u0932\u093f\u0916\u094b\u0964 \u0918\u0921\u093c\u0940 \u0928\u0939\u0940\u0902 - Alt+R \u0938\u0947 \u092b\u093f\u0930 \u0938\u0941\u0928\u094b\u0964",
    "echo": "\u092f\u093e\u0926\u0926\u093e\u0936\u094d\u0924 \u0915\u093e \u0916\u0947\u0932\u0964 \u091b\u094b\u091f\u093e \u0915\u094d\u0930\u092e \u0938\u0941\u0928\u094b \u0914\u0930 \u0935\u0948\u0938\u093e \u0915\u093e \u0935\u0948\u0938\u093e \u0932\u093f\u0916\u094b\u0964 \u0918\u0921\u093c\u0940 \u0928\u0939\u0940\u0902 - \u0938\u0939\u0940 \u092a\u0930 \u0915\u094d\u0930\u092e \u0932\u0902\u092c\u093e, \u0917\u0932\u0924\u0940 \u092a\u0930 \u091b\u094b\u091f\u093e \u0939\u094b\u0917\u093e\u0964",
    "hands": "\u0936\u0941\u0926\u094d\u0927\u0924\u093e \u0915\u093e \u0916\u0947\u0932\u0964 \u0932\u0915\u094d\u0937\u094d\u092f \u092c\u093e\u0930\u0940 \u092c\u093e\u0930\u0940 \u0938\u0947 \u092c\u093e\u090f\u0901 \u0914\u0930 \u0926\u093e\u090f\u0901 \u0939\u093e\u0925 \u0915\u0940 \u0915\u0941\u0902\u091c\u093f\u092f\u094b\u0902 \u092a\u0930 \u0906\u090f\u0901\u0917\u0947\u0964 \u0932\u092f \u092c\u0928\u093e\u090f \u0930\u0916\u094b\u0964 \u0918\u0921\u093c\u0940 \u0928\u0939\u0940\u0902 - \u0938\u093f\u0930\u094d\u092b \u0938\u0939\u0940 \u0932\u093f\u0916\u093e\u0908 \u0938\u0947 \u0932\u092f \u092c\u0922\u093c\u0947\u0917\u0940\u0964",
    "pairs": "\u0938\u0941\u0928\u0928\u0947 \u0915\u093e \u0916\u0947\u0932\u0964 \u0926\u094b \u092e\u093f\u0932\u0924\u0947-\u091c\u0941\u0932\u0924\u0947 \u0905\u0915\u094d\u0937\u0930 \u0938\u0941\u0928\u093e\u090f \u091c\u093e\u090f\u0901\u0917\u0947\u0964 \u0926\u094b\u0928\u094b\u0902 \u0938\u0941\u0928\u094b, \u092b\u093f\u0930 \u091c\u094b \u0915\u0939\u093e \u091c\u093e\u090f \u0935\u0939\u0940 \u0932\u093f\u0916\u094b\u0964 \u0918\u0921\u093c\u0940 \u0928\u0939\u0940\u0902 - Alt+R \u0938\u0947 \u092b\u093f\u0930 \u0938\u0941\u0928\u094b\u0964",
    "chain": "\u0938\u094b\u091a \u0915\u093e \u0916\u0947\u0932\u0964 \u0939\u0930 \u0936\u092c\u094d\u0926 \u0932\u093f\u0916\u094b\u0964 \u0905\u0917\u0932\u093e \u0936\u092c\u094d\u0926 \u092a\u093f\u091b\u0932\u0947 \u092a\u0942\u0930\u0947 \u0936\u092c\u094d\u0926 \u0915\u0947 \u0906\u0916\u093f\u0930\u0940 \u0905\u0915\u094d\u0937\u0930 \u0938\u0947 \u0936\u0941\u0930\u0942 \u0939\u094b\u0917\u093e\u0964 \u0918\u0921\u093c\u0940 \u0928\u0939\u0940\u0902 - \u091c\u093f\u0924\u0928\u093e \u091a\u093e\u0939\u094b \u0938\u094b\u091a\u094b\u0964",
    "perfect": "\u0936\u0941\u0926\u094d\u0927\u0924\u093e \u0915\u093e \u0916\u0947\u0932\u0964 \u092a\u0942\u0930\u093e \u0936\u092c\u094d\u0926 \u092c\u093f\u0928\u093e \u090f\u0915 \u092d\u0940 \u0917\u0932\u0924\u0940 \u0915\u0947 \u0932\u093f\u0916\u094b\u0964 \u090f\u0915 \u0917\u0932\u0924 \u0915\u0941\u0902\u091c\u0940 \u0914\u0930 \u0936\u092c\u094d\u0926 \u092b\u093f\u0930 \u0938\u0947 \u0936\u0941\u0930\u0942 \u0939\u094b\u0917\u093e\u0964 \u0918\u0921\u093c\u0940 \u0928\u0939\u0940\u0902 - \u091c\u0940\u0924 \u0936\u0941\u0926\u094d\u0927\u0924\u093e \u092e\u0947\u0902 \u0939\u0948, \u0930\u092b\u093c\u094d\u0924\u093e\u0930 \u092e\u0947\u0902 \u0928\u0939\u0940\u0902\u0964",
    "sentence": "\u0930\u092b\u093c\u094d\u0924\u093e\u0930 \u0915\u093e \u0916\u0947\u0932\u0964 \u092a\u0942\u0930\u093e \u0935\u093e\u0915\u094d\u092f \u0916\u093e\u0932\u0940 \u091c\u0917\u0939 \u0938\u092e\u0947\u0924 \u0932\u093f\u0916\u094b\u0964 \u0932\u0902\u092c\u0947 \u0935\u093e\u0915\u094d\u092f \u0915\u0947 \u0932\u093f\u090f \u091c\u093c\u094d\u092f\u093e\u0926\u093e \u0938\u0947\u0915\u0902\u0921 \u092e\u093f\u0932\u0947\u0902\u0917\u0947\u0964",
    "reverse": "\u092f\u093e\u0926\u0926\u093e\u0936\u094d\u0924 \u0915\u093e \u0916\u0947\u0932\u0964 \u091b\u094b\u091f\u093e \u0915\u094d\u0930\u092e \u0938\u0941\u0928\u094b \u0914\u0930 \u0909\u0938\u0947 \u0909\u0932\u094d\u091f\u093e \u0932\u093f\u0916\u094b\u0964 \u0918\u0921\u093c\u0940 \u0928\u0939\u0940\u0902 - \u0938\u0939\u0940 \u092a\u0930 \u0915\u094d\u0930\u092e \u0932\u0902\u092c\u093e, \u0917\u0932\u0924\u0940 \u092a\u0930 \u091b\u094b\u091f\u093e \u0939\u094b\u0917\u093e\u0964",
    "digits": "\u092f\u093e\u0926\u0926\u093e\u0936\u094d\u0924 \u0915\u093e \u0916\u0947\u0932\u0964 \u0928\u0902\u092c\u0930 \u090f\u0915-\u090f\u0915 \u0905\u0902\u0915 \u092c\u094b\u0932\u0947 \u091c\u093e\u090f\u0901\u0917\u0947\u0964 \u091c\u094b \u0938\u0941\u0928\u094b \u0935\u0939\u0940 \u0932\u093f\u0916\u094b\u0964 \u0918\u0921\u093c\u0940 \u0928\u0939\u0940\u0902 - \u0938\u0939\u0940 \u092a\u0930 \u0928\u0902\u092c\u0930 \u0932\u0902\u092c\u0947, \u0917\u0932\u0924\u0940 \u092a\u0930 \u091b\u094b\u091f\u0947 \u0939\u094b\u0902\u0917\u0947\u0964",
    "symbols": "\u0915\u0941\u0902\u091c\u0940-\u0905\u092d\u094d\u092f\u093e\u0938 \u0915\u093e \u0916\u0947\u0932\u0964 \u090f\u0915 \u092c\u093e\u0930 \u092e\u0947\u0902 \u090f\u0915 \u091a\u093f\u0939\u094d\u0928\u0964 \u091c\u094b \u091a\u093f\u0939\u094d\u0928 \u0938\u0941\u0928\u094b \u0935\u0939\u0940 \u0932\u093f\u0916\u094b\u0964 \u0918\u0921\u093c\u0940 \u0928\u0939\u0940\u0902 - \u0905\u092a\u0928\u0940 \u0930\u092b\u093c\u094d\u0924\u093e\u0930 \u0938\u0947 \u0915\u0941\u0902\u091c\u0940 \u0922\u0942\u0901\u0922\u094b\u0964",
    "mix": "\u0926\u092c\u093e\u0935 \u0915\u093e \u0916\u0947\u0932\u0964 \u0905\u0915\u094d\u0937\u0930, \u0928\u0902\u092c\u0930 \u0914\u0930 \u091a\u093f\u0939\u094d\u0928\u094b\u0902 \u0915\u093e \u091b\u094b\u091f\u093e \u092e\u093f\u0936\u094d\u0930\u0923, \u090f\u0915-\u090f\u0915 \u0935\u0930\u094d\u0923\u0964 \u0938\u092e\u092f \u0938\u0947 \u092a\u0939\u0932\u0947 \u091c\u094b \u0938\u0941\u0928\u094b \u0935\u0939\u0940 \u0932\u093f\u0916\u094b\u0964",
}

# Confusable pairs for Tell Them Apart: only pairs whose both members are in
# the taught pool are offered, so a learner never meets untaught letters.
CONF_PAIRS_EN = (
    ("b", "d"), ("p", "q"), ("i", "l"), ("e", "a"), ("m", "n"),
    ("u", "v"), ("s", "z"), ("f", "t"), ("c", "o"), ("g", "j"),
)
CONF_PAIRS_HI = (
    ("ब", "व"), ("श", "ष"), ("स", "श"), ("ट", "त"), ("ड", "द"),
    ("ठ", "थ"), ("ढ", "ध"), ("च", "छ"), ("ज", "झ"), ("ख", "ग"),
    ("न", "ण"), ("कि", "की"), ("कु", "कू"), ("के", "कै"), ("को", "कौ"),
)


class ExperienceMixin:
    def courseLessons(self, lang):
        return curriculum.course(lang)

    def modal(self, dlg, focus=None):
        st = self.learnState if self.state == "learn" else None
        game = st.get("game") if st else None
        timed = game and game.get("kind") != "alphabet"
        if timed:
            game["gen"] += 1
            game["clock_start"] = None
        result = super().modal(dlg, focus)
        if (
            timed
            and self.learnState is st
            and st.get("game") is game
            and game.get("target")
        ):
            self.repeatGameTarget()
        return result

    def ensureLearnerName(self):
        ui = self.store.data["ui"]
        if ui.get("name") or ui.get("name_prompted"):
            return True
        dlg = wx.Dialog(
            self,
            title="Learner name (optional)",
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        box = wx.BoxSizer(wx.VERTICAL)
        box.Add(
            wx.StaticText(
                dlg,
                label="Save your name once for occasional Learn feedback, or continue without a name. You can change it in Settings.",
            ),
            0,
            wx.EXPAND | wx.ALL,
            10,
        )
        name = wx.TextCtrl(dlg, value="")
        name.SetName("Learner name (optional)")
        name.SetMaxLength(60)
        box.Add(name, 0, wx.EXPAND | wx.ALL, 10)
        row = wx.WrapSizer(wx.HORIZONTAL)
        save = wx.Button(dlg, wx.ID_OK, "Save name")
        skip = wx.Button(dlg, wx.ID_CANCEL, "Continue without name")
        row.Add(save, 0, wx.ALL, 6)
        row.Add(skip, 0, wx.ALL, 6)
        box.Add(row, 0, wx.EXPAND)
        dlg.SetSizer(box)
        dlg.SetSize((600, 300))
        dlg.SetMinSize((450, 280))
        try:
            result = self.modal(dlg, skip)
            ui["name"] = name.GetValue().strip() if result == wx.ID_OK else ""
            ui["name_prompted"] = True
            try:
                self.store.save()
            except Exception:
                ui["name_prompted"] = False
                self.message(
                    "Name not saved",
                    "The name preference could not be saved. Check write access to the NVDA configuration folder. It may be asked again next time.",
                )
        finally:
            dlg.Destroy()
        return True

    def occasionalName(self, lang):
        ui = self.store.data["ui"]
        if not ui.get("use_name", True) or not self.funFeedback():
            return ""
        count = getattr(self, "_name_count", 0) + 1
        self._name_count = count
        return ui.get("name", "").strip() if count % 5 == 0 else ""

    def silentLearnValue(self, value):
        # ChangeValue does not emit EVT_TEXT or an add-on deletion message.
        self.learnCtl["typing"].ChangeValue(value)
        self.learnCtl["typing"].SetInsertionPointEnd()
        if self.learnState:
            self.learnState["typed_len"] = len(value)
            self.learnState["typed_value"] = value

    def correctionLine(self, lang, mistakes_in_row):
        """Varied playful correction opener from the praise books."""
        if not self.funFeedback():
            return ""
        try:
            return self.praiseBook(lang).correction(mistakes_in_row) or ""
        except Exception:
            return ""

    def wrongLearn(self, got, want):
        st = self.learnState
        if not st:
            return
        lang = st["lang"]
        key = (want, self.lessonTarget())
        if st.get("hint_error_key") != key:
            st["hint_errors"] = 0
            st["hint_error_key"] = key
        st["hint_errors"] = st.get("hint_errors", 0) + 1
        n = st["hint_errors"]
        name = self.occasionalName(lang)
        opener = self.correctionLine(lang, n)
        if lang == "hi":
            if not opener:
                opener = "अरे, यह नहीं।" if n % 3 == 2 else "गलत।"
            parts = [
                opener + ((" " + name + "।") if name and "{name}" not in opener else ""),
                "आपने " + drills.hindi_char_name(got) + " लिखा है।",
                "आपको " + drills.hindi_char_name(want) + " लिखना है।",
            ]
            if n % 3 == 1:
                parts.append(hindiHints.anchor(want))
        else:
            if not opener:
                opener = "Wrong."
            parts = [
                opener + ((", " + name + ".") if name and "{name}" not in opener else ""),
                "You pressed " + self.spokenCharacter(got) + ".",
                "Type " + self.spokenCharacter(want) + ".",
            ]
        # From the fifth successive error on the same target, name the
        # correct finger for THIS target; then every third error after.
        if n >= 5 and (n - 5) % 3 == 0:
            hint = fingermap.finger_hint(want, lang)
            if hint:
                parts.append(hint)
        self.playKind("wrong")
        self._pitch_feedback = True
        self.lessonSpeak(parts, initial_delay=150)

    def framedTargetParts(self, st, target, lang, parts):
        """Repeat/new framing: same target announced again says so, a changed
        target is marked as the next one. First prompt of a session stays
        plain. Alt+R replays do not pass through here."""
        if not parts:
            return parts
        last = st.get("last_spoken_target")
        st["last_spoken_target"] = target
        if last is None:
            return parts
        # v15: the framing word and the target were rushed together; the
        # framing is now its own phrase followed by about a second of
        # silence so the target lands on its own.
        if last == target:
            framing = "फिर से।" if lang == "hi" else "Again."
        else:
            framing = "अब अगला।" if lang == "hi" else "Next."
        return [framing, Gap(GAP_FRAMING_MS)] + parts

    def spellingParts(self, text, lang):
        """Letter-by-letter spelling of a word target, spoken clearly.

        v15: letters get a real gap between them; spelling merged into one
        rush was a source of confusion."""
        header = "वर्तनी।" if lang == "hi" else "Spelling."
        name = drills.hindi_char_name if lang == "hi" else drills.say_key
        end = "।" if lang == "hi" else "."
        parts = [header, Gap(GAP_SPELL_HEADER_MS)]
        for i, c in enumerate(text):
            if i:
                parts.append(Gap(GAP_SPELL_LETTER_MS))
            parts.append(name(c) + end)
        return parts

    def pauseGameClock(self, g):
        """Freeze the live response clock; returns remaining seconds."""
        remaining = max(
            0.05, g.get("deadline", time.monotonic() + 5) - time.monotonic()
        )
        g["gen"] += 1
        g["clock_start"] = None
        return remaining

    def resumeGameClock(self, st, g, remaining):
        gen = g["gen"]

        def resume():
            if self.learnState is st and st.get("game") is g and gen == g["gen"]:
                g["clock_start"] = time.monotonic()
                g["deadline"] = time.monotonic() + remaining
                self.learnGameTick(gen, g)

        return resume

    def gameSpell(self):
        """Alt+S during a game: spell the current word target. Missing
        Letter refuses - spelling would hand over the puzzle answer."""
        st = self.learnState
        g = st.get("game") if st else None
        if not g:
            return True
        lang = st["lang"]
        if g.get("kind") == "missing":
            self.repeatGameTarget(
                [
                    (
                        "वर्तनी बताने से उत्तर खुल जाएगा। शब्द फिर सुनने के लिए Alt R दबाओ।"
                        if lang == "hi"
                        else "Spelling would reveal the answer. Alt R repeats the word."
                    )
                ]
            )
            return True
        target = g.get("target")
        if not target:
            return True
        if g.get("kind") == "sentence":
            # Spelling a whole sentence letter by letter is a lecture; spell
            # only the word at the cursor.
            rest = target[g.get("pos", 0):]
            target = rest.split(" ", 1)[0] or target
        remaining = None
        if g.get("clock_start") is not None:
            remaining = self.pauseGameClock(g)
        parts = self.spellingParts(target, lang)
        if remaining is not None:
            self.lessonSpeak(parts, self.resumeGameClock(st, g, remaining), delay=0)
        else:
            self.lessonSpeak(parts, delay=0)
        return True

    def capsLockOn(self):
        import sys

        if sys.platform != "win32":
            return False
        try:
            import ctypes

            return bool(ctypes.windll.user32.GetKeyState(0x14) & 1)
        except Exception:
            return False

    def capsLockBlocksTarget(self):
        """Capital exercises teach Shift; a latched Caps Lock would cheat
        the lesson, so advancement is gated while it is on."""
        st = self.learnState
        if not st or st.get("lang") != "en":
            return False
        target = self.lessonTarget()
        if not target or not any(c.isupper() for c in target):
            return False
        return self.capsLockOn()

    def capsLockAlert(self):
        now = time.monotonic()
        if now - getattr(self, "_caps_alert_at", 0) < 4:
            return
        self._caps_alert_at = now
        st = self.learnState
        g = st.get("game") if st else None
        after = None
        if g and g.get("clock_start") is not None:
            after = self.resumeGameClock(st, g, self.pauseGameClock(g))
        self.playKind("blocked")
        self.lessonSpeak(
            [
                (
                    "Caps Lock बंद करो। बड़े अक्षर Shift से बनाओ, तभी आगे बढ़ेंगे।"
                    if st and st.get("lang") == "hi"
                    else "Turn Caps Lock off. Use Shift for capitals, then we continue."
                )
            ],
            after,
            delay=0,
            initial_delay=150,
        )

    def guideInput(self, value, new, backspaced):
        st = self.learnState
        gd = st["guide"]
        if backspaced:
            for _ in range(st.get("backspaces", 0)):
                if gd.get("pos", 0) > 0:
                    gd["pos"] -= 1
                elif gd["i"] > 0:
                    gd["i"] -= 1
                    gd["pos"] = len(gd["seq"][gd["i"]]) - 1
        accepted = value[: len(value) - len(new)] if new else value
        for ch in new:
            if not self.learnState or self.learnState.get("awaiting"):
                break
            if ch in "\r\n":
                continue
            unit = gd["seq"][gd["i"]]
            pos = gd.get("pos", 0)
            want = unit[pos]
            if ch != want:
                st["session_errors"] += 1
                gd["wrong_first"].add(gd["i"])
                self.wrongLearn(ch, want)
                continue
            accepted += ch
            gd["pos"] = pos + 1
            st["hint_errors"] = 0
            if gd["pos"] >= len(unit):
                gd["i"] += 1
                gd["pos"] = 0
                if gd["i"] >= len(gd["seq"]):
                    self.silentLearnValue(accepted)
                    st["guide"] = None
                    self.learnRoundsDone(True)
                    return
                # v15: a finished target leaves the field, so the box only
                # ever holds the current target. This also shrinks any
                # accidental select-all overwrite to the current target.
                accepted = ""
                self.lessonFeedback(True, self.learnGuidePrompt)
        self.silentLearnValue(accepted)

    def exerciseInput(self, value, new, backspaced):
        st = self.learnState
        d = st.get("drill")
        if not d:
            return
        if backspaced:
            for _ in range(st.get("backspaces", 0)):
                d.backspace()
        accepted = value[: len(value) - len(new)] if new else value
        for ch in new:
            for event in d.feed(ch):
                if event[0] == "wrong":
                    st["session_errors"] += 1
                    st["mission_errors"] += 1
                    # Remove only the just-rejected committed input. Keep
                    # error counters/first-try errors for accuracy.
                    d.wrong_tail = max(0, d.wrong_tail - 1)
                    word = drills.current_word(d.expected, d.pos)
                    if word and word not in st["retry_words"]:
                        st["retry_words"].append(word)
                    self.wrongLearn(ch, event[2])
                elif event[0] == "correct":
                    accepted += ch
                    st["hint_errors"] = 0
                    if d.pos < len(d.expected) and d.expected[d.pos - 1] == " ":
                        st["mission_words_done"] += 1
                        # v15: the finished word leaves the field; the box
                        # holds only the word being typed now. The drill
                        # position is absolute, so progress is unaffected,
                        # and an accidental select-all can no longer wipe
                        # the whole round back to the first word.
                        accepted = ""
                        word = drills.current_word(d.expected, d.pos)
                        self.lessonSpeak(
                            ["अगला शब्द।" if st["lang"] == "hi" else "Next word."],
                            lambda word=word: self.learnSayWord(word, st["lang"]),
                        )
                    elif (
                        self.store.data["ui"].get("letter_praise", True)
                        and self.funFeedback()
                        and d.pos < len(d.expected)
                        and not d.expected[d.pos].isspace()
                    ):
                        last = d.pos + 1 == len(d.expected) or (
                            d.pos + 1 < len(d.expected)
                            and d.expected[d.pos + 1].isspace()
                        )
                        self.lessonFeedback(
                            True,
                            suffix=(
                                (
                                    "आखिरी अक्षर।"
                                    if st["lang"] == "hi"
                                    else "Last letter."
                                )
                                if last
                                else None
                            ),
                        )
                elif event[0] == "done":
                    self.silentLearnValue(accepted)
                    st["mission_words_done"] += 1
                    if d.passed(learn.PASS_MARK):
                        self.learnFinish(True)
                    else:
                        self.waitLearnChoice(
                            (
                                "अभ्यास पूरा। फिर कोशिश चुनो।"
                                if st["lang"] == "hi"
                                else "Section complete. Choose Repeat for more practice."
                            ),
                            self.learnNextRound,
                            self.learnNextRound,
                        )
                    return
        self.silentLearnValue(accepted)

    def learnFinish(self, passed):
        st = self.learnState
        if not st:
            return
        chapter = st.get("chapter")
        if not chapter:
            return super().learnFinish(passed)
        progress = self.store.data.setdefault("learnProgress", {})
        part = st.get("chapter_part", 0)
        lesson = st["lesson"]
        rec = progress.setdefault(lesson["id"], {})
        rec.update(
            passed=bool(passed) or rec.get("passed", False),
            tried=rec.get("tried", 0) + 1,
            last_mistakes=st.get("session_errors", 0),
            last_seconds=round(time.monotonic() - st["started_at"], 1),
        )
        # New merged chapter completion is only earned after every part
        # has run under its new chapter progress record.
        chapter_rec = progress.setdefault(chapter["id"], {})
        finished = set(chapter_rec.get("sections", []))
        if passed:
            finished.add(part)
        chapter_rec["sections"] = sorted(finished)
        complete = len(finished) == len(chapter["parts"])
        chapter_rec["passed"] = complete
        self.saveStoreQuiet()
        self.refreshLessons()
        index = st["lesson_index"]

        def restart():
            self._chapter_part = part
            self.onLearnStart()

        def next_part():
            self._chapter_part = part + 1
            self.onLearnStart()

        def next_chapter():
            self.learnCtl["lesson"].SetSelection(index + 1)
            self.onLearnStart()

        next_action = (
            next_part
            if part + 1 < len(chapter["parts"])
            else (next_chapter if index + 1 < len(self.courseLessons("hi")) else None)
        )
        summary = ("पाठ पूरा।" if complete else "भाग पूरा।") + " %d गलतियाँ।" % st.get(
            "session_errors", 0
        )
        self.waitLearnChoice(summary, next_action, restart, games_action=True)

    def learnedHiInventory(self, st):
        """Aksharas/matras from every Hindi chapter up to the selected one.

        Chapters teach in a fixed order, so everything in earlier chapters
        counts as taught; nothing from later chapters leaks into targets.
        """
        chapters = self.courseLessons("hi")
        idx = st.get("lesson_index", 0)
        letters = ""
        for ch in chapters[: idx + 1]:
            letters += ch.get("letters", "")
        return set(letters)

    def gamePoolFor(self, st, words=False):
        lesson = st["lesson"]
        originals = learn.HI if st["lang"] == "hi" else learn.EN
        if st["lang"] == "en" and any(
            x in lesson.get("stage", "").lower() for x in ("home", "upper")
        ):
            allowed = set("asdfghjklqwertyuiop")
            items = []
            for item in originals:
                items += item.get("words", [])
            items += ["there", "have", "last"]
        else:
            allowed = set(lesson.get("letters", "") + "".join(lesson.get("units", [])))
            if st["lang"] == "hi":
                # Learned-inventory rule: word targets use only aksharas and
                # matras taught up to the current chapter, never later ones.
                allowed |= self.learnedHiInventory(st)
            items = []
            # For Hindi games use all authored banks, filtered to known
            # target characters when this stage defines a pool.
            for item in originals:
                items += item.get("words", [])
        if words:
            pool = [
                w
                for w in dict.fromkeys(items)
                if w and (not allowed or set(w) <= allowed) and len(w) <= 10
            ]
            if not pool:
                pool = [u for u in lesson.get("units", []) if len(u) > 1]
            if not pool:
                # Honest two-character groups, never advertised as words.
                letters = [x for x in allowed if x.isalpha()]
                pool = [c + c for c in sorted(letters)[:12]]
            return pool
        pool = lesson.get("units") or [
            c for c in lesson.get("letters", "") if not c.isspace()
        ]
        if not pool:
            pool = (
                list("कखगघतथदधचछजझटठडढपफबभमनयरलवशषसह")
                if st["lang"] == "hi"
                else list("asdfghjklqwertyuiop")
            )
        return list(dict.fromkeys(pool))

    def gameHandFor(self, ch, lang):
        """Which hand types this target, or None when unknown."""
        found = (
            fingermap.hindi_finger(ch) if lang == "hi"
            else fingermap.english_finger(ch)
        )
        return found[0] if found else None

    def chooseLearnGame(self, e=None):
        if not self.ensureLearnerName():
            return
        lang = self.learnCourse()
        names = GAME_NAMES_HI if lang == "hi" else GAME_NAMES_EN
        dlg = wx.SingleChoiceDialog(
            self,
            "Choose a game. All games use the selected lesson language.",
            "Learn games",
            list(names),
        )
        dlg.SetSize((600, 700))
        dlg.SetMinSize((520, 620))
        index = None
        try:
            if self.modal(dlg) == wx.ID_OK:
                index = dlg.GetSelection()
        finally:
            # Destroy FIRST: closing the modal generates a focus-change
            # announcement, and on NVDA a focus change cancels speech in
            # progress. The rules intro must only speak once nothing is
            # left that could cancel it (device-reported bug: games opened
            # with a long silence and no audible rules/Enter prompt).
            dlg.Destroy()
        if index is not None:
            wx.CallAfter(self._beginChosenGame, index, lang)

    def _beginChosenGame(self, index, lang):
        # Runs after the dialog-close focus event has been processed.
        self._chosen_game = GAME_KINDS[index]
        lessons = self.courseLessons(lang)
        selected = max(0, min(self.learnCtl["lesson"].GetSelection(), len(lessons) - 1))
        item = lessons[selected]
        base = item["parts"][-1] if item.get("parts") else item
        self.learnStop()
        self.state = "learn"
        self.setLearnLockdown(True)
        self.learnCtl["typing"].Enable(True)
        self.learnCtl["typing"].SetFocus()
        self.learnState = dict(
            lang=lang,
            lesson=base,
            lesson_index=selected,
            game=None,
            typed_len=0,
            input_ready=True,
            standalone=True,
            games_played=0,
            games_left=1,
            total_hits=0,
            total_misses=0,
            session_errors=0,
            started_at=time.monotonic(),
        )
        # Second hop: let the SetFocus(typing) announcement process too,
        # then the rules intro speaks with nothing pending to cancel it.
        wx.CallAfter(self.learnStartGame)

    def symbolPoolFor(self, st):
        """Symbols the authored curriculum teaches for this language, in
        curriculum order. The user explicitly asked for symbol practice;
        the pool stays grounded in authored content, never arbitrary."""
        import string

        originals = learn.HI if st["lang"] == "hi" else learn.EN
        pool = []
        for item in originals:
            chars = item.get("letters", "") + "".join(item.get("units", []))
            for c in chars:
                if c in string.punctuation and c not in pool:
                    pool.append(c)
        return pool

    def mixPoolFor(self, st):
        """Taught letters plus digits plus taught symbols, for the mixed
        challenge the user asked for."""
        return self.gamePoolFor(st, False) + list("0123456789") + self.symbolPoolFor(st)

    def offerWarmChoice(self, st, g):
        hi = st["lang"] == "hi"
        summary = (
            "कुछ कुंजियों का अभ्यास बाकी है। दो रास्ते हैं। अभ्यास जारी: उन्हीं कुंजियों का अभ्यास फिर। आगे बढ़ो: अभी शब्दों के साथ खेल जारी - घड़ी नहीं चलेगी; अभ्यास अगली बार फिर होगा।"
            if hi
            else "Some keys still need practice. Two choices. Keep practicing: more practice on those keys. Move ahead: continue to words now - still no clock; the warm-up will run again next time."
        )

        def keep_practicing():
            # Non-trapping: the untimed stage simply continues.
            g["tries"] = 0
            self.learnGameNext()

        def move_ahead():
            # Voluntary, this session only; mastery is NOT recorded, so
            # the warm-up runs again next session. Find and Type has no
            # clock, so moving ahead stays untimed too.
            g["warm_done"] = True
            g["warm_capped"] = True
            g["warm_tries"] = g["tries"]
            self.learnGameNext()

        self.waitLearnChoice(
            summary,
            keep_practicing,
            move_ahead,
            next_label="अभ्यास जारी" if hi else "Keep practicing",
            repeat_label="आगे बढ़ो" if hi else "Move ahead",
        )

    def gameClockFact(self, kind, g, lang):
        """One plain intro line naming this game's clock: whole-round time,
        per-target seconds, lives, or no timer at all (relaxed games)."""
        hi = lang == "hi"
        g["last_announced_secs"] = None
        if self.store.data["ui"].get("relaxed_games", False):
            return (
                "इस खेल में समय की घड़ी नहीं चलेगी। आराम से लिखो।"
                if hi
                else "No timer in this game. Type at your own pace."
            )
        if kind in UNTIMED_GAME_KINDS:
            return (
                "अपनी रफ़्तार से खेलो।"
                if hi
                else "Play at your own pace."
            )
        phase = (
            "words"
            if kind in ("words", "sentence")
            else "letters"
        )
        secs = g["paces"][phase].seconds
        g["last_announced_secs"] = secs
        fact = (
            "हर लक्ष्य के लिए अभी %d सेकंड।" % secs
            if hi
            else "Each target gets %d seconds for now." % secs
        )
        if kind == "sprint":
            return (
                "पूरा खेल 1 मिनट का है। " + fact
                if hi
                else "The whole game lasts 1 minute. " + fact
            )
        if kind in ("survival", "words"):
            line = (
                "तीन जान हैं। " + fact
                if hi
                else "You have 3 lives. " + fact
            )
            return (
                line + " लंबे शब्दों के लिए कुछ सेकंड और मिलते हैं।"
                if hi and kind == "words"
                else line + " Longer words get a few more seconds."
                if kind == "words"
                else line
            )
        if kind == "sentence":
            return (
                "पहले शब्द के लिए %d सेकंड, फिर हर अगले शब्द के लिए 4 सेकंड और।"
                % secs
                if hi
                else "%d seconds for the first word, plus 4 more for every extra word."
                % secs
            )
        if kind == "mix":
            return (
                fact + " लंबे मिश्रण के लिए कुछ सेकंड और मिलते हैं।"
                if hi
                else fact + " Longer strings get a few more seconds."
            )
        return fact

    def gameLimitChangeParts(self, st, g, phase):
        """Announcement when the per-target allowance actually changes
        (adaptive ladder or letters-to-words phase), so the player always
        knows the current limit. Silent in relaxed games and warm-up."""
        if (
            self.store.data["ui"].get("relaxed_games", False)
            or g.get("warm")
            or g["kind"] in UNTIMED_GAME_KINDS
        ):
            return []
        secs = g["paces"][phase].seconds
        if g.get("last_announced_secs") == secs:
            return []
        g["last_announced_secs"] = secs
        return [
            (
                "अब हर लक्ष्य %d सेकंड का है।" % secs
                if st["lang"] == "hi"
                else "Now each target gets %d seconds." % secs
            )
        ]

    READY_QUESTION = {
        "en": "Ready? Press Enter.",
        "hi": "तैयार हो तो एंटर दबाओ।",
    }

    def learnReadyGate(self, parts, action):
        """Speak the intro/instructions immediately, then hold for a human
        Enter: no estimate or callback-dependent wait stands between the
        learner and the start. The Enter itself starts the action; other
        keys during the wait are ignored and never counted."""
        st = self.learnState
        if not st:
            return
        st["await_ready"] = True
        st["ready_action"] = action
        st["ready_parts"] = list(parts)
        q = self.READY_QUESTION["hi" if st.get("lang") == "hi" else "en"]
        # Keep whatever is already readable (a speed run's full sentence,
        # the lesson's authored instructions) and add the question below
        # it; the wait must never hide the thing being asked about.
        existing = self.learnCtl["feedback"].GetValue().strip()
        fb = self.learnCtl["feedback"]
        fb.SetValue((existing + "\n\n" + q) if existing else q)
        # Caret/viewport to the TOP: the thing being asked about (the
        # sentence target, the instructions) stays visible first.
        try:
            fb.SetInsertionPoint(0)
            fb.ShowPosition(0)
        except Exception:
            pass
        # The Learn page scrolls: bring the feedback line (the sentence
        # target, the instructions) into the visible area, so the user
        # never has to scroll to read what is being asked.
        page = self.areaPages.get("Learn Typing")
        try:
            if page is not None:
                rng = page.GetScrollRange(wx.VERTICAL)
                if rng > 0:
                    # Feedback is the last control: the range end puts it
                    # fully in view (ScrollChildIntoView can undershoot
                    # while layout is still pending).
                    page.Scroll(-1, rng)
        except Exception:
            pass
        self.lessonSpeak(list(parts) + [q], None, delay=0)

    def learnReadyGo(self):
        st = self.learnState
        if not st or not st.get("await_ready"):
            return
        action = st.get("ready_action")
        st["await_ready"] = False
        st["ready_action"] = None
        st["ready_parts"] = None
        # The learner pressed Enter: stop any instruction still sounding
        # and start now.
        self.cancelLessonSpeech()
        if action:
            action()

    def learnStartGame(self):
        st = self.learnState
        if not st:
            return
        kind = (
            getattr(self, "_chosen_game", None)
            if st.get("standalone")
            else GAME_KINDS[st.get("games_played", 0) % len(GAME_KINDS)]
        )
        if not st.get("standalone"):
            st["games_left"] = len(GAME_KINDS) - st.get("games_played", 0)
        pace_state = self.store.data["ui"].get("adaptive_paces", {})
        g = dict(
            kind=kind,
            target=None,
            pos=0,
            hits=0,
            misses=0,
            tries=0,
            gen=0,
            clock_start=None,
            # Gameplay seconds start at the learner's ready Enter (the
            # first learnGameNext call), never at instruction time: the
            # user asked that understanding before start is untimed.
            started_at=None,
            clean=True,
            bag=[],
            phase="letters",
            paces={},
            tokens=3,
            strikes=3,
            timeouts=0,
            streak=0,
            best_streak=0,
            echo_level=0,
            confirm_queue=[],
            confirmed=[],
            since_confirm=99,
            confirming=False,
            draining=False,
            trio=None,
        )
        # Durable resume: the untimed warm-up is mastery practice, not a
        # ritual. Once completed for this lesson and game it stays done
        # across app restarts; only a fresh lesson runs it again.
        warm_key = "%s:%s:%s" % (st["lang"], st["lesson"]["id"], kind)
        g["warm_key"] = warm_key
        g["warm_done"] = bool(
            self.store.data["ui"].get("warm_done", {}).get(warm_key)
        )
        saved_warm = self.store.data["ui"].get("warm_progress", {}).get(warm_key, {})
        g["warm_hits"] = dict(saved_warm.get("hits", {}))
        g["warm_missed"] = set(saved_warm.get("missed", []))
        g["warm_capped"] = False
        st["game"] = g
        self.learnCtl["rescue_meter"].Show(kind == "rescue")
        self.learnCtl["rescue_label"].Show(kind == "rescue")
        self.areaPages["Learn Typing"].Layout()
        for phase in ("letters", "words"):
            key = "%s:%s:%s:%s" % (st["lang"], st["lesson"]["id"], kind, phase)
            g["paces"][phase] = Pace(pace_state.get(key, 0))
        self.silentLearnValue("")
        st["input_ready"] = True
        name = (GAME_NAMES_HI if st["lang"] == "hi" else GAME_NAMES_EN)[
            GAME_KINDS.index(kind)
        ]
        if kind in UNTIMED_GAME_KINDS:
            generic = (
                "लक्ष्य सुनो, फिर लिखो।"
                if st["lang"] == "hi"
                else "Listen, then type."
            )
        else:
            generic = (
                "लक्ष्य सुनो, फिर लिखो। समय आपकी गति के साथ बदलेगा।"
                if st["lang"] == "hi"
                else "Listen, then type. The response time adapts to your play."
            )
        intro = [
            name + "।" if st["lang"] == "hi" else name + ".",
            generic,
        ]
        extra = (GAME_INTROS_HI if st["lang"] == "hi" else GAME_INTROS_EN).get(kind)
        if extra:
            intro.append(extra)
        intro.append(self.gameClockFact(kind, g, st["lang"]))
        if kind == "rescue":
            self.gameEffect("fall_start")
        # The rules stay readable while waiting: put them in the feedback
        # box so the ready gate's question lands below them, and the
        # Lesson instructions button re-speaks them until Enter starts.
        self.learnCtl["feedback"].SetValue(
            "\n".join(str(piece) for piece in intro)
        )
        # Ready gate (user-designed flow): rules speak at once, then the
        # learner presses Enter to start; no timed wait before control.
        self.learnReadyGate(intro, self.learnGameNext)

    def gameEffect(self, kind):
        if self.store.data["ui"].get("game_sounds", True):
            self.playKind(kind)

    def gameWordParts(self, st, word):
        """Word announcement; the first encounter of a word adds its
        spelling, later encounters stay plain (Alt+S spells on demand)."""
        parts = self.wordParts(word, st["lang"])
        seen = st.setdefault("seen_words", set())
        key = (st["lang"], word)
        if key not in seen and len(word) > 1:
            seen.add(key)
            parts = parts + [Gap(GAP_WORD_SPELLING_MS)] + self.spellingParts(word, st["lang"])
        return parts

    def learnGameNext(self):
        st = self.learnState
        if not st or not st.get("game"):
            return
        g = st["game"]
        kind = g["kind"]
        if g.get("started_at") is None:
            # First target after the ready Enter: the play clock and the
            # sprint round start here, so a long ready wait never counts.
            g["started_at"] = time.monotonic()
            if kind == "sprint":
                g["round_end"] = g["started_at"] + 60
        if kind == "sprint" and time.monotonic() >= g.get("round_end", float("inf")):
            if g.get("confirm_queue"):
                g["draining"] = True
            else:
                self.learnGameEnd()
                return
        if kind in ("survival", "words") and g.get("strikes", 3) <= 0:
            if g.get("confirm_queue"):
                g["draining"] = True
            else:
                self.learnGameEnd()
                return
        total = GAME_TOTALS.get(kind, 24)
        # The untimed mastery warm-up is practice, not part of the game
        # count: Find and Type runs its full timed course after it ends.
        warm_active = kind == "hunt" and not g.get("warm_done", False)
        if kind == "hunt":
            total += g.get("warm_tries", 0)
        if kind not in ("sprint", "survival") and not warm_active and g["tries"] >= total:
            if g.get("confirm_queue"):
                g["draining"] = True
            else:
                self.learnGameEnd()
                return
        if kind == "sprint":
            phase = (
                "words"
                if time.monotonic() - g["started_at"] > 30
                and self.gamePoolFor(st, True)
                else "letters"
            )
        else:
            phase = (
                "words"
                if kind in ("words", "missing", "chain", "perfect", "sentence")
                or (kind == "hunt" and g["tries"] >= 15 and not warm_active)
                else "letters"
            )
        if phase != g["phase"]:
            g["bag"] = []
        g["phase"] = phase
        if kind == "digits":
            # Number practice the user asked for: spoken one digit at a
            # time, starting at 2-3 digits. The digit pool is the teaching
            # content itself, so it is not gated on a numbers lesson.
            pool = list("0123456789")
        elif kind == "symbols":
            pool = self.symbolPoolFor(st)
        elif kind == "mix":
            pool = self.mixPoolFor(st)
        else:
            pool = self.gamePoolFor(st, phase == "words")
        if not pool:
            self.learnGameEnd()
            return
        # Twice-correct confirmation: an error-streak target that was just
        # typed correctly comes back once within the next few targets.
        confirming = False
        if (
            g.get("confirm_queue")
            and (g.get("draining") or g.get("since_confirm", 99) >= 2)
            and kind
            not in ("missing", "odd", "echo", "pairs", "reverse", "chain", "digits")
        ):
            target = g["confirm_queue"].pop(0)
            confirming = True
            g["since_confirm"] = 0
        else:
            g["since_confirm"] = g.get("since_confirm", 0) + 1
            if not g["bag"]:
                g["bag"] = pool[:]
                random.shuffle(g["bag"])
            target = g["bag"].pop()
        g["confirming"] = confirming
        # Feedback 4 staging: Find and Type opens with untimed key targets
        # before the clock starts; words only follow letter practice.
        # The warm-up lasts until every letter in the pool has been typed
        # right once (trouble keys repeat), with a safety cap so nobody is
        # trapped. Completion is remembered across sessions.
        was_warm = g.get("warm", False)
        g["warm"] = warm_active
        g["full_word"] = target
        g["missing_index"] = None
        if kind == "missing":
            # Avoid splitting Hindi combining clusters. A first base
            # consonant is a clear accessible missing-letter challenge.
            candidates = [
                i
                for i, c in enumerate(target)
                if c.isalpha() and not ("\u093a" <= c <= "\u094d")
            ]
            index = random.choice(candidates or [0])
            g["missing_index"] = index
            g["missing_ordinal"] = (
                candidates.index(index) + 1 if index in candidates else 1
            )
            target = target[index]
        if kind == "echo" and not confirming:
            n = 2 + min(3, g.get("echo_level", 0))
            target = "".join(random.choice(pool) for _ in range(n))
            g["full_word"] = target
        if kind == "digits" and not confirming:
            # Start short: 2-3 digits, longer strings only after success.
            # A string, never an int: leading zeros stay meaningful.
            n = 2 + min(2, g.get("digit_level", 0))
            target = "".join(random.choice("0123456789") for _ in range(n))
            g["full_word"] = target
        if kind == "mix" and not confirming:
            n = 2 + min(1, g.get("mix_level", 0))
            target = "".join(random.choice(pool) for _ in range(n))
            g["full_word"] = target
        if kind == "hands" and confirming:
            # Confirm replay: the target is fixed; the hand cue must
            # describe THIS target, not a fresh random one.
            g["side"] = self.gameHandFor(target, st["lang"])
        if kind == "hands" and not confirming:
            sides = {"left": [], "right": []}
            for c in pool:
                hand = self.gameHandFor(c, st["lang"])
                if hand in sides:
                    sides[hand].append(c)
            want_side = "right" if g.get("side") == "left" else "left"
            if sides["left"] and sides["right"]:
                target = random.choice(sides[want_side])
                g["side"] = want_side
            else:
                # A pool without both hands cannot alternate; play it plain.
                target = random.choice(pool)
                g["side"] = None
            g["full_word"] = target
        if kind == "pairs":
            table = CONF_PAIRS_HI if st["lang"] == "hi" else CONF_PAIRS_EN
            usable = [(a, b) for a, b in table if a in pool and b in pool]
            if usable:
                a, b = random.choice(usable)
                target = random.choice((a, b))
                g["pair"] = (a, b)
            else:
                # No confusable pair taught yet: plain letter target.
                g["pair"] = None
            g["full_word"] = target
        if kind == "chain":
            anchor = g.get("chain_anchor")
            followers = (
                [w for w in pool if w and w[0] == anchor] if anchor else []
            )
            if followers:
                target = random.choice(followers)
                g["chain_used"] = True
            else:
                g["chain_used"] = False
            g["full_word"] = target
        if kind == "sentence" and not confirming:
            words = [w for w in pool if " " not in w]
            n = min(len(words), random.choice((3, 4, 5)))
            target = " ".join(random.sample(words, n))
            g["full_word"] = target
        if kind == "reverse":
            singles = [u for u in pool if len(u) == 1]
            if len(singles) < 3:
                singles = [
                    c for c in st["lesson"].get("letters", "") if c.isalpha()
                ]
            n = 2 + min(2, g.get("reverse_level", 0))
            forward = "".join(random.choice(singles) for _ in range(n))
            g["full_word"] = forward
            target = forward[::-1]
        g.update(target=target, pos=0, clock_start=None, clean=True, gen=g["gen"] + 1)
        gen = g["gen"]
        self.silentLearnValue("")
        if kind == "missing":
            parts = [
                (
                    "शब्द: " + g["full_word"] + "।"
                    if st["lang"] == "hi"
                    else "Word: " + g["full_word"] + "."
                ),
                (
                    "अक्षर नंबर %d लिखो।" % (g["missing_ordinal"])
                    if st["lang"] == "hi"
                    else "Type letter number %d." % (g["missing_ordinal"])
                ),
            ]
        elif kind == "odd":
            others = [c for c in pool if c != target] or [target]
            distractor = random.choice(others)
            trio = [target, distractor, distractor]
            random.shuffle(trio)
            g["trio"] = trio
            if st["lang"] == "hi":
                parts = ["तीन अक्षर सुनो।"]
                parts += [drills.hindi_char_name(t) + "।" for t in trio]
                parts.append("अलग अक्षर लिखो।")
            else:
                parts = ["Listen to three letters."]
                parts += [drills.say_key(t) + "." for t in trio]
                parts.append("Type the different one.")
        elif kind == "echo":
            if st["lang"] == "hi":
                parts = ["सुनो और वापस लिखो।"]
                parts += [drills.hindi_char_name(c) + "।" for c in target]
            else:
                parts = ["Type this back."]
                parts += [self.spokenCharacter(c) + "." for c in target]
        elif kind == "hands" and g.get("side"):
            cue = (
                ("बाएँ हाथ।" if g["side"] == "left" else "दाएँ हाथ।")
                if st["lang"] == "hi"
                else ("Left hand." if g["side"] == "left" else "Right hand.")
            )
            parts = [cue] + self.targetParts(target, st["lang"], g["tries"])
        elif kind == "pairs" and g.get("pair"):
            a, b = g["pair"]
            if st["lang"] == "hi":
                parts = ["दो अक्षर सुनो।"]
                parts += [drills.hindi_char_name(a) + "।", drills.hindi_char_name(b) + "।"]
                parts.append("लिखो " + drills.hindi_char_name(target) + "।")
            else:
                parts = ["Two letters."]
                parts += [drills.say_key(a) + ".", drills.say_key(b) + "."]
                parts.append("Type " + drills.say_key(target) + ".")
        elif kind == "sentence":
            # Honest naming: a chapter with no real words yet gets rows of
            # letter groups, announced as such, never as sentences.
            groups_only = all(len(w) <= 2 for w in target.split())
            if groups_only:
                parts = [
                    (
                        "अक्षर-समूहों की कतार लिखो।"
                        if st["lang"] == "hi"
                        else "Type the row of letter groups."
                    )
                ]
            else:
                parts = [
                    "वाक्य लिखो।" if st["lang"] == "hi" else "Type the sentence."
                ]
            for w in target.split():
                parts += self.gameWordParts(st, w)
        elif kind == "reverse":
            if st["lang"] == "hi":
                parts = ["सुनो और उल्टा लिखो।"]
                parts += [drills.hindi_char_name(c) + "।" for c in g["full_word"]]
            else:
                parts = ["Type it back in reverse."]
                parts += [self.spokenCharacter(c) + "." for c in g["full_word"]]
        elif kind == "digits":
            # One digit at a time; a whole-number reading would hide the
            # individual keys (and any leading zero).
            if st["lang"] == "hi":
                parts = ["नंबर।"]
                parts += [drills.hindi_char_name(c) + "।" for c in target]
            else:
                parts = ["Number."]
                parts += [drills.say_key(c) + "." for c in target]
        elif kind == "mix":
            # No per-target "mix" prefix: the intro states the game once;
            # repeating it before every target is noise (user feedback).
            if st["lang"] == "hi":
                parts = [drills.hindi_char_name(c) + "।" for c in target]
            else:
                parts = [drills.say_key(c) + "." for c in target]
        else:
            parts = (
                self.gameWordParts(st, target)
                if phase == "words"
                else self.targetParts(target, st["lang"], g["tries"])
            )
        if was_warm and not g["warm"] and kind == "hunt":
            if g.get("warm_capped"):
                line = (
                    "कुछ कुंजियों का अभ्यास बाकी है, इसलिए अगली बार बिना समय का अभ्यास फिर होगा। अभी आगे बढ़ते हैं।"
                    if st["lang"] == "hi"
                    else "Some keys still need practice, so the untimed warm-up will run again next time. Moving on for now."
                )
            else:
                line = (
                    "अभ्यास पूरा। अब शब्द भी लिखो। इस खेल में घड़ी नहीं है।"
                    if st["lang"] == "hi"
                    else "Warm-up complete. Now words too - still no clock in this game."
                )
            parts.insert(0, line)
        if kind not in ("missing", "odd", "echo", "pairs", "reverse"):
            if confirming:
                parts = [
                    ("पुष्टि के लिए, फिर से।" if st["lang"] == "hi" else "Once more, to confirm.")
                ] + parts
            else:
                parts = self.framedTargetParts(st, g["full_word"], st["lang"], parts)
        parts = self.gameLimitChangeParts(st, g, phase) + parts
        self.learnCtl["feedback"].SetValue(
            "%s. Target %d of %d. %s" % (g["kind"], g["tries"] + 1, total, target)
        )
        self.lessonSpeak(parts, lambda: self.learnGameClockStart(gen, g), delay=0)
    def gameLimit(self, game):
        """Effective response seconds for the live target: adaptive letter
        ladder (5/4/3/2/1) plus a small per-character allowance for words;
        survival tightens further as hits accumulate."""
        target = game.get("target") or "x"
        if game["kind"] == "sentence":
            # Whole-second allowance per word; the per-letter cap used for
            # single words would make a sentence a trap.
            count = target.count(" ") + 1
            limit = game["paces"][game["phase"]].seconds + 4 * (count - 1)
        else:
            limit = game["paces"][game["phase"]].for_target(target)
        if game["kind"] == "survival":
            limit = max(1.0, limit - 0.2 * (game["hits"] // 5))
        return limit

    def userArmGameClock(self, st, g):
        """The user typed while the prompt audio was still playing. Their
        input counts immediately - typed work is never swallowed - but the
        response clock itself still starts only when the prompt audio
        finishes (learnGameClockStart). Typing early never shortens the
        answer window. Navigation keys never reach this path: only text
        committed to the Typing field does."""
        if g.get("clock_start") is not None:
            return
        g["clock_start"] = time.monotonic()
        g["deadline"] = None
        g["clock_pending"] = False

    def learnGameClockStart(self, gen, game=None):
        st = self.learnState
        if not st or st.get("game") is not game or game["gen"] != gen:
            return
        user_started = game.get("clock_start") is not None
        if not user_started:
            game["clock_start"] = time.monotonic()
        game["deadline"] = None
        game["clock_pending"] = False
        if (
            self.store.data["ui"].get("relaxed_games", False)
            or game.get("warm")
            or game["kind"] in UNTIMED_GAME_KINDS
        ):
            return
        if not getattr(self, "_lesson_terminal_seen", False):
            # No grounded audio-end signal from this synth (no index
            # support, or the marker was lost). Never arm from a guess:
            # the target stays untimed until the user's first key, and
            # the clock starts there - no response time is consumed.
            game["clock_pending"] = True
            note = (
                "इस लक्ष्य की घड़ी आपकी पहली key से शुरू होगी।"
                if st["lang"] == "hi"
                else "This target's clock starts on your first key."
            )
            current = self.learnCtl["feedback"].GetValue()
            if note not in current:
                self.learnCtl["feedback"].SetValue((current + " " + note).strip())
            if not game.get("pending_announced"):
                game["pending_announced"] = True
                self.lessonSpeak([note], None, delay=0)
            return
        # The window is measured from the grounded audio end (now), never
        # backdated to an eager first key: typing early must not cost time.
        game["deadline"] = time.monotonic() + self.gameLimit(game)
        self.learnGameTick(gen, game)

    def learnGameTick(self, gen, game=None):
        st = self.learnState
        if (
            not st
            or st.get("game") is not game
            or game["gen"] != gen
            or game.get("clock_start") is None
        ):
            return
        if self.store.data["ui"].get("relaxed_games", False):
            return
        if game.get("deadline") is None:
            return
        left = game["deadline"] - time.monotonic()
        limit = self.gameLimit(game)
        if game["kind"] == "rescue":
            percent = max(0, min(100, int(100 * left / limit)))
            self.learnCtl["rescue_meter"].SetValue(percent)
            self.learnCtl["rescue_label"].SetLabel(
                "Rescue time remaining: %d%%" % percent
            )
        if left <= 0:
            self.learnGameTimeout(gen, game)
            return
        # Urgency cadence: the ticking accelerates as time runs out.
        frac = max(0.0, left / limit)
        if frac > 0.6:
            interval, effect = 1000, "clock_tick"
        elif frac > 0.4:
            interval, effect = 600, "urg1"
        elif frac > 0.2:
            interval, effect = 350, "urg2"
        else:
            interval, effect = 180, "urg3"
        if not getattr(self, "_lesson_speech_busy", False):
            self.gameEffect(effect)
        wx.CallLater(
            min(interval, max(25, int(left * 1000))), self.learnGameTick, gen, game
        )
    def learnGameTimeout(self, gen, game=None):
        st = self.learnState
        if not st or st.get("game") is not game or game["gen"] != gen:
            return
        g = game
        kind = g["kind"]
        hi = st["lang"] == "hi"
        g["paces"][g["phase"]].answer(False, g["paces"][g["phase"]].seconds)
        g["gen"] += 1
        g["target"] = None
        g["clock_start"] = None
        g["clean"] = False
        g["tries"] += 1
        if kind == "chain":
            g["chain_anchor"] = None
            g["chain_len"] = 0
        extra = []
        if kind in ("survival", "words"):
            g["strikes"] = g.get("strikes", 3) - 1
            self.gameEffect("fall_miss")
            left = g["strikes"]
            if left > 0:
                extra = [("जान गई। %d बाकी।" % left) if hi else ("Life lost. %d left." % left)]
        else:
            g["misses"] += 1
            if kind == "sprint":
                g["timeouts"] = g.get("timeouts", 0) + 1
            self.gameEffect("fall_miss" if kind == "rescue" else "prompt_timeout")
        self.lessonSpeak(
            [("समय पूरा।" if hi else "Time up.")]
            + extra
            + [("अगला लक्ष्य।" if hi else "Next target.")],
            self.learnGameNext,
        )
    def learnGameKey(self, ch):
        st = self.learnState
        if not st or not st.get("game") or st.get("awaiting"):
            return
        if st.get("await_ready"):
            return
        g = st["game"]
        if g.get("kind") == "alphabet":
            return self.alphabetKey(ch)
        if not g.get("target"):
            return
        if g.get("clock_start") is None:
            # First key ahead of the prompt audio: it starts the clock and
            # counts, it is never swallowed.
            self.userArmGameClock(st, g)
        if (
            not self.store.data["ui"].get("relaxed_games", False)
            and g.get("deadline") is not None
            and time.monotonic() >= g["deadline"]
        ):
            self.learnGameTimeout(g["gen"], g)
            return
        if g.get("clock_pending"):
            # Deliberate start: the user began typing; arm the clock now.
            g["clock_pending"] = False
            g["clock_start"] = time.monotonic()
            g["deadline"] = g["clock_start"] + self.gameLimit(g)
            self.learnGameTick(g["gen"], g)
        want = g["target"][g["pos"]]
        if ch != want:
            g["misses"] += 1
            g["clean"] = False
            self.wrongLearn(ch, want)
            # Pause the response clock for corrective speech. Its new
            # callback resumes the remainder, not a fresh full window.
            if g.get("deadline") is not None:
                remaining = self.pauseGameClock(g)
                resume = self.resumeGameClock(st, g, remaining)
            else:
                resume = None
            parts = getattr(self, "_lesson_resume", (["Try again."], None, 0))[0]
            if g.get("kind") == "perfect":
                # One wrong key restarts the word from the beginning.
                g["pos"] = 0
                self.silentLearnValue("")
                parts = parts + [
                    (
                        "फिर से पूरा शब्द लिखो।"
                        if st["lang"] == "hi"
                        else "Now retype the whole word."
                    )
                ]
            self._pitch_feedback = True
            self.lessonSpeak(parts, resume, delay=0, initial_delay=150)
            return
        g["pos"] += 1
        if g["pos"] < len(g["target"]):
            return
        elapsed = time.monotonic() - g["clock_start"]
        g["hits"] += 1
        g["tries"] += 1
        if not g.get("warm"):
            g["paces"][g["phase"]].answer(g["clean"], elapsed)
        else:
            # Warm-up evidence: a key counts as learned only when typed
            # clean. Trouble keys re-enter the bag so they come back.
            if g["phase"] == "letters":
                pool = self.gamePoolFor(st, False)
                key = g["full_word"]
                if g["clean"]:
                    hits = g.setdefault("warm_hits", {})
                    hits[key] = hits.get(key, 0) + 1
                else:
                    g.setdefault("warm_missed", set()).add(key)
                    if key not in g.get("bag", []):
                        g.setdefault("bag", []).append(key)
                # A key is learned on a clean type; a key ever missed needs
                # the twice-correct confirmation, not a clean-once pass.
                hits = g.get("warm_hits", {})
                missed = g.get("warm_missed", set())
                # Durable partial progress: an interrupted warm-up resumes
                # where it stopped instead of starting over.
                self.store.data["ui"].setdefault("warm_progress", {})[
                    g.get("warm_key", "")
                ] = {"hits": dict(hits), "missed": sorted(missed)}
                done = all(
                    hits.get(k, 0) >= (2 if k in missed else 1) for k in pool
                )
            else:
                done = False
            if done:
                # Durable mastery is grounded only in real clean completion.
                g["warm_done"] = True
                g["warm_tries"] = g["tries"]
                ui = self.store.data["ui"]
                ui.setdefault("warm_done", {})[g.get("warm_key", "")] = True
                ui.get("warm_progress", {}).pop(g.get("warm_key", ""), None)
                self.saveStoreQuiet()
            elif g["tries"] >= len(self.gamePoolFor(st, False)) + 8:
                # Safety cap: never trap, never record mastery. Offer a
                # deliberate choice: more untimed practice, or move on to
                # the timed stage for this session only (warm-up still
                # runs again next session). The choice replaces the normal
                # completion advance.
                g["target"] = None
                g["clock_start"] = None
                g["gen"] += 1
                self.saveStoreQuiet()
                self.offerWarmChoice(st, g)
                return
        if g["kind"] == "streak":
            if g["clean"]:
                g["streak"] = g.get("streak", 0) + 1
                if g["streak"] > g.get("best_streak", 0):
                    g["best_streak"] = g["streak"]
                if g["streak"] >= 3:
                    self.gameEffect("streak")
            else:
                g["streak"] = 0
        if g["kind"] == "echo":
            if g["clean"]:
                g["echo_level"] = min(3, g.get("echo_level", 0) + 1)
            else:
                g["echo_level"] = max(0, g.get("echo_level", 0) - 1)
        if g["kind"] == "reverse":
            if g["clean"]:
                g["reverse_level"] = min(2, g.get("reverse_level", 0) + 1)
            else:
                g["reverse_level"] = max(0, g.get("reverse_level", 0) - 1)
        if g["kind"] == "digits":
            if g["clean"]:
                g["digit_level"] = min(2, g.get("digit_level", 0) + 1)
            else:
                g["digit_level"] = max(0, g.get("digit_level", 0) - 1)
        if g["kind"] == "mix" and g["clean"]:
            g["mix_level"] = min(1, g.get("mix_level", 0) + 1)
        if g["kind"] == "hands":
            if g["clean"]:
                g["streak"] = g.get("streak", 0) + 1
                if g["streak"] > g.get("best_streak", 0):
                    g["best_streak"] = g["streak"]
            else:
                g["streak"] = 0
        if g["kind"] == "chain":
            if g["clean"]:
                anchor = next(
                    (c for c in reversed(g["full_word"]) if c.isalpha()), None
                )
                g["chain_anchor"] = anchor
                if g.get("chain_used"):
                    g["chain_len"] = g.get("chain_len", 0) + 1
                    g["best_chain"] = max(g.get("best_chain", 0), g["chain_len"])
            else:
                g["chain_anchor"] = None
                g["chain_len"] = 0
        # Twice-correct confirmation bookkeeping.
        confirm_ack = None
        if g.get("confirming"):
            if g["clean"]:
                g.setdefault("confirmed", []).append(g["full_word"])
                confirm_ack = (
                    "पक्का हुआ।" if st["lang"] == "hi" else "Confirmed."
                )
            elif not g.get("draining") and len(g.get("confirm_queue", [])) < 4:
                # Re-queue once for a later retry - never during the
                # end-of-game drain, so the drain always terminates.
                g["confirm_queue"].append(g["full_word"])
            g["confirming"] = False
        elif (
            not g["clean"]
            and not g.get("warm")
            and g["kind"]
            not in ("missing", "odd", "echo", "pairs", "reverse", "chain", "digits")
        ):
            g.setdefault("confirm_queue", []).append(g["full_word"])
        g["target"] = None
        g["clock_start"] = None
        g["gen"] += 1
        if g["kind"] == "rescue":
            self.gameEffect("fall_catch")
        self.lessonFeedback(True, self.learnGameNext, suffix=confirm_ack)
    def learnGameEnd(self):
        st = self.learnState
        if not st:
            return
        g = st.get("game")
        if not g:
            return
        st["game"] = None
        g["gen"] += 1
        self.learnCtl["rescue_meter"].Hide()
        self.learnCtl["rescue_label"].Hide()
        st["games_played"] = st.get("games_played", 0) + 1
        st["games_left"] = max(0, st.get("games_left", 1) - 1)
        st["total_hits"] = st.get("total_hits", 0) + g["hits"]
        st["total_misses"] = st.get("total_misses", 0) + g["misses"]
        elapsed = round(time.monotonic() - (g.get("started_at") or time.monotonic()), 1)
        if g["kind"] == "sprint":
            self.gameEffect("sprint_end")
        ui = self.store.data["ui"]
        saved = ui.setdefault("adaptive_paces", {})
        for phase, pace in g["paces"].items():
            saved[
                "%s:%s:%s:%s" % (st["lang"], st["lesson"]["id"], g["kind"], phase)
            ] = pace.level
        key = "adaptive12:%s:%s:%s:%s" % (
            st["lang"],
            st["lesson"]["id"],
            g["kind"],
            "untimed"
            if ui.get("relaxed_games", False)
            or g["kind"] in UNTIMED_GAME_KINDS
            else "timed",
        )
        if g["kind"] == "streak":
            rank = [g.get("best_streak", 0), g["hits"], -g["misses"]]
        else:
            rank = [g["hits"], -g["misses"], -elapsed]
        old = self.store.data.setdefault("bestScores", {}).get(key, {})
        # Timing base changed in v17: play seconds now start at the ready
        # Enter, older records included instruction speech. Elapsed is only
        # a tiebreak between records with the SAME base; across bases only
        # hits/misses decide, so old records stay valid and are never
        # silently reset on an incompatible seconds comparison.
        old_rank = old.get("rank", [])
        if not old:
            best = True
        elif old.get("timing_base") != "ready-enter":
            best = rank[:2] > old_rank[:2]
        else:
            best = rank > old_rank
        if best:
            self.store.data["bestScores"][key] = dict(
                rank=rank, hits=g["hits"], mistakes=g["misses"], seconds=elapsed,
                timing_base="ready-enter",
            )
        self.saveStoreQuiet()
        hi = st["lang"] == "hi"
        if g["kind"] == "sprint":
            summary = (
                "एक मिनट पूरी। %d सही। %d गलत। %d समय पूरा हुए।"
                % (g["hits"], g["misses"], g.get("timeouts", 0))
                if hi
                else "One minute done. %d correct. %d wrong. %d timed out."
                % (g["hits"], g["misses"], g.get("timeouts", 0))
            )
        elif g["kind"] == "survival":
            summary = (
                "खेल पूरा। %d लक्ष्य बचाए।" % g["hits"]
                if hi
                else "Game over. %d targets saved." % g["hits"]
            )
        elif g["kind"] == "words":
            summary = (
                "खेल पूरा। %d शब्द बचाए।" % g["hits"]
                if hi
                else "Game over. %d words saved." % g["hits"]
            )
        elif g["kind"] == "streak":
            summary = (
                "खेल पूरा। सबसे लंबी लय %d। कुल %d सही।"
                % (g.get("best_streak", 0), g["hits"])
                if hi
                else "Game complete. Longest streak %d. %d correct."
                % (g.get("best_streak", 0), g["hits"])
            )
        elif g["kind"] == "hands":
            summary = (
                "खेल पूरा। सबसे लंबी हाथों की लय %d। कुल %d सही।"
                % (g.get("best_streak", 0), g["hits"])
                if hi
                else "Game complete. Longest hand rhythm %d. %d correct."
                % (g.get("best_streak", 0), g["hits"])
            )
        elif g["kind"] == "chain":
            summary = (
                "खेल पूरा। सबसे लंबी शृंखला %d शब्द। कुल %d सही।"
                % (g.get("best_chain", 0), g["hits"])
                if hi
                else "Game complete. Longest chain %d words. %d correct."
                % (g.get("best_chain", 0), g["hits"])
            )
        elif g["kind"] == "perfect":
            summary = (
                "खेल पूरा। %d शब्द बिना गलती पूरे। %d बार रुके।"
                % (g["hits"], g["misses"])
                if hi
                else "Game complete. %d words typed perfectly. %d restarts."
                % (g["hits"], g["misses"])
            )
        elif g["kind"] == "sentence":
            summary = (
                "खेल पूरा। %d वाक्य पूरे। %d गलतियाँ।"
                % (g["hits"], g["misses"])
                if hi
                else "Game complete. %d sentences done. %d mistakes."
                % (g["hits"], g["misses"])
            )
        elif g["kind"] == "reverse":
            summary = (
                "खेल पूरा। सबसे लंबा उल्टा क्रम %d अक्षर। कुल %d सही।"
                % (2 + g.get("reverse_level", 0), g["hits"])
                if hi
                else "Game complete. Longest reversed sequence %d letters. %d correct."
                % (2 + g.get("reverse_level", 0), g["hits"])
            )
        else:
            summary = (
                "खेल पूरा। %d सही। %d गलतियाँ। %.1f सेकंड।"
                % (g["hits"], g["misses"], elapsed)
                if hi
                else "Game complete. %d saved; %d mistakes; %.1f seconds."
                % (g["hits"], g["misses"], elapsed)
            )
        if best:
            summary += " नया रिकॉर्ड।" if st["lang"] == "hi" else " Personal best."
        played = st["games_played"]

        def repeat():
            st["games_played"] = played - 1
            st["games_left"] += 1
            self.learnStartGame()

        if st.get("standalone"):
            next_action = None
        elif st["games_left"] > 0:
            next_action = self.learnStartGame
        else:

            def done():
                self.learnFinish(True)

            next_action = done
        self.waitLearnChoice(summary, next_action, repeat)

    def repeatGameTarget(self, parts=None):
        st = self.learnState
        if not st:
            return
        if st.get("await_ready"):
            # During the ready gate Alt+R re-reads the instructions (and
            # the speed-run target) instead of doing nothing.
            held = list(st.get("ready_parts") or [])
            if held:
                q = self.READY_QUESTION["hi" if st.get("lang") == "hi" else "en"]
                self.lessonSpeak(held + [q], None, delay=0)
            return
        if not st.get("game"):
            return
        g = st["game"]
        if not g.get("target"):
            return
        if g["kind"] == "alphabet":
            self.lessonSpeak(["Alphabet run. Continue in order."])
            return
        g["gen"] += 1
        g["clock_start"] = None
        gen = g["gen"]
        self.lessonSpeak(
            parts or self.wordParts(g["target"], st["lang"]),
            lambda: self.learnGameClockStart(gen, g),
            delay=0,
        )

    def wordParts(self, text, lang):
        # Targets are Verbatim: a danda or other symbol the learner must
        # type keeps its character instead of being sanitized as ornament.
        if lang == "hi":
            return self.targetParts(text, lang) if len(text) == 1 else [Verbatim(text)]
        return [Verbatim(self.caseText(text))]

    def spokenCharacter(self, ch):
        if ch.isascii() and ch.isdigit():
            return drills.say_key(ch)
        return ("\ufff0" if ch.isupper() else "") + drills.say_key(ch.lower())

    def caseText(self, text):
        """Speech-only capitalization tokens, never stored as target text.

        Initial cap: one case cue then the word. All caps: cue then letter
        names separated by real breaks. Mixed case: cue per uppercase,
        each letter explicitly spelled, preserving case information.
        """
        from .coaching import dictation_speech

        output = []
        for word in text.split():
            letters = [c for c in word if c.isalpha()]
            if not any(c.isupper() for c in letters):
                output.append(dictation_speech(word))
                continue
            if word[0].isupper() and sum(c.isupper() for c in letters) == 1:
                output.append("\ufff0" + dictation_speech(word.lower()))
            elif letters and all(c.isupper() for c in letters):
                output.append(
                    "\ufff0"
                    + "\ufff1".join(
                        (
                            drills.say_key(c.lower())
                            if c.isalpha()
                            else dictation_speech(c)
                        )
                        for c in word
                    )
                )
            else:
                output.append(
                    "\ufff1".join(
                        ("\ufff0" if c.isupper() else "") + drills.say_key(c.lower())
                        for c in word
                    )
                )
        return " ".join(output)

    def caseSequence(self, text):
        from speech.commands import BeepCommand, BreakCommand

        sequence = []
        buf = []
        for c in text:
            if c in ("\ufff0", "\ufff1"):
                if buf:
                    sequence.append("".join(buf))
                    buf = []
                if c == "\ufff0":
                    sequence += [BeepCommand(2000, 35), BreakCommand(80)]
                else:
                    sequence.append(BreakCommand(200))
            else:
                buf.append(c)
        if buf:
            sequence.append("".join(buf))
        return sequence

    def onLearnText(self, e=None):
        st = self.learnState
        if not st or self.state != "learn":
            return
        if st.get("await_ready"):
            # Ready-gate Enter is not composition- or Caps-sensitive; skip
            # the Hindi settle deferral and Caps gate (handled in super).
            return super().onLearnText(e)
        if self.capsLockBlocksTarget():
            # Capital work teaches Shift. While Caps Lock is latched, input
            # is not validated and a throttled alert explains the gate.
            self.capsLockAlert()
            return
        if st.get("lang") == "hi" and not getattr(self, "_settled_hindi", False):
            # Let an IME replace its transient suffix before comparing.
            # Only the settled event is checked. This is not an OS-level
            # composition proof; real Windows input methods need testing.
            generation = getattr(self, "_hindi_edit_gen", 0) + 1
            self._hindi_edit_gen = generation

            def settled():
                if self.learnState is st and generation == self._hindi_edit_gen:
                    if self.hindiComposing():
                        wx.CallLater(100, settled)
                        return
                    self._settled_hindi = True
                    try:
                        self.onLearnText()
                    finally:
                        self._settled_hindi = False

            wx.CallLater(220, settled)
            return
        return super().onLearnText(e)

    def hindiComposing(self):
        """Do not validate/delete the active Windows IME composition.

        IMM32 supplies composition text for classic IMEs. A TSF-only IME
        may expose no composition here, so composition remains an explicit
        real-device acceptance item; a short settle delay is a second guard.
        """
        import sys

        if sys.platform != "win32":
            return False
        try:
            import ctypes

            imm = ctypes.windll.imm32
            imm.ImmGetContext.argtypes = [ctypes.c_void_p]
            imm.ImmGetContext.restype = ctypes.c_void_p
            imm.ImmGetCompositionStringW.argtypes = [
                ctypes.c_void_p,
                ctypes.c_uint,
                ctypes.c_void_p,
                ctypes.c_uint,
            ]
            imm.ImmReleaseContext.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
            hwnd = self.learnCtl["typing"].GetHandle()
            context = imm.ImmGetContext(hwnd)
            if not context:
                return False
            try:
                return imm.ImmGetCompositionStringW(context, 8, None, 0) > 0
            finally:
                imm.ImmReleaseContext(hwnd, context)
        except Exception:
            return False
