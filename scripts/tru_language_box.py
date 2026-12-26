"""The language button of the installer window (tru_setup_gui.py): the flag of the current language with an arrow. It opens a list
with the flag and the name of every language in its own words, the current one ticked.

A list of its own in the colours of the window: a ttk.Combobox shows no pictures, a tk.Menu does not follow the design. Mouse: a
click on a line, anywhere else closes the list. Keys: Tab to the button, then Space, Enter or Down open it; Up, Down, Home, End or
the first letter move, Enter or Space choose, Esc closes. window = SetupWindow; the language is switched by its set_language()."""
from __future__ import annotations

import os
import time
from typing import Callable

try:
    import tkinter as tk
    from tkinter import font as tkfont, ttk
except ImportError:                                    # the main window says so
    tk = tkfont = ttk = None                           # type: ignore[assignment]

ARROW, TICK = '\u25be', '\u2714'
TIP_MS = 600                                           # the pointer rests so long before the name shows
REOPEN_S = 0.3                                         # the click that closed the list by taking the focus does not open it again


def flag_colours(flag: dict, width: int, height: int) -> list[list[str]]:
    """the pixels of a flag of a language file, row by row: stripes (horizontal / vertical, colours) or the union-jack pattern"""
    if flag.get('pattern') == 'union-jack':
        return [[_union_jack(x + 0.5, y + 0.5, width, height) for x in range(width)] for y in range(height)]
    colours = flag.get('colors', '#888888').split()
    if flag.get('stripes') == 'vertical':
        return [[colours[x * len(colours) // width] for x in range(width)]] * height
    return [[colours[y * len(colours) // height]] * width for y in range(height)]


def _union_jack(x: float, y: float, width: int, height: int) -> str:
    """the colour of one point: the upright red cross on white over the diagonal one on blue"""
    unit = height / 20
    straight = min(abs(x - width / 2), abs(y - height / 2)) / unit
    length = (width * width + height * height) ** 0.5
    slanting = min(abs(x * height - y * width), abs(x * height + y * width - width * height)) / length / unit
    if straight <= 2:
        return '#c8102e'
    if straight <= 3.5:
        return '#ffffff'
    return '#c8102e' if slanting <= 1 else '#ffffff' if slanting <= 2.5 else '#012169'


def place_list(button: tuple[int, int, int, int], size: tuple[int, int], area: tuple[int, int, int, int]) -> tuple[int, int]:
    """where the list goes: under the button (left, top, width, height), above it when there is no room below, moved to the left at
    the right edge; always inside the area (left, top, right, bottom)"""
    left, top, _width, high = button
    x, y = left, top + high
    if y + size[1] > area[3] and top - size[1] >= area[1]:
        y = top - size[1]
    return max(area[0], min(x, area[2] - size[0])), max(area[1], min(y, area[3] - size[1]))


def screen_area(widget: 'tk.Misc', x: int, y: int) -> tuple[int, int, int, int]:
    """(left, top, right, bottom) of the screen the point is on, without the task bar on Windows; elsewhere the whole screen"""
    if os.name == 'nt':
        import ctypes
        from ctypes import wintypes

        class MonitorInfo(ctypes.Structure):
            """MONITORINFO"""
            _fields_ = [('cbSize', wintypes.DWORD), ('rcMonitor', wintypes.RECT), ('rcWork', wintypes.RECT), ('dwFlags', wintypes.DWORD)]
        user32 = ctypes.WinDLL('user32')               # an own copy: argtypes here do not change those of others
        user32.MonitorFromPoint.restype = wintypes.HMONITOR
        user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
        user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(MonitorInfo)]
        info = MonitorInfo(cbSize=ctypes.sizeof(MonitorInfo))
        if user32.GetMonitorInfoW(user32.MonitorFromPoint(wintypes.POINT(x, y), 2), ctypes.byref(info)):     # 2 = the nearest one
            work = info.rcWork
            return work.left, work.top, work.right, work.bottom
    return 0, 0, widget.winfo_screenwidth(), widget.winfo_screenheight()


class LanguageBox:
    """the button, its list and its tip: built once, the list and the tip hidden until they are wanted"""

    def __init__(self, window: object, parent: 'ttk.Frame', languages: list[tuple[str, str, dict]], colours: Callable[[], dict]) -> None:
        """languages: (code, name, flag of the language file); colours: the palette of the current design"""
        self.window, self.root, self.colours = window, window.root, colours
        self.codes, self.names = [row[0] for row in languages], [row[1] for row in languages]
        self.opened, self.chosen, self.closed_at = False, 0, 0.0
        self.tip_wait: str | None = None
        height = tkfont.nametofont('TkDefaultFont', self.root).metrics('linespace') + 3      # grows with the scaling
        self.flags = {code: self.picture(flag, height * 3 // 2, height) for code, _name, flag in languages}
        self.button = ttk.Button(parent, style='Flag.TButton', text=ARROW, compound='left', command=self.toggle)
        self.top, self.rows = self.build_list()
        self.tip, self.tip_text = self.build_tip()
        for key in ('<Return>', '<KP_Enter>', '<Down>'):         # Space is the button's own
            self.button.bind(key, lambda _event: self.open())
        for event, action in (('<Enter>', self.tip_soon), ('<FocusIn>', self.tip_soon), ('<Leave>', self.tip_off),
                              ('<FocusOut>', self.tip_off), ('<ButtonPress>', self.tip_off)):
            self.button.bind(event, lambda _event, act=action: act(), add='+')
        for event in ('<Configure>', '<Unmap>'):       # the window moves away from under the list
            self.root.bind(event, self.window_moved, add='+')

    def picture(self, flag: dict, width: int, height: int) -> 'tk.PhotoImage':
        """the flag as a picture for a button or a label"""
        image = tk.PhotoImage(master=self.root, width=width, height=height)
        image.put(' '.join('{%s}' % ' '.join(row) for row in flag_colours(flag, width, height)))
        return image

    # ---------------------------------------------------------- the parts
    def popup(self) -> 'tk.Toplevel':
        """a hidden window without a frame"""
        top = tk.Toplevel(self.root)
        top.withdraw()
        top.overrideredirect(True)
        return top

    def build_list(self) -> tuple['tk.Toplevel', list[tuple]]:
        """the list window and its lines: (line, tick, name)"""
        top, rows = self.popup(), []
        inner = tk.Frame(top, bd=0)
        inner.pack(padx=1, pady=1)                     # what shows around it is the border
        for index, (code, name) in enumerate(zip(self.codes, self.names)):
            line = tk.Frame(inner, bd=0)
            line.pack(fill='x')
            tick = tk.Label(line, width=2, bd=0)
            tick.pack(side='left', padx=(6, 0))
            text = tk.Label(line, image=self.flags[code], text='  ' + name, compound='left', anchor='w', bd=0)
            text.pack(side='left', fill='x', expand=True, padx=(2, 18), pady=5)
            for part in (line, tick, text):
                part.bind('<Enter>', lambda _event, number=index: self.move_to(number))
                part.bind('<ButtonRelease-1>', lambda _event, number=index: self.choose(number))
            rows.append((line, tick, text))
        top.bind('<Key>', lambda event: self.on_key(event.keysym))
        top.bind('<Button-1>', self.on_click)
        top.bind('<FocusOut>', self.focus_lost)
        self.window.paint(top, lambda: self.paint_list(top, inner, rows))
        return top, rows

    def paint_list(self, top: 'tk.Toplevel', inner: 'tk.Frame', rows: list[tuple]) -> None:
        """the colours of the design: those of a choice box in the settings, the line the player is on like a button under the pointer"""
        p = self.colours()
        top.configure(background=p['muted'])
        inner.configure(background=p['field'])
        for index, (line, tick, text) in enumerate(rows):
            back = p['select'] if index == self.chosen else p['field']
            line.configure(background=back)
            tick.configure(background=back, foreground=p['accent'])
            text.configure(background=back, foreground=p['fg'])

    def build_tip(self) -> tuple['tk.Toplevel', 'tk.Label']:
        """the tip with the name of the button"""
        top = self.popup()
        text = tk.Label(top, padx=6, pady=3, bd=0)
        text.pack(padx=1, pady=1)

        def paint() -> None:
            """the colours of the design"""
            p = self.colours()
            top.configure(background=p['muted'])
            text.configure(background=p['field'], foreground=p['fg'])
        self.window.paint(top, paint)
        return top, text

    def refresh(self) -> None:
        """the current language: its flag on the button, its tick in the list, its name in the tip"""
        current = self.codes.index(self.window.lang)
        self.button.configure(image=self.flags[self.window.lang])
        for index, (_line, tick, _text) in enumerate(self.rows):
            tick.configure(text=TICK if index == current else '')
        self.tip_text.configure(text='%s: %s' % (self.window.tr.get('Gui.Language'), self.names[current]))

    # ---------------------------------------------------------- the list
    def spot(self, top: 'tk.Toplevel') -> tuple[int, int]:
        """where the list or the tip goes for the button as it stands on the screen now"""
        top.update_idletasks()
        button = self.button
        rect = (button.winfo_rootx(), button.winfo_rooty(), button.winfo_width(), button.winfo_height())
        area = screen_area(button, rect[0] + rect[2] // 2, rect[1] + rect[3] // 2)
        return place_list(rect, (top.winfo_reqwidth(), top.winfo_reqheight()), area)

    def toggle(self) -> None:
        """a click on the button, or Space"""
        if self.opened:
            self.close()
        elif time.monotonic() - self.closed_at > REOPEN_S:
            self.open()

    def open(self) -> str:
        """show the list, on the line of the current language (a hidden main window - the self test - keeps it hidden)"""
        self.tip_off()
        self.opened = True
        self.move_to(self.codes.index(self.window.lang))
        if self.root.winfo_viewable():
            self.show(self.top)
            self.take_keys()
        return 'break'

    def show(self, top: 'tk.Toplevel') -> None:
        """a popup at its place, over the main window"""
        top.geometry('+%d+%d' % self.spot(top))
        top.transient(self.root)
        top.deiconify()
        top.lift()

    def take_keys(self) -> None:
        """the keys and every click of the window go to the list while it is open"""
        self.top.focus_force()
        self.top.grab_set()

    def close(self, back: bool = True) -> None:
        """hide the list; back: the keys go to the button again (not when the player went elsewhere)"""
        if not self.opened:
            return
        self.opened = False
        self.top.grab_release()
        self.top.withdraw()
        if back and self.root.winfo_viewable():
            self.button.focus_set()
            self.tip_off()

    def move_to(self, number: int) -> None:
        """another line is the one Enter takes"""
        self.chosen = number % len(self.rows)
        self.paint_list(self.top, self.rows[0][0].master, self.rows)

    def choose(self, number: int) -> None:
        """this language: the list closes, the window switches"""
        self.close()
        if self.codes[number] != self.window.lang:
            self.window.set_language(self.codes[number])

    def on_key(self, key: str) -> str:
        """a key while the list is open"""
        moves = {'Up': self.chosen - 1, 'Down': self.chosen + 1, 'Home': 0, 'End': len(self.rows) - 1}
        if key in moves:
            self.move_to(moves[key])
        elif key in ('Return', 'KP_Enter', 'space'):
            self.choose(self.chosen)
        elif key in ('Escape', 'Tab', 'ISO_Left_Tab'):
            self.close()
        elif len(key) == 1:
            found = [index for index, name in enumerate(self.names) if name.lower().startswith(key.lower())]
            self.move_to(found[0] if found else self.chosen)
        return 'break'

    def on_click(self, event: 'tk.Event') -> None:
        """a click beside the list closes it (the grab sends it here)"""
        x, y = event.x_root - self.top.winfo_rootx(), event.y_root - self.top.winfo_rooty()
        if not (0 <= x < self.top.winfo_width() and 0 <= y < self.top.winfo_height()):
            self.close()

    def focus_lost(self, event: 'tk.Event') -> None:
        """another window or program took the keys"""
        if self.opened and event.widget is self.top:
            self.closed_at = time.monotonic()
            self.close(back=False)

    def window_moved(self, event: 'tk.Event') -> None:
        """the main window moved, changed its size or was minimised"""
        if self.opened and event.widget is self.root:
            self.close(back=False)

    # ---------------------------------------------------------- the tip
    def tip_soon(self) -> None:
        """the name shows after a moment"""
        self.tip_off()
        self.tip_wait = self.root.after(TIP_MS, self.tip_on)

    def tip_on(self) -> None:
        """the name of the button under it"""
        self.tip_wait = None
        if not self.opened and self.root.winfo_viewable():
            self.show(self.tip)

    def tip_off(self) -> None:
        """no name any more"""
        if self.tip_wait is not None:
            self.root.after_cancel(self.tip_wait)
            self.tip_wait = None
        self.tip.withdraw()
