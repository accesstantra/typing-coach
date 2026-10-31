# Learn Typing for Typing Coach, plus the dormant Spelling Practice and
# Games code kept aside for the planned separate Spelling tool add-on.
# This mixin adds the Learn Typing area to CoachDialog without touching
# the Practice / Timed dictation / Exam code paths.
#
# Spoken instructions are short and separated. LessonSpeechMixin owns
# real speech breaks; Practice/Exam timing remains in the original core.

import random
import time

import wx

from . import drills, games, learn, praise, spelling
from .lessonSpeech import Gap, GAP_WORD_SPELLING_MS, Verbatim
from .audio import play as play_sound

# Overall Home holds the only mode choices (feedback 16): inside Practice
# or Learn Typing no sibling mode control appears in Tab navigation.
AREAS = ("Practice", "Learn Typing")
GAME_NAMES = (
    "Press the letter (timed)",
    "Save the falling letters",
    "Beat the clock",
    "Survival",
    "Letter hunt",
    "Race against your best",
)
HONORIFIC_HI = {"neutral": "", "bhai": "भाई", "behen": "बहन", "jee": "जी"}


class AreasMixin:
    # ---------- construction ----------
    def initAreas(self):
        self.areaPages = {}
        self.learnCtl = {}
        self.spellCtl = {}
        self.gameCtl = {}
        self.learnState = None  # dict with lesson, drill, pos...
        self.spellSession = None
        self.spellMode_ = "practice"
        self.spellHintsOn = True
        self.spellSentenceCtx = {}
        self.spellConfusable = {}
        self.gameState = None  # dict with engine, kind, timing...
        self.gameTimer = wx.Timer(self)
        self.Bind(wx.EVT_TIMER, self.onGameTick, self.gameTimer)
        self.praiseBooks = {}
        self.weak = spelling.WeakWords(self.store.data.get("weakWords"))
        self.store.data["weakWords"] = self.weak.data
        self.gameTimerLast = 0
        self.buildAreaPages()

    def _areaIndex(self):
        return (
            AREAS.index(self.store.data["ui"]["area"])
            if self.store.data["ui"]["area"] in AREAS
            else 0
        )

    def currentArea(self):
        idx = self.areaBook.GetSelection()
        if 0 <= idx < len(AREAS):
            return AREAS[idx]
        return "Practice"

    def buildAreaPages(self):
        # Two native tabs: Practice first, then Learn Typing. The visible
        # tab strip gives NVDA the tab names and standard Ctrl+Tab /
        # arrow-key movement between the two modes.
        self.areaBook.AddPage(self.practicePage, _("Practice"))
        self.areaPages["Practice"] = self.practicePage
        page = wx.ScrolledWindow(self.areaBook, style=wx.VSCROLL)
        page.SetScrollRate(0, 15)
        box = wx.BoxSizer(wx.VERTICAL)
        self.buildLearnPanel(page, box)
        page.SetSizer(box)
        self.areaBook.AddPage(page, _("Learn Typing"))
        self.areaPages["Learn Typing"] = page
        self.areaBook.ChangeSelection(0)

    def lessonIntroText(self, lesson, lang):
        """One short spoken intro that says what THIS lesson actually is,
        in plain words. The task line comes from the lesson's own authored
        instructions (up to the Alt-shortcut boilerplate), so two lessons
        of the same kind never sound identical. Full authored instructions
        stay in the feedback box and on the Lesson instructions button."""
        hi = lang == "hi"
        title = lesson.get("title", "")
        raw = lesson.get("instructions", "") or ""
        task = raw.split(" Alt")[0].split(" alt")[0].strip()
        # The exact-content line ("This lesson: a, s, d, ..." / "इस पाठ में:
        # ...") is for the instructions button and feedback box; speaking a
        # whole key bank out loud is a flood, so the spoken cue drops the
        # enumeration and keeps the authored task sentence.
        for marker in ("This lesson: ", "इस पाठ में: "):
            if task.startswith(marker):
                rest = task[len(marker):]
                cut = rest.find(". ")
                if cut == -1:
                    cut = rest.find("। ")
                if cut != -1:
                    task = rest[cut + 2:].strip()
                break
        # Trim to the first sentence-ish chunk so the cue stays short.
        for cut in (". ", "। "):
            if cut in task:
                task = task.split(cut)[0] + cut.strip()
                break
        if not task:
            task = (
                "अभ्यास। एक लक्ष्य सुनो, वही लिखो।"
                if hi
                else "Practice. Hear one target, type it."
            )
        elif hi and not task.endswith("।"):
            task = task + "।"
        elif not hi and not task.endswith("."):
            task = task + "."
        help_line = "मदद के लिए Alt H।" if hi else "Alt H for help."
        sep = "। " if hi else ". "
        return (title + sep + task + " " + help_line).strip()

    def onHomeLearn(self, e=None):
        # A first-time learner cannot know the name lives in the Menu:
        # ask once, up front, with a real skip that is remembered.
        self.ensureLearnerName()
        self.switchArea("Learn Typing")

    def switchArea(self, area):
        if self.state in ("warmup", "running"):
            return  # never interrupt an active Practice attempt
        idx = AREAS.index(area)
        if idx != self.areaBook.GetSelection():
            # wx.Notebook.ChangeSelection fires no page event; run the
            # silent page handler by hand on every programmatic switch.
            self.areaBook.ChangeSelection(idx)
            self.onAreaPageChanged()
        page = self.areaPages.get(area)
        if page is not None:
            page.Layout()
            page.Refresh()

    def onAreaPageChanged(self, e=None):
        # Tab changes stay silent: NVDA announces the native tab name.
        # Page content speaks only after the user tabs into the page.
        area = self.currentArea()
        if self.state in ("learn", "spell", "game"):
            self.stopAreaWork()
        if self.store.data["ui"].get("area") != area:
            self.store.data["ui"]["area"] = area
            try:
                self.store.save()
            except Exception:
                pass
        if area != "Learn Typing":
            # re-arm the one-time entry greeting for the next visit
            self._learnGreeted = False
        if e is not None and hasattr(e, "Skip"):
            e.Skip()

    def stopAreaWork(self):
        self.cancelSpelling()
        self.gameTimer.Stop()
        self.gameState = None
        self.learnAwaitNext = False
        if self.state == "learn":
            self.learnStop()
        self.learnState = None
        self.spellSession = None
        if self.state in ("learn", "spell", "game"):
            self.state = "setup"

    MODE_LINES = {
        "Learn Typing": "Step by step keyboard lessons in English and Hindi",
        "Practice": "Typing practice with dictation and passages",
    }

    def announceArea(self, area, initial=False):
        # The only spoken orientation left is the one-time startup intro.
        # Tab-arrow navigation speaks nothing: NVDA announces the native
        # tab name, and page content speaks only after tabbing in.
        line = self.MODE_LINES.get(area, "")
        if initial:
            if getattr(self, "_area_intro_spoken", False):
                return
            self._area_intro_spoken = True
            self.say(
                "Typing Coach. Practice tab opens first; press Right Arrow "
                "on the tab strip for Learn Typing. " + line
            )

    # ---------- praise ----------
    def praiseBook(self, lang):
        ui = self.store.data["ui"]
        name = ui.get("name", "")
        hon = (
            HONORIFIC_HI.get(ui.get("honorific", "neutral"), "") if lang == "hi" else ""
        )
        key = (lang, name, hon)
        if key not in self.praiseBooks:
            import os

            path = os.path.join(
                os.path.dirname(__file__), "data", "praise_%s.txt" % lang
            )
            self.praiseBooks[key] = praise.load_book(path, name, hon)
        return self.praiseBooks[key]

    def funFeedback(self):
        return bool(self.store.data["ui"].get("fun_feedback", True))

    def cheerPraise(self, lang, section="praise"):
        if self.funFeedback():
            line = self.praiseBook(lang).say(section)
            if line:
                self.say(line)

    def correctionPraise(self, lang, mistakes_in_row):
        if self.funFeedback():
            line = self.praiseBook(lang).correction(mistakes_in_row)
            if line:
                self.say(line)

    # ---------- Learn Typing ----------
    EXPLORE_KEYS = 12

    def buildLearnPanel(self, p, box):
        c = {}
        intro = wx.StaticText(
            p,
            label=_(
                "Learn Typing. Choose a course and lesson, then Start. "
                "Play learning games sits after the last lesson. "
                "Escape stops a running lesson and returns here. "
                "Back to top moves focus to Course. Close Typing Coach exits."
            ),
        )
        # Keep the unwrapped label so later resize re-wraps start clean
        # (Wrap burns newlines into the label), then wrap for first show.
        intro._coach_unwrapped = intro.GetLabel()
        intro.Wrap(520)
        box.Add(
            intro,
            0,
            wx.EXPAND | wx.ALL,
            6,
        )
        lang = self.store.data["ui"].get("default_lang", "en")
        box.Add(wx.StaticText(p, label=_("Course")), 0, wx.ALL, 4)
        c["course"] = wx.Choice(p, choices=[_("English typing"), _("Hindi typing")])
        c["course"].SetName(_("Course"))
        c["course"].SetSelection(1 if lang == "hi" else 0)
        c["course"].Bind(wx.EVT_CHOICE, self.onLearnCourse)
        c["course"].Bind(wx.EVT_SET_FOCUS, self.onLearnSetupFocus)
        box.Add(c["course"], 0, wx.EXPAND | wx.ALL, 4)
        self.learnCtl = c
        box.Add(wx.StaticText(p, label=_("Lesson")), 0, wx.ALL, 4)
        c["lesson"] = wx.ListBox(p)
        c["lesson"].SetName(_("Lesson"))
        c["lesson"].SetMinSize((-1, 210))
        c["lesson"].Bind(wx.EVT_LISTBOX_DCLICK, self.onLearnStart)
        c["lesson"].Bind(wx.EVT_LISTBOX, self.onLearnLessonSelected)
        c["lesson"].Bind(wx.EVT_SET_FOCUS, self.onLessonListFocus)
        box.Add(c["lesson"], 1, wx.EXPAND | wx.ALL, 4)
        self.refreshLessons(p)
        p.Bind(wx.EVT_CHAR_HOOK, self.onLearnPageKey)
        # WrapSizer: the six buttons exceed the page width when Back to
        # lessons is shown during an active lesson, so the row must wrap
        # to a second line instead of clipping the last button.
        row2 = wx.WrapSizer(wx.HORIZONTAL)
        c["start"] = wx.Button(p, label=_("Start lesson"))
        c["start"].Bind(wx.EVT_BUTTON, self.onLearnStart)
        row2.Add(c["start"], 0, wx.ALL, 4)
        c["stop"] = wx.Button(p, label=_("Stop lesson"))
        c["stop"].Bind(wx.EVT_BUTTON, self.learnBackToLessons)
        row2.Add(c["stop"], 0, wx.ALL, 4)
        c["back"] = wx.Button(p, label=_("Back to lessons"))
        c["back"].Bind(wx.EVT_BUTTON, self.learnBackToLessons)
        row2.Add(c["back"], 0, wx.ALL, 4)
        # Only meaningful while a lesson runs; hidden controls leave the
        # Tab order entirely.
        c["back"].Hide()
        c["home"] = wx.Button(p, label=_("Back to top"))
        c["home"].Bind(wx.EVT_BUTTON, self.learnBackHome)
        row2.Add(c["home"], 0, wx.ALL, 4)
        c["menu"] = wx.Button(p, label=_("Menu"))
        c["menu"].SetName(_("Menu - opens Settings, sounds, lists, help and About"))
        c["menu"].Bind(wx.EVT_BUTTON, self.onMenu)
        row2.Add(c["menu"], 0, wx.ALL, 4)
        c["close"] = wx.Button(p, label=_("Close Typing Coach"))
        c["close"].Bind(wx.EVT_BUTTON, self.learnClose)
        row2.Add(c["close"], 0, wx.ALL, 4)
        c["progress"] = wx.Button(p, label=_("My progress"))
        c["progress"].Bind(wx.EVT_BUTTON, self.onLearnProgress)
        row2.Add(c["progress"], 0, wx.ALL, 4)
        box.Add(row2, 0, wx.EXPAND)
        choices = wx.WrapSizer(wx.HORIZONTAL)
        for key, label, handler in (
            ("next", "Next", self.learnContinue),
            ("repeat", "Repeat", self.learnRepeat),
            ("choice_back", "Back to lessons", self.learnBackToLessons),
            ("choice_games", "Play games", self.learnChoiceGames),
        ):
            c[key] = wx.Button(p, label=_(label))
            c[key].Bind(wx.EVT_BUTTON, handler)
            c[key].Hide()
            choices.Add(c[key], 0, wx.ALL, 4)
        box.Add(choices, 0, wx.EXPAND)
        c["instructions"] = wx.Button(p, label=_("Lesson instructions"))
        c["instructions"].Bind(wx.EVT_BUTTON, self.showLessonInstructions)
        box.Add(c["instructions"], 0, wx.ALL, 4)
        c["alphabet"] = wx.Button(p, label=_("Alphabet speed run"))
        c["alphabet"].Bind(wx.EVT_BUTTON, self.startAlphabetRun)
        box.Add(c["alphabet"], 0, wx.ALL, 4)
        c["pangram"] = wx.Button(p, label=_("Sentence time trial"))
        c["pangram"].Bind(wx.EVT_BUTTON, self.startPangramRun)
        box.Add(c["pangram"], 0, wx.ALL, 4)

        c["rescue_label"]=wx.StaticText(p,label=_("Rescue time remaining: 100%"))
        c["rescue_label"].Hide();box.Add(c["rescue_label"],0,wx.EXPAND|wx.ALL,4)
        c["rescue_meter"]=wx.Gauge(p,range=100,size=(-1,24))
        c["rescue_meter"].SetMinSize((-1,24))
        c["rescue_meter"].SetName(_("Rescue time remaining"));c["rescue_meter"].Hide()
        box.Add(c["rescue_meter"],0,wx.EXPAND|wx.ALL,4)
        box.Add(wx.StaticText(p, label=_("Lesson typing")), 0, wx.ALL, 4)
        c["typing"] = wx.TextCtrl(p, style=wx.TE_MULTILINE)
        c["typing"].SetName(_("Lesson typing"))
        c["typing"].Bind(wx.EVT_TEXT, self.onLearnText)
        c["typing"].Enable(False)
        box.Add(c["typing"], 1, wx.EXPAND | wx.ALL, 4)
        # Multiline so long content (a full sentence target plus the ready
        # question, authored instructions) stays visible instead of
        # scrolling out of a one-line field.
        c["feedback"] = wx.TextCtrl(
            p, value="", style=wx.TE_READONLY | wx.TE_MULTILINE
        )
        c["feedback"].SetMinSize((-1, 56))
        c["feedback"].SetName(_("Lesson feedback"))
        box.Add(c["feedback"], 0, wx.EXPAND | wx.ALL, 4)

    def setLearnLockdown(self, on):
        # During a lesson the setup controls leave the Tab order; only the
        # session controls plus the way-out buttons stay reachable.
        # Back to lessons exists only while a lesson runs.
        c = self.learnCtl
        for key in (
            "course",
            "lesson",
            "start",
            "progress",
            "alphabet",
            "pangram",
        ):
            c[key].Enable(not on)
        for key in ("stop", "home", "close"):
            c[key].Enable(True)
        c["back"].Enable(True)
        if c["back"].IsShown() != bool(on):
            c["back"].Show(bool(on))
        # Relayout the whole page: row sizers alone can leave a freshly
        # shown control unmapped.
        c["back"].GetParent().Layout()
        c["back"].GetParent().Refresh()

    def learnCourse(self):
        return "hi" if self.learnCtl["course"].GetSelection() == 1 else "en"

    def showLessonInstructions(self, e=None):
        st = self.learnState
        if st and st.get("await_ready") and st.get("ready_parts"):
            # Before the start Enter, this button repeats the rules aloud.
            q = self.READY_QUESTION["hi" if st.get("lang") == "hi" else "en"]
            self.lessonSpeak(list(st["ready_parts"]) + [q], None, delay=0)
            return
        lessons = self.courseLessons(self.learnCourse())
        index = max(0, min(self.learnCtl["lesson"].GetSelection(), len(lessons) - 1))
        lesson = lessons[index]
        self.message(lesson["title"], lesson.get("instructions", ""))

    def onLearnCourse(self, e=None):
        self.refreshLessons()
        self.store.data["ui"]["default_lang"] = self.learnCourse()
        self.applyLearnResume()

    def refreshLessons(self, panel=None):
        c = self.learnCtl
        lessons = self.courseLessons(self.learnCourse())
        prog = self.store.data.get("learnProgress", {})
        titles = []
        for i, L in enumerate(lessons):
            mark = " (passed)" if prog.get(L["id"], {}).get("passed") else ""
            titles.append("Lesson %d: %s%s" % (i + 1, L["title"], mark))
        # Terminal row: the standalone games entry, unnumbered and never
        # marked passed. It is not a lesson; progress math only ever
        # reads courseLessons().
        titles.append(
            "खेल खेलें" if self.learnCourse() == "hi" else _("Play learning games")
        )
        sel = c["lesson"].GetSelection()
        c["lesson"].Set(titles)
        c["lesson"].SetSelection(sel if 0 <= sel < len(titles) else 0)
        self.onLearnLessonSelected()

    def onLearnLessonSelected(self, e=None):
        # The Start button follows the selection: a real lesson starts
        # the lesson; the terminal games row opens the games chooser.
        lessons = self.courseLessons(self.learnCourse())
        games_row = self.learnCtl["lesson"].GetSelection() >= len(lessons)
        if games_row:
            label = "खेल खेलें" if self.learnCourse() == "hi" else _("Play games")
        else:
            label = _("Start lesson")
        if "start" in self.learnCtl:
            self.learnCtl["start"].SetLabel(label)
        if e is not None and hasattr(e, "Skip"):
            e.Skip()

    def onLearnPageKey(self, e):
        # Enter belongs to the focused native control, not a page-wide
        # accelerator which could start a lesson from the wrong button.
        e.Skip()

    def onLearnSetupFocus(self, e):
        # Tab into the Learn page: greet or resume once per page entry.
        # Tab-strip arrows never speak; NVDA announces the tab name and
        # this fires only when focus actually enters the page.
        if e is not None and hasattr(e, "Skip"):
            e.Skip()
        if getattr(self, "_learnGreeted", False):
            return
        self._learnGreeted = True
        self.learnEntered()

    def onLessonListFocus(self, e):
        # Belt for a missed Course event on real Windows (same class of
        # miss as the Practice Language combo): the list re-reads the
        # current course whenever it gains focus.
        if e is not None and hasattr(e, "Skip"):
            e.Skip()
        self.refreshLessons()

    def learnEntered(self):
        """Resume where the learner left off, or give one first-run hint."""
        if self.state == "learn":
            return
        self.refreshLessons()
        prog = self.store.data.get("learnProgress", {})
        any_progress = any(
            prog.get(L["id"], {}).get("passed") or prog.get(L["id"], {}).get("tried")
            for L in learn.EN + learn.HI
        )
        if any_progress:
            self.applyLearnResume()
        else:
            self.say("Choose a course then a lesson then Start lesson")

    def learnSayWord(self,word,lang):
        if not word:return
        if self.store.data["ui"].get("learnAnnounce","word")=="letters":
            parts=[]
            for ch in word:parts+=self.targetParts(ch,lang)
        else:parts=self.wordParts(word,lang)
        st=self.learnState
        if st is not None and len(word)>1:
            seen=st.setdefault("seen_words",set())
            if (lang,word) not in seen:
                seen.add((lang,word))
                # v15: real silence between the word and its first spelling
                parts=parts+[Gap(GAP_WORD_SPELLING_MS)]+self.spellingParts(word,lang)
        self.lessonSpeak(parts)

    def learnCurrentWord(self):
        st = self.learnState
        if not st or not st.get("drill"):
            return ""
        d = st["drill"]
        return drills.current_word(d.expected, d.pos)

    def applyLearnResume(self):
        lessons = self.courseLessons(self.learnCourse())
        prog = self.store.data.get("learnProgress", {})
        idx = 0
        for i, L in enumerate(lessons):
            if prog.get(L["id"], {}).get("passed"):
                idx = i + 1
            else:
                break
        idx = min(idx, len(lessons) - 1)
        self.learnCtl["lesson"].SetSelection(idx)
        done = sum(1 for L in lessons if prog.get(L["id"], {}).get("passed"))
        if done:
            self.say(
                "You have completed %d of %d lessons Continue from lesson %d %s"
                % (done, len(lessons), idx + 1, lessons[idx]["title"])
            )
        return idx

    def onLearnStart(self, e=None):
        if not self.ensureLearnerName():return
        self.cancelLessonSpeech()
        self.showLearnChoices(False)
        self.learnAwaitNext = False
        lessons = self.courseLessons(self.learnCourse())
        idx = max(0, self.learnCtl["lesson"].GetSelection())
        if idx >= len(lessons):
            # Terminal row: "Play learning games". Opens the standalone
            # games chooser; no lesson progress is touched.
            self.chooseLearnGame()
            return
        chapter=lessons[idx]
        saved_parts=self.store.data.get("learnProgress",{}).get(chapter["id"],{}).get("sections",[])
        default_part=next((i for i in range(len(chapter.get("parts",[]))) if i not in saved_parts),0)
        part=getattr(self,"_chapter_part",default_part)
        if hasattr(self,"_chapter_part"):del self._chapter_part
        lesson=chapter["parts"][min(part,len(chapter["parts"])-1)] if chapter.get("kind")=="chapter" else chapter
        lang = self.learnCourse()
        self.learnState = {
            "lesson": lesson,
            "chapter": chapter if chapter.get("kind")=="chapter" else None,
            "chapter_part": part,
            "lesson_index": idx,
            "lang": lang,
            "round": 0,
            "drill": None,
            "typed_len": 0,
            "mistakes_in_row": 0,
            "rounds_passed": 0,
            "passed": False,
            "guide": None,
            "game": None,
            "seen": set(),
            "retry_words": [],
            "previous_mission": [],
            "mission_words_done": 0,
            "mission_errors": 0,
            "started_at": time.monotonic(),
            "session_errors": 0,
            "clean_rounds": 0,
            "input_ready": False,
        }
        self.learnCtl["typing"].ChangeValue("")
        self.learnCtl["typing"].Enable(True)
        self.learnCtl["typing"].SetFocus()
        self.state = "learn"
        self.setLearnLockdown(True)
        # Initial instruction and first target are sequenced below.
        kind = lesson["kind"]
        if kind == "guided":
            self.learnState["guide"] = {
                "seq": self.guidedSequence(lesson.get("units") or []),
                "i": 0,
                "pos": 0,
                "wrong_first": set(),
            }
            first = self.learnGuidePrompt
        elif kind == "games":
            self.learnState.update(
                games_left=3, games_played=0, total_hits=0, total_misses=0, passed=True
            )
            first = self.learnStartGame
        elif kind == "compose":
            first = self.learnComposeLine
        elif kind == "explore":
            first = None
        else:
            first = self.learnNextRound
        # Keep the complete authored instructions available on demand.
        # The start cue names THIS lesson and its real task - never the
        # same generic line in every lesson - and never lists all games
        # or percentages.
        intro = self.lessonIntroText(lesson, lang)
        self.learnCtl["feedback"].SetValue(lesson.get("instructions", ""))
        st = self.learnState

        def begin():
            if self.learnState is st:
                self.learnCtl["typing"].ChangeValue("")
                st["typed_len"] = 0
                st["typed_value"] = ""
                st["input_ready"] = True
                if first:
                    first()

        if kind == "games":
            # Games lessons gate inside learnStartGame (game rules, then
            # Ready Enter); a second outer gate would ask twice.
            self.lessonSpeak([intro], begin)
        else:
            # Instructions speak immediately, then the learner presses
            # Enter when ready - the start is never estimate- or
            # callback-timed and keys during the wait are ignored.
            self.learnReadyGate([intro], begin)

    # ----- guided single-key prompts -----
    def guidedSequence(self, units):
        """Each new unit twice, then one earlier unit, then a short mix.
        Units are strings: one English key or one Hindi akshara."""
        keys = [k for k in units if k and not k.isspace()]
        rng = random.Random()
        seq = []
        seen = []
        for k in keys:
            seq.append(k)
            seq.append(k)
            if seen:
                seq.append(rng.choice(seen))
            seen.append(k)
        for _ in range(18):
            if seen:
                seq.append(rng.choice(seen))
        return seq

    def learnGuidePrompt(self):
        st = self.learnState
        if not st or st.get("guide") is None or st.get("awaiting"):
            return
        g = st["guide"]
        unit = g["seq"][g["i"]]
        intro = self.firstIntroduction(unit, st["lang"])
        parts = self.targetParts(unit, st["lang"], g["i"])
        self.lessonSpeak(intro + self.framedTargetParts(st, unit, st["lang"], parts))
        self.learnCtl["feedback"].SetValue(
            "Key %d of %d. Alt H: hint. Alt R: repeat." % (g["i"] + 1, len(g["seq"]))
        )

    def onLearnText(self, e=None):
        st = self.learnState
        if self.state != "learn" or not st:
            return
        if st.get("await_ready"):
            # Ready gate: only Enter starts; every other key is ignored
            # and never counted as an answer or an error.
            value = self.learnCtl["typing"].GetValue()
            st["typed_value"] = ""
            st["typed_len"] = 0
            self.silentLearnValue("")
            if "\r" in value or "\n" in value:
                self.learnReadyGo()
            return
        if st.get("awaiting"):
            return
        value = self.learnCtl["typing"].GetValue()
        if not st.get("input_ready", True):
            st["typed_len"] = len(value)
            return
        pending_game = st.get("game")
        if pending_game and not pending_game.get("target"):
            self.silentLearnValue("")
            return
        # A live target whose clock has not started (prompt audio still
        # playing, or a synth without completion signals) no longer
        # swallows keys: learnGameKey arms the clock on the first key and
        # that key counts as input.
        lesson = st.get("lesson", {})
        previous=st.get("typed_value", "")
        prefix=0
        for old,new_char in zip(previous,value):
            if old!=new_char:break
            prefix+=1
        new=value[prefix:]
        backspaced=prefix<len(previous)
        st["backspaces"]=len(previous)-prefix
        st["typed_value"]=value
        st["typed_len"]=len(value)
        if new or backspaced:
            self.cancelLessonSpeech()
            import speech

            speech.cancelSpeech()

        # ----- in-lesson game round -----
        g = st.get("game")
        if g is not None:
            for ch in new:
                if ch in "\r\n":
                    continue
                self.learnGameKey(ch)
            if self.learnState is st:self.silentLearnValue("")
            return

        if st.get("guide") is not None:
            self.guideInput(value,new,backspaced)
            return

        # ----- guided fill-in-the-blank composition -----
        if lesson["kind"] == "compose":
            self.composeInput(value, new)
            return

        # ----- free keyboard exploration -----
        if lesson["kind"] == "explore":
            if backspaced:
                self.say("backspace")
                st["seen"].add("backspace")
            for ch in new:
                if ch in "\r\n":
                    self.say("enter")
                    st["seen"].add("enter")
                    continue
                key = ch.lower()
                if st["lang"] == "hi":
                    # Text controls may deliver committed Devanagari, not
                    # the physical Latin key. Only map Latin tour input.
                    unit = learn.HI_KEYMAP.get(ch, ch)
                    parts = self.targetParts(unit, "hi")
                    if ch in learn.HI_KEYMAP:
                        parts.append(
                            ("Shift के साथ " if ch.isupper() else "बिना Shift के ")
                            + drills.say_key(key)
                            + "।"
                        )
                    self.lessonSpeak(parts)
                else:
                    info = drills.key_info(key)
                    parts = [
                        ("Capital " if ch.isupper() else "") + drills.say_key(key) + "."
                    ]
                    if info:
                        parts += [
                            "Use your " + info[3] + " hand.",
                            info[2] + " finger.",
                        ]
                    self.lessonSpeak(parts)
                st["seen"].add(key)
            tried = len(st["seen"])
            self.learnCtl["feedback"].SetValue(
                "Keys tried %d of %d" % (tried, self.EXPLORE_KEYS)
            )
            if tried >= self.EXPLORE_KEYS:
                self.learnFinish(True)
            return

        self.exerciseInput(value,new,backspaced)

    # ----- guided fill-in-the-blank composition (v20) -----
    # The learner writes their own personal text line by line: each prompt
    # names its blank, Enter commits the line, and the finished piece is
    # shown and read back whole. Nothing is graded, saved, exported or
    # shared - the answers live only in this session's state.
    def learnComposeLine(self, repeat=False):
        st = self.learnState
        if not st:
            return
        lang = st["lang"]
        comp = st.setdefault("compose", {"i": 0, "answers": []})
        lines = st["lesson"].get("lines") or []
        i = comp["i"]
        if i >= len(lines):
            self.learnComposeFinish()
            return
        line = lines[i]
        template = line.get(lang) or line.get("en")
        spoken = template.replace(
            "___", "खाली जगह" if lang == "hi" else "blank"
        )
        assembled = self._composeText(st)
        self.learnCtl["feedback"].SetValue(
            (assembled + "\n" if assembled else "") + template
        )
        try:
            self.learnCtl["feedback"].SetInsertionPoint(0)
            self.learnCtl["feedback"].ShowPosition(0)
        except Exception:
            pass
        parts = []
        if repeat:
            parts.append(
                "कुछ लिखो, फिर एंटर दबाओ।"
                if lang == "hi"
                else "Type something, then press Enter."
            )
        parts.append(spoken)
        self.lessonSpeak(parts)

    def composeInput(self, value, new):
        st = self.learnState
        if not st or st["lesson"].get("kind") != "compose":
            return
        if "\r" not in new and "\n" not in new:
            return
        comp = st.setdefault("compose", {"i": 0, "answers": []})
        lines = st["lesson"].get("lines") or []
        answer = value.replace("\r", "").replace("\n", "").strip()
        self.silentLearnValue("")
        st["typed_value"] = ""
        st["typed_len"] = 0
        if comp["i"] >= len(lines):
            return
        if not answer:
            # Empty line: re-speak the same prompt instead of advancing.
            self.learnComposeLine(repeat=True)
            return
        comp["answers"].append(answer)
        comp["i"] += 1
        if comp["i"] >= len(lines):
            self.learnComposeFinish()
        else:
            self.learnComposeLine()

    def _composeText(self, st):
        comp = st.get("compose") or {}
        lines = st["lesson"].get("lines") or []
        lang = st["lang"]
        out = []
        for idx, ans in enumerate(comp.get("answers", [])):
            t = lines[idx].get(lang) or lines[idx].get("en")
            out.append(t.replace("___", ans))
        return "\n".join(out)

    def learnComposeFinish(self):
        st = self.learnState
        if not st:
            return
        lang = st["lang"]
        text = self._composeText(st)
        self.learnCtl["feedback"].SetValue(text)
        try:
            self.learnCtl["feedback"].SetInsertionPoint(0)
            self.learnCtl["feedback"].ShowPosition(0)
        except Exception:
            pass
        done = (
            "पूरी बात तैयार। सुनो।"
            if lang == "hi"
            else "Your piece is ready. Listen."
        )

        def finish():
            if self.learnState is not st:
                return
            self.learnFinish(True)
            # The completion summary must not hide the piece: the finished
            # text stays readable at the top of the feedback box.
            cur = self.learnCtl["feedback"].GetValue()
            self.learnCtl["feedback"].SetValue(text + "\n\n" + cur)
            try:
                self.learnCtl["feedback"].SetInsertionPoint(0)
                self.learnCtl["feedback"].ShowPosition(0)
            except Exception:
                pass

        # Verbatim: the learner's own finished piece is read exactly as
        # written; it is never graded, saved, exported or shared.
        self.lessonSpeak([done, Verbatim(text)], finish)

    def learnNextRound(self):
        st = self.learnState
        if not st:
            return
        lesson = st["lesson"]
        specs = lesson.get("gen") or [("words", 8)]
        spec = specs[st["round"] % len(specs)]
        text = self.learnMissionText(st, spec)
        if not text:
            st["round"] += 1
            self.learnNextRound()
            return
        st["drill"] = drills.Drill(text)
        st["typed_len"] = 0
        st["typed_value"] = ""
        st["announced"] = 0
        self.learnCtl["typing"].ChangeValue("")
        total = text.count(" ") + 1
        self.learnCtl["feedback"].SetValue(
            "Round %d Word 1 of %d Alt+R repeats Alt+S spells"
            % (st["round"] + 1, total)
        )
        mission = st["round"] + 1
        goal = (
            "मिशन %d में %d शब्द आराम से सही लिखो" % (mission, total)
            if st["lang"] == "hi"
            else "Mission %d Type %d words carefully" % (mission, total)
        )
        active_drill = st["drill"]

        def firstWord():
            if self.learnState is st and st.get("drill") is active_drill:
                self.learnSayWord(drills.current_word(text, 0), st["lang"])

        self.lessonSpeak([goal + "।" if st["lang"] == "hi" else goal + "."], firstWord)

    def learnMissionText(self, st, spec):
        lesson = st["lesson"]
        rng = random.Random()
        # Keep authored sentences intact and extend short word/unit sets.
        text = drills.build_drill(lesson, spec, rng)
        tokens = text.split()
        if not tokens:
            return text
        if spec[0] == "sentences":
            bank = list(lesson.get("sentences", []))
            rng.shuffle(bank)
            selected = []
            while bank and len(" ".join(selected).split()) < 60:
                selected.append(bank[len(selected) % len(bank)])
            return " ".join(selected) or text
        candidates = list(
            dict.fromkeys(
                tokens + list(lesson.get("words", [])) + list(lesson.get("units", []))
            )
        )
        candidates = [w for w in candidates if w and not any(c.isspace() for c in w)]
        retries = [w for w in st.get("retry_words", []) if w in candidates]
        rng.shuffle(retries)
        chosen = retries[:2]
        fresh = [
            w
            for w in candidates
            if w not in chosen and w not in st.get("previous_mission", [])
        ]
        rng.shuffle(fresh)
        chosen += fresh[: max(0, 45 - len(chosen))]
        remaining = [w for w in candidates if w not in chosen]
        rng.shuffle(remaining)
        chosen += remaining[: max(0, 45 - len(chosen))]
        # Small banks may repeat only after all available targets.
        while chosen and len(chosen) < 45:
            refill = candidates[:]
            rng.shuffle(refill)
            chosen.extend(refill[: 45 - len(chosen)])
        st["previous_mission"] = chosen[:]
        return " ".join(chosen) if chosen else text

    def learnRoundsDone(self, passed):
        st = self.learnState
        if not st:
            return
        st["passed"] = passed
        self.learnFinish(passed)

    # ----- end-of-stage games: find it, beat the shrinking clock, then
    # type real words from the stage letters. Every game speaks running
    # counts and ends with hits and misses. -----
    GAME_SECONDS = 60

    def learnGamePool(self, st):
        """Targets for find/speed: stage units when the lesson teaches
        multi-character aksharas, else single letters."""
        lesson = st["lesson"]
        units = [u for u in (lesson.get("units") or []) if u.strip()]
        if st["lang"] == "hi" and units:
            return units
        letters = [ch for ch in lesson.get("letters", "") if not ch.isspace()]
        return letters

    def learnGameWords(self, st):
        """Words for the word game: this stage's own list first, then every
        earlier exercise list, filtered to letters taught so far."""
        lessons = self.courseLessons(st["lang"])
        allowed = set()
        for L in lessons[: st["lesson_index"] + 1]:
            allowed.update(L.get("letters") or "")
        pool = []
        for L in reversed(lessons[: st["lesson_index"] + 1]):
            pool.extend(L.get("words") or [])
            pool.extend(u for u in (L.get("units") or []) if len(u) > 1)
        seen, out = set(), []
        for w in pool:
            if w and w not in seen and set(w) <= allowed:
                seen.add(w)
                out.append(w)
        return out

    def learnLearned(self, st):
        """Keys already taught before and in this lesson: the anchor set
        for 'U is above J' style hints."""
        lessons = self.courseLessons(st["lang"])
        out = []
        for L in lessons[: st["lesson_index"]]:
            out.extend(L.get("units") or [])
            out.extend(L.get("letters") or "")
        out.extend(st["lesson"].get("units") or [])
        out.extend(st["lesson"].get("letters") or "")
        return out

    def learnGameHint(self, st, target):
        keymap = learn.HI_REVERSE if st["lang"] == "hi" else None
        hint = drills.relative_hint(target, self.learnLearned(st), keymap)
        if not hint and st["lang"] == "en":
            hint = drills.position_hint(target)
        return hint

    def learnStartGame(self):
        st = self.learnState
        if not st:
            return
        played = st.get("games_played", 0)
        kind = ("hunt", "speed", "words")[played % 3]
        pool = self.learnGamePool(st)
        if kind == "words":
            pool = self.learnGameWords(st)
        if not pool:
            self.learnGameEnd()
            return
        g = {
            "kind": kind,
            "pool": pool,
            "rng": random.Random(),
            "hits": 0,
            "misses": 0,
            "target": None,
            "pos": 0,
            "gen": 0,
            "engine": None,
            "clock_start": None,
            "started_at": time.monotonic(),
        }
        st["game"] = g
        g["start_level"] = self.store.data["ui"].get("speed_level", 1)
        labels = (
            ("अक्षर खोज", "आवाज़ पहचान", "शब्द यात्रा")
            if st["lang"] == "hi"
            else ("Treasure trail", "Sound detective", "Keyboard explorer")
        )
        g["challenge"] = random.choice(labels)
        if kind == "speed":
            level = self.store.data["ui"].get("speed_level", 1)
            g["engine"] = games.SpeedPress(pool, level=level)
        st["typed_len"] = 0
        st["typed_value"] = ""
        self.learnCtl["typing"].SetValue("")
        name = {
            "hunt": "Find the target",
            "speed": "Beat the clock",
            "words": "Word game",
        }[kind]
        intro = (
            "लक्ष्य सुनकर लिखो।"
            if st["lang"] == "hi"
            else name + ". Listen, then type."
        )
        if kind != "speed":
            intro += " साठ सेकंड।" if st["lang"] == "hi" else " Sixty seconds."

        def begin():
            if self.learnState is not st or st.get("game") is not g:
                return
            self.learnGameNext()
            if kind != "speed":
                self.learnTimedGameBegin(g)

        self.lessonSpeak([intro], begin)

    def learnTimedGameBegin(self, game):
        st = self.learnState
        if not st or st.get("game") is not game:
            return
        game["started_at"] = time.monotonic()
        game["deadline"] = game["started_at"] + self.GAME_SECONDS
        self.learnTimedGameTick(game)

    def learnTimedGameTick(self, game):
        st = self.learnState
        if not st or st.get("game") is not game:
            return
        left = max(0, int(round((game["deadline"] - time.monotonic()) * 1000)))
        if left <= 0:
            self.playKind("prompt_timeout")
            self.learnGameEnd()
            return
        if not getattr(self, "_lesson_speech_busy", False):
            self.playKind("clock_tick")
        step = min(1000, left)
        wx.CallLater(step, self.learnTimedGameTick, game)

    def learnGameDraw(self, g):
        bag = g.setdefault("draw_bag", [])
        if not bag:
            bag.extend(dict.fromkeys(g["pool"]))
            g["rng"].shuffle(bag)
            if len(bag) > 1 and bag[-1] == g.get("target"):
                bag[0], bag[-1] = bag[-1], bag[0]
        return bag.pop()

    def learnGameNext(self):
        st = self.learnState
        if not st or not st.get("game"):
            return
        g = st["game"]
        g["gen"] += 1
        kind = g["kind"]
        if kind == "speed":
            eng = g["engine"]
            target = eng.next_letter()
            if target is None:
                self.learnGameEnd()
                return
            g["target"] = target
            g["pos"] = 0
            g["clock_start"] = None
            name = (
                drills.hindi_char_name(target)
                if st["lang"] == "hi"
                else drills.say_key(target)
            )
            gen = g["gen"]
            self.lessonSpeak(
                self.targetParts(target, st["lang"], g["gen"]),
                lambda: self.learnGameClockStart(gen, g),
                delay=0,
            )
            return
        if kind == "words":
            g["target"] = self.learnGameDraw(g)
            g["pos"] = 0
            self.learnSayWord(g["target"], st["lang"])
            self.learnCtl["feedback"].SetValue(
                "Words right %d Misses %d" % (g["hits"], g["misses"])
            )
            return
        # hunt
        g["target"] = self.learnGameDraw(g)
        g["pos"] = 0
        name = (
            drills.hindi_char_name(g["target"])
            if st["lang"] == "hi"
            else drills.say_key(g["target"])
        )
        self.lessonSpeak(self.targetParts(g["target"], st["lang"], g["gen"]))

    def learnGameClockStart(self, gen, game=None):
        """Speech callback: the shrinking clock starts when the letter
        announcement finishes, not when it begins."""
        st = self.learnState
        if not st or not st.get("game"):
            return
        g = st["game"]
        if (
            g["kind"] != "speed"
            or g["gen"] != gen
            or (game is not None and g is not game)
        ):
            return
        import time

        g["clock_start"] = time.monotonic()
        eng = g["engine"]
        wx.CallLater(eng.limit_ms(), self.learnGameTimeout, gen, g)
        self.learnGameTick(gen, g)

    def learnGameTick(self, gen, game=None):
        st = self.learnState
        if not st or not st.get("game"):
            return
        g = st["game"]
        if (
            g["kind"] != "speed"
            or g["gen"] != gen
            or g["clock_start"] is None
            or (game is not None and g is not game)
        ):
            return
        import time

        eng = g["engine"]
        if (time.monotonic() - g["clock_start"]) * 1000 >= eng.limit_ms():
            return
        if not getattr(self, "_lesson_speech_busy", False):
            self.playKind("clock_tick")
        wx.CallLater(eng.tick_ms(), self.learnGameTick, gen, g)

    def learnGameTimeout(self, gen, game=None):
        st = self.learnState
        if not st or not st.get("game"):
            return
        g = st["game"]
        if (
            g["kind"] != "speed"
            or g["gen"] != gen
            or g["clock_start"] is None
            or (game is not None and g is not game)
        ):
            return
        g["engine"].timeout()
        g["gen"] += 1
        self.playKind("prompt_timeout")
        g["target"] = None
        self.lessonSpeak(
            [self.lessonPhrase("retry", st["lang"])],
            self.learnGameNext,
            initial_delay=450,
        )

    def learnGameKey(self, ch):
        st = self.learnState
        if not st or not st.get("game") or st.get("awaiting"):
            return
        g = st["game"]
        if g.get("kind") == "alphabet":
            self.alphabetKey(ch)
            return
        target = g.get("target")
        if not target:
            return
        kind = g["kind"]
        # Ignore input while a speed prompt has not finished speaking.
        if kind == "speed" and g.get("clock_start") is None:
            return
        if kind != "speed" and g.get("deadline") and time.monotonic() >= g["deadline"]:
            self.learnGameEnd()
            return
        want = target[g["pos"]]
        if ch.lower() == want.lower():
            g["pos"] += 1
            if g["pos"] < len(target):
                return
            g["hits"] += 1
            g["target"] = None
            if kind == "speed":
                eng = g["engine"]
                elapsed = int((time.monotonic() - g["clock_start"]) * 1000)
                g["gen"] += 1
                eng.answer(target, elapsed)
                if eng.round_tries >= games.SPEED_PER_LEVEL:
                    self.learnGameEnd()
                    return
            self.lessonFeedback(True, self.learnGameNext)
            return
        self.playKind("wrong")
        if kind == "speed":
            eng = g["engine"]
            g["gen"] += 1
            eng.answer(ch, eng.limit_ms() + 1)
            g["target"] = None
            if eng.round_tries >= games.SPEED_PER_LEVEL:
                self.learnGameEnd()
                return
            self.lessonFeedback(False, self.learnGameNext)
        else:
            g["misses"] += 1
            parts = [self.lessonPhrase("retry", st["lang"])]
            if target.isascii() and target.isdigit():
                parts += self.targetParts(target, st["lang"])
            self.lessonSpeak(parts, initial_delay=150)

    def learnGameEnd(self):
        st = self.learnState
        if not st:
            return
        g = st.get("game")
        st["game"] = None
        if g is None:
            # nothing playable in this slot; move to the next game
            st["games_played"] = st.get("games_played", 0) + 1
            st["games_left"] = st.get("games_left", 1) - 1
            if st["games_left"] > 0:
                self.waitLearnChoice(
                    "No targets in this game.", self.learnStartGame, None
                )
                return
            self.learnFinish(st.get("passed", True))
            return
        st["games_played"] = st.get("games_played", 0) + 1
        if g["kind"] == "speed":
            st["total_hits"] = st.get("total_hits", 0) + g["engine"].round_hits
            st["total_misses"] = st.get("total_misses", 0) + (
                g["engine"].round_tries - g["engine"].round_hits
            )
        else:
            st["total_hits"] = st.get("total_hits", 0) + g["hits"]
            st["total_misses"] = st.get("total_misses", 0) + g["misses"]
        st["games_left"] = st.get("games_left", 1) - 1
        if g["kind"] == "speed":
            eng = g["engine"]
            round_hits = eng.round_hits
            round_tries = eng.round_tries
            passed = eng.finish_round()
            eng.stop()
            self.store.data["ui"]["speed_level"] = eng.level
            self.saveStoreQuiet()
            if round_hits:
                self.playKind("race_win")
            else:
                self.playKind("clock_lose")
            if passed:
                self.playKind("levelup")
            result_line = "Level done You hit %d of %d Misses %d %s" % (
                round_hits,
                round_tries,
                round_tries - round_hits,
                (
                    "Level up Next time level %d" % eng.level
                    if passed
                    else "Same level again next time"
                ),
            )
        else:
            self.playKind("race_win" if g["hits"] else "clock_lose")
            result_line = "Game over %d hits Misses %d" % (g["hits"], g["misses"])
        key = "stage:v11:%s:%s:%s:%s" % (
            st["lang"],
            st["lesson"]["id"],
            g["kind"],
            g["start_level"] if g["kind"] == "speed" else self.GAME_SECONDS,
        )
        points = g["engine"].round_hits if g["kind"] == "speed" else g["hits"]
        bests = self.store.data.setdefault("bestScores", {})
        old = bests.get(key)
        previous = int(old.get("points", 0)) if isinstance(old, dict) else 0
        elapsed = round(max(0, time.monotonic() - g["started_at"]), 1)
        misses = (
            (g["engine"].round_tries - g["engine"].round_hits)
            if g["kind"] == "speed"
            else g["misses"]
        )
        # Fixed-length speed rounds: fewer misses then faster. Timed
        # find/word games: more hits first (otherwise doing nothing wins),
        # then fewer misses and elapsed seconds. Never a pass gate.
        rank = (
            (-misses, -elapsed) if g["kind"] == "speed" else (points, -misses, -elapsed)
        )
        old_rank = tuple(old.get("rank", [])) if isinstance(old, dict) else ()
        if not old_rank or rank > old_rank:
            bests[key] = {
                "points": points,
                "misses": misses,
                "seconds": elapsed,
                "rank": list(rank),
            }
            self.saveStoreQuiet()
            best_line = "Personal best %d points %d mistakes %.1f seconds" % (
                points,
                misses,
                elapsed,
            )
        else:
            best_line = (
                "Today %d points %d mistakes %.1f seconds Your best %d points %d mistakes %.1f seconds"
                % (
                    points,
                    misses,
                    elapsed,
                    previous,
                    old.get("misses", 0),
                    old.get("seconds", 0),
                )
            )
        summary = "Game complete. %d points; %d mistakes; %.1f seconds." % (
            points,
            misses,
            elapsed,
        )
        self.learnCtl["feedback"].SetValue(summary + " " + best_line)
        played = st["games_played"]

        def repeat():
            st["games_played"] = played - 1
            st["games_left"] += 1
            st["total_hits"] -= points
            st["total_misses"] -= misses
            self.learnStartGame()

        if st["games_left"] > 0:
            next_action = self.learnStartGame
        else:
            prog = self.store.data.setdefault("learnProgress", {})
            rec = prog.setdefault(st["lesson"]["id"], {})
            rec.update(
                passed=True,
                tried=rec.get("tried", 0) + 1,
                last_seconds=round(time.monotonic() - st["started_at"], 1),
                last_mistakes=st.get("total_misses", 0),
            )
            self.saveStoreQuiet()
            self.refreshLessons()
            lessons = self.courseLessons(st["lang"])
            index = st["lesson_index"]

            def next_lesson():
                self.learnCtl["lesson"].SetSelection(index + 1)
                self.onLearnStart()

            next_action = next_lesson if index + 1 < len(lessons) else None
        self.waitLearnChoice(summary, next_action, repeat)

    def learnFinish(self, passed):
        st = self.learnState
        if not st:
            return
        lesson = st["lesson"]
        lang = st["lang"]
        prog = self.store.data.setdefault("learnProgress", {})
        rec = prog.setdefault(lesson["id"], {})
        rec["tried"] = rec.get("tried", 0) + 1
        rec["passed"] = True
        elapsed = round(max(0, time.monotonic() - st["started_at"]), 1)
        mistakes = (
            st.get("total_misses", 0)
            if lesson["kind"] == "games"
            else st.get("session_errors", 0)
        )
        rec.update(last_seconds=elapsed, last_mistakes=mistakes)
        if lesson["kind"] != "games":
            best = rec.get("personal_best")
            if not isinstance(best, dict) or (mistakes, elapsed) < (
                best.get("mistakes", mistakes + 1),
                best.get("seconds", elapsed + 1),
            ):
                rec["personal_best"] = {"mistakes": mistakes, "seconds": elapsed}
        self.saveStoreQuiet()
        self.refreshLessons()
        summary = (
            "पाठ पूरा। %.1f सेकंड। %d गलतियाँ।" % (elapsed, mistakes)
            if lang == "hi"
            else "Lesson complete. %.1f seconds; %d mistakes." % (elapsed, mistakes)
        )
        if st.get("drill"):
            summary += " Accuracy: %d percent." % round(st["drill"].accuracy() * 100)
        lessons = self.courseLessons(lang)
        index = st["lesson_index"]

        def repeat():
            self.learnCtl["lesson"].SetSelection(index)
            self.onLearnStart()

        def next_lesson():
            self.learnCtl["lesson"].SetSelection(index + 1)
            self.onLearnStart()

        if all(prog.get(item["id"], {}).get("passed") for item in lessons):
            summary += (
                " Course complete. Your course record is available in My progress."
            )
        self.waitLearnChoice(
            summary, next_lesson if index + 1 < len(lessons) else None, repeat,
            games_action=True,
        )

    def showLearnChoices(self, visible):
        for key in ("next", "repeat", "choice_back"):
            if key in self.learnCtl:
                self.learnCtl[key].Show(visible)
        (
            self.areaPages["Learn Typing"].Layout()
            if hasattr(self, "areaPages") and "Learn Typing" in self.areaPages
            else None
        )

    def waitLearnChoice(self, summary, next_action, repeat_action, next_label=None, repeat_label=None, games_action=None):
        st = self.learnState
        if not st:
            return
        self.cancelLessonSpeech()
        st["awaiting"] = True
        st["wait_started"] = time.monotonic()
        st["next_action"] = next_action
        st["repeat_action"] = repeat_action
        if games_action is True:
            # Lesson completion offers the games entry point. Cancelling the
            # chooser re-offers this same completion choice unchanged.
            def games_action(st=st, summary=summary, next_action=next_action,
                             repeat_action=repeat_action, next_label=next_label,
                             repeat_label=repeat_label):
                st["awaiting"] = False
                self.learnChoiceDone()
                self.chooseLearnGame()
                if self.learnState is st:
                    # Chooser cancelled or unavailable: restore the choice.
                    self.waitLearnChoice(
                        summary, next_action, repeat_action,
                        next_label, repeat_label, games_action=True,
                    )

        st["games_action"] = games_action
        self.learnCtl["typing"].Enable(False)
        self.showLearnChoices(True)
        cg = self.learnCtl.get("choice_games")
        if cg is not None:
            if games_action:
                cg.SetLabel(
                    "खेल खेलें" if st.get("lang") == "hi" else "Play games"
                )
            if cg.IsShown() != bool(games_action):
                cg.Show(bool(games_action))
                cg.GetParent().Layout()
        if next_label:
            self.learnCtl["next"].SetLabel(next_label)
        if repeat_label:
            self.learnCtl["repeat"].SetLabel(repeat_label)
        self.learnCtl["next"].Enable(next_action is not None)
        self.learnCtl["repeat"].Enable(repeat_action is not None)
        self.learnCtl["feedback"].SetValue(summary)
        self.applyAppearance()
        focus = self.learnCtl["next"] if next_action else self.learnCtl["repeat"]

        def place_focus():
            # The result must be fully heard before a button announcement
            # can interrupt it; the watchdog guarantees focus even if the
            # speech callback is dropped.
            if self.learnState is st and st.get("awaiting"):
                focus.SetFocus()

        self.lessonSpeak([summary], place_focus, delay=0)

    def learnChoiceDone(self):
        self.learnCtl["next"].SetLabel(_("Next"))
        self.learnCtl["repeat"].SetLabel(_("Repeat"))
        self.showLearnChoices(False)
        cg = self.learnCtl.get("choice_games")
        if cg is not None and cg.IsShown():
            cg.Show(False)
            cg.GetParent().Layout()

    def learnContinue(self, e=None):
        st = self.learnState
        if not st or not st.get("awaiting"):
            return
        action = st.get("next_action")
        if action:
            if "started_at" in st:
                st["started_at"] += max(
                    0, time.monotonic() - st.get("wait_started", time.monotonic())
                )
            st["awaiting"] = False
            self.learnChoiceDone()
            self.learnCtl["typing"].Enable(True)
            self.learnCtl["typing"].SetFocus()
            action()

    def learnChoiceGames(self, e=None):
        st = self.learnState
        if not st or not st.get("awaiting"):
            return
        action = st.get("games_action")
        if action:
            action()

    def learnRepeat(self, e=None):
        st = self.learnState
        if not st or not st.get("awaiting"):
            return
        action = st.get("repeat_action")
        if action:
            if "started_at" in st:
                st["started_at"] += max(
                    0, time.monotonic() - st.get("wait_started", time.monotonic())
                )
            st["awaiting"] = False
            self.learnChoiceDone()
            self.learnCtl["typing"].Enable(True)
            self.learnCtl["typing"].SetFocus()
            action()

    # Speed trials are not case lessons: all-lowercase targets, so a correct
    # lowercase typing is never marked wrong for an undisclosed capital.
    # Capital teaching lives in the lessons, untouched.
    RUN_PANGRAMS_EN = (
        "the quick brown fox jumps over the lazy dog",
        "pack my box with five dozen liquor jugs",
        "how vexingly quick daft zebras jump",
        "sphinx of black quartz, judge my vow",
    )

    def startAlphabetRun(self, e=None):
        from . import curriculum

        if self.learnCourse() == "hi":
            seq = curriculum.taught_consonants_hi()
            if not seq:
                self.say("पहले अक्षरों वाला अध्याय खोलो।")
                return
            self.startRun(
                seq,
                "वर्णमाला स्पीड रन",
                "Varnamala speed run",
                ["वर्णमाला स्पीड रन।", "क से अंत तक क्रम से लिखो।"],
                "alphabet:hi",
            )
        else:
            self.startRun(
                "abcdefghijklmnopqrstuvwxyz",
                "Alphabet speed run",
                "Alphabet speed run",
                ["Alphabet speed run.", "Type a through z in order."],
                "alphabet:en",
            )

    def startPangramRun(self, e=None):
        from . import curriculum

        if self.learnCourse() == "hi":
            sentences = curriculum.hi_trial_sentences()
            if not sentences:
                self.say("वाक्य सूची उपलब्ध नहीं।")
                return
            text = random.choice(sentences)
            best = "trial:hi:" + text
            prompt = [
                "वाक्य टाइम ट्रायल।",
                "पूरा वाक्य लिखो। वाक्य स्क्रीन पर भी लिखा है।",
                "Alt+R से फिर सुनो। समझने का समय नापा नहीं जाता।",
                text,
            ]
            title_en = "Sentence time trial"
            title = "वाक्य टाइम ट्रायल"
        else:
            text = random.choice(self.RUN_PANGRAMS_EN)
            best = "trial:en:" + text
            prompt = [
                "Pangram time trial.",
                "Type the whole sentence. It is also written on screen.",
                "Small letters, with spaces. Alt+R repeats the sentence. Reading time is not timed.",
                text,
            ]
            title_en = "Pangram time trial"
            title = title_en
        self.startRun(text, title, title_en, prompt, best)

    def startRun(self, seq, title, title_en, prompt_parts, bestkey, commentary=None):
        """Ready gate (instructions at once, Enter to start), then a 3-2-1
        countdown, a start sound, clock from the sound, and a native
        result box at the end. Single player, local best only."""
        self.learnStop()
        self.showLearnChoices(False)
        self.learnState = {
            "lang": self.learnCourse(),
            "game": {
                "kind": "alphabet",
                "seq": seq,
                "target": seq[0] if seq else "a",
                "pos": 0,
                "hits": 0,
                "misses": 0,
                "started_at": None,
                "run_title": title,
                "run_title_en": title_en,
                "bestkey": bestkey,
            },
            "typed_len": 0,
            "input_ready": False,
        }
        self.state = "learn"
        self.setLearnLockdown(True)
        self.learnCtl["typing"].Enable(True)
        self.learnCtl["typing"].SetValue("")
        self.learnCtl["typing"].SetFocus()
        if len(seq) > 1:
            # The full run target (sentence/sequence) is readable up front.
            self.learnCtl["feedback"].SetValue(seq)
        st = self.learnState

        def begin():
            if self.learnState is st:
                self.learnCtl["typing"].ChangeValue("")
                st["typed_len"] = 0
                st["typed_value"] = ""
                # The clock starts with the start sound.
                self.playKind("go")
                st["game"]["started_at"] = time.monotonic()
                st["input_ready"] = True

        def countdown():
            # One utterance, not three chained parts: a callback-dropping
            # synth would otherwise add a watchdog gap (est + 3s) between
            # the numbers. Speech is never cut; the clock still starts at
            # the beep after the grounded end (single est+3s worst case).
            # Separate parts in ONE sequence: real breaks between the
            # numbers, no spoken dots, and still a single utterance so a
            # callback-dropping synth adds no watchdog gap between them.
            self.lessonSpeak(["3", "2", "1"], begin, delay=0)

        # User-designed flow: instructions (and any varied commentary)
        # speak at once, then the learner presses Enter and the countdown
        # runs straight into the start sound.
        self.learnReadyGate(list(commentary or []) + prompt_parts, countdown)

    def runCommentary(self, lang, last_secs):
        """Short varied lead-in for a repeated speed run; cites the actual
        previous run seconds when one exists."""
        hi = lang == "hi"
        if isinstance(last_secs, (int, float)):
            secs = max(1, int(round(last_secs)))
            pool = (
                [
                    "पिछली बार %d सेकंड लगे। इस बार देखते हैं।" % secs,
                    "फिर से तैयारी। पिछला समय %d सेकंड।" % secs,
                    "%d सेकंड से बेहतर कर सकते हो?" % secs,
                ]
                if hi
                else [
                    "Last time: %d seconds. Let's see this run." % secs,
                    "Once more. Previous run: %d seconds." % secs,
                    "Can you beat %d seconds?" % secs,
                ]
            )
        else:
            pool = (
                ["चलो एक और बार।", "फिर से कोशिश करो।", "एक और दौर।"]
                if hi
                else ["One more run.", "Try again.", "Another round."]
            )
        return random.choice(pool)

    def showRunResult(self, g, elapsed):
        """Native result box for speed runs: seconds, mistakes, best."""
        lang = self.learnState["lang"] if self.learnState else "en"
        bests = self.store.data.setdefault("bestScores", {})
        key = g["bestkey"]
        old = bests.get(key)
        rank = (g["misses"], round(elapsed, 2))
        is_best = not isinstance(old, dict) or rank < (
            old.get("mistakes", 999),
            old.get("seconds", 99999),
        )
        if is_best:
            bests[key] = {"mistakes": g["misses"], "seconds": round(elapsed, 2)}
            self.saveStoreQuiet()
        self.playKind("result")
        st = self.learnState
        if lang == "hi":
            lines = [
                "पूरा हुआ।",
                "समय: %.2f सेकंड।" % elapsed,
                "गलतियाँ: %d।" % g["misses"],
            ]
            if is_best:
                lines.append("नया रिकॉर्ड।")
        else:
            lines = [
                "Complete.",
                "Time: %.2f seconds." % elapsed,
                "Mistakes: %d." % g["misses"],
            ]
            if is_best:
                lines.append("New personal best.")
        g["last_elapsed"] = elapsed
        dlg = wx.Dialog(
            self,
            title=g.get("run_title", "Result"),
            style=wx.DEFAULT_DIALOG_STYLE,
        )
        box = wx.BoxSizer(wx.VERTICAL)
        text = wx.StaticText(dlg, label="\n".join(lines))
        box.Add(text, 0, wx.EXPAND | wx.ALL, 14)
        row = wx.WrapSizer(wx.HORIZONTAL)
        again = wx.Button(dlg, wx.ID_OK, "Repeat" if lang != "hi" else "फिर से")
        done = wx.Button(dlg, wx.ID_CANCEL, "Close" if lang != "hi" else "बंद करें")
        row.Add(again, 0, wx.ALL, 6)
        row.Add(done, 0, wx.ALL, 6)
        box.Add(row, 0, wx.EXPAND | wx.ALL, 6)
        dlg.SetSizer(box)
        dlg.SetSize((520, 320))
        dlg.SetMinSize((420, 260))
        st = self.learnState

        def repeat():
            self.startRun(
                g["seq"],
                g.get("run_title", "Speed run"),
                g.get("run_title_en", "Speed run"),
                [],
                g["bestkey"],
                commentary=[self.runCommentary(lang, g.get("last_elapsed"))],
            )

        summary = " ".join(lines)
        # Result stays readable after the dialog closes.
        self.learnCtl["feedback"].SetValue(summary)

        def show_dialog():
            if self.learnState is not st:
                dlg.Destroy()
                return
            if not getattr(self, "_lesson_terminal_seen", False):
                # No grounded end-of-audio (legacy synth or lost callback):
                # never pop a focus-taking dialog over speech that may
                # still be playing. The result stays readable in the
                # feedback box; the non-modal choice row offers Again/Close
                # with focus moving only after speech.
                dlg.Destroy()
                hi = lang == "hi"
                self.waitLearnChoice(
                    summary,
                    repeat,
                    lambda: self.learnBackHome(),
                    next_label="फिर से" if hi else "Again",
                    repeat_label="बंद करें" if hi else "Close",
                )
                return
            # Grounded completion: the result audio has finished; opening
            # now cannot talk over it (modal() cancels only busy speech).
            try:
                if self.modal(dlg, again) == wx.ID_OK:
                    if self.learnState is st:
                        repeat()
                    elif self.state == "setup":
                        repeat()
            finally:
                dlg.Destroy()

        self.lessonSpeak(lines, show_dialog, delay=0)

    def alphabetKey(self, ch):
        st = self.learnState
        g = st["game"]
        if g["started_at"] is None:
            return
        seq = g.get("seq") or "abcdefghijklmnopqrstuvwxyz"
        target = seq[g["pos"]]
        if ch != target:
            g["misses"] += 1
            self.playKind("wrong")
            self.lessonFeedback(False)
            return
        g["pos"] += 1
        if g["pos"] < len(seq):
            return
        elapsed = round(time.monotonic() - g["started_at"], 2)
        self.showRunResult(g, elapsed)

    def learnBackHome(self, e=None):
        # Home for a learner is the Learn Typing setup: the Course combo.
        self.stopAreaWork()
        self.learnAwaitNext = False
        self.setLearnLockdown(False)
        self.switchArea("Learn Typing")
        self.learnCtl["course"].SetFocus()

    def learnBackToLessons(self, e=None):
        # Way out of any running lesson or game, straight back to the
        # lesson list. Always available during a session.
        if self.state in ("learn", "spell", "game"):
            self.stopAreaWork()
        self.learnAwaitNext = False
        self.setLearnLockdown(False)
        self.learnCtl["lesson"].SetFocus()
        self.say("Back to lessons")

    def learnClose(self, e=None):
        # Close the add-on window from inside a session.
        if self.state in ("learn", "spell", "game"):
            self.stopAreaWork()
        self.onClose(e)

    def learnStop(self):
        self.cancelLessonSpeech()
        import speech

        speech.cancelSpeech()
        self.showLearnChoices(False)
        self.learnState = None
        if self.learnCtl.get("rescue_meter"):self.learnCtl["rescue_meter"].Hide();self.learnCtl["rescue_label"].Hide()
        if self.learnCtl.get("typing"):
            self.learnCtl["typing"].SetValue("")
            self.learnCtl["typing"].Enable(False)
        self.setLearnLockdown(False)
        if self.state == "learn":
            self.state = "setup"

    def saveStoreQuiet(self):
        try:
            self.store.save()
        except Exception:
            pass

    def onLearnProgress(self, e=None):
        prog = self.store.data.get("learnProgress", {})
        lines = []
        for title, lessons in (("English", self.courseLessons("en")), ("Hindi chapters", self.courseLessons("hi"))):
            done = sum(1 for L in lessons if prog.get(L["id"], {}).get("passed"))
            tried = sum(1 for L in lessons if prog.get(L["id"], {}).get("tried"))
            lines.append(
                "%s course: %d of %d lessons passed, %d tried."
                % (title, done, len(lessons), tried)
            )
        lang = self.learnCourse()
        lessons = self.courseLessons(lang)
        if all(prog.get(item["id"], {}).get("passed") for item in lessons):
            name = self.store.data["ui"].get("name", "").strip() or "Learner"
            lines += [
                "",
                "Accessible Tantra certificate",
                name
                + " has completed the "
                + ("Hindi Inscript" if lang == "hi" else "English")
                + " Learn Typing course.",
            ]
        self.message("My progress", "\n".join(lines))

    def showCertificate(self, lesson, lang):
        name = self.store.data["ui"].get("name", "").strip() or "Learner"
        course = "Hindi (Inscript)" if lang == "hi" else "English"
        self.message(
            "Course complete",
            "Accessible Tantra certificate\n\n%s\nhas completed the %s Learn Typing course.\n\n"
            "Well done!" % (name, course),
        )

    # ---------- Spelling Practice ----------
    SPELL_MODES = (
        ("practice", "Word practice"),
        ("learn", "Learn mode (word spelled out, hints on)"),
        ("test", "Test mode (no hints, result at the end)"),
        ("sentence", "Sentence spelling"),
        ("confusables", "Confusable words"),
        ("weak", "Weak words review"),
        ("timed", "Timed game (60 seconds)"),
    )

    def spellModeKey(self):
        for i, (key, _title) in enumerate(self.SPELL_MODES):
            if self.spellCtl["mode"][i].GetValue():
                return key
        return "practice"

    def spellLength(self):
        for i, rb in enumerate(self.spellCtl["length"]):
            if rb.GetValue():
                return (5, 10, 20, 0)[i]
        return 10

    def buildSpellPanel(self, p, box):
        c = {}
        box.Add(
            wx.StaticText(
                p,
                label=_(
                    "Spelling Practice. Choose a mode, a list and Start. Alt+R repeats "
                    "the word, Alt+S spells it, Alt+D gives the meaning, Alt+U a "
                    "sentence, Alt+M the Hindi meaning, Alt+W reviews weak words. "
                    "Test mode has no hints."
                ),
            ),
            0,
            wx.EXPAND | wx.ALL,
            6,
        )
        row = wx.WrapSizer(wx.HORIZONTAL)
        lang = self.store.data["ui"].get("default_lang", "en")
        c["en"] = wx.RadioButton(p, label=_("English"), style=wx.RB_GROUP)
        c["hi"] = wx.RadioButton(p, label=_("Hindi"))
        (c["hi"] if lang == "hi" else c["en"]).SetValue(True)
        for w in (c["en"], c["hi"]):
            row.Add(w, 0, wx.ALL, 4)
            w.Bind(wx.EVT_RADIOBUTTON, self.onSpellLang)
        box.Add(row, 0, wx.EXPAND)
        self.spellCtl = c
        box.Add(wx.StaticText(p, label=_("Mode")), 0, wx.ALL, 4)
        mrow = wx.WrapSizer(wx.HORIZONTAL)
        c["mode"] = []
        for i, (key, title) in enumerate(self.SPELL_MODES):
            rb = wx.RadioButton(p, label=_(title), style=wx.RB_GROUP if i == 0 else 0)
            if i == 0:
                rb.SetValue(True)
            mrow.Add(rb, 0, wx.ALL, 4)
            c["mode"].append(rb)
        box.Add(mrow, 0, wx.EXPAND)
        box.Add(
            wx.StaticText(
                p, label=_("Word list (used by Word practice, Learn and Test modes)")
            ),
            0,
            wx.ALL,
            4,
        )
        c["cat"] = wx.ListBox(p)
        c["cat"].SetName(_("Word list"))
        box.Add(c["cat"], 1, wx.EXPAND | wx.ALL, 4)
        self.refreshSpellCats(p)
        row3 = wx.WrapSizer(wx.HORIZONTAL)
        row3.Add(
            wx.StaticText(p, label=_("Session length")),
            0,
            wx.ALL | wx.ALIGN_CENTER_VERTICAL,
            4,
        )
        c["length"] = []
        for i, t in enumerate(("5 words", "10 words", "20 words", "All words")):
            rb = wx.RadioButton(p, label=_(t), style=wx.RB_GROUP if i == 0 else 0)
            if i == 1:
                rb.SetValue(True)
            row3.Add(rb, 0, wx.ALL, 4)
            c["length"].append(rb)
        box.Add(row3, 0, wx.EXPAND)
        row4 = wx.WrapSizer(wx.HORIZONTAL)
        c["start"] = wx.Button(p, label=_("Start spelling"))
        c["start"].Bind(wx.EVT_BUTTON, self.onSpellStart)
        row4.Add(c["start"], 0, wx.ALL, 4)
        c["stop"] = wx.Button(p, label=_("Stop and summary"))
        c["stop"].Bind(wx.EVT_BUTTON, lambda e: self.spellFinish(early=True))
        row4.Add(c["stop"], 0, wx.ALL, 4)
        c["daily"] = wx.Button(p, label=_("Daily word"))
        c["daily"].Bind(wx.EVT_BUTTON, self.onDailyWord)
        row4.Add(c["daily"], 0, wx.ALL, 4)
        c["export"] = wx.Button(p, label=_("Export weak words"))
        c["export"].Bind(wx.EVT_BUTTON, self.onExportWeak)
        row4.Add(c["export"], 0, wx.ALL, 4)
        c["custom"] = wx.Button(p, label=_("My word lists"))
        c["custom"].Bind(wx.EVT_BUTTON, self.onCustomLists)
        row4.Add(c["custom"], 0, wx.ALL, 4)
        box.Add(row4, 0, wx.EXPAND)
        box.Add(wx.StaticText(p, label=_("Type the word you hear")), 0, wx.ALL, 4)
        c["typing"] = wx.TextCtrl(p, style=wx.TE_PROCESS_ENTER)
        c["typing"].SetName(_("Type the word you hear"))
        c["typing"].Bind(wx.EVT_TEXT_ENTER, self.onSpellEnter)
        c["typing"].Enable(False)
        box.Add(c["typing"], 0, wx.EXPAND | wx.ALL, 4)
        c["feedback"] = wx.TextCtrl(p, value="", style=wx.TE_READONLY)
        c["feedback"].SetName(_("Spelling feedback"))
        box.Add(c["feedback"], 0, wx.EXPAND | wx.ALL, 4)
        c["summary"] = wx.TextCtrl(p, value="", style=wx.TE_MULTILINE | wx.TE_READONLY)
        c["summary"].SetName(_("Spelling summary"))
        box.Add(c["summary"], 1, wx.EXPAND | wx.ALL, 4)

    def spellLang(self):
        return "hi" if self.spellCtl["hi"].GetValue() else "en"

    def onSpellLang(self, e=None):
        self.store.data["ui"]["default_lang"] = self.spellLang()
        self.refreshSpellCats()

    def refreshSpellCats(self, panel=None):
        c = self.spellCtl
        lang = self.spellLang()
        cats = spelling.list_categories(lang)
        choices = ["All lists mixed", "Weak words (%d)" % self.weak.count(lang)]
        self.spellCatSlugs = ["mix", "__weak__"]
        for slug, title, count in cats:
            choices.append("%s (%d)" % (title, count))
            self.spellCatSlugs.append(slug)
        custom = self.store.data.get("wordlists", {}).get(lang, {})
        for name in sorted(custom):
            choices.append("My list: " + name)
            self.spellCatSlugs.append("custom:" + name)
        sel = c["cat"].GetSelection()
        c["cat"].Set(choices)
        c["cat"].SetSelection(sel if 0 <= sel < len(choices) else 0)

    def spellWords(self, slug):
        lang = self.spellLang()
        if slug == "__weak__":
            return self.weak.words(lang)
        if slug.startswith("custom:"):
            return list(
                self.store.data.get("wordlists", {}).get(lang, {}).get(slug[7:], [])
            )
        return spelling.load_words(lang, slug)

    def onSpellStart(self, e=None):
        c = self.spellCtl
        mode = self.spellModeKey()
        lang = self.spellLang()
        length = self.spellLength()
        self.spellSentenceCtx = {}
        self.spellConfusable = {}
        if mode == "weak":
            words = self.weak.words(lang)
        elif mode == "confusables":
            groups = spelling.load_confusables(lang)
            for g in groups:
                for w in g:
                    self.spellConfusable[w] = [x for x in g if x != w]
            words = list(self.spellConfusable)
        elif mode == "sentence":
            sents = spelling.load_sentences(lang)
            words = []
            if sents:
                rng = random.Random()
                rng.shuffle(sents)
                nsent = {5: 1, 10: 2, 20: 3, 0: 5}[length]
                for sent in sents[:nsent]:
                    toks = [t.strip(".,!?;:'\"()\u0964") for t in sent.split()]
                    toks = [t for t in toks if t]
                    if not toks:
                        continue
                    self.spellSentenceCtx[len(words)] = sent
                    words.extend(toks)
                length = 0  # every word of the picked sentences
        else:
            slug = self.spellCatSlugs[max(0, c["cat"].GetSelection())]
            words = self.spellWords(slug)
        if not words:
            self.message(
                "Spelling Practice", "This list is empty. Pick another list or mode."
            )
            return
        timed = mode == "timed"
        drill = mode in ("practice", "learn", "sentence", "confusables", "weak")
        self.spellHintsOn = mode != "test"
        self.spellSession = spelling.SpellingSession(words, length=length, drill=drill)
        self.spellLang_ = lang
        self.spellMode_ = mode
        self.spellTimed = timed
        self.spellTimedLeft = 60 if timed else 0
        self.state = "spell"
        c["typing"].SetValue("")
        c["typing"].Enable(True)
        c["typing"].SetFocus()
        c["summary"].SetValue("")
        self.playKind("start")
        if timed:
            self.say("Timed spelling. Sixty seconds. Go!")
            self.gameTimer.Start(1000)
        elif mode == "test":
            self.say("Test mode. No hints. Your result comes at the end.")
        self.spellNext()

    def spellNext(self):
        s = self.spellSession
        if not s:
            return
        w = s.next_word()
        if w is None:
            self.spellFinish()
            return
        self.spellCtl["typing"].SetValue("")
        self.playKind("chunk")
        sent = getattr(self, "spellSentenceCtx", {}).get(s.idx)
        if sent:
            self.say("Sentence: " + self.dictationSpeech(sent), verbatim=True)
        self.sayWord(w)
        if getattr(self, "spellMode_", "practice") == "learn":
            wx.CallLater(700, self.startSpell, w)

    def sayWord(self, w):
        self.say(self.dictationSpeech(w), verbatim=True)

    def onSpellEnter(self, e=None):
        s = self.spellSession
        if self.state != "spell" or not s:
            return
        typed = self.spellCtl["typing"].GetValue()
        result, diff = s.check(typed)
        lang = self.spellLang_
        if result == "right":
            self.playKind("quiz_right")
            self.spellCtl["feedback"].SetValue("Correct: " + s.words[s.idx - 1])
            self.weak.correct(lang, s.words[s.idx - 1])
            self.cheerPraise(lang)
            self.recordSpellProgress(s.words[s.idx - 1], True)
            self.spellNext()
        elif result == "wrong":
            word = s.current
            self.playKind("quiz_wrong")
            self.weak.wrong(lang, word)
            self.recordSpellProgress(word, False)
            if getattr(self, "spellMode_", "practice") == "test":
                self.spellCtl["feedback"].SetValue("Wrong.")
                wx.CallLater(600, self.spellNext)
            else:
                self.spellCtl["feedback"].SetValue("Not right. Listen to the spelling.")
                self.saySpellDiff(word, diff)
                group = getattr(self, "spellConfusable", {}).get(word)
                if group:
                    wx.CallLater(1400, self.say, "Sounds like: " + ", ".join(group))
                if s.drill_enabled and s.in_drill():
                    self.say("Type it five times correctly.")
                    self.spellCtl["typing"].SetValue("")
                else:
                    wx.CallLater(900, self.spellNext)
        elif result == "drill_right":
            left = s.drill_left
            self.playKind("learn_correct")
            self.spellCtl["feedback"].SetValue(
                "Good. %d more time%s." % (left, "" if left == 1 else "s")
            )
            self.spellCtl["typing"].SetValue("")
        elif result == "drill_wrong":
            self.playKind("wrong")
            self.spellCtl["feedback"].SetValue(
                "That is not it. Type " + s.current + " again."
            )
            self.saySpellDiff(s.current, diff)
            self.spellCtl["typing"].SetValue("")
        elif result == "drill_done":
            self.playKind("word_done")
            self.spellCtl["feedback"].SetValue("Drill done for " + s.words[s.idx - 1])
            self.spellNext()
        try:
            self.store.save()
        except Exception:
            pass

    def saySpellDiff(self, word, diff):
        if diff:
            pos, got, want = diff
            if got:
                msg = "Letter %d is %s; correct is %s." % (pos, got, want)
            else:
                msg = "Letter %d is missing: %s." % (pos, want)
        else:
            msg = ""
        # spell the word letter by letter, then the difference
        self.startSpell(word)
        if msg:
            wx.CallLater(900, self.say, msg)

    def recordSpellProgress(self, word, right):
        prog = self.store.data.setdefault("spellProgress", {}).setdefault(
            self.spellLang_, {}
        )
        rec = prog.setdefault(word, {"right": 0, "wrong": 0})
        rec["right" if right else "wrong"] += 1

    def spellFinish(self, early=False):
        s = self.spellSession
        if not s:
            return
        self.gameTimer.Stop()
        summ = s.summary()
        lines = [
            "Words done: %d of %d" % (s.idx, summ["total"]),
            "Right first time: %d" % summ["right_first"],
            "Wrong words: %d" % summ["wrong"],
        ]
        if summ["wrong_words"]:
            lines.append("To review: " + ", ".join(summ["wrong_words"][:20]))
        if getattr(self, "spellMode_", "practice") == "test" and summ["total"]:
            pct = round(100 * summ["right_first"] / summ["total"])
            lines.append("Score: %d percent." % pct)
        self.spellCtl["summary"].SetValue("\n".join(lines))
        self.spellCtl["typing"].Enable(False)
        if self.state == "spell":
            self.state = "setup"
        good = summ["right_first"] >= summ["wrong"]
        self.playKind("quiz_right" if good else "quiz_wrong")
        self.cheerPraise(
            getattr(self, "spellLang_", "en"), "end_pass" if good else "end_fail"
        )
        self.say(". ".join(lines[:3]))
        try:
            self.store.save()
        except Exception:
            pass

    def spellStartWeak(self):
        lang = self.spellLang()
        if not self.weak.words(lang):
            self.message("Weak words", "No weak words saved yet.")
            return
        for i, (key, _t) in enumerate(self.SPELL_MODES):
            if key == "weak":
                self.spellCtl["mode"][i].SetValue(True)
        self.onSpellStart()

    def onExportWeak(self, e=None):
        lang = self.spellLang()
        text = spelling.export_weak(self.store.data.get("weakWords"), lang)
        if not text.strip():
            self.message("Export weak words", "No weak words saved yet.")
            return
        dlg = wx.FileDialog(
            self,
            "Save weak words",
            wildcard="Text files (*.txt)|*.txt",
            style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT,
            defaultFile="weak_words.txt",
        )
        if dlg.ShowModal() == wx.ID_OK:
            try:
                with open(dlg.GetPath(), "w", encoding="utf-8") as f:
                    f.write(text)
                self.message("Export weak words", "Saved to " + dlg.GetPath())
            except Exception as err:
                self.message("Export weak words", "Could not save: " + str(err))
        dlg.Destroy()

    def onDailyWord(self, e=None):
        slug = self.spellCatSlugs[max(0, self.spellCtl["cat"].GetSelection())]
        if slug.startswith("custom:") or slug == "__weak__":
            slug = "mix"
        w = spelling.daily_word(self.spellLang(), slug)
        if not w:
            self.message("Daily word", "No words in this list.")
            return
        self.playKind("daily_word")
        self.message(
            "Daily word",
            "Today's word: %s\n\nHear it, then try spelling it in a session." % w,
        )
        self.sayWord(w)

    def onCustomLists(self, e=None):
        self.showWordlistEditor()

    def showWordlistEditor(self):
        dlg = wx.Dialog(
            self,
            title=_("My word lists"),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        outer = wx.BoxSizer(wx.VERTICAL)
        outer.Add(
            wx.StaticText(
                dlg,
                label=_(
                    "Paste or type words, one per line, then Save. Saved lists appear "
                    "in the Word list choice as My list. Hindi and English lists are "
                    "kept separate."
                ),
            ),
            0,
            wx.EXPAND | wx.ALL,
            6,
        )
        row = wx.WrapSizer(wx.HORIZONTAL)
        row.Add(
            wx.StaticText(dlg, label=_("Language")),
            0,
            wx.ALL | wx.ALIGN_CENTER_VERTICAL,
            4,
        )
        langChoice = wx.Choice(dlg, choices=["English", "Hindi"])
        langChoice.SetSelection(1 if self.spellLang() == "hi" else 0)
        row.Add(langChoice, 0, wx.ALL, 4)
        outer.Add(row, 0, wx.EXPAND)
        row2 = wx.WrapSizer(wx.HORIZONTAL)
        row2.Add(
            wx.StaticText(dlg, label=_("List name")),
            0,
            wx.ALL | wx.ALIGN_CENTER_VERTICAL,
            4,
        )
        nameCtl = wx.TextCtrl(dlg)
        nameCtl.SetName(_("List name"))
        row2.Add(nameCtl, 0, wx.ALL, 4)
        outer.Add(row2, 0, wx.EXPAND)
        outer.Add(wx.StaticText(dlg, label=_("Words (one per line)")), 0, wx.ALL, 4)
        wordsCtl = wx.TextCtrl(dlg, style=wx.TE_MULTILINE)
        wordsCtl.SetName(_("Words, one per line"))
        outer.Add(wordsCtl, 1, wx.EXPAND | wx.ALL, 4)
        lists = {}

        def langkey():
            return "hi" if langChoice.GetSelection() == 1 else "en"

        def fill(*a):
            lk = langkey()
            lists.clear()
            lists.update(self.store.data.get("wordlists", {}).get(lk, {}))
            nameChoice.Clear()
            for n in sorted(lists):
                nameChoice.Append(n)

        row3 = wx.WrapSizer(wx.HORIZONTAL)
        row3.Add(
            wx.StaticText(dlg, label=_("Saved lists")),
            0,
            wx.ALL | wx.ALIGN_CENTER_VERTICAL,
            4,
        )
        nameChoice = wx.Choice(dlg, choices=[])
        nameChoice.SetName(_("Saved lists"))
        row3.Add(nameChoice, 0, wx.ALL, 4)

        def loadSel(e):
            i = nameChoice.GetSelection()
            if i < 0:
                return
            n = nameChoice.GetString(i)
            nameCtl.SetValue(n)
            wordsCtl.SetValue("\n".join(lists.get(n, [])))

        nameChoice.Bind(wx.EVT_CHOICE, loadSel)

        def save(e):
            n = nameCtl.GetValue().strip()
            words = [w.strip() for w in wordsCtl.GetValue().splitlines() if w.strip()]
            if not n or not words:
                self.message("My word lists", "Give a list name and at least one word.")
                return
            wl = self.store.data.setdefault("wordlists", {}).setdefault(langkey(), {})
            wl[n] = words
            try:
                self.store.save()
            except Exception as err:
                self.message("My word lists", "Could not save: " + str(err))
                return
            fill()
            self.refreshSpellCats()
            self.message(
                "My word lists", "Saved list '%s' with %d words." % (n, len(words))
            )

        def delete(e):
            i = nameChoice.GetSelection()
            if i < 0:
                return
            n = nameChoice.GetString(i)
            wl = self.store.data.setdefault("wordlists", {}).setdefault(langkey(), {})
            if n in wl:
                del wl[n]
                try:
                    self.store.save()
                except Exception:
                    pass
            fill()
            self.refreshSpellCats()

        langChoice.Bind(wx.EVT_CHOICE, fill)
        fill()
        outer.Add(row3, 0, wx.EXPAND)
        row4 = wx.WrapSizer(wx.HORIZONTAL)
        b1 = wx.Button(dlg, label=_("Save list"))
        b1.Bind(wx.EVT_BUTTON, save)
        row4.Add(b1, 0, wx.ALL, 4)
        b2 = wx.Button(dlg, label=_("Delete selected list"))
        b2.Bind(wx.EVT_BUTTON, delete)
        row4.Add(b2, 0, wx.ALL, 4)
        b3 = wx.Button(dlg, id=wx.ID_CANCEL, label=_("Close"))
        row4.Add(b3, 0, wx.ALL, 4)
        outer.Add(row4, 0, wx.ALIGN_RIGHT)
        dlg.SetSizer(outer)
        dlg.SetSize((640, 560))
        dlg.ShowModal()
        dlg.Destroy()

    def spellHints(self, kind):
        # Alt+D definition / Alt+U sentence / Alt+M Hindi meaning
        s = self.spellSession
        word = s.current if s and s.current else None
        if not word and s and s.idx > 0 and s.idx <= len(s.words):
            word = s.words[s.idx - 1]
        if not word:
            self.say("No current word.")
            return
        if kind == "M":
            gloss = spelling.load_glosses().get(word)
            self.say(gloss if gloss else "No Hindi meaning saved for this word.")
            return
        hints = spelling.load_hints("en")
        h = hints.get(word)
        if kind == "D":
            self.say(h[0] if h else "No meaning saved for this word.")
        else:
            self.say(h[1] if h else "No sentence saved for this word.")

    # ---------- Games ----------
    def buildGamePanel(self, p, box):
        c = {}
        box.Add(
            wx.StaticText(
                p,
                label=_(
                    "Typing games. Pick a game and Start. Everything is spoken; "
                    "watch the rising beeps in timed games."
                ),
            ),
            0,
            wx.EXPAND | wx.ALL,
            6,
        )
        row = wx.WrapSizer(wx.HORIZONTAL)
        lang = self.store.data["ui"].get("default_lang", "en")
        c["en"] = wx.RadioButton(p, label=_("English"), style=wx.RB_GROUP)
        c["hi"] = wx.RadioButton(p, label=_("Hindi"))
        (c["hi"] if lang == "hi" else c["en"]).SetValue(True)
        for w in (c["en"], c["hi"]):
            row.Add(w, 0, wx.ALL, 4)
        box.Add(row, 0, wx.EXPAND)
        box.Add(wx.StaticText(p, label=_("Game")), 0, wx.ALL, 4)
        c["game"] = wx.Choice(p, choices=[_(g) for g in GAME_NAMES])
        c["game"].SetName(_("Game"))
        c["game"].SetSelection(0)
        box.Add(c["game"], 0, wx.EXPAND | wx.ALL, 4)
        row2 = wx.WrapSizer(wx.HORIZONTAL)
        c["start"] = wx.Button(p, label=_("Start game"))
        c["start"].Bind(wx.EVT_BUTTON, self.onGameStart)
        row2.Add(c["start"], 0, wx.ALL, 4)
        c["stop"] = wx.Button(p, label=_("Stop game"))
        c["stop"].Bind(wx.EVT_BUTTON, lambda e: self.gameStop("Game stopped."))
        row2.Add(c["stop"], 0, wx.ALL, 4)
        c["scores"] = wx.Button(p, label=_("Best scores"))
        c["scores"].Bind(wx.EVT_BUTTON, self.onBestScores)
        row2.Add(c["scores"], 0, wx.ALL, 4)
        box.Add(row2, 0, wx.EXPAND)
        box.Add(wx.StaticText(p, label=_("Game typing")), 0, wx.ALL, 4)
        c["typing"] = wx.TextCtrl(p, style=wx.TE_PROCESS_ENTER)
        c["typing"].SetName(_("Game typing"))
        c["typing"].Bind(wx.EVT_TEXT, self.onGameText)
        c["typing"].Bind(wx.EVT_TEXT_ENTER, self.onGameEnter)
        c["typing"].Enable(False)
        box.Add(c["typing"], 0, wx.EXPAND | wx.ALL, 4)
        c["feedback"] = wx.TextCtrl(p, value="", style=wx.TE_READONLY)
        c["feedback"].SetName(_("Game feedback"))
        box.Add(c["feedback"], 0, wx.EXPAND | wx.ALL, 4)
        self.gameCtl = c

    def gameLang(self):
        return "hi" if self.gameCtl["hi"].GetValue() else "en"

    def gamePool(self):
        return games.HI_LETTERS if self.gameLang() == "hi" else games.EN_LETTERS

    def gameWords(self):
        lang = self.gameLang()
        words = (
            spelling.load_words(lang, "level_easy")
            if lang == "en"
            else spelling.load_words(lang, "roz_ke_shabd")
        )
        return words or ["cat", "dog"] if lang == "en" else words

    def onGameStart(self, e=None):
        idx = max(0, self.gameCtl["game"].GetSelection())
        name = GAME_NAMES[idx]
        lang = self.gameLang()
        self.store.data["ui"]["default_lang"] = lang
        rng = random.Random()
        st = {
            "kind": name,
            "lang": lang,
            "start": __import__("time").time(),
            "urgency": 0,
        }
        if name == GAME_NAMES[0]:
            eng = games.PromptGame(self.gamePool(), rng=rng)
            st["engine"] = eng
            letter = eng.next_letter()
            self.say("Press %s" % letter)
            self.playKind("prompt_go")
        elif name == GAME_NAMES[1]:
            eng = games.FallingGame(self.gamePool(), rng=rng)
            st["engine"] = eng
            letter = eng.drop_next()
            st["fall_start"] = st["start"]
            self.say("Falling: %s" % letter)
            self.playKind("fall_start")
        elif name == GAME_NAMES[2]:
            eng = games.BeatTheClock(self.gameWords(), secs=60, rng=rng)
            st["engine"] = eng
            st["left"] = 60
            self.say("Beat the clock. Type: " + eng.current(), verbatim=True)
        elif name == GAME_NAMES[3]:
            eng = games.SurvivalGame(self.gamePool(), rng=rng)
            st["engine"] = eng
            letter = eng.next_letter()
            st["round_start"] = st["start"]
            self.say("Survival. Press %s" % letter)
        elif name == GAME_NAMES[4]:
            eng = games.LetterHunt(self.gamePool(), rng=rng)
            st["engine"] = eng
            t = eng.next_target()
            self.say("Find %s. %s" % (t, eng.hint() or ""))
        else:
            eng = games.RaceGame(self.gameWords(), rng=rng)
            st["engine"] = eng
            self.say("Race. Type: " + eng.current(), verbatim=True)
        self.gameState = st
        self.state = "game"
        self.gameCtl["typing"].SetValue("")
        self.gameCtl["typing"].Enable(True)
        self.gameCtl["typing"].SetFocus()
        self.gameTimer.Start(200)

    def onGameTick(self, e=None):
        # shared 1s tick for timed spelling; 200ms for games
        if self.state == "spell" and getattr(self, "spellTimed", False):
            self.spellTimedLeft -= 1
            if self.spellTimedLeft <= 0:
                self.gameTimer.Stop()
                self.say("Time!")
                self.spellFinish()
            elif self.spellTimedLeft <= 10:
                self.playKind("clock_tick")
            return
        st = self.gameState
        if self.state != "game" or not st:
            self.gameTimer.Stop()
            return
        import time

        eng = st["engine"]
        now = time.time()
        kind = st["kind"]
        if kind == GAME_NAMES[0]:
            elapsed = now - st.get("round_start", st["start"])
            if "round_start" not in st:
                st["round_start"] = st["start"]
                elapsed = 0
            stage = eng.urgency(elapsed)
            if stage > st.get("urgency", 0):
                st["urgency"] = stage
                self.playKind("urg%d" % stage)
            if elapsed > eng.deadline:
                letter = eng.timeout()
                self.playKind("prompt_timeout")
                self.say("Too late, it was %s. Next." % letter)
                st["round_start"] = now
                st["urgency"] = 0
                letter = eng.next_letter()
                self.say("Press %s" % letter)
                self.playKind("prompt_go")
            if eng.hits >= 20:
                self.gameStop(
                    "Twenty letters! Score %.1f seconds saved." % eng.score,
                    sound="race_win",
                    best=("prompt", eng.score),
                )
        elif kind == GAME_NAMES[1]:
            elapsed = now - st.get("fall_start", st["start"])
            if elapsed > eng.fall_secs:
                lost = eng.landed()
                if lost:
                    self.playKind("fall_miss")
                    self.say("Lost %s." % lost)
                st["fall_start"] = now
                if eng.lost >= 5:
                    self.gameStop(
                        "Five letters lost. You saved %d." % eng.saved,
                        sound="surv_over",
                        best=("falling", eng.saved),
                    )
                    return
                letter = eng.drop_next()
                self.say("Falling: %s" % letter)
        elif kind == GAME_NAMES[2]:
            left = st.get("left", 60) - 0.2
            st["left"] = left
            if left <= 10.2 and left > 0 and int(left * 5) % 5 == 0:
                pass
            if left <= 0:
                self.gameStop(
                    "Time! You typed %d words, %d errors." % (eng.done, eng.errors),
                    sound="clock_win" if eng.done >= 8 else "clock_lose",
                    best=("clock", eng.done),
                )
        elif kind == GAME_NAMES[3]:
            elapsed = now - st.get("round_start", st["start"])
            if elapsed > eng.deadline:
                ok, left = eng.strike()
                self.playKind("surv_hit")
                if eng.over:
                    self.gameStop(
                        "Game over. You survived %d rounds." % eng.score,
                        sound="surv_over",
                        best=("survival", eng.score),
                    )
                    return
                self.say("Missed. %d lives left." % left)
                st["round_start"] = now
                letter = eng.next_letter()
                self.say("Press %s" % letter)

    def onGameText(self, e=None):
        st = self.gameState
        if self.state != "game" or not st:
            return
        value = self.gameCtl["typing"].GetValue()
        if not value:
            return
        kind = st["kind"]
        eng = st["engine"]
        ch = value[-1]
        import time

        now = time.time()
        if kind == GAME_NAMES[0]:
            res = eng.answer(ch, now - st.get("round_start", now))
            if res:
                ok, saved = res
                if ok:
                    self.playKind("prompt_saved")
                    self.say("Saved %.1f" % saved)
                    st["round_start"] = now
                    st["urgency"] = 0
                    letter = eng.next_letter()
                    self.say("Press %s" % letter)
                    self.playKind("prompt_go")
                else:
                    self.playKind("wrong")
        elif kind == GAME_NAMES[1]:
            res = eng.answer(ch)
            if res and res[0] == "catch":
                self.playKind("fall_catch")
                self.say("Saved!")
                st["fall_start"] = now
                letter = eng.drop_next()
                self.say("Falling: %s" % letter)
            elif res and res[0] == "wrong":
                self.playKind("wrong")
        elif kind == GAME_NAMES[3]:
            res = eng.answer(ch, now - st.get("round_start", now))
            if res:
                ok, left = res
                if ok:
                    self.playKind("quiz_right")
                    st["round_start"] = now
                    letter = eng.next_letter()
                    self.say("Press %s" % letter)
                else:
                    self.playKind("surv_hit")
                    if eng.over:
                        self.gameStop(
                            "Game over. You survived %d rounds." % eng.score,
                            sound="surv_over",
                            best=("survival", eng.score),
                        )
                        return
                    self.say("Missed. %d lives left." % left)
                    st["round_start"] = now
                    letter = eng.next_letter()
                    self.say("Press %s" % letter)
        elif kind == GAME_NAMES[4]:
            if eng.answer(ch):
                self.playKind("hunt_found")
                self.say("Found it! %d of %d tries." % (eng.found, eng.tries))
                if eng.found >= 10:
                    self.gameStop(
                        "Ten letters found in %d tries." % eng.tries,
                        sound="hunt_found",
                        best=("hunt", eng.tries),
                    )
                    return
                t = eng.next_target()
                self.say("Find %s. %s" % (t, eng.hint() or ""))
            else:
                self.playKind("hunt_no")
                hint = eng.hint() or ""
                msg = "No Find %s" % eng.target
                if hint:
                    msg += " " + hint
                self.say(msg)
        wx.CallAfter(self.gameCtl["typing"].SetValue, "")

    def onGameEnter(self, e=None):
        st = self.gameState
        if self.state != "game" or not st:
            return
        value = self.gameCtl["typing"].GetValue().strip()
        kind = st["kind"]
        eng = st["engine"]
        if kind == GAME_NAMES[2]:
            if eng.submitted(value):
                self.playKind("word_done")
                self.say("Yes. Next: " + eng.current())
            else:
                self.playKind("wrong")
                self.say("No. Again: " + eng.current())
            self.gameCtl["typing"].SetValue("")
        elif kind == GAME_NAMES[5]:
            res = eng.submitted(value)
            if res:
                self.playKind("word_done")
                if eng.finished():
                    import time

                    secs = round(time.time() - st["start"], 1)
                    self.gameStop(
                        "Race done in %.1f seconds, %d errors." % (secs, eng.errors),
                        sound="race_win",
                        best=("race", secs),
                        best_low=True,
                    )
                    return
                self.say("Yes. Next: " + eng.current())
            else:
                self.playKind("wrong")
                self.say("No. Again: " + eng.current())
            self.gameCtl["typing"].SetValue("")

    def gameStop(self, msg, sound=None, best=None, best_low=False):
        self.gameTimer.Stop()
        if self.gameState:
            lang = self.gameState.get("lang", "en")
        else:
            lang = "en"
        if best:
            key, value = best
            scores = self.store.data.setdefault("bestScores", {})
            old = scores.get(key)
            better = old is None or (value < old if best_low else value > old)
            if better:
                scores[key] = value
                try:
                    self.store.save()
                except Exception:
                    pass
                self.playKind("race_record")
                msg += " New best!"
        if sound:
            self.playKind(sound)
        self.gameCtlFeedback(msg)
        self.say(msg)
        self.gameState = None
        if self.state == "game":
            self.state = "setup"
        if self.gameCtl.get("typing"):
            self.gameCtl["typing"].Enable(False)

    def gameCtlFeedback(self, msg):
        if self.gameCtl.get("feedback"):
            self.gameCtl["feedback"].SetValue(msg)

    def onBestScores(self, e=None):
        scores = self.store.data.get("bestScores", {})
        names = {
            "prompt": "Press the letter (seconds saved)",
            "falling": "Falling letters (saved)",
            "clock": "Beat the clock (words)",
            "survival": "Survival (rounds)",
            "hunt": "Letter hunt (tries, lower is better)",
            "race": "Race (seconds, lower is better)",
        }
        lines = [
            "%s: %s" % (label, scores.get(k, "not played yet"))
            for k, label in names.items()
        ]
        self.message("Best scores", "\n".join(lines))

    # ---------- sounds helper ----------
    def playKind(self, kind):
        # Use the main dialog helper, whose package root is defined.
        # Mixin module globals do not include __init__.py's ROOT.
        return self.sound(kind)

    # ---------- menu ----------
    def onMenu(self, e=None):
        menu = wx.Menu()
        items = [
            ("Settings", lambda: self.onSettings(None, 0)),
            ("Sounds", lambda: self.onSettings(None, 1)),
            ("My passages", lambda: self.onSettings(None, 3)),
            ("Keyboard shortcuts", lambda: self.showShortcuts()),
            ("User guide", lambda: self.onSettings(None, 4)),
            ("About Typing Coach", lambda: self.onSettings(None, 5)),
        ]
        for label, fn in items:
            it = menu.Append(wx.ID_ANY, _(label))
            self.Bind(wx.EVT_MENU, lambda e, f=fn: f(), it)
        btn = e.GetEventObject() if e else None
        pos = (0, 0)
        if btn:
            self.PopupMenu(
                menu, btn.GetPosition()[0], btn.GetPosition()[1] + btn.GetSize()[1]
            )
        else:
            self.PopupMenu(menu)
        menu.Destroy()

    # ---------- area shortcuts (Alt+letters in new areas) ----------
    def areaAltKey(self, key):
        """Handle Alt+letter while a Learn/Spelling/Game session is active.
        Returns True when the key was consumed."""
        if self.state == "spell":
            if key == ord("R"):
                s = self.spellSession
                w = s.current or (s.words[s.idx - 1] if s.idx else None)
                if w:
                    self.sayWord(w)
                return True
            if key == ord("S"):
                if not getattr(self, "spellHintsOn", True):
                    self.say("Hints are off in Test mode.")
                    return True
                s = self.spellSession
                w = s.current or (s.words[s.idx - 1] if s.idx else None)
                if w:
                    self.playKind("spell_letters")
                    self.startSpell(w)
                return True
            if key in (ord("D"), ord("U"), ord("M")):
                if not getattr(self, "spellHintsOn", True):
                    self.say("Hints are off in Test mode.")
                    return True
                self.spellHints(chr(key))
                return True
            if key == ord("W"):
                self.spellStartWeak()
                return True
        elif self.state == "learn":
            if self.learnState and not self.learnState.get("input_ready", True):
                return key in map(ord, "HWRSL")
            if key == ord("H"):
                self.lessonHint()
                return True
            if self.learnState and self.learnState.get("awaiting"):
                return key in map(ord, "RSLW")
            if key == ord("W"):
                ui = self.store.data["ui"]
                mode = (
                    "letters" if ui.get("learnAnnounce", "word") == "word" else "word"
                )
                ui["learnAnnounce"] = mode
                self.saveStoreQuiet()
                self.say("Letter by letter" if mode == "letters" else "Whole words")
                return True
            if key == ord("R"):
                st = self.learnState
                if not st:
                    return True
                if st.get("game"):
                    self.repeatGameTarget()
                elif st.get("guide") is not None:
                    self.learnGuidePrompt()
                elif st["lesson"]["kind"] == "explore":
                    self.say(st["lesson"].get("instructions", ""))
                elif st.get("drill"):
                    self.cancelSpelling()
                    self.learnSayWord(self.learnCurrentWord(), st["lang"])
                return True
            if key == ord("S"):
                st = self.learnState
                if st and st.get("game"):
                    return self.gameSpell()
                if st and st.get("guide") is not None:
                    guide = st["guide"]
                    unit = guide["seq"][guide["i"]]
                    if st["lang"] == "hi":
                        self.say(drills.hindi_explanation(unit))
                    else:
                        self.startSpell(unit)
                    return True
                if st and st.get("drill"):
                    word = self.learnCurrentWord()
                    if word:
                        self.playKind("spell_letters")
                        self.startSpell(word)
                return True
            if key == ord("L"):
                st = self.learnState
                if st and st.get("drill"):
                    d = st["drill"]
                    rem = drills.word_remainder(d.expected, d.pos)
                    if rem:
                        self.playKind("spell_letters")
                        self.startSpell(rem)
                    else:
                        self.learnSayWord(self.learnCurrentWord(), st["lang"])
                return True
        elif self.state == "game":
            if key == ord("R"):
                st = self.gameState
                if st and st["kind"] == GAME_NAMES[0] and st["engine"].letter:
                    self.say("Press %s" % st["engine"].letter)
                elif st and st["kind"] in (GAME_NAMES[2], GAME_NAMES[5]):
                    cur = st["engine"].current()
                    if cur:
                        self.say(cur)
                elif st and st["kind"] == GAME_NAMES[4] and st["engine"].target:
                    self.say(
                        "Find %s. %s" % (st["engine"].target, st["engine"].hint() or "")
                    )
                return True
        return False
