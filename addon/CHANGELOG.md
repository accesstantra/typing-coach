# Typing Coach 26.1 - v21

Release packaging for the first public release. No functional changes from v20: lessons, games, Practice, Timed dictation, Exam, scoring, banks, certificates and saved progress are identical.

- The last-tested NVDA declaration is updated to 2026.2 after the author used v20 on his own PC with NVDA 2026.2 and reported it working (ordinary use, not lab testing). Minimum supported NVDA stays 2026.1.
- The in-package documents (README.md, VERIFICATION.txt, this file, CHANGES-HI.txt) are refreshed to describe the current build only.
- Sound provenance finalized: the end sound was recorded by the author himself. Details in globalPlugins/typingCoach/SOURCES.txt.

## v20 (previous)

Built from Sumit's session feedback on v19r2 (voice notes of October 27, 2026).

Game start: choosing a learning game now speaks the rules immediately and then asks for an explicit Enter. The chooser closes and focus settles before the rules begin, so the opening speech is no longer cancelled by the window change (the long silence Sumit reported on every game, English and Hindi). The rules also stay readable in the feedback box while waiting, and the Lesson instructions button repeats them aloud until Enter starts. The ready wait never counts toward play time or bests, as before.

Twice-correct confirmation: a word you mistyped comes back once within the next few targets. Type it cleanly and you hear a clear confirmation (Confirmed. / pakka hua); the confirmation prompt uses the real hand cue for that target. If the game reaches its end while confirmations are still pending, it serves the remaining ones first (no new targets, no re-queuing, always bounded), then ends. A wrong-again confirmation is dropped during this drain instead of looping.

Speech clarity: punctuation that ornaments an explanation (commas, danda, question marks) is turned into real pauses and is never read out as a symbol name - the "dot dot" chatter Sumit reported. Text you must actually type (Hindi sentences with danda, capitalized English) is still spoken exactly, so nothing you need is hidden. Countdown digits are spoken as plain digits.

Hindi speech identity: prompts and corrections now say svar (vowel) and matra distinctly - "aapne swar wala aa likha hai; aapko aa ki matra likhni hai" - and the sibilants are named clearly (sher wala sha, shatkon wala shha, sarp wala sa). The exclamation, question mark and colon keys now have spoken names instead of silence.

New lessons. Hindi, chapter Khaas shabd aur niyam: joined-letter (halant) words with the braille-versus-typing order explained, the ri akshar (ri sign and Ri letter), double-vowel words, nukta words, ann and anh endings, and au with visarga. Hindi, chapter Apni rachna: guided writing of your own introduction and your own letter, one prompt at a time, with your finished text read back and shown. English: Everyday words, Days and dates, and the same two guided-writing lessons. The ृ (equals key), ऋ (Shift+equals), ण (Shift+C) and ञ (Shift+]) keys are now taught and mapped. Every drill lesson closes with short natural passages using its own taught letters and words, and a dedicated lesson drills ऋ/ृ in words and sentences (ऋषि वन में रहते थे। / कृषि से अन्न मिलता है।). All example words and passages were machine-audited for exact key sequences, and every key named in the instructions matches the keymap (physical base key + Shift, e.g. Shift+q for औ).

Compose lessons are session-only: nothing is graded against banks, exported or shared; the finished text is spoken and shown, and completion is recorded by lesson id like any other lesson.

Practice, Timed dictation and Exam typing, their scoring, banks, certificates and saved progress are unchanged. Existing lesson ids, chapters and game mechanics are unchanged; all additions layer on top with new ids.

Everything below is build history.

## v19 (previous)

The Home screen is gone. The window opens straight on the Practice tab; Learn Typing is the second tab. Move between them with Left/Right on the tab strip or Ctrl+Tab (Ctrl+Shift+Tab goes back). Play learning games is no longer a button above Start: it is the last row of the lesson list, after the final lesson, and the Start button reads Play games when that row is selected; the Play games choice after a completed lesson remains (the Menu button has no games entry; this older note was wrong). A regular lesson now speaks its instructions at once and waits for your Enter instead of starting on a silent timer - keys pressed during the instructions are ignored and wiped, never judged. Practice, Timed dictation and Exam typing, scoring, banks, certificates and saved progress are unchanged from v18.

Everything below is build history. Older sections mention a Home screen and a Home button row; v19 replaces that navigation with the two tabs.


Learn-only silent wrong-input removal with counted errors and clear received/expected diagnosis; 45-target word/unit practice; progressive Hindi anchors; optional persistent learner name and pitch variation; case tick/spelling speech everywhere; six Hindi chapters preserving original sections/content; five visible adaptive English/Hindi games; native explicit choices and existing Practice-first startup retained. Full choices/caveats are in CHANGES-HI.txt and VERIFICATION.txt.

Scored typing/scoring rules, original banks, certificate issuer and GPL-2.0-or-later remain. This private replacement stays version 26.1 at the author's request. Do not overwrite an already public Store 26.1 asset with changed bytes. No Store submission/acceptance or Windows/NVDA execution claimed.
