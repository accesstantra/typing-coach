# Download Typing Coach

[Download Typing Coach 26.2 for NVDA](https://github.com/accesstantra/typing-coach/releases)

On the Releases page, open the latest release (26.2) and download the file typingCoachAT-26.2.nvda-addon under Assets. Then open that file with NVDA installed and press Enter on the install prompt. Restart NVDA when asked.

Typing Coach is also available in the NVDA Add-on Store (Tools menu, Add-on Store, search "Typing Coach").

# Typing Coach

An NVDA add-on to learn English and Hindi Inscript typing: guided lessons,
learning games, passage practice, timed dictation, exam results and local
certificates. Runs locally; makes no network requests.

Developed by Sumit Mahto - Accessible Tantra (https://accesstantra.com/).
License: GPL-2.0-or-later (see LICENSE.txt).

## Layout

- `addon/` - the add-on source exactly as packaged: manifest.ini,
 doc/en/readme.html, globalPlugins/typingCoach/ (code, lessons, data,
 sounds) and the documents shipped inside the package.
- `tests/` - automated regression tests. They run the add-on code under
 plain Python with simulated NVDA interfaces and a wxPython dialog rig.
- `build_addon.sh` / `build_addon.py` - build
 `dist/typingCoachAT-26.1.nvda-addon`, a plain zip of `addon/`.
 Both scripts produce the same package contents.

## Build

Linux/macOS: ./build_addon.sh
Windows: python build_addon.py

The shell script needs Info-ZIP; the Python script needs only Python 3.
Neither needs NVDA installed.

## Test

 python -m unittest discover -s tests

Requires Python 3 and wxPython. The tests simulate NVDA's speech and
configuration interfaces; they verify logic and sequencing, not real
screen-reader audio, timing or focus behavior.

## Test status

The 60 automated checks pass. The author also used the same add-on
build on Windows with NVDA 2026.2 and reported everything working
(ordinary use, not lab testing). The manifest's last-tested NVDA 2026.2
is declared on that basis; the minimum NVDA 2026.1 is a declared
compatibility target and was not separately verified.
