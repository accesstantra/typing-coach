"""Minimal NVDA runtime stubs so the add-on code imports and runs under
plain CPython + wx (test environment only, never shipped)."""
import sys, types
from types import SimpleNamespace


class _Action:
    def __init__(self):
        self._handlers = []
    def register(self, h):
        self._handlers.append(h)
    def unregister(self, h):
        if h in self._handlers:
            self._handlers.remove(h)
    def notify(self, *a, **k):
        for h in list(self._handlers):
            h(*a, **k)


# ---- speech ----
speech_mod = types.ModuleType("speech")
commands_mod = types.ModuleType("speech.commands")
speech_speech_mod = types.ModuleType("speech.speech")


class CallbackCommand:
    def __init__(self, callback, name=None):
        self.callback = callback
        self.name = name or ""
    def __repr__(self):
        return "<CallbackCommand %s>" % self.name


class IndexCommand:
    def __init__(self, index):
        self.index = index


class BreakCommand:
    def __init__(self, time=0):
        self.time = time


class PitchCommand:
    def __init__(self, multiplier=None, offset=None):
        self.multiplier = multiplier
        self.offset = offset


class BeepCommand:
    def __init__(self, hz, length, left=50, right=50):
        self.hz, self.length = hz, length


class _SpeechLog:
    def __init__(self):
        self.sequences = []      # every speak() call, as a list of items
        self.callbacks = []      # CallbackCommand objects, in speak order
        self.cancel_count = 0
    def reset(self):
        self.sequences[:] = []
        self.callbacks[:] = []
        self.cancel_count = 0
    def text(self):
        """All spoken text pieces joined, commands skipped."""
        out = []
        for seq in self.sequences:
            for item in seq:
                if isinstance(item, str):
                    out.append(item)
        return "\n".join(out)


LOG = _SpeechLog()


def speak(sequence, *args, **kwargs):
    items = list(sequence)
    LOG.sequences.append(items)
    for item in items:
        if isinstance(item, CallbackCommand):
            LOG.callbacks.append(item)


def speakText(text, *args, **kwargs):
    speak([text])


def cancelSpeech():
    LOG.cancel_count += 1


def getSpellingSpeech(text, endsUtterance=True, **kwargs):
    return [text]


speech_mod.speak = speak
speech_mod.speakText = speakText
speech_mod.cancelSpeech = cancelSpeech
speech_mod.LOG = LOG
speech_mod.commands = commands_mod
for cls in (CallbackCommand, IndexCommand, BreakCommand, PitchCommand, BeepCommand):
    setattr(commands_mod, cls.__name__, cls)
speech_speech_mod.getSpellingSpeech = getSpellingSpeech
sys.modules["speech"] = speech_mod
sys.modules["speech.commands"] = commands_mod
sys.modules["speech.speech"] = speech_speech_mod

# ---- config ----
config_mod = types.ModuleType("config")
config_mod.conf = {"development": {}, "speech": {}, "keyboard": {"speakTypedCharacters": False, "speakTypedWords": False, "speakCommandKeys": False, "speechInterruptForCharacters": False, "speechInterruptForEnter": False, "alertForSpellingErrors": False}}
config_mod.pre_configSave = _Action()
config_mod.pre_configReset = _Action()
config_mod.post_configProfileSwitch = _Action()
sys.modules["config"] = config_mod

# ---- gui ----
gui_mod = types.ModuleType("gui")
gui_mod.mainFrame = None
gui_mod.messageBox = lambda *a, **k: __import__("wx").ID_OK
sys.modules["gui"] = gui_mod

# ---- globalPluginHandler ----
gph_mod = types.ModuleType("globalPluginHandler")


class GlobalPlugin:
    def __init__(self, *a, **k):
        pass


gph_mod.GlobalPlugin = GlobalPlugin
sys.modules["globalPluginHandler"] = gph_mod

# ---- globalVars ----
gv_mod = types.ModuleType("globalVars")
gv_mod.appArgs = SimpleNamespace(configPath=None)
sys.modules["globalVars"] = gv_mod

# ---- controlTypes ----
ct_mod = types.ModuleType("controlTypes")


class _Role:
    def __getattr__(self, name):
        v = abs(hash(name)) % 1000
        setattr(self, name, v)
        return v


ct_mod.Role = _Role()
ct_mod.STATE_FOCUSED = 1
sys.modules["controlTypes"] = ct_mod

# ---- NVDAObjects ----
no_mod = types.ModuleType("NVDAObjects")


class NVDAObject:
    def __init__(self, *a, **k):
        self.processID = 0
        self.role = 0
        self.name = ""
    def _get_name(self):
        return self.name
    def _get_role(self):
        return self.role


no_mod.NVDAObject = NVDAObject
sys.modules["NVDAObjects"] = no_mod

# ---- scriptHandler ----
sh_mod = types.ModuleType("scriptHandler")


def script(func=None, **kwargs):
    def deco(f):
        return f
    if func is None:
        return deco
    return func


sh_mod.script = script
sys.modules["scriptHandler"] = sh_mod

# ---- logHandler ----
lh_mod = types.ModuleType("logHandler")


class _Log:
    def info(self, *a, **k): pass
    def debug(self, *a, **k): pass
    def warning(self, *a, **k):
        print("NVDA-LOG-WARNING:", *a)
    def error(self, *a, **k):
        print("NVDA-LOG-ERROR:", *a)
    def exception(self, *a, **k):
        import traceback
        print("NVDA-LOG-EXCEPTION:", *a)
        traceback.print_exc()


lh_mod.log = _Log()
sys.modules["logHandler"] = lh_mod

# ---- addonHandler ----
ah_mod = types.ModuleType("addonHandler")
def _init_translation():
    import builtins
    builtins._ = lambda s: s
    return builtins._
ah_mod.initTranslation = _init_translation
sys.modules["addonHandler"] = ah_mod

# ---- synthDriverHandler ----
sdh_mod = types.ModuleType("synthDriverHandler")
sdh_mod.synthIndexReached = _Action()
sdh_mod.synthDoneSpeaking = _Action()
sdh_mod.getSynth = lambda: SimpleNamespace(supportedCommands=set(), name="stub")
sys.modules["synthDriverHandler"] = sdh_mod

# ---- nvwave / winsound ----
nw_mod = types.ModuleType("nvwave")
nw_mod.playWaveFile = lambda *a, **k: None
sys.modules["nvwave"] = nw_mod
ws_mod = types.ModuleType("winsound")
ws_mod.SND_FILENAME = 0x20000
ws_mod.SND_ASYNC = 1
ws_mod.SND_NODEFAULT = 2
ws_mod.PlaySound = lambda *a, **k: None
sys.modules["winsound"] = ws_mod
