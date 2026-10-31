"""v19 lesson-open sweep: every lesson in both courses opens without an
exception, input becomes ready only after the intro, and the open cost is
measured structurally (estimates reported, not treated as acceptance)."""
import unittest
import wx
from harness import Harness
from typingCoach.lessonSpeech import estimateSpeechMs, WATCHDOG_SLACK_MS


class LessonOpenSweep(Harness):
    def _open_lesson(self, course, idx):
        dlg = self.dlg
        self.sched.advance()  # settle startup before driving the dialog
        dlg.learnCtl["course"].SetSelection(0 if course == "en" else 1)
        dlg.onLearnCourse()
        dlg.learnCtl["lesson"].SetSelection(idx)
        import speech as speech_stub
        speech_stub.LOG.reset()
        dlg.onLearnStart()
        intro_text = speech_stub.LOG.text()
        pending = self.sched.pending()
        watchdogs = [d for d, n in pending if "watchdog" in n]
        st = dlg.learnState
        kind = st["lesson"].get("kind")
        if kind == "games":
            # Games lessons gate inside learnStartGame: finish the intro
            # first, then the game rules + Ready gate appear.
            self.synth_terminal_index()
            self.flush_callbacks()
            self.sched.advance()
        # Every lesson waits at a Ready gate: instructions speak at once
        # and Enter starts.
        self.assertTrue(st.get("await_ready"), "%s %d (%s)" % (course, idx, kind))
        dlg.learnCtl["typing"].SetValue("\n")
        dlg.onLearnText()
        # Synth finishes the callback chain (index-reporting path).
        self.synth_terminal_index()
        self.flush_callbacks()
        self.sched.advance()
        return intro_text, watchdogs

    def _sweep(self, course):
        lessons = self.dlg.courseLessons(course)
        report = []
        for i in range(len(lessons)):
            dlg = self.dlg
            # fresh state per lesson
            dlg.learnBackToLessons()
            dlg.state = "setup"
            self.sched.queue[:] = []
            intro, watchdogs = self._open_lesson(course, i)
            st = dlg.learnState
            self.assertIsNotNone(st, "%s lesson %d" % (course, i))
            est = estimateSpeechMs([intro])
            report.append((i, len(intro), est, watchdogs[:1]))
            # input became ready and the typing field is enabled
            self.assertTrue(st.get("input_ready"), "%s %d" % (course, i))
            self.assertTrue(dlg.learnCtl["typing"].IsEnabled())
            dlg.learnBackToLessons()
            dlg.state = "setup"
            self.sched.queue[:] = []
        return report

    def test_every_english_lesson_opens(self):
        report = self._sweep("en")
        self.assertEqual(len(report), len(self.dlg.courseLessons("en")))
        slowest = max(report, key=lambda r: r[2])
        print("\nEN slowest intro: lesson %d, %d chars, est %d ms"
              % (slowest[0] + 1, slowest[1], slowest[2]))

    def test_every_hindi_lesson_opens(self):
        report = self._sweep("hi")
        self.assertEqual(len(report), len(self.dlg.courseLessons("hi")))
        slowest = max(report, key=lambda r: r[2])
        print("\nHI slowest intro: lesson %d, %d chars, est %d ms"
              % (slowest[0] + 1, slowest[1], slowest[2]))

    def test_ready_gate_replaces_estimated_wait(self):
        # The start no longer depends on speech estimates or callbacks:
        # after onLearnStart the learner sits at the Ready gate, and only
        # Enter starts the lesson - on any synthesizer.
        lessons = self.dlg.courseLessons("en")
        self.dlg.learnCtl["lesson"].SetSelection(0)
        import speech as speech_stub
        speech_stub.LOG.reset()
        self.dlg.onLearnStart()
        st = self.dlg.learnState
        self.assertTrue(st.get("await_ready"))
        self.assertIn("Ready", speech_stub.LOG.text())
        self.assertIn("Press Enter", speech_stub.LOG.text())
        self.assertNotIn("?", speech_stub.LOG.text())
        # No callback, no watchdog advance: input stays held.
        self.assertFalse(st.get("input_ready"))
        # Non-Enter keys during the wait are ignored, never counted.
        self.dlg.learnCtl["typing"].SetValue("asdf")
        self.dlg.onLearnText()
        self.assertTrue(st.get("await_ready"))
        self.assertFalse(st.get("input_ready"))
        self.assertEqual(self.dlg.learnCtl["typing"].GetValue(), "")
        # Enter starts: input ready, first target path runs.
        self.dlg.learnCtl["typing"].SetValue("\n")
        self.dlg.onLearnText()
        self.assertFalse(st.get("await_ready"))
        self.assertTrue(st.get("input_ready"))

    def test_intro_is_lesson_specific(self):
        # Two different lessons must not open with the same spoken line.
        seen = []
        for i in (0, 1, 2):
            self.dlg.learnBackToLessons()
            self.dlg.state = "setup"
            self.sched.queue[:] = []
            intro, _ = self._open_lesson("en", i)
            seen.append(intro)
        self.assertEqual(len(set(seen)), len(seen), seen)

    def test_games_lesson_ready_gate(self):
        # A games lesson: lesson intro, then game rules, then one Ready
        # gate; only Enter starts play.
        lessons = self.dlg.courseLessons("en")
        gi = next(i for i, L in enumerate(lessons) if L.get("kind") == "games")
        self.sched.advance()
        self.dlg.learnCtl["course"].SetSelection(0)
        self.dlg.onLearnCourse()
        self.dlg.learnCtl["lesson"].SetSelection(gi)
        import speech as speech_stub
        speech_stub.LOG.reset()
        self.dlg.onLearnStart()
        st = self.dlg.learnState
        # Intro finishes (index path), then rules + Ready question appear.
        self.synth_terminal_index()
        self.flush_callbacks()
        self.sched.advance()
        self.assertTrue(st.get("await_ready"), st.keys())
        self.assertIn("Ready", speech_stub.LOG.text())
        self.assertIn("Press Enter", speech_stub.LOG.text())
        self.assertNotIn("?", speech_stub.LOG.text())
        # Non-Enter key: ignored, play not started, no error counted.
        g = st["game"]
        self.dlg.learnCtl["typing"].SetValue("x")
        self.dlg.onLearnText()
        self.assertTrue(st.get("await_ready"))
        self.assertIsNone(g.get("target"))
        self.assertEqual(g.get("misses"), 0)
        self.assertEqual(self.dlg.learnCtl["typing"].GetValue(), "")
        # Enter starts play: first target speaks, game clock may now run.
        self.dlg.learnCtl["typing"].SetValue("\n")
        self.dlg.onLearnText()
        self.assertFalse(st.get("await_ready"))
        self.synth_terminal_index()
        self.flush_callbacks()
        self.sched.advance()
        self.assertIsNotNone(g.get("target"))


if __name__ == "__main__":
    unittest.main()
