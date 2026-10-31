"""Playback of generated or user-supplied WAV sounds, with volume scaling.

A WAV file named <kind>.wav in the user's typingCoachAT/sounds folder
replaces the matching built-in sound. Anything unplayable falls back to
simple tones so an event never passes silently unless it is muted.
"""

from pathlib import Path
import tempfile
import os
import wave

KINDS = (
    "welcome",
    "chunk",
    "wrong",
    "blocked",
    "start",
    "end",
    "passage",
    "returning",
    "exit",
    "time",
)
BEEP_FALLBACK = {
    "welcome": [(660, 55), (880, 65)],
    "wrong": [(180, 60)],
    "blocked": [(520, 40), (520, 40)],
    "chunk": [(1500, 30)],
    "start": [(550, 50), (850, 60)],
    "end": [(750, 65), (400, 80)],
    "passage": [(980, 100)],
    "returning": [(620, 55), (740, 55)],
    "exit": [(450, 60), (260, 80)],
    "time": [(1000, 65)],
    "clock_tick": [(1568, 22)],
    "prompt_timeout": [(349, 150), (233, 250)],
    # Urgency bands rise in pitch as the remaining time shrinks (the
    # matching wavs ship in sounds/; these tones are the fallback).
    "urg1": [(1760, 20)],
    "urg2": [(2093, 18)],
    "urg3": [(2637, 16)],
    "countdown": [(880, 45)],
    "go": [(1318, 90)],
    "result": [(740, 55), (988, 70)],
    "sprint_end": [(523, 70), (784, 70), (1046, 110)],
    "odd": [(1174, 35)],
    "echo": [(932, 35)],
    "streak": [(1568, 28), (2093, 36)],
    "confirm": [(1046, 40)],
}
_cache = {}


def _scaled_copy(path, volume):
    with wave.open(str(path), "rb") as w:
        channels = w.getnchannels()
        width = w.getsampwidth()
        rate = w.getframerate()
        frames = w.readframes(w.getnframes())
    if width == 2 and volume < 100:
        factor = volume / 100
        data = bytearray(frames)
        for i in range(0, len(data) - 1, 2):
            value = int.from_bytes(data[i : i + 2], "little", signed=True)
            data[i : i + 2] = int(value * factor).to_bytes(2, "little", signed=True)
        frames = bytes(data)
    fd, temp = tempfile.mkstemp(suffix=".wav", prefix="typingCoach_")
    os.close(fd)
    try:
        with wave.open(temp, "wb") as w:
            w.setnchannels(channels)
            w.setsampwidth(width)
            w.setframerate(rate)
            w.writeframes(frames)
    except Exception:
        Path(temp).unlink(missing_ok=True)
        raise
    return temp


def clear_cache():
    for path in _cache.values():
        try:
            Path(path).unlink(missing_ok=True)
        except Exception:
            pass
    _cache.clear()


def resolve(kind, package_dir, custom_dir):
    custom = Path(custom_dir) / (kind + ".wav")
    if custom.is_file():
        return custom
    builtin = Path(package_dir) / "sounds" / (kind + ".wav")
    return builtin if builtin.is_file() else None


def play(kind, package_dir, custom_dir, volume=100, enabled=True):
    """Play one sound. Returns True when a WAV was queued for playback."""
    if not enabled or int(volume) <= 0:
        return False
    path = resolve(kind, package_dir, custom_dir)
    if path is not None:
        try:
            with wave.open(str(path), "rb") as check:
                if check.getcomptype() != "NONE" or check.getsampwidth() != 2 or check.getnchannels() not in (1, 2):
                    raise ValueError("Sound must be mono or stereo 16 bit PCM WAV")
        except Exception:
            try:
                from logHandler import log
                log.exception("Typing Coach rejected invalid WAV %s" % path)
            except Exception:
                pass
            builtin = Path(package_dir) / "sounds" / (kind + ".wav")
            path = builtin if builtin.is_file() and builtin != path else None
    if path is not None:
        try:
            import nvwave

            key = (str(path), path.stat().st_mtime, max(0, min(100, int(volume))))
            temp = _cache.get(key)
            if not temp or not Path(temp).exists():
                temp = str(path) if key[2] == 100 else _scaled_copy(path, key[2])
                if key[2] != 100:
                    _cache[key] = temp
            nvwave.playWaveFile(temp, asynchronous=True)
            return True
        except Exception:
            try:
                from logHandler import log

                log.exception("Typing Coach sound failed", exc_info=True)
            except Exception:
                pass
    if path is not None:
        try:
            import winsound
            # Synchronous NVDA failure only. Native Windows default
            # device may differ from NVDA's selected device.
            fallback = str(path) if int(volume) == 100 else _scaled_copy(path, int(volume))
            if fallback != str(path):
                _cache[("fallback", str(path), int(volume))] = fallback
            winsound.PlaySound(fallback, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
            from logHandler import log
            log.warning("Typing Coach used Windows default-output sound fallback for %s" % kind)
            return True
        except Exception:
            try:
                from logHandler import log
                log.exception("Typing Coach Windows sound fallback failed for %s" % kind)
            except Exception:
                pass
    try:
        import tones

        for frequency, duration in BEEP_FALLBACK.get(kind, [(520, 70)]):
            tones.beep(frequency, duration, left=25, right=25)
    except Exception:
        pass
    return False
