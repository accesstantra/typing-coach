"""Local display preferences. Native widgets and keyboard focus stay intact."""
import sys
import wx

MODES = ('system', 'dark', 'contrast_light', 'contrast_dark')
MODE_LABELS = ('Follow Windows', 'Dark', 'High contrast light', 'High contrast dark')
SCALES = (100, 125, 150, 175, 200)
PALETTES = {
    'dark': ('#17191c', '#f5f5f5', '#25282d'),
    'contrast_light': ('#ffffff', '#000000', '#ffffff'),
    'contrast_dark': ('#000000', '#ffffff', '#000000'),
}

def windows_high_contrast():
    if sys.platform != 'win32':
        return False
    try:
        import ctypes
        class HIGHCONTRAST(ctypes.Structure):
            _fields_ = [('cbSize', ctypes.c_uint), ('dwFlags', ctypes.c_uint), ('lpszDefaultScheme', ctypes.c_wchar_p)]
        info = HIGHCONTRAST()
        info.cbSize = ctypes.sizeof(info)
        if ctypes.windll.user32.SystemParametersInfoW(0x0042, info.cbSize, ctypes.byref(info), 0):
            return bool(info.dwFlags & 1)
    except Exception:
        pass
    return False

class AppearanceMixin:
    def applyAppearance(self, root=None):
        root = root or self
        ui = self.store.data['ui']
        mode = ui.get('colour_mode', 'system')
        if windows_high_contrast():
            mode = 'system'
        scale = ui.get('text_scale', 100) / 100
        palette = PALETTES.get(mode)
        def capture(w):
            if not hasattr(w, '_coach_base_font'):
                # New dialogs inherit a parent's already-scaled font.
                # Recover its original size once before applying scale.
                font = wx.Font(w.GetFont())
                parent = w.GetParent() if hasattr(w, 'GetParent') else None
                if parent is not None and getattr(parent, '_coach_applied_scale', 1) != 1:
                    font.SetPointSize(max(1, int(round(font.GetPointSize() / parent._coach_applied_scale))))
                w._coach_base_font = font
            for child in w.GetChildren(): capture(child)
        capture(root)
        def apply(w):
            if not hasattr(w, '_coach_base_font'):
                capture(w)
            font = wx.Font(w._coach_base_font)
            size = w._coach_base_font.GetPointSize()
            font.SetPointSize(max(1, int(round(size * scale))))
            w.SetFont(font)
            w._coach_applied_scale = scale
            if palette:
                background, foreground, entry = palette
                w.SetBackgroundColour(wx.Colour(entry if isinstance(w, (wx.TextCtrl, wx.ListBox, wx.ListCtrl, wx.Choice, wx.ComboBox)) else background))
                w.SetForegroundColour(wx.Colour(foreground))
            else:
                # wx.NullColour removes overrides, restoring native colours
                # including selected rows, disabled controls and OS contrast.
                w.SetBackgroundColour(wx.NullColour)
                w.SetForegroundColour(wx.NullColour)
            for child in w.GetChildren():
                apply(child)
            if hasattr(w, "InvalidateBestSize"):
                w.InvalidateBestSize()
            if isinstance(w, wx.StaticText):
                # Long guide labels wrap without increasing the page
                # width. Wrap() burns newlines into the label, so the
                # original text is kept and restored first: a later
                # wider wrap must be able to undo an earlier narrow one.
                orig = getattr(w, "_coach_unwrapped", None)
                if orig is None:
                    orig = w.GetLabel()
                    w._coach_unwrapped = orig
                elif w.GetLabel() != orig:
                    w.SetLabel(orig)
                # Measure against the top-level window, not the immediate
                # parent: during startup the parent's client size is still
                # zero, which trapped wraps at the 260px floor.
                top = w.GetTopLevelParent() if hasattr(w, 'GetTopLevelParent') else None
                if top is not None and top.GetClientSize().width > 0:
                    available = top.GetClientSize().width - 60
                else:
                    available = 600
                w.Wrap(max(280, min(640, available)))
            if isinstance(w, (wx.StaticText, wx.Button, wx.CheckBox, wx.Choice, wx.ComboBox)) and hasattr(w, 'GetTextExtent'):
                # Native best-size caches can lag a font change. Measure
                # current text instead, including wrapped label lines.
                label = w.GetLabel() if hasattr(w, 'GetLabel') else ''
                if isinstance(w, (wx.Choice, wx.ComboBox)):
                    label = max(w.GetItems() or ['Ag'], key=len)
                widths = [w.GetTextExtent(line or ' ')[0] for line in label.split('\n')]
                line_height = w.GetTextExtent('Ag')[1]
                width = max(widths or [0])
                height = line_height * max(1, len(label.split('\n')))
                if isinstance(w, wx.Button): width += 36; height += 18
                elif isinstance(w, wx.CheckBox): width += 34; height += 14
                elif isinstance(w, (wx.Choice, wx.ComboBox)): width = -1; height += 20
                else: height += 6
                w.SetMinSize((width, height))
            if isinstance(w, wx.TextCtrl) and hasattr(w, 'IsMultiLine') and not w.IsMultiLine():
                w.SetMinSize((-1, w.GetTextExtent('Ag')[1] + 16))
            if hasattr(w, 'GetSizer'):
                def reset(sizer):
                    if not sizer or not hasattr(sizer, 'GetChildren'): return
                    for item in sizer.GetChildren():
                        if item.IsWindow():
                            child = item.GetWindow()
                            item.SetMinSize(child.GetMinSize())
                        elif item.IsSizer(): reset(item.GetSizer())
                reset(w.GetSizer())
            if isinstance(w, wx.Listbook) and hasattr(w, 'GetListView'):
                # Native listbook navigation is an internal child whose
                # Python wrapper is not stable across GetChildren calls.
                nav = w.GetListView()
                nav.SetFont(font)
            if w is getattr(self, 'setupPanel', None) and hasattr(w.GetSizer(), 'CalcMin'):
                # The whole Practice page scrolls at large sizes; do not
                # compress its nested passage controls to a few pixels.
                minimum = w.GetSizer().CalcMin()
                w.SetMinSize((-1, minimum.height))
            if isinstance(w, wx.ScrolledWindow):
                w.FitInside()
            w.Layout()
            w.Refresh()
        apply(root)
        root.Layout()

    def toggleDarkMode(self):
        ui = self.store.data['ui']
        if ui.get('colour_mode', 'system') == 'dark':
            ui['colour_mode'] = ui.get('previous_colour_mode', 'system')
        else:
            ui['previous_colour_mode'] = ui.get('colour_mode', 'system')
            ui['colour_mode'] = 'dark'
        self.saveStoreQuiet()
        self.applyAppearance()
        for dlg in self.childrenDialogs:
            self.applyAppearance(dlg)
        self.syncAppearanceControls()
        if windows_high_contrast():
            self.say('Windows high contrast stays in control Dark preference saved')
        else:
            self.say('Dark mode on' if ui['colour_mode'] == 'dark' else 'Dark mode off')

    def syncAppearanceControls(self):
        controls = getattr(self, '_appearance_controls', None)
        if controls:
            controls['colour'].SetSelection(MODES.index(self.store.data['ui'].get('colour_mode', 'system')))
            controls['scale'].SetSelection(SCALES.index(self.store.data['ui'].get('text_scale', 100)))
