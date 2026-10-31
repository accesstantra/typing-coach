"""Single-phrase finger hints for English QWERTY and Hindi Inscript targets.

One shared table powers the automatic hint after repeated errors and the
Alt+H next-letter hint, so both always agree. English hints come from the
QWERTY finger database in drills; Hindi hints resolve the Inscript key for
the akshara (learn.HI_REVERSE) and reuse the same physical finger data.
"""

from . import drills, learn

FINGER_HI = {
    "index": "तर्जनी उंगली",
    "middle": "मध्यमा उंगली",
    "ring": "अनामिका उंगली",
    "pinky": "कनिष्ठी उंगली",
    "little": "कनिष्ठी उंगली",
    "thumb": "अंगूठा",
}
HAND_HI = {"left": "बाएँ हाथ की", "right": "दाएँ हाथ की"}


def _normalize_finger(name):
    return {"little": "pinky"}.get(name, name)


def english_finger(ch):
    """(hand, finger) for an English character, or None."""
    info = drills.key_info(ch)
    if not info:
        return None
    return info[3], _normalize_finger(info[2])


def hindi_finger(ch):
    """(hand, finger, shifted) for a Hindi akshara via its Inscript key."""
    key = learn.HI_REVERSE.get(ch)
    if not key:
        return None
    base = key.lower()
    info = drills.key_info(base)
    if not info:
        return None
    shifted = key.isupper() or key in '~!@#$%^&*()_+{}|:"<>?'
    return info[3], _normalize_finger(info[2]), shifted


def finger_hint(ch, lang):
    """One short spoken phrase naming the hand and finger for the target.

    English: 'Use your right hand index finger.'
    Hindi: 'दाएँ हाथ की तर्जनी उंगली।' (plus 'Shift के साथ।' when needed)
    Empty string when the target has no known mapping.
    """
    if not ch:
        return ""
    if lang == "hi":
        found = hindi_finger(ch)
        if not found:
            return ""
        hand, finger, shifted = found
        parts = [
            HAND_HI.get(hand, hand) + " " + FINGER_HI.get(finger, finger) + "।"
        ]
        if shifted:
            parts.append("Shift के साथ।")
        return " ".join(parts)
    found = english_finger(ch)
    if not found:
        return ""
    hand, finger = found
    hint = "Use your %s hand %s finger." % (hand, finger)
    if ch.isupper() or ch in '~!@#$%^&*()_+{}|:"<>?':
        hint += " Hold Shift."
    return hint
