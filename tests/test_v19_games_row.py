"""v19 games placement: terminal unnumbered list row, no button between
lesson list and Start, completion route retained."""
import unittest
import wx
from harness import Harness


class GamesRowTests(Harness):
    def setUp(self):
        super().setUp()
        self.sched.advance()
        self.dlg.switchArea("Learn Typing")

    def _rows(self):
        lb = self.dlg.learnCtl["lesson"]
        return [lb.GetString(i) for i in range(lb.GetCount())]

    def test_terminal_row_en(self):
        lessons = self.dlg.courseLessons("en")
        rows = self._rows()
        self.assertEqual(len(rows), len(lessons) + 1)
        self.assertEqual(rows[-1], "Play learning games")
        for i, r in enumerate(rows[:-1]):
            self.assertTrue(r.startswith("Lesson %d: " % (i + 1)), r)

    def test_terminal_row_hi(self):
        self.dlg.learnCtl["course"].SetSelection(1)
        self.dlg.onLearnCourse()
        lessons = self.dlg.courseLessons("hi")
        rows = self._rows()
        self.assertEqual(len(rows), len(lessons) + 1)
        self.assertEqual(rows[-1], "खेल खेलें")

    def test_games_row_never_marked_passed(self):
        # Pass every lesson, then rebuild the list.
        for L in self.dlg.courseLessons("en"):
            self.dlg.store.data.setdefault("learnProgress", {})[L["id"]] = {"passed": True}
        self.dlg.refreshLessons()
        rows = self._rows()
        self.assertTrue(all("(passed)" in r for r in rows[:-1]))
        self.assertNotIn("(passed)", rows[-1])
        self.assertEqual(rows[-1], "Play learning games")

    def test_start_label_follows_selection(self):
        lb = self.dlg.learnCtl["lesson"]
        start = self.dlg.learnCtl["start"]
        lb.SetSelection(0)
        self.dlg.onLearnLessonSelected()
        self.assertEqual(start.GetLabel(), "Start lesson")
        lb.SetSelection(lb.GetCount() - 1)
        self.dlg.onLearnLessonSelected()
        self.assertEqual(start.GetLabel(), "Play games")

    def test_games_row_start_opens_chooser_no_progress(self):
        lb = self.dlg.learnCtl["lesson"]
        lb.SetSelection(lb.GetCount() - 1)
        called = []
        self.dlg.chooseLearnGame = lambda e=None: called.append(True)
        before = dict(self.dlg.store.data.get("learnProgress", {}))
        self.dlg.onLearnStart()
        self.assertEqual(called, [True])
        self.assertIsNone(self.dlg.learnState)
        self.assertEqual(dict(self.dlg.store.data.get("learnProgress", {})), before)
        self.assertEqual(self.dlg.state, "setup")

    def test_games_row_double_click_opens_chooser(self):
        lb = self.dlg.learnCtl["lesson"]
        lb.SetSelection(lb.GetCount() - 1)
        called = []
        self.dlg.chooseLearnGame = lambda e=None: called.append(True)
        self.dlg.onLearnStart(e=None)
        self.assertEqual(called, [True])

    def test_chooser_clamps_scope_to_last_lesson(self):
        lb = self.dlg.learnCtl["lesson"]
        lessons = self.dlg.courseLessons("en")
        lb.SetSelection(lb.GetCount() - 1)  # terminal row
        self.dlg.modal = lambda d, focus=None: wx.ID_OK
        self.dlg.chooseLearnGame()
        # v20: the dialog is destroyed first and the game start is deferred
        # past the pending focus announcements (NVDA focus change cancels
        # in-progress speech; the intro must speak after focus settles).
        self.sched.advance()
        st = self.dlg.learnState
        self.assertIsNotNone(st)
        self.assertTrue(st.get("standalone"))
        self.assertEqual(st["lesson_index"], len(lessons) - 1)
        base = lessons[-1]["parts"][-1] if lessons[-1].get("parts") else lessons[-1]
        self.assertEqual(st["lesson"]["id"], base["id"])

    def test_no_games_button_between_list_and_start(self):
        # The v18 games button directly under the lesson list is gone.
        self.assertNotIn("games", self.dlg.learnCtl)

    def test_completion_route_still_present(self):
        # The after-lesson "Play games" choice button still exists (hidden
        # until a lesson completes).
        self.assertIn("choice_games", self.dlg.learnCtl)
        self.assertEqual(self.dlg.learnCtl["choice_games"].GetLabel(), "Play games")


if __name__ == "__main__":
    unittest.main()
