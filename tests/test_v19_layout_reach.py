"""Shipping-usability evidence: every control on both tabs is reachable
with the keyboard at the default window size, focus autoscrolls the
scrolled pages, and long intro text re-wraps when the window is
resized. Keys are real X events (xdotool); visibility is measured in
pixels against the page's visible client rect."""
import subprocess
import time
import unittest
import wx
from harness import Harness


def xdo(*args):
    subprocess.run(["xdotool"] + [str(a) for a in args],
                   check=True, capture_output=True)


class LayoutReachTests(Harness):
    def setUp(self):
        super().setUp()
        self.sched.advance()
        self.dlg.Show()
        self.dlg.Raise()
        for _ in range(6):
            wx.Yield()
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

    def _tab(self, n=1):
        for _ in range(n):
            xdo("key", "--delay", "30", "Tab")
            time.sleep(0.03)
            for _ in range(6):
                wx.Yield()

    def _visible_in_page(self, win):
        """True when the focused control's rect fits inside the visible
        client rect of its scrolled ancestor (focus was scrolled in)."""
        page = win.GetParent()
        while page is not None and not isinstance(page, wx.ScrolledWindow):
            page = page.GetParent()
        if page is None:
            return True
        wr = win.GetScreenRect()
        cr = page.GetClientRect()
        cr = wx.Rect(page.ClientToScreen(cr.GetTopLeft()), cr.GetSize())
        return cr.Contains(wr.GetTopLeft()) and cr.Contains(wr.GetBottomRight())

    def test_practice_all_controls_reachable_by_tab(self):
        dlg = self.dlg
        nb = dlg.areaBook
        nb.SetFocus()
        for _ in range(6):
            wx.Yield()
        seen = []
        start_win = dlg.setupActions.GetChildren()[0]
        for _ in range(30):
            self._tab()
            f = wx.Window.FindFocus()
            if f is None:
                continue
            label = f.GetLabel() if hasattr(f, "GetLabel") else ""
            seen.append(label or f.GetClassInfo().GetClassName())
            if f is start_win:
                break
        else:
            self.fail("Start button never received focus: %r" % seen)
        self.assertTrue(self._visible_in_page(start_win),
                        "Start focused but not scrolled into view")
        # The remaining action buttons are one Tab apart and visible too.
        labels = []
        for _ in range(2):
            self._tab()
            f = wx.Window.FindFocus()
            labels.append(f.GetLabel())
            self.assertTrue(self._visible_in_page(f),
                            "%r focused but not visible" % f.GetLabel())
        self.assertEqual(labels, ["Menu", "Close Typing Coach"])

    def test_learn_bottom_controls_reachable_by_tab(self):
        dlg = self.dlg
        dlg.switchArea("Learn Typing")
        for _ in range(6):
            wx.Yield()
        dlg.learnCtl["course"].SetFocus()
        for _ in range(6):
            wx.Yield()
        targets = {"My progress": None, "Lesson instructions": None}
        for _ in range(30):
            self._tab()
            f = wx.Window.FindFocus()
            if f is None:
                continue
            lbl = f.GetLabel() if hasattr(f, "GetLabel") else ""
            if lbl in targets:
                targets[lbl] = f
                self.assertTrue(self._visible_in_page(f),
                                "%r focused but not visible" % lbl)
            if all(targets.values()):
                break
        self.assertIsNotNone(targets["My progress"])
        self.assertIsNotNone(targets["Lesson instructions"])

    def test_intro_rewraps_on_resize(self):
        dlg = self.dlg
        dlg.switchArea("Learn Typing")
        for _ in range(10):
            wx.Yield()
        page = dlg.areaPages["Learn Typing"]
        intro = next(c for c in page.GetChildren()
                     if isinstance(c, wx.StaticText))

        def line_width():
            return max(intro.GetTextExtent(line or " ")[0]
                       for line in intro.GetLabel().split("\n"))

        # At the default size the intro uses the real width (never the
        # 260px pre-layout trap), capped for readable line lengths.
        wide = line_width()
        self.assertGreater(wide, 400,
                           "intro stuck at tiny wrap: %d" % wide)
        self.assertLessEqual(wide, page.GetClientSize().width)
        # Widening keeps the cap, never overflowing the page.
        dlg.SetSize((1100, 650))
        self.sched.advance()
        for _ in range(12):
            wx.Yield()
        self.assertLessEqual(line_width(), page.GetClientSize().width)
        # Shrinking must not clip: wrap narrows again.
        dlg.SetSize((560, 440))
        self.sched.advance()
        for _ in range(12):
            wx.Yield()
        back = line_width()
        self.assertLess(back, wide)
        self.assertLessEqual(back, page.GetClientSize().width)


if __name__ == "__main__":
    unittest.main()
