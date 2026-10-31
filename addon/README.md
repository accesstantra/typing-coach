# Typing Coach 26.1

Developed by Sumit Mahto. Accessible Tantra.

Typing Coach is an NVDA add-on for English and Hindi Inscript typing. It has step-by-step lessons and games, passage practice, timed dictation, exam results and printable local certificates. It uses your NVDA voice and rate. No separate speech engine is included.

AI tools assisted with the code. The author directs the design and uses the add-on on his own PC with NVDA 2026.2.

## Install

1. If you received the add-on as a `.txt` file (for example `typingCoachAT-26.1-v21.txt`), rename it so the name ends in `.nvda-addon`. The `.txt` is only a transfer copy with identical bytes; do not open and resave it in a text editor.
2. Open the `.nvda-addon` file and follow NVDA's installation prompts. Restart NVDA.
3. Open NVDA menu, Tools, Typing Coach.
4. The window opens on Practice, with Learn Typing to its right. Use Right arrow on the tab strip or Ctrl+Tab to reach Learn. Use Tab and Shift+Tab for controls. Enter activates the focused button. Alt+slash opens the add-on's shortcut list.

The add-on identity is `typingCoachAT`. Uninstall deliberately leaves the `typingCoachAT` data folder in NVDA's configuration folder.

## Included files

- `manifest.ini`: add-on identity and compatibility declarations.
- `doc/en/readme.html`: the full English help.
- `globalPlugins/typingCoach/`: code, lessons, word banks and sounds, with `SOURCES.txt` (sound and word-list provenance).
- `CHANGELOG.md` / `CHANGES-HI.txt`: change history in English and Hindi.
- `VERIFICATION.txt`: exactly what was checked and what remains unverified.
- `LICENSE.txt`: the complete licence text.

## Compatibility

Last tested: NVDA 2026.2, which the author ran on his own PC. The minimum NVDA 2026.1 is a declared compatibility target and was not separately verified. Automated checks simulate NVDA interfaces and cannot prove real screen-reader audio or timing on every machine.

## Licence

GPL-2.0-or-later. See `LICENSE.txt`. Preserve copyright and licence notices when redistributing or modifying. Provide the corresponding source and build instructions when distributing the add-on. Sound and word-list provenance is recorded in `globalPlugins/typingCoach/SOURCES.txt`.
