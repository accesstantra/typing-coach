"""Typing Coach. Developed by Sumit Mahto, Accessible Tantra."""

from pathlib import Path
import time
from dataclasses import replace
from copy import deepcopy
import webbrowser
import wx
import config
import gui
import speech
import globalPluginHandler
import globalVars
import controlTypes
from NVDAObjects import NVDAObject
from scriptHandler import script
from logHandler import log
from .engine import (
    Settings,
    Session,
    Store,
    PassageBank,
    words,
    normalize,
    canonical,
    MAX_CHARS,
)
from .certificate import make_certificate
from .engine import PACE_STEPS
from .coaching import (
    HintTracker,
    DevanagariCoach,
    spell_units,
    remaining_word,
    dictation_speech,
    premature_space,
)
from .audio import play as play_sound, clear_cache as clear_sound_cache
from .areas import AreasMixin, AREAS
from .lessonSpeech import LessonSpeechMixin, narrativeFragments, PART_BREAK_MS
from .experience import ExperienceMixin
from .appearance import AppearanceMixin, MODES, MODE_LABELS, SCALES
from speech.commands import CallbackCommand, BreakCommand
from speech.speech import getSpellingSpeech
import addonHandler

addonHandler.initTranslation()

VERSION = "26.1"
ROOT = Path(__file__).parent
WEBSITE = "https://accesstantra.com/"
YOUTUBE = "https://youtube.com/@accessibletantra"
CONTACT = "https://wa.me/917260920093"
WELCOME = "Typing Coach Learn typing from the first key in English and Hindi and practise with passages timed dictation and exam training Developed by Sumit Mahto To learn about computers Android technology and assistive technology subscribe to the Accessible Tantra YouTube channel www.accesstantra.com Press Alt+slash on any Typing Coach screen to see the keyboard shortcuts"
GROUPS = [
    ("English very easy", "en:very_easy"),
    ("English easy", "en:easy"),
    ("English medium", "en:medium"),
    ("English hard", "en:hard"),
    ("Hindi very easy", "hi:very_easy"),
    ("Hindi easy", "hi:easy"),
    ("Hindi medium", "hi:medium"),
    ("Hindi hard", "hi:hard"),
]

LANGS = [("English", "en"), ("Hindi", "hi")]
LEVELS = [("Very easy", "very_easy"), ("Easy", "easy"), ("Medium", "medium"), ("Hard", "hard")]
RANDOM_ENTRY = "Random (no repeat)"


class FocusOnlyDialog(NVDAObject):
    # NVDA normally gathers all static dialog text as a description.
    # Apply only to this add-on's own dialog windows, never other apps.
    def _get_description(self):
        return ""


class EchoGuard:
    VALUES = {
        "speakTypedCharacters": 0,
        "speakTypedWords": 0,
        "speakCommandKeys": False,
        "speechInterruptForCharacters": False,
        "speechInterruptForEnter": False,
        "alertForSpellingErrors": False,
    }

    def __init__(self):
        self.saved = None
        self.section = None

    def acquire(self):
        if self.saved is not None:
            return
        self.section = config.conf["keyboard"]
        self.saved = {key: self.section[key] for key in self.VALUES}
        try:
            for key, value in self.VALUES.items():
                self.section[key] = value
        except Exception:
            self.release()
            raise

    def release(self):
        if self.saved is None:
            return
        saved, section = self.saved, self.section
        self.saved = None
        self.section = None
        for key, value in saved.items():
            try:
                section[key] = value
            except Exception:
                log.exception("Typing Coach could not restore a keyboard setting")


def button(parent, sizer, label, handler):
    b = wx.Button(parent, label=_(label))
    b.Bind(wx.EVT_BUTTON, handler)
    sizer.Add(b, 0, wx.ALL, 4)
    return b


def field(parent, sizer, label, factory, proportion=0):
    label = _(label)
    caption = wx.StaticText(parent, label=label)
    sizer.Add(caption, 0, wx.TOP | wx.BOTTOM, 4)
    control = factory()
    control.SetName(label)
    control._label = caption
    sizer.Add(control, proportion, wx.EXPAND | wx.BOTTOM, 8)
    return control


def combo(parent, values, default):
    """Fixed-list picker. Must be a wx.Choice (a dropdown LIST): on real
    Windows an editable wx.ComboBox sends Up and Down arrows to the text
    caret instead of moving the selection, so the option never changes.
    A wx.Choice moves to the next or previous option on every arrow
    press and fires EVT_CHOICE immediately, like any normal combo box."""
    c = wx.Choice(parent, choices=[_(v) for v in values])
    c.SetSelection(values.index(default) if default in values else 0)
    return c


def minutes_value(value):
    if value == "No time limit":
        return 0
    try:
        return int(value)
    except ValueError:
        raise ValueError("Enter a whole number of minutes.")


class CoachDialog(ExperienceMixin, LessonSpeechMixin, AppearanceMixin, AreasMixin, wx.Dialog):
    def __init__(self, plugin):
        super().__init__(
            gui.mainFrame,
            title="Typing Coach",
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self.plugin = plugin
        self.childrenDialogs = []
        self.echo = EchoGuard()
        self.state = "main"
        self.session = None
        folder = Path(globalVars.appArgs.configPath) / "typingCoachAT"
        self.store = Store(folder)
        randomState = self.store.data.get("randomState")
        if not isinstance(randomState, dict):
            randomState = {}
            self.store.data["randomState"] = randomState
        self.bank = PassageBank(ROOT / "data/passages.json", state=randomState)
        self.soundsDir = folder / "sounds"
        self.practiceWrongCount = 0
        self.hindiAttempt = False
        self.devanagariCoach = DevanagariCoach()
        self.timer = wx.Timer(self)
        self.hintSpoken = False
        self.lastErrorTone = 0
        self.replay = None
        self.result = None
        self.setupControls = {}
        self.runMode = ""
        self.setupPanel = None
        self.setupActions = None
        self.setupFilterPanel = None
        self.pendingText = None
        self.textCallback = False
        self.root = wx.BoxSizer(wx.VERTICAL)
        self.root.Add(wx.StaticText(self, label=_("Typing Coach")), 0, wx.ALL | wx.LEFT, 8)
        # Native tabs: Practice first, then Learn Typing (his standing
        # tab order). The visible tab strip gives NVDA the tab names and
        # standard Ctrl+Tab / arrow-key movement between the two modes.
        self.areaBook = wx.Notebook(self)
        self.areaBook.Bind(wx.EVT_NOTEBOOK_PAGE_CHANGED, self.onAreaPageChanged)
        # Never let a page's full-content best size push the book past the
        # window: the pages are ScrolledWindows and must scroll instead.
        # Without this cap the book asks for the tallest page's best size,
        # the root sizer overflows the dialog, and controls at the bottom
        # (Lesson typing, Lesson feedback) sit outside the visible window.
        self.areaBook.SetMinSize((-1, 200))
        # This wx reports effective min as max(min, best), so the best
        # (a full page of content) still wins; clamp the max as well.
        self.areaBook.SetMaxSize((-1, 620))
        self.practicePage = wx.ScrolledWindow(self.areaBook, style=wx.VSCROLL)
        self.practicePage.SetScrollRate(0, 15)
        main = wx.BoxSizer(wx.VERTICAL)
        self.modeChoice = field(
            self.practicePage,
            main,
            "Mode",
            lambda: wx.Choice(
                self.practicePage, choices=[_("Practice"), _("Timed dictation"), _("Exam")]
            ),
        )
        self.modeChoice.SetSelection(
            ("Practice", "Timed dictation", "Exam").index(
                self.store.data["defaults"]["mode"]
            )
        )
        self.modeChoice.Bind(
            wx.EVT_CHOICE,
            lambda e: self.showSetup(
                ("Practice", "Timed dictation", "Exam")[self.modeChoice.GetSelection()],
                focus_mode=True,
            ),
        )
        self.hints = HintTracker()
        self.heldKey = None
        self.repeatKey = False
        self.lastBlockedTone = 0
        self.spellGeneration = 0
        self.spellingActive = False
        self.pendingPaceAnnouncement = False
        self.pace = self.store.data["defaults"]["pace"]
        self.chunkSize = self.store.data["defaults"]["chunk"]
        self.soundGeneration = 0
        self.practicePage.SetSizer(main)
        # buildAreaPages adds Practice first and Learn Typing second.
        # Do not insert pages before an existing native tab.
        self.root.Add(self.areaBook, 1, wx.EXPAND | wx.ALL, 10)
        self.runPanel = wx.Panel(self)
        run = wx.BoxSizer(wx.VERTICAL)
        self.instructions = wx.StaticText(self.runPanel, label="")
        run.Add(self.instructions, 0, wx.EXPAND | wx.ALL, 5)
        run.Add(wx.StaticText(self.runPanel, label=_("Typing")), 0, wx.ALL, 5)
        self.typing = wx.TextCtrl(self.runPanel, style=wx.TE_MULTILINE)
        self.typing.SetName(_("Typing"))
        run.Add(self.typing, 1, wx.EXPAND | wx.ALL, 5)
        self.feedback = field(
            self.runPanel,
            run,
            "Typing status",
            lambda: wx.TextCtrl(self.runPanel, value="", style=wx.TE_READONLY),
        )
        row = wx.WrapSizer(wx.HORIZONTAL)
        self.finishButton = button(self.runPanel, row, "Finish attempt", self.onFinish)
        button(self.runPanel, row, "Keyboard shortcuts", self.showShortcuts)
        button(self.runPanel, row, "User guide", self.onHelp)
        self.cancelButton = button(
            self.runPanel, row, "Cancel practice", self.onBackRunning
        )
        run.Add(row, 0, wx.ALIGN_RIGHT)
        self.runPanel.SetSizer(run)
        self.runPanel.Hide()
        self.root.Add(self.runPanel, 1, wx.EXPAND | wx.ALL, 10)
        self.SetSizer(self.root)
        self.SetSize((760, 650))
        self.SetMinSize((560, 440))
        self.CentreOnScreen()
        self.Bind(wx.EVT_CHAR_HOOK, self.onKey)
        self.installSharedAccelerators(self)
        self.Bind(wx.EVT_CLOSE, self.onClose)
        self.Bind(wx.EVT_SIZE, self.onDialogResizeRewrap)
        self.Bind(wx.EVT_TIMER, self.onTick, self.timer)
        self.Bind(wx.EVT_ACTIVATE, self.onActivate)
        if hasattr(wx, "EVT_SYS_COLOUR_CHANGED"):
            self.Bind(wx.EVT_SYS_COLOUR_CHANGED, self.onSystemColourChanged)
        if hasattr(wx, "EVT_DPI_CHANGED"):
            self.Bind(wx.EVT_DPI_CHANGED, self.onDpiChanged)
        self.typing.Bind(wx.EVT_TEXT, self.onText)
        self.typing.Bind(wx.EVT_SET_FOCUS, self.onTypingFocus)
        self.typing.Bind(wx.EVT_KILL_FOCUS, self.onTypingBlur)
        self.typing.Bind(wx.EVT_CONTEXT_MENU, self.onContext)
        self.typing.Bind(wx.EVT_MIDDLE_DOWN, self.onContext)
        self.typing.Bind(wx.EVT_LEFT_DOWN, self.onMouse)
        self.typing.Bind(wx.EVT_KEY_UP, self.onKeyUp)
        config.pre_configSave.register(self.onConfigChange)
        config.pre_configReset.register(self.onConfigChange)
        config.post_configProfileSwitch.register(self.onConfigChange)
        self.initAreas()
        self.applyAppearance()
        # The first size event fired before the resize binding existed;
        # do the initial label re-wrap explicitly.
        wx.CallAfter(self.rewrapStatics)
        wx.CallAfter(self.startupArea)

    def onDialogResizeRewrap(self, e):
        e.Skip()
        w = self.GetClientSize().width
        if w > 0 and w != getattr(self, "_rewrapWidth", None):
            self._rewrapWidth = w
            wx.CallAfter(self.rewrapStatics)

    def rewrapStatics(self):
        # Long labels (the Learn intro and guide lines) wrap to the
        # window the user actually has, not a fixed pixel guess made
        # before layout. Re-runs on every resize so enlarging the window
        # widens the text and shrinking never clips it.
        w = self.GetClientSize().width
        if w <= 0:
            return
        wrap = max(280, min(640, w - 60))

        def walk(win):
            for ch in win.GetChildren():
                if isinstance(ch, wx.StaticText) and len(ch.GetLabel()) > 60:
                    # Wrap() burns newlines into the label; restore the
                    # original text first or a narrow wrap is permanent.
                    orig = getattr(ch, "_coach_unwrapped", None)
                    if orig is None:
                        orig = ch.GetLabel()
                        ch._coach_unwrapped = orig
                    elif ch.GetLabel() != orig:
                        ch.SetLabel(orig)
                    ch.Wrap(wrap)
                    ch.InvalidateBestSize()
                walk(ch)

        walk(self)
        self.Layout()
        for pg in (
            self.practicePage,
            getattr(self, "setupPanel", None),
            self.areaPages.get("Learn Typing"),
        ):
            if isinstance(pg, wx.ScrolledWindow):
                pg.FitInside()

    def onSystemColourChanged(self, e):
        e.Skip()
        wx.CallAfter(self.applyAppearance)

    def onDpiChanged(self, e):
        e.Skip()
        wx.CallAfter(self.refreshLayout)

    def refreshLayout(self):
        def update(w):
            w.InvalidateBestSize()
            if isinstance(w, (wx.StaticText, wx.Button, wx.CheckBox)):
                width, height = w.GetTextExtent(w.GetLabel())
                if isinstance(w, wx.Button):
                    width += 36
                    height += 18
                elif isinstance(w, wx.CheckBox):
                    width += 32
                    height += 14
                else:
                    height += 6
                w.SetMinSize((width, height))
            elif isinstance(w, (wx.Choice, wx.ComboBox)):
                height = w.GetTextExtent("Ag")[1] + 20
                w.SetMinSize((-1, height))
            for child in w.GetChildren():
                update(child)

            def resetItems(sizer):
                if not sizer:
                    return
                for item in sizer.GetChildren():
                    if item.IsWindow():
                        item.SetMinSize(item.GetWindow().GetMinSize())
                    elif item.IsSizer():
                        resetItems(item.GetSizer())

            resetItems(w.GetSizer())
            w.Layout()

        update(self)
        if self.setupPanel:
            self.setupPanel.FitInside()
        self.Layout()

    def _nvdaSay(self, text):
        import re
        text=re.sub(r"\bcapital ([A-Za-z])",lambda match:"￰"+match.group(1),text)
        speech.cancelSpeech()
        if "￰" in text or "￱" in text:speech.speak(self.caseSequence(text))
        else:speech.speakText(_(text))

    def say(self, text, verbatim=False):
        # A display/help status must not strand a pending lesson transition
        # or speed clock by discarding its speech-completion callback.
        pending = getattr(self, "_lesson_resume", None)
        if (self.state == "learn" and self.learnState
                and not self.learnState.get("awaiting")
                and getattr(self, "_lesson_speech_busy", False)
                and pending and pending[1] is not None):
            self.lessonSpeak([text] + pending[0], pending[1], delay=pending[2])
            return
        self.cancelLessonSpeech()
        self.cancelSpelling()
        if verbatim:
            # Dictation and Practice target text: symbols keep their spoken
            # names; narrative ornaments are never in this path.
            self._nvdaSay(text)
            return
        # Narrative status: ornament punctuation becomes real pauses, never
        # a spoken symbol name (matches lesson-speech behaviour).
        import re
        frags = narrativeFragments(_(text))
        if len(frags) <= 1:
            self._nvdaSay(text)
            return
        seq = []
        for i, frag in enumerate(frags):
            if i:
                seq.append(BreakCommand(PART_BREAK_MS))
            frag = re.sub(r"\bcapital ([A-Za-z])", lambda m: "\ufff0" + m.group(1), frag)
            if "\ufff0" in frag or "\ufff1" in frag:
                seq.extend(self.caseSequence(frag))
            else:
                seq.append(frag)
        speech.cancelSpeech()
        speech.speak(seq)

    def sayCb(self, text, callback):
        """Speak, then run callback when the utterance finishes. Used to
        start the speed-game clock after the letter is heard."""
        self.cancelSpelling()
        speech.speak([
            text,
            CallbackCommand(callback, name="Typing Coach announcement done"),
        ])

    def phrase(self, en, hi):
        return hi if self.hindiAttempt else en

    def dictationSpeech(self,text):
        return self.caseText(text)

    def openLink(self, url):
        try:
            if not webbrowser.open(url):
                self.message(
                    "Open link", "The browser could not open this link. " + url
                )
        except Exception:
            self.message("Open link", "The browser could not open this link. " + url)

    def modal(self, dlg, focus=None):
        lesson = self.learnState if self.state == "learn" else None
        resume = getattr(self, "_lesson_resume", None) if getattr(self, "_lesson_speech_busy", False) else None
        if lesson and resume:
            self.cancelLessonSpeech()
            speech.cancelSpeech()
        self.cancelSpelling()
        self.childrenDialogs.append(dlg)
        dlg.Bind(wx.EVT_CHAR_HOOK, self.onSharedDialogKey)
        self.installSharedAccelerators(dlg)
        self.applyAppearance(dlg)
        dlg.Layout()
        self.applyAppearance(dlg)
        if focus:
            wx.CallAfter(focus.SetFocus)
        try:
            return dlg.ShowModal()
        finally:
            self.childrenDialogs.remove(dlg)
            if lesson and self.learnState is lesson and resume and not lesson.get("awaiting"):
                self.lessonSpeak(resume[0], resume[1], delay=resume[2])

    def message(self, title, text):
        dlg = wx.Dialog(
            self, title=title, style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER
        )
        box = wx.BoxSizer(wx.VERTICAL)
        view = field(
            dlg,
            box,
            title,
            lambda: wx.TextCtrl(
                dlg, value=text, style=wx.TE_MULTILINE | wx.TE_READONLY
            ),
            1,
        )
        close = wx.Button(dlg, id=wx.ID_CANCEL, label=_("Close"))
        box.Add(close, 0, wx.ALIGN_RIGHT | wx.ALL, 8)
        dlg.SetSizer(box)
        dlg.SetSize((680, 460))
        try:
            self.modal(dlg, view)
        finally:
            dlg.Destroy()

    def confirm(self, title, text, yes_label="Continue"):
        dlg = wx.Dialog(
            self, title=title, style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER
        )
        box = wx.BoxSizer(wx.VERTICAL)
        view = field(
            dlg,
            box,
            title,
            lambda: wx.TextCtrl(
                dlg, value=_(text), style=wx.TE_READONLY | wx.TE_MULTILINE
            ),
            1,
        )
        row = wx.WrapSizer(wx.HORIZONTAL)
        yes = wx.Button(dlg, id=wx.ID_OK, label=_(yes_label))
        no = wx.Button(dlg, id=wx.ID_CANCEL, label=_("Cancel"))
        row.Add(yes, 0, wx.ALL, 5)
        row.Add(no, 0, wx.ALL, 5)
        box.Add(row, 0, wx.ALIGN_RIGHT)
        dlg.SetSizer(box)
        dlg.SetSize((550, 240))
        try:
            return self.modal(dlg, no) == wx.ID_OK
        finally:
            dlg.Destroy()

    def showWelcome(self):
        self.sound("welcome")
        dlg = wx.Dialog(
            self,
            title=_("Welcome to Typing Coach"),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        box = wx.BoxSizer(wx.VERTICAL)
        view = field(
            dlg,
            box,
            "Welcome",
            lambda: wx.TextCtrl(
                dlg, value=_(WELCOME), style=wx.TE_MULTILINE | wx.TE_READONLY
            ),
            1,
        )
        hide = wx.CheckBox(dlg, label=_("Don't show again"))
        hide.SetValue(bool(self.store.data["hideWelcome"]))
        box.Add(hide, 0, wx.ALL, 8)
        row = wx.WrapSizer(wx.HORIZONTAL)
        for label, url in [
            ("Website", WEBSITE),
            ("Contact", CONTACT),
            ("YouTube channel", YOUTUBE),
        ]:
            button(dlg, row, label, lambda e, u=url: self.openLink(u))
        box.Add(row, 0, wx.ALL, 4)
        row = wx.WrapSizer(wx.HORIZONTAL)
        proceed = wx.Button(dlg, id=wx.ID_OK, label=_("Continue"))
        row.Add(proceed, 0, wx.ALL, 5)
        close = wx.Button(dlg, id=wx.ID_CANCEL, label=_("Close Typing Coach"))
        row.Add(close, 0, wx.ALL, 5)
        box.Add(row, 0, wx.ALIGN_RIGHT)
        dlg.SetSizer(box)
        dlg.SetSize((720, 420))
        try:
            code = self.modal(dlg, view)
            self.store.data["hideWelcome"] = hide.GetValue()
            self.store.save()
        except Exception:
            self.message(
                "Could not save preference",
                "The welcome preference could not be saved. Your passages were not changed.",
            )
            code = wx.ID_OK
        finally:
            dlg.Destroy()
        if self.childrenDialogs:
            self.childrenDialogs[-1].SetFocus()
        elif code != wx.ID_OK:
            self.onClose(None)
        else:
            self.areaBook.SetFocus()
            self.startupAnnounce()

    def startupArea(self):
        self.showSetup(self.store.data["defaults"]["mode"])
        # The window opens on the Practice tab; Right Arrow on the tab
        # strip moves to Learn Typing.
        idx = AREAS.index("Practice")
        self.store.data["ui"]["area"] = "Practice"
        if idx != self.areaBook.GetSelection():
            self.areaBook.ChangeSelection(idx)
        self.areaBook.SetFocus()
        if self.store.data.get("hideWelcome"):
            self.startupAnnounce()

    def startupAnnounce(self):
        # the single initial announce: the one-time two-tab orientation
        self.announceArea(self.currentArea(), initial=True)

    def showMain(self):
        self.showSetup(
            self.runMode or self.store.data["defaults"]["mode"], focus_mode=True
        )

    def showSetup(self, mode, focus_mode=False):
        self.stop()
        self.state = "setup"
        self.runMode = mode
        self.areaBook.Show()
        self.runPanel.Hide()
        self.modeChoice.SetSelection(
            ("Practice", "Timed dictation", "Exam").index(mode)
        )
        psizer = self.practicePage.GetSizer()
        if self.setupPanel:
            psizer.Detach(self.setupPanel)
            self.setupPanel.Destroy()
        if self.setupActions:
            psizer.Detach(self.setupActions)
            self.setupActions.Destroy()
        if self.setupFilterPanel is not None:
            psizer.Detach(self.setupFilterPanel)
            self.setupFilterPanel.Destroy()
            self.setupFilterPanel = None
        c = {}
        self.setupControls = c
        d = self.store.data["defaults"]
        lang_key, _sep, level_key = d["group"].partition(":")
        lang_keys = [l[1] for l in LANGS]
        if lang_key not in lang_keys:
            lang_key = lang_keys[0]
        level_keys = [l[1] for l in LEVELS]
        if level_key not in level_keys:
            level_key = level_keys[0]
        # Sumit's exact order: Mode, Language, Passage source, Level,
        # Passage, time limit, time alerts, Start. Language sits directly
        # on the Practice page like Mode and is created BEFORE the
        # scrolled panel: wx tab traversal follows creation order, and in
        # v4 creating this panel after the scrolled panel put Language
        # and Level at the END of the tab order.
        fp = wx.Panel(self.practicePage)
        self.setupFilterPanel = fp
        fbox = wx.BoxSizer(wx.VERTICAL)
        c["lang"] = field(
            fp,
            fbox,
            "Language",
            lambda: wx.Choice(fp, choices=[_(l[0]) for l in LANGS]),
        )
        c["lang"].SetSelection(lang_keys.index(lang_key))
        fp.SetSizer(fbox)
        p = wx.ScrolledWindow(self.practicePage, style=wx.VSCROLL)
        p.SetScrollRate(0, 15)
        box = wx.BoxSizer(wx.VERTICAL)
        self.setupPanel = p
        c["source"] = field(
            p,
            box,
            "Passage source",
            lambda: wx.Choice(
                p, choices=[_("Built-in random passage"), _("My saved passage")]
            ),
        )
        c["source"].SetSelection(0 if d["source"] == "random" else 1)
        c["level"] = field(
            p,
            box,
            "Level",
            lambda: wx.Choice(p, choices=[_(l[0]) for l in LEVELS]),
        )
        c["level"].SetSelection(level_keys.index(level_key))
        c["passage"] = field(
            p, box, "Passage", lambda: wx.Choice(p, choices=[])
        )
        c["saved"] = field(p, box, "My saved passage", lambda: wx.Choice(p, choices=[]))
        c["title"] = field(
            p, box, "Selected passage", lambda: wx.TextCtrl(p, style=wx.TE_READONLY)
        )
        self.newRandomButton = button(p, box, "New random passage", self.onNewRandom)
        # Feedback: an empty My-saved-passages list was a dead end; offer a
        # direct route to add one from Home.
        self.addPassageButton = button(
            p, box, "Add new passage", self.onAddPassageFromHome
        )
        self.addPassageButton.Hide()
        if mode == "Exam":
            c["name"] = field(
                p, box, "Examinee name", lambda: wx.TextCtrl(p, value=d["name"])
            )
            c["name"].SetMaxLength(120)
        if mode != "Practice":
            c["wpm"] = field(
                p,
                box,
                "Dictation speed in words per minute",
                lambda: combo(
                    p,
                    [
                        "2",
                        "5",
                        "10",
                        "15",
                        "20",
                        "25",
                        "30",
                        "35",
                        "40",
                        "50",
                        "60",
                        "80",
                        "100",
                        "120",
                    ],
                    str(d["wpm"]),
                ),
            )
        if mode in ("Practice", "Exam"):
            values = ["1", "2", "3", "5", "10", "15", "20", "30", "45", "60", "120"]
            if mode == "Practice":
                values.insert(0, "No time limit")
            minutes = d["practice_minutes"] if mode == "Practice" else d["exam_minutes"]
            c["minutes"] = field(
                p,
                box,
                (
                    "Practice time limit in minutes"
                    if mode == "Practice"
                    else "Test length in minutes"
                ),
                lambda: combo(
                    p, values, "No time limit" if not minutes else str(minutes)
                ),
            )
        if mode == "Timed dictation":
            c["correct"] = wx.CheckBox(p, label=_("Allow corrections"))
            c["correct"].SetValue(d["corrections"])
            box.Add(c["correct"], 0, wx.ALL, 6)
        if mode == "Exam":
            box.Add(
                wx.StaticText(
                    p, label=_("Corrections are disabled in Exam. Wrong entries stay.")
                ),
                0,
                wx.ALL,
                6,
            )
        if mode == "Exam":
            # Feedback: timer alerts are meaningless in ordinary Practice;
            # the checkbox stays for Exam only. Setting value unchanged.
            c["alerts"] = wx.CheckBox(p, label=_("Time alerts"))
            c["alerts"].SetValue(d["alerts"])
            box.Add(c["alerts"], 0, wx.ALL, 6)
        box.Add(
            wx.StaticText(
                p, label=_("While typing: Alt+1 to Alt+5 chooses words per chunk.")
            ),
            0,
            wx.ALL,
            4,
        )
        actions = wx.Panel(self.practicePage)
        self.setupActions = actions
        row = wx.WrapSizer(wx.HORIZONTAL)
        start = button(
            actions,
            row,
            "Start "
            + (
                "practice"
                if mode == "Practice"
                else "dictation" if mode == "Timed dictation" else "exam"
            ),
            self.onStart,
        )
        menu_btn = button(actions, row, "Menu", self.onMenu)
        menu_btn.SetName(_("Menu - opens Settings, sounds, lists, help and About"))
        button(actions, row, "Close Typing Coach", self.onClose)
        actions.SetSizer(row)
        p.SetSizer(box)
        psizer.Add(fp, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 10)
        psizer.Add(p, 1, wx.EXPAND | wx.ALL, 10)
        psizer.Add(actions, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        self.populatePassageCombo(force=True)
        self.selectedRandom = self.bank.pick(self.currentGroupKey())
        self.saveRandomState()
        self.refreshSaved()
        wx.CallLater(600, self.announceSetupPassage)
        self.updateSource()
        c["source"].Bind(wx.EVT_CHOICE, self.onSourceChanged)
        c["lang"].Bind(wx.EVT_CHOICE, self.onLangChanged)
        c["level"].Bind(wx.EVT_CHOICE, self.onLevelChanged)
        c["lang"].Bind(wx.EVT_KEY_UP, self.onFilterKeyUp)
        c["level"].Bind(wx.EVT_KEY_UP, self.onFilterKeyUp)
        c["passage"].Bind(wx.EVT_CHOICE, self.onPassageChanged)
        c["passage"].Bind(wx.EVT_SET_FOCUS, self.onPassageFilterFocus)
        c["passage"].Bind(
            wx.EVT_COMBOBOX_DROPDOWN,
            self.onPassageFilterFocus,
        )
        self._filterSel = (c["lang"].GetSelection(), c["level"].GetSelection())
        c["saved"].Bind(wx.EVT_CHOICE, lambda e: self.updateSource())
        c["saved"].Bind(wx.EVT_SET_FOCUS, self.onPassageFilterFocus)
        self.applyAppearance()
        self.Layout()
        p.FitInside()
        (self.modeChoice if focus_mode else c["source"]).SetFocus()

    def filteredSavedPassages(self):
        lang, level = self.currentGroupKey().split(":")
        records = []
        for item in self.store.data["passages"]:
            # Explicit metadata wins. Legacy text with Devanagari letters
            # belongs to Hindi; otherwise Latin-letter text is English.
            # Unknown scripts/numbers alone are not assigned a language.
            tagged = item.get("language")
            if tagged not in ("en", "hi"):
                text = item.get("text", "")
                if any("\u0900" <= ch <= "\u097f" and ch.isalpha() for ch in text):
                    tagged = "hi"
                elif any("a" <= ch.lower() <= "z" for ch in text):
                    tagged = "en"
                else:
                    tagged = None
            if tagged == lang and (not item.get("level") or item["level"] == level):
                records.append(item)
        return records

    def refreshSaved(self, select=None):
        if not self.setupPanel:
            return
        c = self.setupControls
        items = self.filteredSavedPassages()
        self._savedFillKey = self.currentGroupKey()
        c["saved"].Set(
            [p["title"] + " (" + str(len(words(p["text"]))) + " words)" for p in items]
        )
        if items:
            index = next((i for i, p in enumerate(items) if p["id"] == select), 0)
            c["saved"].SetSelection(index)

    def onAddPassageFromHome(self, e):
        self.editPassage()
        self._savedFillKey = None
        self.refreshSaved()
        self.updateSource()
        c = self.setupControls
        if c["saved"].GetCount():
            c["saved"].SetFocus()

    def updateSource(self):
        c = self.setupControls
        randomSource = c["source"].GetSelection() == 0
        if not randomSource:
            key = self.currentGroupKey()
            if getattr(self, "_savedFillKey", None) != key:
                self.refreshSaved()
                self._savedFillKey = key
        if randomSource:
            # Re-read visible filter values on source switches and on
            # return from Settings, even if no choice event arrived.
            key = self.currentGroupKey()
            self.populatePassageCombo()
            ids = {r["id"] for r in self.bank.group(key)}
            if not self.selectedRandom or self.selectedRandom.get("id") not in ids:
                self.selectedRandom = self.bank.pick(key)
                self.store.data["defaults"]["group"] = key
                self.saveRandomState()
        groups = {
            "lang": [c["lang"]._label, c["lang"]],
            "level": [c["level"]._label, c["level"]],
            "passage": [c["passage"]._label, c["passage"]],
            "saved": [c["saved"]._label, c["saved"]],
        }
        for key, shown in (
            ("lang", True),
            ("level", True),
            ("passage", randomSource),
            ("saved", not randomSource),
        ):
            for w in groups[key]:
                w.Show(shown)
        self.newRandomButton.Show(
            randomSource and c["passage"].GetSelection() == 0
        )
        if randomSource:
            p = self.selectedRandom
            self.addPassageButton.Hide()
        else:
            i = c["saved"].GetSelection()
            items = self.filteredSavedPassages()
            p = items[i] if 0 <= i < len(items) else None
            self.addPassageButton.Show(not items)
        c["title"].ChangeValue(
            p["title"] + " - " + str(len(words(p["text"]))) + " words"
            if p
            else _("No saved passage matches this language and level. Add one in Settings > My passages.")
        )
        if self.setupFilterPanel is not None:
            self.setupFilterPanel.Layout()
        self.setupPanel.Layout()
        self.setupPanel.FitInside()

    def onPassageFilterFocus(self, e):
        # Silent healing for a missed Language/Level event. Refill the
        # list AND reconcile the selected-passage display/random pick.
        self.updateSource()
        e.Skip()

    def onSourceChanged(self, e):
        self.refreshSaved()
        self.updateSource()

    def currentGroupKey(self):
        c = self.setupControls
        i = c["lang"].GetSelection()
        if not 0 <= i < len(LANGS):
            i = 0
            c["lang"].SetSelection(0)
        sel = c["level"].GetSelection()
        if not 0 <= sel < len(LEVELS):
            sel = 0
            c["level"].SetSelection(0)
        return LANGS[i][1] + ":" + LEVELS[sel][1]

    def populatePassageCombo(self, force=False):
        # Refill only when the language/level group actually changed, so a
        # stale list can never survive a real-Windows event quirk.
        key = self.currentGroupKey()
        if not force and getattr(self, "_passageFillKey", None) == key:
            return
        self._passageFillKey = key
        c = self.setupControls
        records = self.bank.group(key)
        combo = c["passage"]
        combo.Clear()
        combo.Append(_(RANDOM_ENTRY))
        for r in records:
            combo.Append(
                r["title"] + " - " + str(len(words(r["text"]))) + " words"
            )
        combo.SetSelection(0)

    def onLangChanged(self, e):
        self.setupControls["level"].SetSelection(0)
        self.onLevelChanged(e)

    def onLevelChanged(self, e):
        c = self.setupControls
        self._filterSel = (c["lang"].GetSelection(), c["level"].GetSelection())
        self.store.data["defaults"]["group"] = self.currentGroupKey()
        self.saveRandomState()
        self.populatePassageCombo()
        self.onPassageChanged(e, announce=False)

    def onFilterKeyUp(self, e):
        # Belt: on real Windows a plain Up/Down on these closed combos
        # changed the selection without delivering EVT_CHOICE to us, so
        # re-check the selection after every navigation key and refilter
        # if it moved. When EVT_CHOICE did arrive this is a no-op.
        e.Skip()
        if e.GetKeyCode() in (
            wx.WXK_UP,
            wx.WXK_DOWN,
            wx.WXK_HOME,
            wx.WXK_END,
            wx.WXK_PAGEUP,
            wx.WXK_PAGEDOWN,
        ):
            wx.CallAfter(self.filterBeltCheck)

    def filterBeltCheck(self):
        c = self.setupControls
        if not c or "lang" not in c:
            return
        sel = (c["lang"].GetSelection(), c["level"].GetSelection())
        last = getattr(self, "_filterSel", None)
        if last == sel:
            return
        if last is not None and sel[0] != last[0]:
            # language moved: level resets to the first entry, as in
            # onLangChanged
            c["level"].SetSelection(0)
            sel = (sel[0], 0)
        self._filterSel = sel
        self.store.data["defaults"]["group"] = self.currentGroupKey()
        self.saveRandomState()
        self.populatePassageCombo()
        self.onPassageChanged(None, announce=False)

    def onPassageChanged(self, e, announce=True):
        c = self.setupControls
        key = self.currentGroupKey()
        i = c["passage"].GetSelection()
        if i > 0:
            records = self.bank.group(key)
            if i - 1 < len(records):
                self.selectedRandom = records[i - 1].copy()
                self.bank.mark_used(key, records[i - 1]["id"])
        else:
            self.selectedRandom = self.bank.pick(key)
        self.saveRandomState()
        self.updateSource()
        if announce:
            self.announcePassage()

    def onNewRandom(self, e):
        c = self.setupControls
        c["source"].SetSelection(0)
        self.populatePassageCombo()
        c["passage"].SetSelection(0)
        self.selectedRandom = self.bank.pick(self.currentGroupKey())
        self.saveRandomState()
        self.updateSource()
        self.announcePassage()

    def saveRandomState(self):
        try:
            self.store.save()
        except Exception:
            log.exception("Typing Coach could not save the passage queue")

    def announcePassage(self):
        p = self.selectedRandom
        if p:
            self.say(p["title"] + " " + str(len(words(p["text"]))) + " words")

    def announceSetupPassage(self):
        c = self.setupControls
        if (
            self.state == "main"
            and self.setupPanel
            and self.setupPanel.IsShown()
            and wx.Window.FindFocus() not in (c.get("lang"), c.get("level"))
        ):
            self.announcePassage()

    def deletePassage(self, p):
        if self.confirm(
            "Delete passage",
            'Delete saved passage "' + p["title"] + '" from this computer?',
        ):
            try:
                self.store.delete(p["id"])
            except Exception as e:
                self.message("Could not delete passage", str(e))

    def onStart(self, e=None, replay=None):
        try:
            if replay:
                settings, passage, group = replay
                settings = replace(settings, chunk_size=self.chunkSize)
            else:
                c = self.setupControls
                mode = self.runMode
                settings = Settings(
                    mode=mode,
                    wpm=int(c["wpm"].GetStringSelection()) if "wpm" in c else 30,
                    minutes=(
                        minutes_value(c["minutes"].GetStringSelection()) if "minutes" in c else 0
                    ),
                    chunk_size=self.chunkSize,
                    corrections=mode == "Practice"
                    or (mode == "Timed dictation" and c["correct"].GetValue()),
                    alerts=c["alerts"].GetValue() if "alerts" in c else False,
                    source="random" if c["source"].GetSelection() == 0 else "own",
                    name=c["name"].GetValue().strip() if "name" in c else "",
                )
                group = self.currentGroupKey()
                if self.store.data["defaults"].get("group") != group:
                    # the Language/Level events may never have reached us
                    # (real-Windows quirk): re-sync before anything uses
                    # the group or the remembered random pick
                    self.store.data["defaults"]["group"] = group
                    self.saveRandomState()
                    self.populatePassageCombo()
                if settings.source == "random":
                    ids = {r["id"] for r in self.bank.group(group)}
                    if (
                        not self.selectedRandom
                        or self.selectedRandom.get("id") not in ids
                    ):
                        self.selectedRandom = self.bank.pick(group)
                        self.saveRandomState()
                    if group.endswith("very_easy") and settings.mode in (
                        "Practice",
                        "Timed dictation",
                    ):
                        passage = self.bank.pick_until(
                            group, 240, first=self.selectedRandom
                        )
                        self.saveRandomState()
                    else:
                        passage = self.selectedRandom.copy()
                else:
                    i = c["saved"].GetSelection()
                    items = self.filteredSavedPassages()
                    if getattr(self, "_savedFillKey", None) != group:
                        self.refreshSaved()
                        self._savedFillKey = group
                        i = c["saved"].GetSelection()
                    if not 0 <= i < len(items):
                        raise ValueError("Add or choose a saved passage matching this language and level first.")
                    passage = items[i].copy()
                if settings.mode == "Exam" and settings.source == "random":
                    capacity = sum(
                        len(words(p["text"])) for p in self.bank.group(group)
                    )
                    if settings.minutes * settings.wpm > capacity:
                        if not self.confirm(
                            "Passages may repeat",
                            "Some passages may repeat during this session. Passages also share some original guidance paragraphs. Continue?",
                        ):
                            return
            if settings.mode == "Exam" and not self.confirm(
                "Start exam",
                "Exam is append-only. Backspace, Delete, selection, rewriting, paste, cut, undo and redo are blocked. Wrong entries stay. Keep typing after a mistake. Repeat and spelling help do not stop the timer. Start this exam?",
                yes_label="Start exam",
            ):
                return
            self.replay = (settings, passage.copy(), group)
            self.hindiAttempt = any(
                "\u0900" <= ch <= "\u097f" for ch in passage["text"]
            )
            self.devanagariCoach = DevanagariCoach()
            self.hints = HintTracker()
            self.practiceWrongCount = 0
            self.heldKey = None
            self.repeatKey = False
            self.session = Session(
                passage["text"], settings, next_passage=lambda: self.bank.pick(group)
            )
            self.stop()
            self.state = "warmup"
            self.oldText = ""
            self.hintSpoken = False
            self.setupPanel.Hide()
            self.setupActions.Hide()
            if self.setupFilterPanel is not None:
                self.setupFilterPanel.Hide()
            self.areaBook.Hide()
            self.runPanel.Show()
            self.typing.ChangeValue("")
            self.typing.SetEditable(True)
            self.feedback.ChangeValue(_("Warm-up is not scored."))
            self.instructions.SetLabel(
                _("Warm-up: type asdf jkl; then press Enter. Escape cancels.")
            )
            self.cancelButton.SetLabel(
                _(
                    "Cancel practice"
                    if settings.mode == "Practice"
                    else (
                        "Cancel dictation"
                        if settings.mode == "Timed dictation"
                        else "Cancel exam"
                    )
                )
            )
            self.finishButton.Enable(False)
            self.Layout()
            self.typing.SetFocus()
            self.echo.acquire()
            wx.CallLater(250, self.warmupPrompt)
        except (ValueError, TypeError) as err:
            msg = str(err)
            if "invalid literal" in msg:
                msg = "Enter a whole number for dictation speed and minutes."
            self.message("Check setup", msg)
        except Exception:
            self.fail()

    def warmupPrompt(self):
        if self.state == "warmup" and wx.Window.FindFocus() == self.typing:
            self.say(
                _(
                    "Warm-up Type a s d f space j k l semicolon Press Enter when ready"
                )
            )

    def begin(self):
        self.typing.ChangeValue("")
        self.oldText = ""
        self.state = "running"
        self.hintSpoken = False
        self.session.start()
        self.instructions.SetLabel(
            _(
                "Alt+R repeat. Alt+S spell. Alt+L remaining. Alt+; examples. Alt+F pace.\nAlt+1 to Alt+5 chunk size. Alt+T time. Alt+/ shortcuts. Finish attempt ends the attempt."
            )
        )
        self.feedback.ChangeValue(
            self.phrase(
                "Practice: correct with Backspace.", "प्रैक्टिस: बैकस्पेस से ठीक करो."
            )
            if self.session.settings.mode == "Practice"
            else (
                "Corrections disabled. Keep typing after a wrong word."
                if not self.session.settings.corrections
                else "Corrections allowed."
            )
        )
        self.instructions.InvalidateBestSize()
        self.runPanel.Layout()
        self.finishButton.Enable(True)
        self.sound("start")
        self.timer.Start(30)

    def errorTone(self):
        now = time.monotonic()
        if now - self.lastErrorTone >= 0.18:
            self.lastErrorTone = now
            try:
                self.sound("wrong")
            except Exception:
                log.exception("Typing Coach error tone failed")

    def onTick(self, e=None):
        if self.state != "running":
            return
        try:
            self.flushText()
            if self.state != "running":
                return
            s = self.session
            s.snapshot()
            if s.expired():
                self.finish("Time is up.")
                return
            self.timeAlerts()
            if time.monotonic() < s.next_due:
                return
            if s.settings.mode == "Practice" and s.current:
                return
            chunk = s.next_chunk()
            if not chunk:
                self.finish("Passage completed.")
                return
            self.cancelSpelling()
            self.hintSpoken = False
            # No pre-prompt sound: it can mask the first dictated word.
            # Scheduling, input checks and scoring stay unchanged.
            self.say(self.dictationSpeech(chunk))
            s.next_due = time.monotonic() + (
                s.interval() if s.settings.mode != "Practice" else 0
            )
        except Exception:
            self.fail()

    def timeAlerts(self):
        s = self.session
        if (
            s.settings.mode not in ("Exam", "Practice")
            or not s.settings.alerts
            or not s.deadline
        ):
            return
        remaining = s.deadline - time.monotonic()
        for seconds, count in ((120, 2), (60, 1)):
            if (
                s.settings.minutes * 60 <= seconds
                or seconds in s.alerted
                or remaining > seconds
            ):
                continue
            s.alerted.add(seconds)
            # Only use a gap with enough room. Never move the dictation deadline.
            if s.next_due - time.monotonic() < 0.45:
                continue
            self.sound("time")
            if count == 2:
                wx.CallLater(130, self.secondTimeTone, s)

    def secondTimeTone(self, session):
        if (
            self.state == "running"
            and self.session is session
            and self.store.data["sounds"]["time"]
        ):
            self.sound("time")

    def onText(self, e):
        e.Skip()
        if self.state != "running":
            return
        now = time.monotonic()
        if self.session.deadline is not None and now >= self.session.deadline:
            self.flushText()
            self.typing.ChangeValue(self.session.text)
            self.finish("Time is up.")
            return
        if self.pendingText is None:
            self.pendingText = []
        self.pendingText.append((self.typing.GetValue(), now))
        if not self.textCallback:
            self.textCallback = True
            wx.CallAfter(self.flushText)

    def flushText(self):
        self.textCallback = False
        items = self.pendingText or []
        self.pendingText = None
        for item in items:
            if self.state != "running":
                break
            self.applyPendingText(item)

    def applyPendingText(self, item):
        try:
            s = self.session
            text, eventTime = item
            locked = not s.settings.corrections and s.settings.mode != "Practice"
            # Changes to committed earlier text are never accepted in append-only mode.
            # Uncommitted IME composition may replace the suffix after the last space.
            boundary = (
                max(
                    self.oldText.rfind(" "),
                    self.oldText.rfind("\n"),
                    self.oldText.rfind("\t"),
                )
                + 1
            )
            suffixComposition = any(
                "\u0900" <= ch <= "\u097f" for ch in text[boundary:]
            ) and len(text) >= len(self.oldText)
            validPrefix = text.startswith(self.oldText) or (
                suffixComposition and text.startswith(self.oldText[:boundary])
            )
            if len(text) > 1000000 or (locked and not validPrefix):
                self.typing.ChangeValue(self.oldText)
                self.typing.SetInsertionPointEnd()
                self.blocked(self.phrase("Earlier text is locked.", "पहले लिखा बदला नहीं जा सकता."))
                return
            if not s.accept(text, eventTime):
                self.typing.ChangeValue(s.text)
                self.finish("Time is up.")
                return
            added = len(text) > len(self.oldText)
            submitted = bool(text and text[-1].isspace() and added)
            if s.settings.mode == "Practice":
                # Deleted words move progress back to the real buffer first,
                # so every prompt below follows what is actually written.
                self.practiceReconcile()
                complete, prefix = s.practice_check(text)
                tokens = words(text)
                typed = tokens[-1] if tokens else ""
                chunkWords = s.tokens[s.announced - len(s.current) : s.announced]
                k = len(tokens) - s.chunk_input_boundary - 1
                if 0 <= k < len(chunkWords):
                    wanted = chunkWords[k]
                else:
                    i = len(tokens) - 1
                    wanted = s.tokens[i] if 0 <= i < len(s.tokens) else ""
                wrongSubmission = (
                    submitted
                    and not complete
                    and bool(s.current)
                    and typed != wanted
                )
                # Submitted words are owned by the wrong-submission path below:
                # no double announcements.
                if added and not prefix and not submitted:
                    if any("\u0900" <= ch <= "\u097f" for ch in text):
                        message, tone = self.devanagariCoach.observe(
                            " ".join(s.tokens[: s.announced]), self.oldText, text
                        )
                        if tone:
                            self.errorTone()
                        if message:
                            self.feedback.ChangeValue(message)
                            self.cancelSpelling()
                            self.say(message)
                        elif tone:
                            self.feedback.ChangeValue(
                                self.phrase(
                                    "Wrong entry. Correct it before continuing.",
                                    "गलत. ठीक करके आगे बढ़ो.",
                                )
                            )
                    else:
                        self.errorTone()
                        self.feedback.ChangeValue(
                            _("Wrong entry. Correct it before continuing.")
                        )
                if wrongSubmission:
                    self.errorTone()
                    self.practiceWrongCount += 1
                    self.feedback.ChangeValue(
                        self.phrase(
                            "Wrong. Delete the wrong word and trailing space, then type it again.",
                            "गलत. गलत शब्द और उसके बाद की स्पेस मिटाओ, फिर दोबारा लिखो.",
                        )
                    )
                    if self.store.data["defaults"].get("speech_correction", True):
                        spaceMessage = premature_space(
                            " ".join(s.tokens[: s.announced]),
                            text,
                            hindi=self.hindiAttempt,
                        )
                        if spaceMessage:
                            sequence = [spaceMessage]
                        elif self.hindiAttempt:
                            sequence = [
                                "गलत. तुमने "
                                + (typed or "कुछ गलत")
                                + " लिखा. उसे और उसके बाद की स्पेस मिटाओ, फिर "
                                + (wanted or "सही शब्द")
                                + " लिखो."
                            ]
                        else:
                            sequence = [
                                "Wrong. You typed "
                                + (typed or "an unknown word")
                                + ". Delete it and the trailing space, then type "
                                + (wanted or "the correct word")
                                + "."
                            ]
                        if self.practiceWrongCount >= 2:
                            sequence.extend(self.caseSequence(self.dictationSpeech(" ".join(s.current))))
                        self.cancelSpelling()
                        speech.cancelSpeech()
                        speech.speak(sequence)
                if not wrongSubmission and self.store.data["defaults"]["hints"]:
                    hint = self.hints.observe(
                        " ".join(s.tokens[: s.announced]),
                        self.oldText,
                        text,
                        submitted,
                        self.repeatKey,
                    )
                    if hint:
                        self.cancelSpelling()
                        self.say(hint)
                if complete and s.current:
                    s.completed = s.announced
                    s.current = []
                    self.hintSpoken = False
                    self.practiceWrongCount = 0
                    self.cancelSpelling()
                    self.hints = HintTracker()
                    self.devanagariCoach = DevanagariCoach()
                    self.feedback.ChangeValue(
                        self.phrase("Correct. Next chunk.", "सही. अगला हिस्सा.")
                    )
                    s.next_due = time.monotonic() + 0.25
            elif submitted:
                tokens = words(text)
                if tokens and not s.word_matches(tokens[-1]):
                    self.errorTone()
                    self.feedback.ChangeValue(
                        self.phrase(
                            "Wrong word. Dictation continues.", "गलत शब्द. डिक्टेशन जारी."
                        )
                    )
                else:
                    self.feedback.ChangeValue(
                        self.phrase(
                            "Word entered. Dictation continues.", "सही. डिक्टेशन जारी."
                        )
                    )
            self.oldText = text
        except Exception:
            self.fail()

    def onKeyUp(self, e):
        self.heldKey = None
        self.repeatKey = False
        e.Skip()

    def installSharedAccelerators(self, window):
        # Native accelerators also receive Windows Alt/system keys that
        # do not arrive as character events in a focused text control.
        if not hasattr(wx, "AcceleratorTable"):
            return
        help_id, dark_id = wx.NewIdRef(), wx.NewIdRef()
        window.Bind(wx.EVT_MENU, self.showShortcuts, id=int(help_id))
        window.Bind(wx.EVT_MENU, lambda e: self.toggleDarkMode(), id=int(dark_id))
        window.SetAcceleratorTable(wx.AcceleratorTable([
            (wx.ACCEL_ALT, ord("/"), int(help_id)),
            (wx.ACCEL_ALT, ord("`"), int(dark_id)),
        ]))

    def sharedShortcut(self, e):
        if not e.AltDown() or e.ControlDown() or e.MetaDown():
            return False
        key = e.GetKeyCode()
        raw = e.GetRawKeyCode() if hasattr(e, "GetRawKeyCode") else 0
        unicode_key = e.GetUnicodeKey() if hasattr(e, "GetUnicodeKey") else 0
        slash = key == ord("/") or unicode_key == ord("/") or (wx.Platform == "__WXMSW__" and raw == 0xBF)
        if slash:
            if not getattr(self, "_shortcuts_open", False):
                self.showShortcuts()
            return True
        grave = key == ord("`") or unicode_key == ord("`") or (wx.Platform == "__WXMSW__" and raw == 0xC0)
        if grave and not e.ShiftDown():
            self.toggleDarkMode()
            return True
        return False

    def onSharedDialogKey(self, e):
        if not self.sharedShortcut(e):
            e.Skip()

    def onKey(self, e):
        if self.sharedShortcut(e):
            return
        if self.childrenDialogs:
            e.Skip()
            return
        key = e.GetKeyCode()
        if key == wx.WXK_TAB and e.ControlDown():
            # Standard tab-strip movement, guaranteed on every platform:
            # Ctrl+Tab forward, Ctrl+Shift+Tab back, wrapping at the ends.
            # Never offered while an attempt is scoring or a lesson runs:
            # the book is hidden then, so there is nothing to switch.
            if self.areaBook.IsShown() and self.state == "setup":
                count = self.areaBook.GetPageCount()
                cur = self.areaBook.GetSelection()
                nxt = (cur - 1 if e.ShiftDown() else cur + 1) % count
                self.switchArea(AREAS[nxt])
                self.areaBook.SetFocus()
            return
        c = self.setupControls
        filterFocused = (
            self.state == "setup"
            and c
            and wx.Window.FindFocus() in (c.get("lang"), c.get("level"))
        )
        if filterFocused and key in (wx.WXK_LEFT, wx.WXK_RIGHT):
            # These combos use Up/Down only. Consume horizontal arrows
            # before native processing: no value change and no speech.
            return
        if key in (
            wx.WXK_UP,
            wx.WXK_DOWN,
            wx.WXK_HOME,
            wx.WXK_END,
            wx.WXK_PAGEUP,
            wx.WXK_PAGEDOWN,
        ):
            c = self.setupControls
            if (
                self.state == "setup"
                and c
                and wx.Window.FindFocus() in (c.get("lang"), c.get("level"))
            ):
                # Belt for the missed combo change events on real
                # Windows: re-check after native key processing, without
                # any add-on speech. NVDA reads the native value only.
                wx.CallAfter(self.filterBeltCheck)
        if key == wx.WXK_ESCAPE:
            if self.state in ("warmup", "running"):
                self.cancelAttempt()
            elif self.state in ("learn", "spell", "game"):
                self.learnBackToLessons()
            else:
                self.learnAwaitNext = False
            # Setup screens are the top level: Escape does nothing there.
            # Closing the add-on still requires an explicit Close action.
            return
        if (
            self.state in ("learn", "spell", "game")
            and e.AltDown()
            and not e.ControlDown()
            and not e.ShiftDown()
            and not e.MetaDown()
            and ord("A") <= key <= ord("Z")
            and self.areaAltKey(key)
        ):
            return
        if wx.Window.FindFocus() != self.typing or self.state not in (
            "warmup",
            "running",
        ):
            e.Skip()
            return
        self.repeatKey = self.heldKey == key
        self.heldKey = key
        plainAlt = (
            e.AltDown()
            and not e.ControlDown()
            and not e.ShiftDown()
            and not e.MetaDown()
        )
        if plainAlt and wx.Platform == "__WXMSW__":
            raw = e.GetRawKeyCode()
            if raw in range(0x31, 0x36):
                key = raw
            elif raw == 0xBA:
                key = ord(";")
            elif ord("1") <= key <= ord("5"):
                e.Skip()
                return
        if plainAlt and key in list(map(ord, "RSTFL12345")) + [ord(";")]:
            if self.state == "running":
                if ord("1") <= key <= ord("5"):
                    self.chunkSize = key - ord("0")
                    self.session.chunk_size = self.chunkSize
                    self.persistQuick("chunk", self.chunkSize)
                    self.cancelSpelling()
                    self.say(
                        str(self.chunkSize)
                        + " words at a time. Applies to the next chunk."
                    )
                elif key == ord("F"):
                    self.pace = PACE_STEPS[
                        (PACE_STEPS.index(self.pace) + 1) % len(PACE_STEPS)
                    ]
                    self.persistQuick("pace", self.pace)
                    if self.spellingActive:
                        self.pendingPaceAnnouncement = True
                    else:
                        self.say(self.paceAnnouncement())
                elif key == ord("R"):
                    self.cancelSpelling()
                    s = self.session
                    if s.settings.mode == "Practice" and s.current:
                        self.practiceReconcile()
                        retained = self.practiceRetained()
                        start = s.announced - len(s.current)
                        outstanding = s.tokens[max(retained, start) : s.announced]
                        speak_tokens = outstanding if outstanding else s.current
                        self.say(self.dictationSpeech(" ".join(speak_tokens)))
                    else:
                        self.say(
                            self.dictationSpeech(" ".join(self.session.current))
                            or self.phrase(
                                "Wait for the next chunk.", "अगले हिस्से का इंतज़ार करो."
                            )
                        )
                elif key == ord("S"):
                    self.startSpell(" ".join(self.session.current))
                elif key == ord("L"):
                    self.spellRemaining()
                elif key == ord(";"):
                    self.spellRemaining(detailed=True)
                else:
                    self.readTime()
            return
        if key in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER):
            if self.state == "warmup":
                self.begin()
            else:
                self.typing.WriteText(" ")
            return
        if self.state == "running":
            if (e.ControlDown() and key in map(ord, "VXYZ")) or (
                e.ShiftDown() and key in (wx.WXK_INSERT, wx.WXK_DELETE)
            ):
                self.blocked(
                    self.phrase(
                        "Paste, cut, undo and redo are unavailable during typing.",
                        "पेस्ट, कट, अंडू और रीडू टाइपिंग के दौरान बंद हैं.",
                    )
                )
                return
            if (
                self.session.settings.mode != "Practice"
                and not self.session.settings.corrections
            ):
                actions = {
                    wx.WXK_BACK: "Backspace",
                    wx.WXK_DELETE: "Delete",
                    wx.WXK_LEFT: "Move left",
                    wx.WXK_RIGHT: "Move right",
                    wx.WXK_UP: "Move up",
                    wx.WXK_DOWN: "Move down",
                    wx.WXK_HOME: "Home",
                    wx.WXK_END: "End",
                    wx.WXK_PAGEUP: "Page Up",
                    wx.WXK_PAGEDOWN: "Page Down",
                }
                if key in actions or (e.ControlDown() and key == ord("A")):
                    self.blocked(
                        self.phrase(
                            actions.get(key, "Select all") + " is blocked. Keep typing.",
                            actions.get(key, "Select all") + " बंद है. टाइप करते रहो.",
                        )
                    )
                    return
                if not e.AltDown() and not e.ControlDown() and key != wx.WXK_TAB:
                    self.typing.SetInsertionPointEnd()
        e.Skip()

    def onContext(self, e):
        if self.state != "running":
            e.Skip()
        else:
            self.blocked(self.phrase("Context menu is unavailable during typing.", "टाइपिंग के दौरान मेनू बंद है."))

    def onMouse(self, e):
        if (
            self.state == "running"
            and not self.session.settings.corrections
            and self.session.settings.mode != "Practice"
        ):
            self.typing.SetFocus()
            self.typing.SetInsertionPointEnd()
            self.blocked(self.phrase("Selection is blocked. Keep typing.", "सिलेक्शन बंद है. टाइप करते रहो."))
            return
        e.Skip()

    def persistQuick(self, key, value):
        old = self.store.data["defaults"][key]
        self.store.data["defaults"][key] = value
        try:
            self.store.save()
        except Exception:
            self.store.data["defaults"][key] = old
            self.feedback.ChangeValue(
                _("The change applies now but could not be saved.")
            )

    def paceAnnouncement(self):
        if self.pace == 0:
            return _("No extra pause between spelling units.")
        return (
            "Spelling pace "
            + str(self.pace)
            + " percent"
            + (". Normal." if self.pace == 100 else ".")
        )

    def cancelSpelling(self):
        self.spellGeneration += 1
        self.spellingActive = False
        self.pendingPaceAnnouncement = False
        self.spellUnits = []

    def startSpell(self, text, detailed=False):
        self.cancelSpelling()
        speech.cancelSpeech()
        self.spellUnits = spell_units(text, detailed)
        self.spellIndex = 0
        self.spellingActive = bool(self.spellUnits)
        if not self.spellUnits:
            self.say(self.phrase("Wait for the next chunk.", "अगले हिस्से का इंतज़ार करो."))
            return
        self.speakSpellUnit(self.spellGeneration)

    def speakSpellUnit(self, generation):
        if generation != self.spellGeneration or self.state not in ("running", "learn", "spell"):
            return
        if self.spellIndex >= len(self.spellUnits):
            return
        text, spell = self.spellUnits[self.spellIndex]
        capital=text.startswith("capital ")
        if capital:text=text[len("capital "):]
        self.spellIndex += 1
        sequence = (
            list(getSpellingSpeech(text, endsUtterance=False)) if spell else [text]
        )
        if capital:
            from speech.commands import BeepCommand,BreakCommand
            sequence=[BeepCommand(2000,35),BreakCommand(80)]+sequence
        sequence.append(
            CallbackCommand(
                lambda: self.afterSpellUnit(generation),
                name="Typing Coach spelling completion",
            )
        )
        speech.speak(sequence)

    def afterSpellUnit(self, generation):
        if generation != self.spellGeneration or self.state not in ("running", "learn", "spell"):
            return
        if self.pendingPaceAnnouncement:
            self.pendingPaceAnnouncement = False
            speech.speak(
                [
                    self.paceAnnouncement(),
                    CallbackCommand(
                        lambda: self.queueSpellUnit(generation),
                        name="Typing Coach pace completion",
                    ),
                ]
            )
        else:
            self.queueSpellUnit(generation)

    def queueSpellUnit(self, generation):
        if generation != self.spellGeneration or self.state not in ("running", "learn", "spell"):
            self.spellingActive = False
            return
        if self.spellIndex >= len(self.spellUnits):
            self.spellingActive = False
            return
        # Start the gap only after the complete spoken unit. Learn and
        # Spelling Practice use a short fixed gap between letter names;
        # dictation keeps its pace-based gap.
        if self.state == "running":
            gap = round(30000 / self.pace) if self.pace else 0
        else:
            gap = 350
        wx.CallLater(gap, self.speakSpellUnit, generation)

    def practiceRetained(self):
        """Complete announced tokens still present, in order, in the buffer.

        Only fully typed words count; a trailing half-typed word is not
        retained. Comparison is case-sensitive, matching practice_check.
        """
        s = self.session
        if not s:
            return 0
        typed = words(s.text)
        if s.text and not s.text[-1].isspace() and typed:
            typed = typed[:-1]
        k = 0
        limit = min(len(typed), s.announced)
        while k < limit and typed[k] == s.tokens[k]:
            k += 1
        return k

    def practiceReconcile(self):
        """Roll Practice progress back to the actual buffer (feedback 17).

        When the learner deletes words from an already-announced chunk, the
        session cursor must follow the real text, not the historical
        position. The chunk containing the last retained word becomes
        current again; scoring, timers and other modes are untouched.
        """
        s = self.session
        if not s or s.settings.mode != "Practice" or not s.current:
            return False
        retained = self.practiceRetained()
        start = s.announced - len(s.current)
        if retained >= start:
            return False
        size = max(1, s.chunk_size)
        while start > retained and start > 0:
            start = max(0, start - size)
        s.index = start
        s.announced = start
        s.current = []
        s.completed = min(s.completed, start)
        s.next_chunk()
        return True

    def spellRemaining(self, detailed=False):
        if self.state != "running":
            return
        if self.pendingText is not None:
            self.cancelSpelling()
            self.say(_("Wait for the current input to finish. Try again."))
            return
        s = self.session
        if not s.current:
            self.cancelSpelling()
            self.say(self.phrase("Wait for the next chunk.", "अगले हिस्से का इंतज़ार करो."))
            return
        status, suffix = remaining_word(
            s.tokens,
            s.announced - len(s.current),
            s.announced,
            s.text,
            s.chunk_input_boundary,
        )
        if status == "remaining":
            self.startSpell(suffix, detailed)
        else:
            self.cancelSpelling()
            self.say(
                _("Word complete. Press Space.")
                if status == "separator"
                else (
                    _("Current chunk complete. Wait for the next chunk.")
                    if status == "complete"
                    else _("Current word not matched. Alt+S spells the current chunk.")
                )
            )

    def readTime(self):
        s = self.session
        if s.deadline:
            seconds = max(0, int(s.deadline - time.monotonic() + 0.999))
            self.say(
                self.phrase(
                    f"{seconds//60} minutes {seconds%60} seconds remaining.",
                    f"{seconds//60} मिनट {seconds%60} सेकंड बाकी.",
                )
            )
            return
        seconds = int(s.elapsed())
        done = s.completed_count()
        total = len(s.tokens)
        self.say(
            self.phrase(
                f"{seconds//60} minutes {seconds%60} seconds elapsed. Word {done} of {total}.",
                f"{seconds//60} मिनट {seconds%60} सेकंड बीते. कुल {total} में से {done} शब्द.",
            )
        )

    def stop(self):
        self.timer.Stop()
        self.cancelSpelling()
        self.pendingText = None
        self.echo.release()

    def onFinish(self, e):
        self.flushText()
        if self.state == "running":
            self.finish("Ended by user.")

    def finish(self, reason):
        if self.state != "running":
            return
        self.state = "results"
        self.stop()
        self.typing.SetEditable(False)
        speech.cancelSpeech()
        self.result = self.session.result(reason)
        settings, _, group = self.replay
        self.result["passage_label"] = (
            next((g[0] for g in GROUPS if g[1] == group), group)
            if settings.source == "random"
            else "My saved passage"
        )
        self.sound("passage" if reason == "Passage completed." else "end")
        wx.CallAfter(self.showResults)

    def cancelAttempt(self):
        if self.state == "running":
            approved = self.confirm(
                "Cancel attempt",
                "Cancel this attempt without results? The timer continues while this question is open.",
            )
            if self.state != "running" or not approved:
                return
        self.stop()
        speech.cancelSpeech()
        self.state = "setup"
        self.runPanel.Hide()
        self.areaBook.Show()
        self.setupPanel.Show()
        self.setupActions.Show()
        if self.setupFilterPanel is not None:
            self.setupFilterPanel.Show()
        self.Layout()
        self.setupControls["source"].SetFocus()
        self.sound("returning")

    def onBackRunning(self, e):
        self.cancelAttempt()

    def resultText(self, r):
        count = (
            f"Typed {r['typed']} words; dictated {r['expected']} words."
            if r["source"] == "random" and r["mode"] == "Exam"
            else f"Typed {r['typed']} words; passage length {r['passage_length']} words."
        )
        lines = [
            r["reason"],
            f"Mode: {r['mode']}",
            (
                f"Dictation speed: {r['dictation_wpm']} spoken words per minute"
                if r["mode"] != "Practice"
                else ""
            ),
            ("Examinee: " + r["name"]) if r["name"] else "",
            (
                f"Selected time: {r['minutes']} minutes"
                if r["minutes"]
                else "No time limit"
            ),
            f"Actual time: {int(round(r['seconds']))//60} min {int(round(r['seconds']))%60} sec",
            count,
            f"Dictated words: {r['expected']}; correct words: {r['correct']}; completed typed words: {r['completed_words']}",
            "Unfinished final word: "
            + ("yes (included in matching)" if r["partial"] else "no"),
            ("Passage: " + r["passage_label"]) if r.get("passage_label") else "",
            f"Net typing speed: {r['net_wpm']:.1f} WPM (gross minus errors per minute)",
            f"Gross typing speed: {r['gross_wpm']:.1f} WPM (5 text characters = 1 word)",
            f"Typed word rate: {r['word_rate']:.1f} words per minute",
            f"Word accuracy: {r['accuracy']:.1f} percent",
            f"Errors: {r['errors']}; wrong: {r['wrong']}; missing: {r['missing']}; extra: {r['extra']}",
            "Corrections: " + ("allowed" if r["corrections"] else "disabled"),
            "Only dictated words are matched. Undictated passage words are not missing errors. Case and punctuation count; repeated whitespace is normalized.",
            "Training result only. These are text metrics, not physical key depressions or an official marking formula.",
        ]
        if r.get("alignment_note"):
            lines.append(r["alignment_note"])
        lines.append("Progress counts net completed typed words, not correct words or WPM. A partial final word is matched but not counted as completed.")
        if r["seconds"] < 1:
            lines.append(
                "Under one second: speed is shown as 0, not a meaningful speed measurement."
            )
        if r["minutes"] and r["seconds"] < r["minutes"] * 60 - 0.1:
            lines.append(
                "This was shorter than the selected time. It does not measure performance for the full selected duration."
            )
        return "\n".join(line for line in lines if line)

    def showResults(self):
        if self.state != "results":
            return
        if self.childrenDialogs:
            wx.CallLater(100, self.showResults)
            return
        r = self.result
        dlg = wx.Dialog(
            self,
            title=_("Typing Coach - Results"),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        box = wx.BoxSizer(wx.VERTICAL)
        view = field(
            dlg,
            box,
            "Results",
            lambda: wx.TextCtrl(
                dlg, value=self.resultText(r), style=wx.TE_MULTILINE | wx.TE_READONLY
            ),
            1,
        )
        row = wx.WrapSizer(wx.HORIZONTAL)
        button(
            dlg,
            row,
            "Mistake review",
            lambda e: self.showTable(
                "Mistake review",
                ["Expected word", "Typed word", "Error", "Position"],
                [tuple(row) + (pos,) for row, pos in zip(r["review"], r["review_positions"])]
                or [("No word errors", "", "", "")],
            ),
        )
        button(
            dlg,
            row,
            "Minute-by-minute progress",
            lambda e: self.showTable(
                "Minute-by-minute progress",
                ["Period", "Net completed typed words", "Completed typed words total"],
                r["progress"]
                or [("Under one minute", r["completed_words"], r["completed_words"])],
            ),
        )
        box.Add(row, 0, wx.ALL, 3)
        row = wx.WrapSizer(wx.HORIZONTAL)
        action = {"value": "setup"}

        def end(value):
            action["value"] = value
            dlg.EndModal(wx.ID_OK)

        button(dlg, row, "Play again", lambda e: end("again"))
        if self.replay[0].source == "random":
            button(dlg, row, "New random passage", lambda e: end("new"))
        if r["mode"] == "Exam":
            button(dlg, row, "View certificate", lambda e: self.openCertificate(r))
        button(dlg, row, "Back to Home", lambda e: end("setup"))
        button(dlg, row, "Close Typing Coach", lambda e: end("close"))
        box.Add(row, 0, wx.ALL, 3)
        dlg.SetSizer(box)
        dlg.SetSize((850, 610))
        dlg.SetMinSize((650, 480))
        try:
            self.modal(dlg, view)
        finally:
            dlg.Destroy()
        if self.state == "closed":
            return
        value = action["value"]
        if value == "close":
            self.onClose(None)
            return
        mode = self.runMode
        replay = self.replay
        self.showSetup(mode)
        if value in ("again", "new"):
            if value == "new":
                settings, passage, group = replay
                replay = (settings, self.bank.pick(group), group)
            self.onStart(replay=replay)

    def showTable(self, title, columns, rows):
        dlg = wx.Dialog(
            self, title=title, style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER
        )
        box = wx.BoxSizer(wx.VERTICAL)
        box.Add(
            wx.StaticText(
                dlg,
                label=_("Use Up/Down to choose a row. Press Enter for row details."),
            ),
            0,
            wx.ALL,
            8,
        )
        table = field(
            dlg,
            box,
            title,
            lambda: wx.ListCtrl(dlg, style=wx.LC_REPORT | wx.LC_SINGLE_SEL),
            1,
        )
        for i, c in enumerate(columns):
            table.InsertColumn(i, c, width=220 if i < 2 else 150)
        for i, row in enumerate(rows):
            table.InsertItem(i, str(row[0]))
            for j, text in enumerate(row[1:], 1):
                table.SetItem(i, j, str(text))

        def detail(e):
            i = table.GetFirstSelected()
            if i < 0:
                i = 0
            self.message(
                title + " details",
                "\n".join(c + ": " + str(v) for c, v in zip(columns, rows[i])),
            )

        table.Bind(wx.EVT_LIST_ITEM_ACTIVATED, detail)
        row = wx.WrapSizer(wx.HORIZONTAL)
        button(dlg, row, "Details", detail)
        close = wx.Button(dlg, id=wx.ID_CANCEL, label=_("Close"))
        row.Add(close, 0, wx.ALL, 4)
        box.Add(row, 0, wx.ALIGN_RIGHT)
        dlg.SetSizer(box)
        dlg.SetSize((800, 440))
        if rows:
            table.Select(0)
            table.Focus(0)
        try:
            self.modal(dlg, table)
        finally:
            dlg.Destroy()

    def openSoundsFolder(self, e=None):
        try:
            self.soundsDir.mkdir(parents=True, exist_ok=True)
            self.openLink(self.soundsDir.resolve().as_uri())
        except Exception:
            self.message(
                "Custom sounds folder",
                "The folder could not be opened. "
                + str(self.soundsDir),
            )

    def chooseSoundFile(self, kind):
        dlg = wx.FileDialog(
            self,
            _("Choose a WAV file for this sound"),
            wildcard="WAV files (*.wav)|*.wav",
            style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST,
        )
        try:
            if dlg.ShowModal() != wx.ID_OK:
                return
            source = Path(dlg.GetPath())
        finally:
            dlg.Destroy()
        try:
            import shutil

            self.soundsDir.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(str(source), str(self.soundsDir / (kind + ".wav")))
            self.message(
                "Sound replaced",
                "Your file will be used for this sound from now. To return to the built-in sound, delete "
                + kind
                + ".wav from the custom sounds folder.",
            )
        except Exception as err:
            self.message("Could not copy sound", str(err))

    def openCertificate(self, r):
        try:
            path = make_certificate(
                self.store.folder / "certificates", r, ROOT / "assets/logo.png"
            )
            self.openLink(path.resolve().as_uri())
        except Exception as e:
            self.message(
                "Certificate could not open",
                str(e) + "\nYour result is still available here.",
            )

    def testSound(self, kind, volume):
        if volume == 0:
            self.message("Sound test", "Sound volume is zero Increase it then test again")
            return
        if not play_sound(kind, ROOT, self.soundsDir, volume, enabled=True):
            self.message("Sound test", "WAV playback could not be queued Check the NVDA log and audio output device A fallback tone was attempted")

    def sound(self, kind, enabled=None):
        # Correct actions are silent. Do not let a chime obscure a word.
        if kind in {"learn_correct", "word_done", "hunt_found", "quiz_right", "race_win", "levelup", "lesson_pass", "applause", "praise"}:
            return False
        if self.state == "learn" and getattr(self, "_lesson_speech_busy", False) and kind != "wrong":
            return False
        if enabled is None:
            enabled = self.store.data["sounds"].get(kind, False)
        if self.state == "learn":
            duration = {"wrong": 0.13, "prompt_timeout": 0.46, "clock_tick": 0.04, "clock_lose": 0.39}.get(kind, 0)
            try:
                import wave
                from .audio import resolve
                path=resolve(kind,ROOT,self.soundsDir)
                if path:
                    with wave.open(str(path),"rb") as wav:
                        duration=wav.getnframes()/wav.getframerate()+0.03
            except (OSError, EOFError, wave.Error):
                pass
            self._lesson_audio_until = max(getattr(self, "_lesson_audio_until", 0), time.monotonic()+duration)
        return play_sound(
            kind,
            ROOT,
            self.soundsDir,
            self.store.data.get("soundVolume", 100),
            enabled=enabled,
        )

    def blocked(self, text):
        self.feedback.ChangeValue(_(text))
        now = time.monotonic()
        if now - self.lastBlockedTone >= 0.25:
            self.lastBlockedTone = now
            self.sound("blocked")

    def editPassage(self, item=None):
        title = "Edit passage" if item else "Add passage"
        dlg = wx.Dialog(
            self, title=_(title), style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER
        )
        box = wx.BoxSizer(wx.VERTICAL)
        name = field(
            dlg,
            box,
            "Passage name",
            lambda: wx.TextCtrl(dlg, value=item["title"] if item else ""),
        )
        name.SetMaxLength(120)
        text = field(
            dlg,
            box,
            "Paste passage (saved only on this computer)",
            lambda: wx.TextCtrl(
                dlg, value=item["text"] if item else "", style=wx.TE_MULTILINE
            ),
            1,
        )
        row = wx.WrapSizer(wx.HORIZONTAL)
        saved = {"item": None}

        def save(e):
            try:
                if item:
                    self.store.edit(item["id"], name.GetValue(), text.GetValue())
                    saved["item"] = next(
                        p for p in self.store.data["passages"] if p["id"] == item["id"]
                    )
                else:
                    saved["item"] = self.store.add(name.GetValue(), text.GetValue())
                dlg.EndModal(wx.ID_OK)
            except Exception as err:
                self.message(
                    "Could not save passage",
                    str(err) + "\nYour text is still in the editor.",
                )

        button(dlg, row, "Save passage", save)
        cancel = wx.Button(dlg, id=wx.ID_CANCEL, label=_("Cancel"))
        row.Add(cancel, 0, wx.ALL, 5)
        box.Add(row, 0, wx.ALIGN_RIGHT)
        dlg.SetSizer(box)
        dlg.SetSize((720, 500))
        dlg.SetMinSize((480, 350))
        try:
            self.modal(dlg, name)
            return saved["item"]
        finally:
            dlg.Destroy()

    def onSettings(self, e=None, section=0):
        if self.state != "setup":
            return
        dlg = wx.Dialog(
            self,
            title=_("Typing Coach Settings"),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        outer = wx.BoxSizer(wx.VERTICAL)
        book = wx.Listbook(dlg, style=wx.LB_LEFT)
        book.SetName(_("Settings sections"))
        pages = []
        for title in (
            "Defaults",
            "Sounds",
            "Keyboard shortcuts",
            "My passages",
            "User guide",
            "About",
        ):
            panel = wx.ScrolledWindow(book, style=wx.VSCROLL)
            panel.SetScrollRate(0, 15)
            box = wx.BoxSizer(wx.VERTICAL)
            panel.SetSizer(box)
            book.AddPage(panel, _(title))
            pages.append((panel, box))
        p, box = pages[0]
        d = self.store.data["defaults"]
        c = {}
        box.Add(
            wx.StaticText(
                p,
                label=_(
                    "Saved defaults apply to new setups. Changes during an attempt do not overwrite them, except chunk size and spelling pace."
                ),
            ),
            0,
            wx.EXPAND | wx.ALL,
            5,
        )
        c["name"] = field(
            p,
            box,
            "Default name for Exam and certificate",
            lambda: wx.TextCtrl(p, value=d["name"]),
        )
        c["name"].SetMaxLength(120)
        c["mode"] = field(
            p,
            box,
            "Default mode",
            lambda: wx.Choice(
                p, choices=[_("Practice"), _("Timed dictation"), _("Exam")]
            ),
        )
        c["mode"].SetSelection(("Practice", "Timed dictation", "Exam").index(d["mode"]))
        c["source"] = field(
            p,
            box,
            "Default passage source",
            lambda: wx.Choice(
                p, choices=[_("Built-in random passage"), _("My saved passage")]
            ),
        )
        c["source"].SetSelection(0 if d["source"] == "random" else 1)
        c["learnAnnounce"] = field(
            p,
            box,
            "Word announcement in lessons (Alt+W switches during a lesson)",
            lambda: wx.Choice(
                p, choices=[_("Whole word"), _("Letter by letter")]
            ),
        )
        c["learnAnnounce"].SetSelection(
            1 if self.store.data["ui"].get("learnAnnounce", "word") == "letters" else 0
        )
        c["group"] = field(
            p,
            box,
            "Default passage group",
            lambda: wx.Choice(p, choices=[_(g[0]) for g in GROUPS]),
        )
        c["group"].SetSelection([g[1] for g in GROUPS].index(d["group"]))
        c["wpm"] = field(
            p,
            box,
            "Default dictation speed in words per minute",
            lambda: combo(
                p, ["10", "20", "30", "40", "50", "60", "80", "100"], str(d["wpm"])
            ),
        )
        c["practice_minutes"] = field(
            p,
            box,
            "Default Practice time limit in minutes",
            lambda: combo(
                p,
                ["No time limit", "1", "2", "5", "10", "15", "30", "60", "120"],
                (
                    "No time limit"
                    if not d["practice_minutes"]
                    else str(d["practice_minutes"])
                ),
            ),
        )
        c["exam_minutes"] = field(
            p,
            box,
            "Default Exam length in minutes",
            lambda: combo(
                p,
                ["1", "2", "5", "10", "15", "30", "60", "120"],
                str(d["exam_minutes"]),
            ),
        )
        c["chunk"] = field(
            p,
            box,
            "Default words per chunk",
            lambda: wx.Choice(p, choices=[str(n) for n in range(1, 6)]),
        )
        c["chunk"].SetSelection(self.chunkSize - 1)
        c["pace"] = field(
            p,
            box,
            "Default spelling pace in percent",
            lambda: wx.Choice(
                p,
                choices=[
                    str(n) if n else _("No extra pause") for n in PACE_STEPS
                ],
            ),
        )
        c["pace"].SetSelection(PACE_STEPS.index(self.pace))
        for key, label in [
            ("corrections", "Allow corrections in Timed dictation by default"),
            ("alerts", "Time alerts by default"),
            ("hints", "Practice character hints"),
            ("speech_correction", "Practice correction and re-dictation"),
        ]:
            c[key] = wx.CheckBox(p, label=_(label))
            c[key].SetValue(d[key])
            box.Add(c[key], 0, wx.ALL, 6)

        box.Add(wx.StaticText(p,label=_("Uppercase speech: short tick; ALL CAPS spelled with pauses.")),0,wx.ALL,6)
        ui = self.store.data["ui"]
        c["ui_name"] = field(
            p,
            box,
            "Learner name for praise (used in Learn Typing)",
            lambda: wx.TextCtrl(p, value=ui.get("name", "")),
        )
        c["ui_name"].SetMaxLength(60)
        c["ui_honorific"] = field(
            p,
            box,
            "Address in Hindi praise",
            lambda: wx.Choice(
                p,
                choices=[_("Name only"), _("भाई (bhai)"), _("बहन (behen)"), _("जी (jee)")],
            ),
        )
        c["ui_honorific"].SetSelection(
            ("neutral", "bhai", "behen", "jee").index(ui.get("honorific", "neutral"))
        )
        c["ui_fun"] = wx.CheckBox(
            p, label=_("Funny feedback and praise in Learn"))
        c["ui_fun"].SetValue(ui.get("fun_feedback", True))
        box.Add(c["ui_fun"], 0, wx.ALL, 6)
        c["letter_praise"] = wx.CheckBox(p, label=_("Praise after each letter in Learn"))
        c["letter_praise"].SetValue(ui.get("letter_praise", True))
        box.Add(c["letter_praise"], 0, wx.ALL, 6)
        for key,label,default in (("vary_pitch","Vary Learn feedback pitch",False),("use_name","Use saved name in Learn feedback",True),("game_sounds","Extra game sounds",True),("relaxed_games","Untimed learning games",False)):
            c[key]=wx.CheckBox(p,label=_(label));c[key].SetValue(ui.get(key,default));box.Add(c[key],0,wx.ALL,6)
        c["ui_hand"] = field(
            p,
            box,
            "Hands used in Learn Typing drills",
            lambda: wx.Choice(p, choices=[_("Both hands"), _("Left hand only"), _("Right hand only")]),
        )
        c["ui_hand"].SetSelection(("both", "left", "right").index(ui.get("one_hand", "both")))
        c["ui_lang"] = field(
            p,
            box,
            "Default language for Learn Typing and Practice",
            lambda: wx.Choice(p, choices=[_("English"), _("Hindi")]),
        )
        c["ui_lang"].SetSelection(1 if ui.get("default_lang") == "hi" else 0)
        box.Add(wx.StaticText(p, label=_("Appearance")), 0, wx.ALL, 6)
        c["colour_mode"] = field(p, box, "Colour mode Alt+grave accent toggles dark mode", lambda: wx.Choice(p, choices=[_(x) for x in MODE_LABELS]))
        c["colour_mode"].SetSelection(MODES.index(ui.get("colour_mode", "system")))
        c["text_scale"] = field(p, box, "Text size", lambda: wx.Choice(p, choices=[_("System default")]+[str(x)+" percent" for x in SCALES[1:]]))
        c["text_scale"].SetSelection(SCALES.index(ui.get("text_scale", 100)))
        box.Add(wx.StaticText(p, label=_("Windows high contrast takes priority Colours and text size affect only Typing Coach Save settings applies these choices Alt+grave accent changes and saves dark mode immediately")), 0, wx.EXPAND | wx.ALL, 6)
        self._appearance_controls = {"colour": c["colour_mode"], "scale": c["text_scale"]}
        hide = wx.CheckBox(p, label=_("Do not show welcome at startup"))
        hide.SetValue(self.store.data["hideWelcome"])
        box.Add(hide, 0, wx.ALL, 6)
        p, box = pages[1]
        soundControls = {}
        caption = wx.StaticText(p, label=_("Sound volume"))
        box.Add(caption, 0, wx.TOP | wx.BOTTOM, 4)
        volume = wx.Slider(
            p,
            value=self.store.data.get("soundVolume", 100),
            minValue=0,
            maxValue=100,
        )
        volume.SetName(_("Sound volume"))
        box.Add(volume, 0, wx.EXPAND | wx.BOTTOM, 8)
        for key, label in [
            ("wrong", "Wrong entry"),
            ("blocked", "Blocked action"),
            ("chunk", "Next chunk in dictation"),
            ("start", "Attempt start"),
            ("end", "Attempt end"),
            ("passage", "Passage completed"),
            ("returning", "Return after cancellation"),
            ("welcome", "Welcome"),
            ("exit", "Close Typing Coach"),
            ("time", "Time-alert sounds (Exam)"),
            ("lesson_pass", "Learn Typing: lesson over"),
            ("praise", "Praise sparkle"),
            ("applause", "Celebration applause"),
            ("quiz_right", "Learn Typing: round passed"),
            ("quiz_wrong", "Learn Typing: round needs another try"),
            ("word_done", "Learn Typing: word finished"),
            ("prompt_timeout", "Game timer: time ran out"),
            ("clock_tick", "Game timer: countdown tick"),
            ("prompt_go", "Lesson game: new letter"),
            ("race_win", "Lesson game: good result"),
            ("clock_lose", "Lesson game: low result"),
        ]:
            row = wx.WrapSizer(wx.HORIZONTAL)
            cb = wx.CheckBox(p, label=_(label))
            cb.SetValue(self.store.data["sounds"][key])
            soundControls[key] = cb
            row.Add(cb, 0, wx.ALL, 7)
            test = wx.Button(p, label=_("Test"))
            test.Bind(
                wx.EVT_BUTTON,
                lambda e, k=key: self.testSound(k, volume.GetValue()),
            )
            row.Add(test, 0, wx.ALL, 3)
            choose = wx.Button(p, label=_("Choose file"))
            choose.Bind(wx.EVT_BUTTON, lambda e, k=key: self.chooseSoundFile(k))
            row.Add(choose, 0, wx.ALL, 3)
            box.Add(row, 0, wx.EXPAND)
        button(p, box, "Open custom sounds folder", self.openSoundsFolder)
        box.Add(
            wx.StaticText(
                p,
                label=_(
                    "Correct typing is silent: a mistake has its own unmistakable sound. Test plays a sound even when its checkbox is off. Choose file replaces a sound with your own WAV file (short, 16-bit PCM recommended, under 2 seconds). Your files live in the custom sounds folder; delete one there to return to the built-in sound. Muting sounds does not mute NVDA or hide text feedback. Exam time alerts also need to be enabled for the attempt."
                ),
            ),
            0,
            wx.EXPAND | wx.ALL,
            6,
        )
        p, box = pages[2]
        box.Add(
            wx.StaticText(
                p,
                label=_(
                    "Only Typing Coach's own shortcuts are listed here. Press Alt+slash on any Typing Coach screen to open this list. General keys like Tab and Enter are described in the User guide."
                ),
            ),
            0,
            wx.EXPAND | wx.ALL,
            6,
        )
        table = field(
            p,
            box,
            "Keyboard shortcuts (read only)",
            lambda: wx.ListCtrl(p, style=wx.LC_REPORT | wx.LC_SINGLE_SEL),
            1,
        )
        for i, (label, width) in enumerate(
            [("Function", 200), ("Shortcut", 170), ("What it does", 450)]
        ):
            table.InsertColumn(i, _(label), width=width)
        for i, row in enumerate(SHORTCUTS_CUSTOM):
            table.InsertItem(i, _(row[0]))
            table.SetItem(i, 1, row[1])
            table.SetItem(i, 2, _(row[2]))

        def details(e):
            i = table.GetFirstSelected()
            if i >= 0:
                self.message(
                    "Shortcut details",
                    "\n".join(
                        _(label) + ": " + _(str(value))
                        for label, value in zip(
                            ("Function", "Shortcut", "What it does"),
                            SHORTCUTS_CUSTOM[i],
                        )
                    ),
                )

        table.Bind(wx.EVT_LIST_ITEM_ACTIVATED, details)
        button(p, box, "Details", details)
        table.Select(0)
        table.Focus(0)
        p, box = pages[3]
        box.Add(
            wx.StaticText(
                p,
                label=_(
                    "Only personal passages can be changed here. The %d built-in passages are protected. Passage saves and deletions take effect immediately, independently of Settings Save or Cancel."
                    % len(self.bank.records)
                ),
            ),
            0,
            wx.EXPAND | wx.ALL,
            6,
        )
        listing = field(p, box, "My saved passages", lambda: wx.ListBox(p), 1)

        def refresh(select=None):
            items = self.store.data["passages"]
            listing.Set(
                [
                    x["title"] + " (" + str(len(words(x["text"]))) + " words)"
                    for x in items
                ]
            )
            if items:
                ids = [x["id"] for x in items]
                listing.SetSelection(ids.index(select) if select in ids else 0)

        def selected():
            i = listing.GetSelection()
            return self.store.data["passages"][i] if i >= 0 else None

        def add(e):
            item = self.editPassage()
            if item:
                refresh(item["id"])

        def edit(e):
            item = selected()
            if item:
                result = self.editPassage(item)
                if result:
                    refresh(result["id"])

        def delete(e):
            item = selected()
            if item:
                self.deletePassage(item)
                refresh()

        def deleteAll(e):
            if self.store.data["passages"] and self.confirm(
                "Delete all personal passages",
                "Permanently delete all personal passages from this computer? This cannot be undone. Built-in passages and certificate files will not be deleted.",
                yes_label="Delete all personal passages",
            ):
                try:
                    self.store.delete_all()
                    refresh()
                except Exception as err:
                    self.message("Could not delete passages", str(err))

        row = wx.WrapSizer(wx.HORIZONTAL)
        for label, handler in [
            ("Add passage", add),
            ("Edit selected", edit),
            ("Delete selected", delete),
            ("Delete all personal passages", deleteAll),
        ]:
            button(p, row, label, handler)
        box.Add(row, 0, wx.ALL, 4)
        refresh()
        p, box = pages[4]
        field(
            p,
            box,
            "Typing Coach Help",
            lambda: wx.TextCtrl(
                p, value=_(HELP), style=wx.TE_MULTILINE | wx.TE_READONLY
            ),
            1,
        )
        p, box = pages[5]
        about = (
            "Typing Coach\nVersion "
            + VERSION
            + "\n\nTyping Coach is a typing tutor for NVDA. "
            "Learn Typing teaches the keyboard step by step in English and "
            "Hindi (Inscript), with lessons and games. Practice gives guided "
            "passages, timed dictation and exam-style tests. Everything runs on your own "
            "computer; nothing is uploaded.\n\n"
            "Learn computers, Android and assistive technology with "
            "Accessible Tantra.\n\n"
            "Developed by Sumit Mahto\n"
            "Accessible Tantra\n"
            "accesstantra.com\n\n"
            "License: GPL-2.0-or-later. The full text ships with the add-on."
        )
        field(
            p,
            box,
            "About Typing Coach",
            lambda: wx.TextCtrl(
                p, value=_(about), style=wx.TE_MULTILINE | wx.TE_READONLY
            ),
            1,
        )
        for label, url in [
            ("Contact on WhatsApp", CONTACT),
            ("Visit our website", WEBSITE),
            ("Visit our YouTube channel", YOUTUBE),
            ("Contact developer", CONTACT),
        ]:
            button(p, box, label, lambda e, u=url: self.openLink(u))

        def welcome(e):
            self.showWelcome()
            hide.SetValue(self.store.data["hideWelcome"])

        button(p, box, "Show welcome", welcome)
        outer.Add(book, 1, wx.EXPAND | wx.ALL, 8)
        row = wx.WrapSizer(wx.HORIZONTAL)
        saved = {"ok": False}

        def save(e):
            try:
                new = dict(
                    name=c["name"].GetValue().strip(),
                    mode=("Practice", "Timed dictation", "Exam")[
                        c["mode"].GetSelection()
                    ],
                    source="random" if c["source"].GetSelection() == 0 else "own",
                    group=GROUPS[c["group"].GetSelection()][1],
                    wpm=int(c["wpm"].GetStringSelection()),
                    practice_minutes=minutes_value(c["practice_minutes"].GetStringSelection()),
                    exam_minutes=minutes_value(c["exam_minutes"].GetStringSelection()),
                    chunk=c["chunk"].GetSelection() + 1,
                    pace=PACE_STEPS[c["pace"].GetSelection()],
                    corrections=c["corrections"].GetValue(),
                    alerts=c["alerts"].GetValue(),
                    hints=c["hints"].GetValue(),
                    speech_correction=c["speech_correction"].GetValue(),
                    announce_capitals=d.get("announce_capitals", False),
                )
                if not 2 <= new["wpm"] <= 300:
                    raise ValueError("Dictation speed must be from 2 to 300.")
                if not 0 <= new["practice_minutes"] <= 120:
                    raise ValueError("Practice minutes must be from 0 to 120.")
                if not 1 <= new["exam_minutes"] <= 120:
                    raise ValueError("Exam minutes must be from 1 to 120.")
                old = deepcopy(self.store.data)
                ui_new = dict(self.store.data["ui"])
                ui_new["learnAnnounce"] = ("word", "letters")[
                    c["learnAnnounce"].GetSelection()
                ]
                ui_new.update(
                    name=c["ui_name"].GetValue().strip(),
                    name_prompted=True,
                    vary_pitch=c["vary_pitch"].GetValue(),
                    use_name=c["use_name"].GetValue(),
                    game_sounds=c["game_sounds"].GetValue(),
                    relaxed_games=c["relaxed_games"].GetValue(),
                    honorific=("neutral", "bhai", "behen", "jee")[c["ui_honorific"].GetSelection()],
                    fun_feedback=c["ui_fun"].GetValue(),
                    letter_praise=c["letter_praise"].GetValue(),
                    one_hand=("both", "left", "right")[c["ui_hand"].GetSelection()],
                    default_lang="hi" if c["ui_lang"].GetSelection() == 1 else "en",
                    colour_mode=MODES[c["colour_mode"].GetSelection()],
                    text_scale=SCALES[c["text_scale"].GetSelection()],
                )
                self.store.data.update(
                    defaults=new,
                    sounds={k: v.GetValue() for k, v in soundControls.items()},
                    hideWelcome=hide.GetValue(),
                    soundVolume=volume.GetValue(),
                    ui=ui_new,
                )
                self.praiseBooks = {}
                try:
                    self.store.save()
                except Exception:
                    self.store.data = old
                    raise
                self.chunkSize = new["chunk"]
                self.pace = new["pace"]
                saved["ok"] = True
                dlg.EndModal(wx.ID_OK)
            except (ValueError, TypeError):
                self.message(
                    "Check defaults",
                    "Enter whole numbers in the allowed ranges: speed 2-300; Practice minutes 0-120; Exam minutes 1-120.",
                )
            except Exception as err:
                self.message("Could not save settings", str(err))

        button(dlg, row, "Save settings", save)
        button(dlg, row, "View keyboard shortcuts", self.showShortcuts)
        cancel = wx.Button(dlg, id=wx.ID_CANCEL, label=_("Cancel"))
        row.Add(cancel, 0, wx.ALL, 5)
        outer.Add(row, 0, wx.ALIGN_RIGHT | wx.ALL, 5)
        dlg.SetSizer(outer)
        dlg.SetSize((1020, 730))
        dlg.SetMinSize((700, 480))
        book.SetSelection(section)
        for p, box in pages:
            for child in p.GetChildren():
                if isinstance(child, wx.StaticText):
                    child.Wrap(620)
            p.FitInside()
        try:
            self.modal(dlg, book)
        finally:
            self._appearance_controls = None
            dlg.Destroy()
        self.applyAppearance()
        if self.state != "setup":
            return
        if saved["ok"]:
            self.showSetup(self.store.data["defaults"]["mode"], focus_mode=True)
        else:
            self.refreshSaved()
            self.updateSource()
            self.setupControls["source"].SetFocus()

    def showShortcuts(self, e=None):
        if getattr(self, "_shortcuts_open", False):
            return
        dlg = wx.Dialog(
            self,
            title=_("Typing Coach keyboard shortcuts"),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        box = wx.BoxSizer(wx.VERTICAL)
        box.Add(
            wx.StaticText(
                dlg,
                label=_(
                    "Only Typing Coach's own shortcuts are listed here. Press Alt+slash on any Typing Coach screen to open this list. General keys like Tab and Enter are described in the User guide."
                ),
            ),
            0,
            wx.EXPAND | wx.ALL,
            6,
        )
        table = field(
            dlg,
            box,
            "Keyboard shortcuts (read only)",
            lambda: wx.ListCtrl(dlg, style=wx.LC_REPORT | wx.LC_SINGLE_SEL),
            1,
        )
        for i, (label, width) in enumerate(
            [("Function", 200), ("Shortcut", 170), ("What it does", 480)]
        ):
            table.InsertColumn(i, _(label), width=width)
        for i, row in enumerate(SHORTCUTS_CUSTOM):
            table.InsertItem(i, _(row[0]))
            table.SetItem(i, 1, row[1])
            table.SetItem(i, 2, _(row[2]))

        def details(e):
            i = table.GetFirstSelected()
            if i >= 0:
                self.message(
                    "Shortcut details",
                    "\n".join(
                        _(label) + ": " + _(str(value))
                        for label, value in zip(
                            ("Function", "Shortcut", "What it does"),
                            SHORTCUTS_CUSTOM[i],
                        )
                    ),
                )

        table.Bind(wx.EVT_LIST_ITEM_ACTIVATED, details)
        row = wx.WrapSizer(wx.HORIZONTAL)
        button(dlg, row, "Details", details)
        close = wx.Button(dlg, id=wx.ID_CANCEL, label=_("Close"))
        row.Add(close, 0, wx.ALL, 5)
        box.Add(row, 0, wx.ALIGN_RIGHT)
        dlg.SetSizer(box)
        dlg.SetSize((880, 420))
        dlg.SetMinSize((560, 320))
        table.Select(0)
        table.Focus(0)
        self._shortcuts_open = True
        try:
            self.modal(dlg, table)
        finally:
            self._shortcuts_open = False
            dlg.Destroy()

    def onHelp(self, e):
        self.message("Typing Coach User guide", HELP)

    def onTypingBlur(self, e):
        self.cancelSpelling()
        self.echo.release()
        e.Skip()

    def onTypingFocus(self, e):
        if self.state in ("warmup", "running"):
            try:
                self.echo.acquire()
            except Exception:
                self.fail()
        e.Skip()

    def onActivate(self, e):
        if not e.GetActive():
            self.echo.release()
        if e.GetActive() and (
            self.state in ("warmup", "running") and wx.Window.FindFocus() == self.typing
        ):
            try:
                self.echo.acquire()
            except Exception:
                self.fail()
        e.Skip()

    def onConfigChange(self, **kwargs):
        if self.state in ("warmup", "running"):
            self.stop()
            self.state = "interrupted"
            wx.CallAfter(self.configStopped)

    def configStopped(self):
        if self.state != "interrupted":
            return
        self.showSetup(self.runMode)
        self.message(
            "Attempt stopped",
            "NVDA settings were saved, reset or switched. The attempt stopped and normal keyboard settings were restored. Start again when ready.",
        )

    def fail(self):
        log.exception("Typing Coach stopped after an error")
        self.stop()
        self.state = "error"
        wx.CallAfter(self.showFailure)

    def showFailure(self):
        if self.state != "error":
            return
        self.showMain()
        self.message(
            "Typing Coach",
            "The attempt stopped after an error. Normal NVDA keyboard settings were restored. See NVDA Tools > View log for details.",
        )

    def dispose(self):
        try:
            self.unregisterSynthHooks()
        except Exception:
            pass
        self.soundGeneration += 1
        clear_sound_cache()
        self.stop()
        self.state = "closed"
        for event in (
            config.pre_configSave,
            config.pre_configReset,
            config.post_configProfileSwitch,
        ):
            try:
                event.unregister(self.onConfigChange)
            except Exception:
                log.exception("Typing Coach cleanup failed")

    def onClose(self, e):
        try:
            self.unregisterSynthHooks()
        except Exception:
            pass
        if self.childrenDialogs:
            return
        if self.state == "running":
            if not self.confirm(
                "Close Typing Coach", "Close and discard this attempt without results?"
            ):
                return
        self.dispose()
        self.sound("exit")
        self.plugin.dialog = None
        self.Destroy()


SHORTCUTS_CUSTOM = [
    ("Current learning hint", "Alt+H", "Learn Typing and its games Read the target explanation once No repeated automatic hints"),
    ("Toggle dark mode", "Alt+grave accent", "Works throughout Typing Coach including typing and dialogs Returns to the previous colour mode Windows high contrast stays in control"),
    (
        "Open Typing Coach",
        "NVDA+Control+Shift+T",
        "Works anywhere NVDA permits.",
    ),
    (
        "Keyboard shortcuts",
        "Alt+/ (slash)",
        "Opens this list from any Typing Coach screen.",
    ),
    (
        "Repeat current chunk",
        "Alt+R",
        "Once: dictates the current chunk again. Every further press repeats it again.",
    ),
    (
        "Spell current chunk",
        "Alt+S",
        "Once: spells the whole current chunk. Further presses spell it again.",
    ),
    (
        "Spell rest of current word",
        "Alt+L",
        "Once: spells the remaining letters of the current word. After typing more letters, press again to hear the new remainder.",
    ),
    (
        "Spell rest of word with examples",
        "Alt+; (semicolon)",
        "Like Alt+L, but with example words, such as D for Delta. Further presses repeat with examples.",
    ),
    (
        "Spelling pace",
        "Alt+F",
        "Each press moves one step and speaks it: No extra pause, then 100, 150, up to 500 percent, then back to No extra pause.",
    ),
    (
        "Words per chunk",
        "Alt+1 to Alt+5 (top row)",
        "Sets the chunk size for the next chunk. Pressing the same number again changes nothing.",
    ),
    (
        "Time and position",
        "Alt+T",
        "Once: remaining time, or elapsed time and position when there is no limit. Press again any time for a fresh reading.",
    ),
    (
        "Switch mode tab",
        "Ctrl+Tab, or Left/Right arrows on the tabs",
        "Moves between the two tabs: Practice first, Learn Typing second. These keys are handled by the tab strip itself.",
    ),
    (
        "Repeat word, drill or prompt",
        "Alt+R",
        "In Learn Typing: repeats the current drill, key prompt, exploration instruction or game letter.",
    ),
]

SHORTCUTS = [
    ("Current learning hint", "Alt+H", "Learn Typing and its games"),
    ("Toggle dark mode", "Alt+grave accent", "All Typing Coach screens including typing and dialogs"),
    ("Open Typing Coach", "NVDA+Control+Shift+T", "Anywhere NVDA permits"),
    ("Move between controls", "Tab / Shift+Tab", "Dialogs and setup"),
    ("Choose mode", "Up / Down", "Mode selector"),
    ("Activate focused button", "Enter", "Buttons"),
    ("Repeat current chunk", "Alt+R", "Scored Typing box"),
    ("Spell current chunk", "Alt+S", "Scored Typing box"),
    ("Spell remaining word", "Alt+L", "Scored Typing box, all modes"),
    (
        "Spell remaining word with example words",
        "Alt+; (semicolon)",
        "Scored Typing box, all modes",
    ),
    ("Cycle spelling pace", "Alt+F", "Scored Typing box"),
    (
        "Set words per chunk",
        "Alt+1 to Alt+5 (top row)",
        "Scored Typing box; next chunk",
    ),
    ("Read time", "Alt+T", "Scored Typing box"),
    ("Switch area", "Ctrl+Tab", "Home and all areas"),
    ("Repeat word or prompt", "Alt+R", "Learn Typing, Spelling Practice, games"),
    ("Spell the word", "Alt+S", "Learn Typing, Spelling Practice"),
    (
        "Word announcement: whole word or letter by letter",
        "Alt+W",
        "Learn Typing word lessons",
    ),
    ("Spell remaining part of the word", "Alt+L", "Learn Typing"),
    ("Word meaning", "Alt+D", "Spelling Practice"),
    ("Word in a sentence", "Alt+U", "Spelling Practice"),
    ("Hindi meaning", "Alt+M", "Spelling Practice"),
    ("Weak words review", "Alt+W", "Spelling Practice"),
    ("Begin after warm-up", "Enter", "Warm-up Typing box"),
    ("Submit word or chunk", "Space / Enter", "Typing box"),
    ("Cancel attempt", "Escape", "Warm-up or running attempt"),
    ("Stop lesson or game", "Escape", "Returns to the lesson list and never closes Typing Coach"),
    ("Back to top", "Button on the Learn Typing tab", "Stops the lesson or game and focuses Course at the top of Learn Typing"),
    (
        "Back to lessons",
        "Button on the Learn Typing tab",
        "Always available during a lesson or game and returns to the lesson list",
    ),
    (
        "Close Typing Coach",
        "Button on the Learn Typing tab",
        "Always available during a lesson or game and closes the window",
    ),
    ("Details", "Enter", "Selected table row"),
]

HELP = """Typing Coach 26.1

Response clocks in Learn games start only after the prompt has actually finished sounding. On synthesizers that report audio progress (eSpeak-NG, Windows OneCore, SAPI 5) the add-on uses NVDA's real progress signal. On a synthesizer without that signal the target simply has no hidden timer: its clock starts on your first typed key, and that key still counts as your answer - the game tells you when a target works this way, and the note also appears in the feedback box. You can start typing while a prompt is still sounding: those keys are never discarded - they count as your answer, and the measured time still begins only when the prompt has finished (or on your first key, on a synthesizer without progress signals), so typing early can never cost you time. Speed-run results are spoken first and stay readable in the feedback box; on synthesizers without progress signals, Again and Close appear as normal buttons instead of a popup, so nothing talks over the result.
Developed by Sumit Mahto
Accessible Tantra
www.accesstantra.com

TABS AND SETTINGS
The window opens on the Practice tab. Two tabs sit at the top: Practice, then Learn Typing. Press Ctrl+Tab, or Left and Right on the tab strip, to move between them. Inside Practice, use Up/Down in Mode to choose Practice, Timed dictation or Exam. Tab and Shift+Tab move between controls. Enter activates the focused button. The Practice tab shows only the passage controls for the selected source. Closing the results returns to the Practice screen. Learn Typing keeps its own Menu, Back to top and Close Typing Coach buttons; Back to top focuses the Course combo. Play learning games is the last row of the lesson list, after the final lesson.

The Menu button opens Settings, Sounds, My passages, Keyboard shortcuts, User guide and About. Settings also keeps the learner name used in praise, the funny feedback switch, the one-hand drill option and the default language for lessons.

Settings has Defaults, Sounds, Keyboard shortcuts, My passages, User guide and About. The View keyboard shortcuts button at the bottom of Settings opens the add-on's own shortcut list, and Alt+slash opens it on any screen. Save settings keeps new defaults; Cancel leaves them unchanged. Passage edits/deletions take effect immediately. Home changes apply to that attempt, not to saved defaults. The exceptions are Alt+1 to Alt+5 chunk size and Alt+F spelling pace, which are saved locally when used. The Default name for Exam and certificate field prefills Exam and its certificate. Changing the examinee name for an attempt does not overwrite the default.

My passages lets you add, edit, delete selected or delete all personal passages. Destructive actions ask for confirmation. Built-in passages cannot be edited or deleted here. No import/export or result history is included.

LEARN TYPING
Choose English or Hindi Inscript, then a lesson and Start. Every lesson announces its own real content when it starts, then asks "Ready? Press Enter." - the Enter starts the lesson, with no waiting in between; other keys during the wait are ignored, and Alt+R repeats the instructions. Games and speed runs work the same way. Speed runs then count down 3-2-1, play a start sound and start the clock; repeating a run adds short varied commentary with your actual previous time. The sentence time trial keeps the sentence on screen and repeatable (Alt+R) before the countdown, and reading time is never timed. The window still opens on Practice first, with Learn Typing to its right. English retains its original lesson IDs/content. Hindi now presents six larger chapters with short ordered internal sections: keyboard; matras and independent vowels; first consonant groups; remaining consonants and words; joins/signs; sentences. Every original Hindi section and bank remains, with new chapter progress IDs so an old pass is not falsely assigned to new merged content. Complete a section, then choose Next, Repeat or Back. The requested matra order and consonant groups are in the chapter sequence. Legacy content can repeat for reinforcement rather than disappear.

Word/unit missions now use 45 targets. Whole-sentence sets stay at least 60 words, without rewriting authored sentence text. The 90 percent rule remains. In Learn only, a newly wrong committed character is silently removed; the mistake is still counted. Feedback says what was received and what is needed. You do not have to Backspace the wrong tail. Correct earlier text is kept. Hindi input waits for a short settle period and classic Windows IME composition to finish before checking; actual input methods still need testing. Hindi first prompts are simple; errors bring anchor words and varied clearer correction. Alt+H gives the next letter's finger hint. Settings controls funny feedback, per-letter praise, name use and optional pitch variation. Name is optional, saved once, editable in Settings, and can be skipped without typing an answer. Saving failure is reported. Names are used occasionally, never every key.

Pitch variation is opt-in and off by default. It uses NVDA PitchCommand at 95/100/105 percent of the configured pitch on short feedback, with explicit resets, without changing saved voice/rate/pitch. Unsupported drivers fall back to ordinary speech. Audible results vary by voice and are not verified here. Learn speech has real 250 ms breaks and a 400 ms post-feedback pause. Correct-key chimes stay off. No long automatic finger lecture. Occasional hints and optional game sound effects are separated from target speech.

PLAY LEARNING GAMES
When a lesson finishes, a Play games button (खेल खेलें in the Hindi course) appears beside Next and Repeat and opens the games for the lesson just finished; and the Play learning games button sits directly under the lesson list, scoped to the selected lesson. The Play learning games button gives nineteen games, each in English and in Hindi: Find and Type, Save the Letters, Word Rescue, Missing Letter, Beat Your Best, One-Minute Sprint, Survival, Streak Builder, Odd One Out, Echo Pairs, Hand to Hand, Tell Them Apart, Word Chain, Perfect or Restart, Sentence Dash, Type It Back, Digit Run, Symbol Hunt and Mixed Challenge. Hindi labels are also provided. Game lessons run these challenges with explicit choices between them. Find and Type runs 15 letter targets then 15 word/group targets. Echo Pairs runs 12 spoken sequences that grow as you succeed. Word Chain, Perfect or Restart and Say It Back run 12 targets; Sentence Dash runs 8; other fixed games run 24 targets. When a stage has too few real words, familiar multi-character units or clearly identified letter groups are used, not invented vocabulary. Home/Upper row games mix those two rows; there and last fit, while have is reserved for pools that include v. Hindi word targets use only aksharas and matras taught up to the current chapter, so a learner is never asked for letters not yet taught.
The nineteen games play as distinct experiences, not one timed loop under nineteen names. Listening games - Missing Letter, Odd One Out, Tell Them Apart - have no clock: hear the target, type it, Alt+R repeats. Memory games - Echo Pairs, Type It Back, Digit Run - have no clock: sequences and number strings grow as you succeed. Accuracy games - Perfect or Restart, Streak Builder, Hand to Hand - have no clock: only first-try-clean typing counts. Word Chain is untimed thinking: each next word starts with the last letter of the word you finished. Find and Type and Symbol Hunt are untimed key practice. Only the speed games - Beat Your Best, One-Minute Sprint, Sentence Dash - and the pressure games - Save the Letters, Survival, Word Rescue, Mixed Challenge - run a response clock. Word Rescue plays three lives against its per-word clock; Survival's prompts quicken as you save more.

In the games that run a clock, response windows adapt through 5, 4, 3, 2 and 1 second after the complete target speech; words get one extra second per additional letter, up to five. Three clean replies within 65 percent of the current limit tighten one step; two slow/unclean replies relax one. Letter and word progress are saved separately by language, game and lesson. Untimed learning games is available in Settings. Corrective speech pauses the remaining response time; replay/hints give a fresh window. Help dialogs invalidate old clocks and replay on return. Score/best comparisons use new keys; older records remain intact. Saved pace levels from older builds are clamped into this ladder.

One-Minute Sprint is his requested round: sixty seconds, a per-target clock, and a final count of correct, wrong and timed-out answers. Survival gives three lives; a timed-out target costs one, and prompts quicken as you save more. Streak Builder rewards first-try clean answers and reports your longest run. Odd One Out speaks three letters, two alike, and asks for the different one - ear training for confusables. Echo Pairs speaks a short sequence to type back in order. Hand to Hand alternates targets between the left and right hand and reports the longest unbroken rhythm. Tell Them Apart speaks two look-alike letters or aksharas and asks for one of them. Word Chain picks each next word starting with the last letter of the word just finished. Perfect or Restart restarts the whole word on a single wrong key. Sentence Dash gives short sentences built from taught words, with four extra seconds per word after the first. Type It Back speaks a short sequence to type in reverse. Digit Run speaks numbers one digit at a time, starting with two or three digits and growing only as you succeed; leading zeros count. Symbol Hunt practices the punctuation marks the course teaches, one at a time. Mixed Challenge gives a short mix of taught letters, digits and symbols, spoken one character at a time.
Every game explains its own task and its real clock when it starts: the per-target seconds, the one-minute round, the three lives, or no timer at all in untimed mode. When the adaptive clock changes your limit, the game says the new number once - for example, now 3 seconds per target - then only speaks it again when it changes. Find and Type opens with untimed key practice that lasts until every new key has been typed right once (a key you missed must be typed right twice and comes back by itself). If that takes long, you get a clear choice: keep practicing without the timer, or start the timed game for this session. Finishing that practice is remembered, so closing and reopening starts you at the timed stage, never back at the beginning. A target you finally type correctly after mistakes returns once more soon after, so two clean replies confirm it; the listening games (Missing Letter, Odd One Out, Echo Pairs, Tell Them Apart, Type It Back) and Word Chain keep their own rhythm instead.

When time runs out the game says Time up and moves to the next target by itself. The urgency ticking accelerates as a target's remaining time shrinks, with rising pitch, while game sounds are on; target speech is never talked over.

Wrong answers now vary their wording, always say what you pressed and what was needed, and from the fifth successive error on the same target add the correct finger for that target, such as use right hand index finger. The finger follows the actual target key, on the English QWERTY or the Hindi Inscript layout.

Alt+S spells the current word target during games as well as lessons; in Missing Letter it politely refuses, because spelling would reveal the answer. Alt+H gives the finger hint for the next outstanding letter only - never the whole word, never letters already typed, never letters ahead; in Missing Letter it refuses for the same reason. The first time a word appears in a session it is spoken and spelled; later appearances are spoken plainly. Prompts mark repetition and change: a repeated target starts with again (फिर से), a changed one with next (अब अगला). Hindi composite prompts name the parts with और and the result, without मिलकर/मिलाकर narration.

Save the Letters uses a draining visual rescue meter and audio-first urgency ticks, not a purely visual falling puzzle. Missing Letter speaks the word and asks for a letter position, counting base letters rather than matras/signs in Hindi. It chooses a base letter, not a detached matra. Shuffled bags, occasional challenge waves, gentle optional humour/name lines and safe rescue/miss effects add variety. No background music, simultaneous spoken falling targets, online play, random penalties or paid rewards. Effects and humour can be turned off. Escape returns to the list and never closes the main window. Tab, Shift+Tab, Ctrl+Tab, native buttons and explicit Close remain available.

SPEED RUNS
The Alphabet speed run and the Sentence time trial are single-player races against your own record. English runs a-z; Hindi runs the taught consonants in chapter order. The Sentence time trial uses verified English pangrams or authored Hindi sentences. Each run counts down ready, 3, 2, 1, plays a start sound, and starts the clock with that sound. Finishing opens a small result box with your seconds, mistakes and personal best, with Repeat and Close buttons.

CAPS LOCK IN CAPITAL EXERCISES
Capital work teaches Shift. While Caps Lock is latched during an English capital target, typing is not accepted; a throttled alert asks you to turn Caps Lock off and use Shift, and any running clock pauses. Caps Lock is never blocked system-wide, and this does not affect scored Practice, Timed dictation or Exam.

NAVIGATION
The two modes are the two tabs at the top: Practice, then Learn Typing. Play learning games is the last row of the lesson list, after the final lesson, and also appears as Play games after a lesson is completed. Back to lessons appears only while a lesson is running; on the lesson list only Back to top is in the Tab order. The lesson list is tall enough to show every Hindi chapter without scrolling.

The separate Practice tab, Timed dictation and Exam do not auto-delete wrong input or add per-letter praise. Their scoring, target text, timers and correction rules stay unchanged. Capital speech cues apply everywhere: a short high tick before an initial-cap word, spoken normally; ALL-CAPS words have one cue then separated letters. Mixed-case words are spelled, with a cue before each uppercase position. The legacy announce-capitals value is retained for data compatibility, but its obsolete checkbox is replaced by a read-only explanation. Cues now stay on as requested. The 35 ms case tick is speech-sequenced and is not a correct-answer chime. No standalone capital-tick asset existed in the recovered add-on, so this cue is explicit rather than misusing the game-clock sound.

BUILT-IN PASSAGES
166 original passage records: 83 English and 83 Hindi. Each language has 12 Very easy, 23 Easy, 25 Medium and 23 Hard. The longer passages reuse some original guidance paragraphs; distinct records are not a promise of wholly unique wording.
Space-separated word ranges, excluding titles:
English Very easy 7-31; Easy 207-212; Medium 265-270; Hard 330-335.
Hindi Very easy 6-33; Easy 180-214; Medium 240-274; Hard 345-353.
Passage choosing has three steps: Language (two radio buttons, Hindi and English; arrow keys move between them), then Level, then Passage. The first Passage entry is Random (no repeat); below it the group's passages appear by title with word counts. Random selection uses every passage in a group once before any repeat, and the order is saved on this computer, so a restart does not bring repeats back. The Selected passage field names the drawn passage with its word count, and it is spoken when the start screen opens and on every new draw. New random passage draws another; it appears only while Random (no repeat) is selected. Very easy draws are chained into one attempt of at least about 240 words in Practice and Timed dictation, so a short passage does not finish too quickly.

PRACTICE
No dictation WPM. Type the current chunk correctly, then Space or Enter to continue. Corrections remain available. Wrong text stays until fixed. After correct submission, the next chunk is queued after 0.25 seconds. The first chunk starts about 0.5 seconds after warm-up. Choose an optional Practice time limit, or No time limit. With a time limit, a finished passage continues with the next unused passage until time is up. With No time limit, the attempt ends when the passage ends. Finish always ends the attempt.
Spoken correction is on by default (Settings, Practice correction and re-dictation). A wrong submitted word is spoken: what you typed, to delete it and the trailing space, and the word to type. From the second wrong submission of the same chunk, the chunk is also dictated again automatically. Character hints (Settings, Practice character hints) speak on the first wrong character: Delete. Type D. Err again at the same spot after deleting and it escalates to example words: Delete. Type D for Delta. Hindi letters use Hindi example words, such as Delete. Type ब, बकरी वाला. Correct the entry and continue; the counter resets on correct progress. Deleting/cursor movement/key repeat does not count. For Hindi passages, Practice speaks Hindi: a wrong committed character is diagnosed at once (क नहीं, त लिखो style, naming matras, nukta, halant and other signs), typing further past the mistake brings one reminder to delete back to it, and a premature Space is named (स्पेस नहीं, with the character due next). For English passages, a premature Space says Delete the space and the letter due next. Diagnosis fires only on newly committed characters, never while an input method is still composing, so unfinished matras are not treated as mistakes. Hindi input methods differ; try a short passage with yours first.

TIMED DICTATION
Choose spoken words per minute. No minutes field. Each chunk arrives whether or not you typed the previous one. Its interval is its actual word count times 60 divided by WPM. Five words at 30 WPM get 10 seconds; a final two words get 4 seconds. One passage, then finish after the last interval. Allow corrections is on by default. Automatic two-attempt hints do not run here.

EXAM
Enter examinee name, spoken WPM and minutes. A focused confirmation explains append-only restrictions before starting. Backspace/Delete, selection, rewriting, paste/cut/undo/redo are blocked; wrong entries stay. Keep typing. These are training restrictions, not secure device lockdown. A Unicode input method may replace an uncommitted Devanagari suffix; not every input method has been verified. Random Exam chains passages until the timer; a personal passage ends at source completion or the timer, whichever comes first. A shorter source is not a full-duration attempt. Automatic two-attempt hints do not run in Exam. Manual repeat/full/remaining spelling are available by design.

WARM-UP AND SHORTCUTS
Source text stays hidden. Type asdf jkl; in the warm-up box, then Enter begins with a blank Typing box. Warm-up is not scored.
Alt+R: repeat current chunk. Punctuation is spoken by name, such as bracket open and bracket close.
Alt+S: spell the whole current chunk with short names.
Alt+L: spell only the remaining part of the current word with short names, in all modes. For visit with vi entered, it spells s, i, t. It aligns with the current chunk, so earlier skipped or wrong words no longer block it; only genuinely ambiguous alignment (such as repeated words) is refused with a not-matched message. It never reads the next unannounced chunk. It does not edit the answer, move the caret, unlock corrections or change scoring rules. Time keeps running.
Alt+; (semicolon): the same remaining word spelled with example words: D for Delta, or Hindi ब, बकरी वाला. It uses the semicolon key next to L. If your keyboard layout needs Shift for semicolon or does not pass this key through, it may not respond; use Alt+L instead and tell us.
Alt+F: cycle spelling pace: No extra pause, then 100, 150, 200, 250, 300, 350, 400, 450, 500 percent, then back to No extra pause. No extra pause is the default. Extra gap after a whole spoken unit is 0.30 seconds at 100 percent and 0.06 at 500; No extra pause removes the gap. A unit finishes before its gap begins. The voice speed itself is your NVDA rate; this controls only the pause between units. This does not change dictation WPM.
Alt+1 through Alt+5: select 1-5 words per chunk, using the top number row only. Current chunk stays unchanged; next chunk uses the new size. Fewer words at the end means a shorter chunk. Numeric keypad and Ctrl+Alt/AltGr are not these shortcuts.
Alt+T: remaining time when limited. Without a limit, elapsed time plus position, such as word 40 of 120. Exam can play optional time alert sounds at two minutes and one minute left; the Time alerts checkbox is offered for Exam only, not ordinary Practice.
Alt+/ (slash): open the keyboard shortcuts list from any Typing Coach screen including typing and child dialogs Unicode slash and the Windows physical slash key are accepted Ctrl+Alt is not intercepted
Alt+grave accent: toggle dark mode and restore the previous colour choice This saves immediately and works throughout Typing Coach Settings Defaults Appearance also offers high contrast choices and text size up to 200 percent Windows high contrast takes priority
These commands work only in the scored Typing box. New chunks cancel old spelling; spelling never delays dictation or extends the timer. At high WPM a new chunk can interrupt spelling. Correct submission in Practice also cancels old spelling.
Finish attempt shows results. Cancel practice/dictation/exam and Escape discard a running attempt after confirmation. Escape in Learn returns to lessons; it never closes the main window. Back to top focuses Course; Back to lessons focuses the lesson list. Close Typing Coach asks before discarding a scored attempt too. Cancelling the question does not pause the clock.

HINDI
Alt+S and Alt+L speak matra/sign names, such as आ की मात्रा, छोटी इ की मात्रा, हलंत and नुक्ता, and name the three sibilants by place: तालव्य श, मूर्धन्य ष, दंत स. Alt+; adds example words, such as ब, बकरी वाला and तालव्य श, शेर वाला. Independent vowels are named as vowels. Spelling follows logical Unicode order, not the visual position of a matra; nukta letters are spelled as base letter then नुक्ता. Original displayed/scored text is unchanged. Use a Hindi-capable NVDA voice and an installed Unicode keyboard/input method. Mangal is a font, not a keyboard layout. Legacy-font encoded text is not converted. Real Hindi composition, spelling pronunciation and append-only input need Windows testing.

ENGLISH
Spelling uses a short tick for uppercase letters instead of repeatedly saying capital. Alt+; uses the phonetic alphabet: D for Delta (Alpha, Bravo, Charlie and so on). Punctuation and symbols are named in spelling and during dictation: full stop, comma, question mark, dash for -, underscore, apostrophe, bracket open and bracket close for ( and ), and their square/curly forms.

SOUNDS
Correct typing stays silent. Sound cues include: a wrong entry is a short, soft low tone, a blocked action is two knocks, the next dictated chunk has no pre-prompt sound, passage completion has its own cue, and start, end, welcome, return and close each have their own motif. A wrong word in Timed dictation or Exam sounds only when the typed word matches no dictated word from your current position; after a skipped word the checker re-syncs, so correct later words stay silent. Held keys are rate-limited. Passage completion plays its own cue instead of stacking an end cue.
Learn Typing keeps wrong-entry and running-clock cues. Correct actions, passed lessons and celebrations do not play their old chimes. Clock ticks skip add-on speech. Built-in sound assets and inactive spelling/game modules remain in the package for continuity; they are not advertised as available tabs. Most sound assets were generated for this add-on; end.wav is an author-supplied recording. Settings still allows individual sounds and short custom WAV files.
Settings has one checkbox per sound, a Test button to hear it, a volume slider, and Choose file to replace any sound with your own short WAV file. Your files live in the custom sounds folder (typingCoachAT/sounds in your NVDA configuration); delete a file there to return to the built-in sound. Muting sounds does not mute NVDA or remove text feedback.
Optional Exam time alerts default off: two high pings at two minutes left and one at one minute left, only for milestones crossed after start. They need both the attempt's Time alerts checkbox and Settings sound permission. An alert may be skipped when there is no safe gap. It never delays dictation. Alt+T gives a spoken check.

RESULTS
Final text is compared only with dictated words. Undictated words are not missing errors. Case and punctuation count; repeated whitespace is normalized. Canonically equivalent Unicode forms match; different matras/nukta/halant still matter. Case counts during typing as well as in final results. Case cues are spoken as described in Learn Typing above; target case is never silently lowered for scoring. The former announce-capitals data is retained for compatibility, not used to disable the requested cue. Word accuracy is correct aligned words divided by max(dictated words, typed words), times 100. Net typing speed subtracts one word per error per minute from gross speed, a common competition figure, and appears in results and on the certificate. Wrong/missing/extra are training estimates using word alignment, not every physical wrong key. Corrected mistakes do not remain as errors.
Typing speed is normalized text characters divided by five divided by actual minutes. Typed word rate counts space-separated words per actual minute. Neither is physical Hindi key depressions. Deadline finish caps measured time at the deadline; early Finish/source completion uses its shorter actual time. Progress records net completed typed-word totals at minute boundaries and labels the last partial period separately. These are not correct-word counts or WPM. The review uses minimum word-edit alignment for bounded blocks and labels approximate alignment for very large differing blocks. An unfinished final word is scored but not counted as completed. Editing can make net minute progress negative.

CERTIFICATE AND PDF
Exam View certificate opens a local printable certificate: name, net and gross typing speed, word accuracy, errors, passage, dictation speed, duration and issue date with time through seconds and timezone, without a random certificate ID, issued by Accessible Tantra. Use its Print button or browser Print (Ctrl+P), choose Save as PDF, then Save and a location. To remove browser-added title, URL, date and page numbers, turn Headers and footers OFF in Print settings (often under More settings). The certificate cannot force this browser setting. Cancelling Print creates no PDF; the page cannot know whether you saved. Results from several candidates can be compared by net typing speed, then accuracy, then errors. PDF reader order, tagging and Windows print layout are not certified here.

LOCAL DATA AND NVDA SETTINGS
Passages, defaults, sounds, lesson and spelling progress, weak words, word lists, best scores and praise preferences are stored in your NVDA user configuration folder under typingCoachAT/settings.json. Certificates are in its certificates folder. No automatic network requests or telemetry. Website/Contact/YouTube links open only when pressed. Shared Windows accounts can expose these local names and texts.
Uninstall removes the add-on code, not personal passages/settings/certificates. To erase personal data, back it up if needed, then remove the typingCoachAT folder from your NVDA user configuration folder after closing the add-on. This avoids silent data loss on reinstall or same-version replacement.
During scored Typing focus, character/word echo and typing interruption are temporarily suppressed. Leaving Typing, stopping, an error or unloading restores them. Saving/resetting/switching NVDA configuration stops an attempt so temporary silence is not saved. Do not change echo options during a test.

TEST STATUS
Logic and Linux wx tests cannot prove real Windows/NVDA focus announcements. Check labels, Tab order, shortcuts, Hindi input, sound timing, high contrast/scaling and browser Print on your system before distributing widely or submitting to the Store. No Store acceptance or security audit is claimed.
"""


class GlobalPlugin(globalPluginHandler.GlobalPlugin):
    def __init__(self):
        super().__init__()
        self.dialog = None
        self.menu = gui.mainFrame.sysTrayIcon.toolsMenu
        self.item = self.menu.Append(wx.ID_ANY, "Typing Coach...")
        gui.mainFrame.sysTrayIcon.Bind(wx.EVT_MENU, self.onOpen, self.item)

    @script(
        description=_("Open Typing Coach"),
        category=_("Typing Coach"),
        gesture="kb:NVDA+control+shift+t",
    )
    def script_openCoach(self, gesture):
        wx.CallAfter(self.onOpen, None)

    def onOpen(self, e):
        if getattr(globalVars.appArgs, "secure", False):
            return
        if self.dialog:
            self.dialog.Show()
            self.dialog.Raise()
            return
        gui.mainFrame.prePopup()
        try:
            self.dialog = CoachDialog(self)
            self.dialog.Show()
            self.dialog.Raise()
            if not self.dialog.store.data["hideWelcome"]:
                wx.CallAfter(self.dialog.showWelcome)
        except Exception:
            log.exception("Typing Coach could not open")
            if self.dialog:
                self.dialog.dispose()
                self.dialog.Destroy()
                self.dialog = None
            gui.messageBox(
                "Typing Coach could not open. Check the NVDA log. Saved files were not overwritten.",
                "Typing Coach",
                wx.OK | wx.ICON_ERROR,
            )
        finally:
            gui.mainFrame.postPopup()

    def chooseNVDAObjectOverlayClasses(self, obj, clsList):
        if not self.dialog or obj.role != controlTypes.Role.DIALOG:
            return
        handles = {self.dialog.GetHandle()}
        handles.update(d.GetHandle() for d in self.dialog.childrenDialogs)
        if getattr(obj, "windowHandle", None) in handles:
            clsList.insert(0, FocusOnlyDialog)

    def terminate(self):
        try:
            if self.dialog:
                for d in self.dialog.childrenDialogs[:]:
                    if d.IsModal():
                        d.EndModal(wx.ID_CANCEL)
                self.dialog.dispose()
                self.dialog.Destroy()
                self.dialog = None
            gui.mainFrame.sysTrayIcon.Unbind(
                wx.EVT_MENU, handler=self.onOpen, source=self.item
            )
            self.menu.Remove(self.item.GetId())
        finally:
            super().terminate()
