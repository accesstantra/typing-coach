"""Real keyboard evidence: the suite runs under Xvfb, the dialog is
activated at the X level with xdotool, and keys are sent as real X
events (xdotool key). Assertions check selection, focus and panel
visibility after each keypress."""
import subprocess
import time
import unittest
import wx
from harness import Harness


def xdo(*args):
    subprocess.run(["xdotool"] + [str(a) for a in args],
                   check=True, capture_output=True)


class KeyboardNavTests(Harness):
    def setUp(self):
        super().setUp()
        self.sched.advance()
        self.dlg.Show()
        self.dlg.Raise()
        for _ in range(6):
            wx.Yield()
        # Activate the real X window so synthetic keys reach it.
        for _ in range(20):
            for _ in range(3):
                wx.Yield()
            r = subprocess.run(
                ["xdotool", "search", "--name", "Typing Coach"],
                capture_output=True, text=True)
            if r.returncode == 0 and r.stdout.strip():
                xdo("windowfocus", "--sync", r.stdout.split()[0])
                break
            time.sleep(0.1)
        else:
            raise RuntimeError("Typing Coach window never mapped")
        time.sleep(0.1)
        for _ in range(6):
            wx.Yield()

    def _key(self, *keys):
        xdo("key", "--delay", "40", *keys)
        time.sleep(0.05)
        for _ in range(8):
            wx.Yield()

    def _focus_strip(self):
        self.dlg.areaBook.SetFocus()
        for _ in range(6):
            wx.Yield()

    def test_right_arrow_on_strip_moves_to_learn(self):
        nb = self.dlg.areaBook
        self._focus_strip()
        self.assertEqual(nb.GetSelection(), 0)
        self._key("Right")
        self.assertEqual(nb.GetSelection(), 1)
        self.assertEqual(self.dlg.currentArea(), "Learn Typing")
        self.assertTrue(self.dlg.areaPages["Learn Typing"].IsShown())
        self.assertFalse(self.dlg.areaPages["Practice"].IsShown())
        # Focus stays on the tab strip so NVDA announces the new tab.
        self.assertIs(wx.Window.FindFocus(), nb)

    def test_left_arrow_returns_to_practice(self):
        nb = self.dlg.areaBook
        self._focus_strip()
        self._key("Right")
        self.assertEqual(nb.GetSelection(), 1)
        self._key("Left")
        self.assertEqual(nb.GetSelection(), 0)
        self.assertEqual(self.dlg.currentArea(), "Practice")

    def test_ctrl_tab_cycles_and_wraps(self):
        nb = self.dlg.areaBook
        self._focus_strip()
        self._key("ctrl+Tab")
        self.assertEqual(nb.GetSelection(), 1)
        self._key("ctrl+Tab")
        self.assertEqual(nb.GetSelection(), 0)  # wraps forward
        self._key("ctrl+shift+Tab")
        self.assertEqual(nb.GetSelection(), 1)  # wraps backward

    def test_ctrl_tab_ignored_during_attempt(self):
        self.dlg.showSetup("Practice")
        self.sched.advance()
        self.dlg.onStart(None)
        self.sched.advance(3000)
        self.assertEqual(self.dlg.state, "warmup")
        self._key("ctrl+Tab")
        self.assertEqual(self.dlg.state, "warmup")
        self.assertFalse(self.dlg.areaBook.IsShown())


if __name__ == "__main__":
    unittest.main()
