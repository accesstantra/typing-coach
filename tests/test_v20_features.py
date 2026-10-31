# -*- coding: utf-8 -*-
"""v20 feature tests: ornament-free narrative speech, game-entry deferral,
confirm-target guards with ack and bounded drain, Hindi speech identity,
curriculum expansion integrity, and the compose kind."""
import unittest
import wx
from harness import Harness
import speech as speech_stub
from typingCoach.lessonSpeech import narrativeFragments, Verbatim, Gap
from typingCoach import drills, learn


class OrnamentSanitizer(unittest.TestCase):
    def test_internal_and_final_ornaments_become_fragments(self):
        self.assertEqual(
            narrativeFragments("Type this. Then that! Really? Yes, ok; done: now।"),
            ["Type this", "Then that", "Really", "Yes", "ok", "done", "now"],
        )

    def test_decimals_survive(self):
        self.assertEqual(narrativeFragments("Best 45.3 seconds."), ["Best 45.3 seconds"])

    def test_ellipsis_and_danda(self):
        self.assertEqual(narrativeFragments("Wait... क्या हाल है।"), ["Wait", "क्या हाल है"])

    def test_empty_and_clean(self):
        self.assertEqual(narrativeFragments(""), [])
        self.assertEqual(narrativeFragments("plain words only"), ["plain words only"])

    def test_say_key_symbols_named(self):
        self.assertEqual(drills.say_key("!"), "exclamation mark")
        self.assertEqual(drills.say_key("?"), "question mark")
        self.assertEqual(drills.say_key(":"), "colon")


class HindiSpeechIdentity(unittest.TestCase):
    def test_swar_wala_naming(self):
        self.assertEqual(drills.hindi_char_name("आ"), "स्वर वाला आ")
        self.assertTrue(drills.hindi_char_name("ई").startswith("स्वर वाला"))

    def test_sibilant_example_names(self):
        self.assertEqual(drills.hindi_char_name("श"), "शेर वाला श")
        self.assertEqual(drills.hindi_char_name("ष"), "षट्कोण वाला ष")
        self.assertEqual(drills.hindi_char_name("स"), "सर्प वाला स")

    def test_matra_swar_message_user_phrasing(self):
        self.assertEqual(
            drills.matra_swar_message("आ", "ा"),
            "आपने स्वर वाला आ लिखा है। आपको आ की मात्रा लिखनी है।",
        )
        self.assertEqual(
            drills.matra_swar_message("ा", "आ"),
            "आपने आ की मात्रा लिखी है। आपको स्वर वाला आ लिखना है।",
        )

    def test_danda_still_named_for_targets(self):
        self.assertEqual(drills.hindi_char_name("।"), "पूर्ण विराम")


class CurriculumExpansion(unittest.TestCase):
    NEW_HI = [
        "hi-halant-1", "hi-halant-ex", "hi-ri-akshar", "hi-do-swar",
        "hi-nukta-shabd", "hi-vyanjan-ann", "hi-au-visarga", "hi-ri-para",
        "hi-compose-intro", "hi-compose-letter",
    ]
    NEW_EN = ["en-words", "en-daily", "en-compose-intro", "en-compose-letter"]

    def test_new_lessons_present_ids_unique(self):
        hi_ids = [L["id"] for L in learn.HI]
        en_ids = [L["id"] for L in learn.EN]
        for i in self.NEW_HI:
            self.assertIn(i, hi_ids)
        for i in self.NEW_EN:
            self.assertIn(i, en_ids)
        self.assertEqual(len(hi_ids), len(set(hi_ids)))
        self.assertEqual(len(en_ids), len(set(en_ids)))
        # Existing lessons keep their ids and positions: the original 15/20
        # still open the list in the same order.
        self.assertEqual(hi_ids[:15], [
            "hi-intro", "hi-matra-1", "hi-matra-2", "hi-matra-ex",
            "hi-matra-games", "hi-vyanjan-1", "hi-vyanjan-2", "hi-vyanjan-3",
            "hi-vyanjan-ex", "hi-mix-ex", "hi-vyanjan-games", "hi-rules",
            "hi-swar", "hi-rules-ex", "hi-text",
        ])

    def test_keymap_additions_and_reverse(self):
        self.assertEqual(learn.HI_KEYMAP["="], "ृ")
        self.assertEqual(learn.HI_KEYMAP["+"], "ऋ")
        self.assertEqual(learn.HI_KEYMAP["C"], "ण")
        self.assertEqual(learn.HI_KEYMAP["}"], "ञ")
        self.assertEqual(learn.HI_REVERSE["ृ"], "=")
        self.assertEqual(learn.HI_REVERSE["ण"], "C")

    def test_every_hi_target_typeable(self):
        chars = set(learn.HI_KEYMAP.values()) | {" ", ",", "."}
        bad = []
        for L in learn.HI:
            for field in ("words", "units", "sentences"):
                for w in L.get(field) or []:
                    for ch in w:
                        if ch.strip() and ch not in chars:
                            bad.append((L["id"], w, ch))
        self.assertEqual(bad, [])

    def test_game_pools_respect_cumulative_inventory(self):
        # learnGameWords filters by letters taught up to the lesson index.
        chars = set(learn.HI_KEYMAP.values())
        for idx, L in enumerate(learn.HI):
            allowed = set()
            for prev in learn.HI[: idx + 1]:
                allowed.update(prev.get("letters") or "")
            for w in (L.get("words") or []) + [u for u in (L.get("units") or []) if len(u) > 1]:
                if set(w) <= allowed:
                    continue
                # The lesson's own mission words are authored targets and
                # may use this lesson's new letters; only the GAME pool is
                # filtered. Assert new letters come from THIS lesson.
                extra = set(w) - allowed
                self.assertTrue(
                    extra <= set(L.get("letters") or ""),
                    (L["id"], w, extra),
                )

    def test_compose_lessons_wellformed(self):
        for L in learn.EN + learn.HI:
            if L.get("kind") != "compose":
                continue
            self.assertTrue(L.get("lines"), L["id"])
            for line in L["lines"]:
                self.assertIn("___", line["en"], (L["id"], line))
            self.assertEqual(L.get("letters"), "")


class V20Flow(Harness):
    def _start_lesson(self, course, lesson_id):
        dlg = self.dlg
        self.sched.advance()
        lessons = dlg.courseLessons(course)
        idx = None
        for i, L in enumerate(lessons):
            if L["id"] == lesson_id:
                idx = i
                break
            if L.get("kind") == "chapter":
                for pi, part in enumerate(L.get("parts", [])):
                    if part["id"] == lesson_id:
                        idx = i
                        dlg._chapter_part = pi
                        break
            if idx is not None:
                break
        self.assertIsNotNone(idx, lesson_id)
        dlg.learnCtl["course"].SetSelection(0 if course == "en" else 1)
        dlg.onLearnCourse()
        dlg.learnCtl["lesson"].SetSelection(idx)
        speech_stub.LOG.reset()
        dlg.onLearnStart()
        st = dlg.learnState
        self.assertTrue(st.get("await_ready"), lesson_id)
        dlg.learnCtl["typing"].SetValue("\n")
        dlg.onLearnText()
        self.synth_terminal_index()
        self.flush_callbacks()
        self.sched.advance()
        return st

    def test_compose_intro_flow_en(self):
        st = self._start_lesson("en", "en-compose-intro")
        self.assertTrue(st.get("input_ready"))
        answers = ["Sumit", "Dadri", "class six", "music"]
        for a in answers:
            speech_stub.LOG.reset()
            self.dlg.learnCtl["typing"].SetValue(a + "\n")
            self.dlg.onLearnText()
            self.sched.advance()
        comp = st["compose"]
        self.assertEqual(comp["answers"], answers)
        # Final readable text assembled and shown; completion recorded by id.
        fb = self.dlg.learnCtl["feedback"].GetValue()
        self.assertIn("My name is Sumit.", fb)
        self.assertIn("I like music.", fb)
        rec = self.dlg.store.data.get("learnProgress", {}).get("en-compose-intro")
        self.assertIsNotNone(rec)
        self.assertTrue(rec.get("passed"))
        # Session-only: no game bests, no export of the personal answers.
        self.assertEqual(self.dlg.store.data.get("bestScores", {}), {})

    def test_compose_empty_enter_repeats_prompt(self):
        st = self._start_lesson("hi", "hi-compose-intro")
        speech_stub.LOG.reset()
        self.dlg.learnCtl["typing"].SetValue("\n")
        self.dlg.onLearnText()
        self.sched.advance()
        self.assertEqual(st["compose"]["i"], 0)
        self.assertEqual(st["compose"]["answers"], [])

    def test_compose_speaks_blank_name(self):
        st = self._start_lesson("hi", "hi-compose-intro")
        text = speech_stub.LOG.text()
        self.assertIn("खाली जगह", text)

    def test_game_entry_deferred_until_focus_settles(self):
        dlg = self.dlg
        self.sched.advance()
        dlg.learnCtl["course"].SetSelection(0)
        dlg.onLearnCourse()
        lb = dlg.learnCtl["lesson"]
        lb.SetSelection(lb.GetCount() - 1)  # terminal games row
        dlg.modal = lambda d, focus=None: wx.ID_OK
        speech_stub.LOG.reset()
        dlg.chooseLearnGame()
        # v20: nothing starts synchronously - the dialog close and focus
        # change must process first so they cannot cancel the rules intro.
        self.assertIsNone(dlg.learnState)
        self.sched.advance()
        st = dlg.learnState
        self.assertIsNotNone(st)
        self.assertTrue(st.get("standalone"))
        self.assertTrue(st.get("await_ready"))
        text = speech_stub.LOG.text()
        self.assertIn("Press Enter", text)
        self.assertNotIn("?", text)

    def test_ready_gate_speech_has_no_ornaments(self):
        self._start_lesson("en", "en-home-keys")
        text = speech_stub.LOG.text()
        for ch in ".,!?;:।॥":
            self.assertNotIn(ch, text)

    def test_verbatim_target_keeps_danda(self):
        # A Hindi sentence target with a danda is spoken verbatim: the
        # learner must type it, so it must be heard.
        self._start_lesson("hi", "hi-text")
        parts = self.dlg.wordParts("राम खाना खाता है।", "hi")
        self.assertEqual(len(parts), 1)
        self.assertIsInstance(parts[0], Verbatim)
        speech_stub.LOG.reset()
        self.dlg.lessonSpeak(parts)
        text = speech_stub.LOG.text()
        self.assertIn("राम खाना खाता है।", text)

    def test_new_hi_lesson_opens_and_prompts(self):
        st = self._start_lesson("hi", "hi-ri-akshar")
        self.assertTrue(st.get("input_ready"))
        text = speech_stub.LOG.text()
        self.assertTrue("ृ" in text or "ऋ" in text or "स्वर" in text)


    def test_game_rules_readable_and_repeatable(self):
        dlg = self.dlg
        self.sched.advance()
        dlg.learnCtl["course"].SetSelection(0)
        dlg.onLearnCourse()
        lb = dlg.learnCtl["lesson"]
        lb.SetSelection(lb.GetCount() - 1)
        dlg.modal = lambda d, focus=None: wx.ID_OK
        speech_stub.LOG.reset()
        dlg.chooseLearnGame()
        self.sched.advance()
        st = dlg.learnState
        self.assertTrue(st.get("await_ready"))
        fb = dlg.learnCtl["feedback"].GetValue()
        # The COMPLETE rules block must be readable in the feedback value,
        # with the Enter cue last (viewport starts at the top; a screen
        # reader user reads the whole value, not just the visible lines).
        self.assertIn("Listen, then type", fb)
        self.assertIn("Learning game", fb)
        self.assertIn("Find the right key", fb)
        self.assertIn("No clock", fb)
        self.assertTrue(fb.rstrip().endswith("Ready? Press Enter."))
        qpos = fb.rfind("Ready? Press Enter.")
        self.assertGreater(qpos, fb.find("Listen"))
        # The rules can be repeated aloud before the start Enter.
        speech_stub.LOG.reset()
        dlg.showLessonInstructions()
        text = speech_stub.LOG.text()
        # Speech is ornament-sanitized ("Listen, then type." -> pauses);
        # assert the words, not the punctuation.
        self.assertIn("Listen", text)
        self.assertIn("then type", text)
        self.assertIn("Press Enter", text)
        self.assertTrue(st.get("await_ready"), "repeat must not start the game")

    def test_halant_instruction_names_d_key(self):
        import typingCoach.learn as learn_mod
        lesson = next(L for L in learn_mod.HI if L.get("id") == "hi-halant-1")
        self.assertIn("d key", lesson["instructions"])
        self.assertNotIn("apostrophe", lesson["instructions"])


if __name__ == "__main__":
    unittest.main()
