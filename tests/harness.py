"""Dialog harness: virtual-time scheduler + fresh dialog per test."""
import os, sys, tempfile, shutil, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import nvda_stub  # noqa: F401  (installs sys.modules stubs)
import globalVars
import speech as speech_stub

PKG_DIR = os.path.join(ROOT, "addon", "globalPlugins")
sys.path.insert(0, PKG_DIR)

import wx  # noqa: E402


class Scheduler:
    """Virtual-time scheduler replacing wx.CallLater/CallAfter in tests."""
    def __init__(self):
        self.now = 0
        self.queue = []  # (due, order, fn, args, kwargs)
        self.order = 0
    def call_later(self, ms, fn, *args, **kwargs):
        self.order += 1
        self.queue.append((self.now + max(0, int(ms)), self.order, fn, args, kwargs))
    def call_after(self, fn, *args, **kwargs):
        self.call_later(0, fn, *args, **kwargs)
    def advance(self, ms=None, max_steps=2000):
        target = None if ms is None else self.now + ms
        steps = 0
        while self.queue:
            self.queue.sort(key=lambda q: (q[0], q[1]))
            due, _, fn, args, kwargs = self.queue[0]
            if target is not None and due > target:
                break
            self.queue.pop(0)
            self.now = max(self.now, due)
            fn(*args, **kwargs)
            steps += 1
            if steps >= max_steps:
                raise AssertionError("scheduler did not settle")
        if target is not None:
            self.now = max(self.now, target)
    def pending(self):
        return sorted((q[0] - self.now, q[2].__qualname__) for q in self.queue)


class Harness(unittest.TestCase):
    fresh_store = True

    @classmethod
    def setUpClass(cls):
        cls.app = wx.App()
        cls.sched = Scheduler()
        cls._real_call_later = wx.CallLater
        cls._real_call_after = wx.CallAfter
        wx.CallLater = cls.sched.call_later
        wx.CallAfter = cls.sched.call_after

    @classmethod
    def tearDownClass(cls):
        wx.CallLater = cls._real_call_later
        wx.CallAfter = cls._real_call_after

    def setUp(self):
        import typingCoach as tc
        self.tc = tc
        if self.fresh_store:
            self.tmp = tempfile.mkdtemp(prefix="tc-test-")
            globalVars.appArgs.configPath = self.tmp
        speech_stub.LOG.reset()
        self.sched.queue[:] = []
        self.sched.now = 0
        self.dlg = tc.CoachDialog(plugin=SimpleNamespaceShim())
        self.dlg.ensureLearnerName = lambda: True
        self.dlg.modal = lambda d, focus=None: wx.ID_CANCEL  # choosers cancel by default
        self.addCleanup(self._dispose)

    def _dispose(self):
        try:
            self.dlg.dispose()
        except Exception:
            pass
        try:
            self.dlg.Destroy()
        except Exception:
            pass
        if self.fresh_store:
            shutil.rmtree(self.tmp, ignore_errors=True)

    # ---- speech helpers ----
    def flush_callbacks(self):
        """Fire every queued speech CallbackCommand (as a synth would)."""
        cbs = speech_stub.LOG.callbacks[:]
        speech_stub.LOG.callbacks[:] = []
        for cb in cbs:
            cb.callback()
        self.sched.advance(0)

    def speech_text(self):
        return speech_stub.LOG.text()

    def synth_terminal_index(self):
        """Simulate an index-reporting synth reaching the terminal marker."""
        import synthDriverHandler
        idx = getattr(self.dlg, "_lesson_terminal_index", None)
        if idx is not None:
            synthDriverHandler.synthIndexReached.notify(None, idx)


class SimpleNamespaceShim:
    dialog = None


VC = None  # backwards-compat name some tests import


class FakeKey:
    def __init__(self, code, alt=False, ctrl=False, shift=False, meta=False):
        self._code = code
        self._alt, self._ctrl, self._shift, self._meta = alt, ctrl, shift, meta
        self.skipped = False
    def GetKeyCode(self):
        return self._code
    def AltDown(self):
        return self._alt
    def ControlDown(self):
        return self._ctrl
    def ShiftDown(self):
        return self._shift
    def MetaDown(self):
        return self._meta
    def Skip(self):
        self.skipped = True
