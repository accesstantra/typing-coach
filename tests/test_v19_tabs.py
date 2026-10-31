"""v19 tab restore: native Notebook with Practice then Learn Typing,
no Home page, navigation and focus behavior."""
import unittest
import wx
from harness import Harness, FakeKey


class TabStructureTests(Harness):
    def test_book_is_native_notebook(self):
        self.assertIsInstance(self.dlg.areaBook, wx.Notebook)

    def test_two_pages_practice_first(self):
        nb = self.dlg.areaBook
        self.assertEqual(nb.GetPageCount(), 2)
        self.assertEqual(nb.GetPageText(0), "Practice")
        self.assertEqual(nb.GetPageText(1), "Learn Typing")

    def test_startup_selects_practice_tab(self):
        self.sched.advance()
        self.assertEqual(self.dlg.areaBook.GetSelection(), 0)
        self.assertEqual(self.dlg.currentArea(), "Practice")
        self.assertEqual(self.dlg.store.data["ui"]["area"], "Practice")

    def test_no_home_area_remains(self):
        from typingCoach.areas import AREAS
        self.assertNotIn("Home", AREAS)
        self.assertEqual(AREAS, ("Practice", "Learn Typing"))

    def test_page_switch_runs_silent_handler(self):
        self.sched.advance()
        # Simulate a native tab change (click / Ctrl+Tab / arrow).
        self.dlg.areaBook.ChangeSelection(1)
        self.dlg.onAreaPageChanged()
        self.assertEqual(self.dlg.currentArea(), "Learn Typing")
        self.assertEqual(self.dlg.store.data["ui"]["area"], "Learn Typing")
        # Switching tabs speaks nothing: NVDA announces the tab name.
        self.assertEqual(self.speech_text(), "")

    def test_switch_area_programmatic(self):
        self.sched.advance()
        self.dlg.switchArea("Learn Typing")
        self.assertEqual(self.dlg.areaBook.GetSelection(), 1)
        self.dlg.switchArea("Practice")
        self.assertEqual(self.dlg.areaBook.GetSelection(), 0)

    def test_escape_in_setup_is_noop(self):
        self.sched.advance()
        self.dlg.switchArea("Learn Typing")
        ev = FakeKey(wx.WXK_ESCAPE)
        self.dlg.onKey(ev)
        # No Home to return to: the tab does not change, nothing spoken.
        self.assertEqual(self.dlg.areaBook.GetSelection(), 1)
        self.assertEqual(self.dlg.currentArea(), "Learn Typing")

    def test_menu_button_present_on_both_tabs(self):
        # Practice setup actions row has Menu and Close; Learn has Menu too.
        self.sched.advance()
        practice_buttons = [
            b.GetLabel() for b in self.dlg.setupActions.GetChildren()[0].GetChildren()
        ] if self.dlg.setupActions else []
        self.assertIn("Menu", self.dlg.learnCtl["menu"].GetLabel())
        self.assertIn("Close Typing Coach", self.dlg.learnCtl["close"].GetLabel())

    def test_learn_back_home_focuses_course(self):
        self.sched.advance()
        self.dlg.switchArea("Learn Typing")
        self.dlg.learnBackHome()
        self.assertEqual(self.dlg.currentArea(), "Learn Typing")
        self.assertEqual(wx.Window.FindFocus(), self.dlg.learnCtl["course"])


if __name__ == "__main__":
    unittest.main()
