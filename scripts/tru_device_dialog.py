"""The small window "Connect a device" of tru_setup_gui.py: address, user, password (or a key file), Connect.

It opens straight from the main window. A new device is shown with its fingerprint first; after the login the window can set up a key
(tru_login.connect), stores address, user and key file - never the password - and hands over to the QuickCheck."""
from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Callable

import tru_login
import tru_remote
import tru_run_steps

try:
    import tkinter as tk
    from tkinter import messagebox, ttk
except ImportError:                                    # the main window says so
    tk = messagebox = ttk = None                       # type: ignore[assignment]

USER = 'deck'                                          # the user of SteamOS
WRAP = 470


class DeviceDialog:
    """one login; window = SetupWindow (texts, colours, settings, the log)"""

    def __init__(self, window: object, background: Callable[[], str], show: bool = True) -> None:
        """the fields with what the settings know; the password always starts empty"""
        self.window, self.running, self.end = window, False, None
        self.top = top = tk.Toplevel(window.root)
        if not show:
            top.withdraw()
        top.transient(window.root)
        top.resizable(False, False)
        window.bind(top, lambda: top.title(self.tr.get('Gui.Con.Title')))
        window.paint(top, lambda: top.configure(background=background()))
        prefs = window.prefs
        self.vars = dict(host=tk.StringVar(value=prefs['gui_ssh_host']), user=tk.StringVar(value=prefs['gui_ssh_user'] or USER),
                         password=tk.StringVar(value=''), key=tk.StringVar(value=prefs['gui_ssh_key']))
        self.make_key, self.status = tk.BooleanVar(value=True), tk.StringVar(value='')
        box = ttk.Frame(top, padding=14)
        box.pack(fill='both', expand=True)
        box.columnconfigure(1, weight=1)
        self.text(box, 0, 'Gui.Con.Need')
        self.entries = {}
        for row, (name, key) in enumerate((('host', 'Gui.Con.Host'), ('user', 'Gui.Dev.User'), ('password', 'Gui.Con.Password'),
                                           ('key', 'Gui.Con.KeyFile')), start=1):
            window.tx(ttk.Label(box), key).grid(row=row, column=0, sticky='w', padx=(0, 12), pady=3)
            line = ttk.Frame(box)
            line.grid(row=row, column=1, sticky='we', pady=3)
            entry = ttk.Entry(line, textvariable=self.vars[name], width=36, show='\u2022' if name == 'password' else '')
            entry.pack(side='left', fill='x', expand=True)
            self.entries[name] = entry
            if name == 'key':
                button = ttk.Button(line, command=lambda: window.browse(self.vars['key'], 'file', what='gui_ssh_key'))
                window.tx(button, 'Browse').pack(side='left', padx=(4, 0))
        window.tx(ttk.Checkbutton(box, variable=self.make_key), 'Gui.Con.MakeKey').grid(row=5, column=0, columnspan=2, sticky='w', pady=(6, 0))
        self.text(box, 6, 'Gui.Con.Note')
        self.answer = ttk.Label(box, textvariable=self.status, wraplength=WRAP, justify='left')
        self.answer.grid(row=7, column=0, columnspan=2, sticky='w', pady=(10, 0))
        row = ttk.Frame(box)
        row.grid(row=8, column=0, columnspan=2, sticky='we', pady=(12, 0))
        window.tx(ttk.Button(row, command=self.close), 'Gui.Cancel').pack(side='right')
        self.button = ttk.Button(row, command=self.connect, style='Accent.TButton')
        window.tx(self.button, 'Gui.Con.Connect').pack(side='right', padx=6)
        top.bind('<Return>', lambda _event: self.connect())
        top.protocol('WM_DELETE_WINDOW', self.close)
        if show:
            top.grab_set()
            self.entries['password' if prefs['gui_ssh_host'] else 'host'].focus_set()

    @property
    def tr(self) -> object:
        """the texts of the window's current language"""
        return self.window.tr

    def text(self, box: 'ttk.Frame', row: int, key: str) -> None:
        """a muted text over both columns"""
        label = ttk.Label(box, style='Muted.TLabel', wraplength=WRAP, justify='left')
        self.window.tx(label, key).grid(row=row, column=0, columnspan=2, sticky='w', pady=(6, 6))

    def close(self) -> None:
        """the window goes, the typed password with it"""
        self.vars['password'].set('')
        self.top.destroy()

    def target(self) -> 'tru_remote.Target | None':
        """the device as typed; without a password the key file, else the installer's own key when it is there"""
        host, user = self.vars['host'].get().strip(), self.vars['user'].get().strip()
        if not host:
            return None
        password = self.vars['password'].get() or None
        own = tru_login.ssh_folder() / tru_login.KEY_NAME
        key = self.vars['key'].get().strip() or (str(own) if own.is_file() else None)
        return tru_remote.Target(host if '@' in host or not user else '%s@%s' % (user, host), None if password else key,
                                 self.window.prefs['gui_ssh_port'] or None, password=password)

    def connect(self) -> None:
        """the login off the window thread; the seconds next to the fields while it runs"""
        if self.running:
            return
        target = self.target()
        if target is None:
            self.status.set(self.tr.get('Gui.Dev.NeedHost'))
            return
        self.running, self.end = True, None
        self.button.state(['disabled'])
        make_key = bool(target.password and self.make_key.get())
        threading.Thread(target=lambda: self.log_in(target, make_key), daemon=True).start()
        self.tick(target, time.monotonic())

    def log_in(self, target: 'tru_remote.Target', make_key: bool) -> None:
        """the login itself (thread): self.end = what tru_login.connect says"""
        with_key = (lambda key: tru_remote.Target(target.host, key, target.port)) if make_key else None
        try:
            self.end = tru_login.connect(target, tru_remote.run_remote, lambda print_: self.trust(target, print_), with_key)
        except (OSError, ValueError, RuntimeError) as exc:
            self.end = dict(ok=False, reason='other', error=str(exc), key='', key_error='')

    def trust(self, target: 'tru_remote.Target', print_: str) -> bool:
        """asks the player on the window thread whether a new device is the right one"""
        asked, answer = threading.Event(), []

        def ask() -> None:
            """the question"""
            if self.top.winfo_exists():
                answer.append(messagebox.askyesno(self.tr.get('Gui.Con.Title'), self.tr.get('Gui.Con.New', target.host, print_), parent=self.top))
            asked.set()
        self.window.call_soon(ask)
        asked.wait()
        return bool(answer and answer[0])

    def tick(self, target: 'tru_remote.Target', start: float) -> None:
        """the clock while it runs, then the end"""
        if not self.top.winfo_exists():
            return
        if self.end is None:
            self.status.set(self.tr.get('Gui.Act.Running', self.tr.get('Gui.Act.What.connection'),
                                        tru_run_steps.clock(int(time.monotonic() - start))))
            self.window.root.after(200, lambda: self.tick(target, start))
            return
        self.running = False
        self.button.state(['!disabled'])
        self.finish(target, self.end)

    def finish(self, target: 'tru_remote.Target', end: dict) -> None:
        """logged in: settings, key, QuickCheck. Not: why, and the fields stay"""
        tr = self.tr
        if not end['ok']:
            text = tr.get('Gui.Con.Why.' + end['reason'], target.host, end['error'] or '-')
            self.answer.configure(style='WarnText.TLabel')
            self.status.set(text)
            self.window.write('%s: %s' % (target.host, text))
            return
        if end['key']:
            self.window.write(tr.get('Gui.Con.KeyOk', Path(end['key'])))
        elif end['key_error']:
            self.window.write(tr.get('Gui.Con.KeyBad', end['key_error']))
        password = None if end['key'] else target.password
        self.close()
        self.window.use_device(target, end['key'] or target.key or '', password)
