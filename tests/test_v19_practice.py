"""v19 practice smoke: setup rows for all three modes, warm-up, running,
cancel with confirmation, and panel visibility across the flow."""
import unittest
import wx
from harness import Harness, FakeKey


class PracticeSmokeTests(Harness):
    def setUp(self):
        super().setUp()
        self.sched.advance()

    def _action_labels(self):
        sizer = self.dlg.setupActions.GetSizer()
        return [
            item.GetWindow().GetLabel()
            for item in sizer.GetChildren()
            if item.IsWindow()
        ]

    def test_setup_actions_have_start_menu_close_no_home(self):
        labels = self._action_labels()
        self.assertTrue(any(l.startswith("Start") for l in labels), labels)
        self.assertIn("Menu", labels)
        self.assertIn("Close Typing Coach", labels)
        self.assertNotIn("Back to home", labels)

    def test_all_three_modes_build(self):
        for mode in ("Practice", "Timed dictation", "Exam"):
            self.dlg.showSetup(mode)
            self.sched.advance()
            labels = self._action_labels()
            self.assertTrue(any(l.startswith("Start") for l in labels), (mode, labels))
            self.assertEqual(self.dlg.state, "setup")

    def test_attempt_flow_visibility(self):
        self.dlg.showSetup("Practice")
        self.sched.advance()
        self.dlg.onStart(None)
        self.sched.advance(3000)
        self.assertEqual(self.dlg.state, "warmup")
        self.assertFalse(self.dlg.areaBook.IsShown())
        self.assertTrue(self.dlg.runPanel.IsShown())
        # Finish the warm-up: type it, then Enter starts the scored attempt.
        self.dlg.typing.SetValue("asdf jkl;")
        self.dlg.typing.SetFocus()
        self.dlg.onKey(FakeKey(wx.WXK_RETURN))
        self.sched.advance(3000)
        self.assertEqual(self.dlg.state, "running")
        # Escape asks before discarding; declining keeps the attempt.
        self.dlg.modal = lambda d, focus=None: wx.ID_CANCEL
        self.dlg.onKey(FakeKey(wx.WXK_ESCAPE))
        self.assertEqual(self.dlg.state, "running")
        # Accepting returns to setup: tabs visible again.
        self.dlg.modal = lambda d, focus=None: wx.ID_OK
        self.dlg.onKey(FakeKey(wx.WXK_ESCAPE))
        self.sched.advance()
        self.assertEqual(self.dlg.state, "setup")
        self.assertTrue(self.dlg.areaBook.IsShown())
        self.assertFalse(self.dlg.runPanel.IsShown())


if __name__ == "__main__":
    unittest.main()
