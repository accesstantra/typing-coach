# -*- coding: utf-8 -*-
"""v20 confirm-flow mechanics: guards, acknowledgment, bounded drain."""
import unittest
import wx
from harness import Harness
import speech as speech_stub
from typingCoach.experience import GAME_KINDS


class ConfirmFlow(Harness):
    def _start_game(self, kind):
        dlg = self.dlg
        self.sched.advance()
        dlg.learnCtl["course"].SetSelection(0)
        dlg.onLearnCourse()
        lb = dlg.learnCtl["lesson"]
        lb.SetSelection(lb.GetCount() - 1)
        dlg._beginChosenGame(GAME_KINDS.index(kind), "en")
        self.sched.advance()
        st = dlg.learnState
        self.assertTrue(st.get("await_ready"), kind)
        dlg.learnCtl["typing"].SetValue("\n")
        dlg.onLearnText()
        self.synth_terminal_index()
        self.flush_callbacks()
        self._settle()
        return st, st["game"]

    def _settle(self):
        # Speech starts are deferred (speak_now CallLater) and follow-ups are
        # chained through CallLater, so loop flush+advance until the queue
        # holds only harmless watchdog timers, then drop those too (they are
        # valid()-guarded no-ops whose real-time role is not under test).
        for _ in range(15):
            fired = len(speech_stub.LOG.callbacks)
            self.flush_callbacks()
            self.sched.advance(1500)
            added = len(speech_stub.LOG.callbacks)
            names = [name for _, name in self.sched.pending()]
            if fired == 0 and added == 0 and all(
                ("watchdog" in n or "learnGameTick" in n) for n in names
            ):
                break
        self.sched.queue[:] = []

    def _type(self, text):
        for ch in text:
            self.dlg.learnGameKey(ch)
        self.synth_terminal_index()
        self._settle()

    def test_confirm_replays_same_target_hands(self):
        st, g = self._start_game("hands")
        g["confirm_queue"] = ["f"]
        g["since_confirm"] = 5
        self.dlg.learnGameNext()
        self.assertTrue(g["confirming"])
        self.assertEqual(g["full_word"], "f")
        self.assertEqual(g["target"], "f")
        from typingCoach import fingermap
        hand = fingermap.english_finger("f")
        self.assertEqual(g["side"], hand[0] if hand else None)

    def test_confirm_replays_same_target_sentence(self):
        st, g = self._start_game("sentence")
        g["confirm_queue"] = ["sad dad glad"]
        g["since_confirm"] = 5
        self.dlg.learnGameNext()
        self.assertTrue(g["confirming"])
        self.assertEqual(g["target"], "sad dad glad")
        self.assertEqual(g["full_word"], "sad dad glad")

    def test_confirm_success_speaks_ack(self):
        st, g = self._start_game("words")
        g.update(target="sad", full_word="sad", pos=0, clean=True,
                 confirming=True, clock_start=None)
        speech_stub.LOG.reset()
        self._type("sad")
        self.assertIn("Confirmed", speech_stub.LOG.text())
        self.assertIn("sad", g.get("confirmed", []))

    def test_drain_before_end_bounded(self):
        st, g = self._start_game("words")
        g["tries"] = 999  # past any total
        g["confirm_queue"] = ["sad", "dad"]
        self.dlg.learnGameNext()
        self.assertIsNotNone(st.get("game"), "game must not end while confirms pending")
        self.assertTrue(g.get("draining"))
        self.assertTrue(g["confirming"])
        self.assertEqual(g["full_word"], "sad")
        # A wrong-then-right completion during drain is dropped, not re-queued.
        self._type("xsad")
        self.assertNotIn("sad", g.get("confirm_queue", []))
        self.assertTrue(g.get("draining"))
        self.assertIsNotNone(st.get("game"), "game must not end while confirms pending")
        # The last queued confirm is served next (it may already be live).
        if g.get("target") is None:
            self.assertEqual(g.get("confirm_queue"), ["dad"])
            self.dlg.learnGameNext()
            self._settle()
        self.assertEqual(g["target"], "dad")
        self.assertTrue(g["confirming"])
        # Complete it clean: queue empties and the game ends.
        self._type("dad")
        self.assertIsNone(st.get("game"))


if __name__ == "__main__":
    unittest.main()
