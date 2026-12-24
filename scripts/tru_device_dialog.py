"""The small window "Connect a device" of tru_setup_gui.py: address, user, password (or a key file), Connect.

It opens straight from the main window. A new device is shown with its fingerprint first; after the login the window can set up a key
(tru_login.connect), stores address, user and key file - never the password - and hands over to the QuickCheck. The last device also
stands in the installer's work folder: a newer release is another folder with settings of its own."""
from __future__ import annotations

import json
import re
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
LAST = 'last_device.json'
HOST, NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9._:-]*'), re.compile(r'[A-Za-z_][A-Za-z0-9_.-]*')


def last_device(folder: Path) -> dict:
    """host, user, port, key of the last login; {} when there is none or the file is not one of ours"""
    try:
        found = json.loads((folder / LAST).read_text(encoding='utf-8'))
        host, user, port, key = found['host'], found['user'], int(found['port'] or 0), str(found['key'] or '')
    except (OSError, ValueError, TypeError, KeyError):
        return {}
    if not isinstance(host, str) or not HOST.fullmatch(host) or not isinstance(user, str) or not (user == '' or NAME.fullmatch(user)):
        return {}
    return dict(host=host, user=user, port=port if 0 < port < 65536 else 0, key=key if key and Path(key).is_file() else '')


def remember_device(folder: Path, target: 'tru_remote.Target', key: str) -> None:
    """the device of a login that worked; never its password. A folder that cannot be written does not matter"""
    user, _at, host = target.host.rpartition('@')
    try:
        folder.mkdir(parents=True, exist_ok=True)
        (folder / LAST).write_text(json.dumps(dict(host=host, user=user, port=target.port or 0, key=key), indent=1), encoding='utf-8')
    except OSError:
        pass


class DeviceDialog:
    """one login; window = SetupWindow (texts, colours, settings, the log)"""

    def __init__(self, window: object, background: Callable[[], str], folder: Path, show: bool = True) -> None:
        """the fields with what the settings know, else the last device of folder; the password always starts empty"""
        self.window, self.running, self.end, self.folder = window, False, None, folder
        self.top = top = tk.Toplevel(window.root)
        if not show:
            top.withdraw()
        top.transient(window.root)
        top.resizable(False, False)
        window.bind(top, lambda: top.title(self.tr.get('Gui.Con.Title')))
        window.paint(top, lambda: top.configure(background=background()))
        prefs = window.prefs
        known = dict(host=prefs['gui_ssh_host'], user=prefs['gui_ssh_user'], port=prefs['gui_ssh_port'], key=prefs['gui_ssh_key'])
        if not known['host']:
            known.update(last_device(folder))
        self.port = known['port'] or None
        self.vars = dict(host=tk.StringVar(value=known['host']), user=tk.StringVar(value=known['user'] or USER),
                         password=tk.StringVar(value=''), key=tk.StringVar(value=known['key']))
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
        self.key_hint = ttk.Label(box, style='Ok.TLabel', wraplength=WRAP, justify='left')
        window.tx(self.key_hint, 'Gui.Con.KeyThere')
        if self.own_key():
            self.key_hint.grid(row=5, column=0, columnspan=2, sticky='w', pady=(4, 0))
        window.tx(ttk.Checkbutton(box, variable=self.make_key), 'Gui.Con.MakeKey').grid(row=6, column=0, columnspan=2, sticky='w', pady=(6, 0))
        self.text(box, 7, 'Gui.Con.Note')
        self.answer = ttk.Label(box, textvariable=self.status, wraplength=WRAP, justify='left')
        self.answer.grid(row=8, column=0, columnspan=2, sticky='w', pady=(10, 0))
        row = ttk.Frame(box)
        row.grid(row=9, column=0, columnspan=2, sticky='we', pady=(12, 0))
        window.tx(ttk.Button(row, command=self.close), 'Gui.Cancel').pack(side='right')
        self.button = ttk.Button(row, command=self.connect, style='Accent.TButton')
        window.tx(self.button, 'Gui.Con.Connect').pack(side='right', padx=6)
        top.bind('<Return>', lambda _event: self.connect())
        top.protocol('WM_DELETE_WINDOW', self.close)
        if show:
            top.grab_set()
            self.entries['password' if known['host'] else 'host'].focus_set()

    @property
    def tr(self) -> object:
        """the texts of the window's current language"""
        return self.window.tr

    def text(self, box: 'ttk.Frame', row: int, key: str) -> None:
        """a muted text over both columns"""
        label = ttk.Label(box, style='Muted.TLabel', wraplength=WRAP, justify='left')
        self.window.tx(label, key).grid(row=row, column=0, columnspan=2, sticky='w', pady=(6, 6))

    @staticmethod
    def own_key() -> str:
        """the key an earlier login set up, '' without one"""
        key = tru_login.ssh_folder() / tru_login.KEY_NAME
        return str(key) if key.is_file() else ''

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
        key = self.vars['key'].get().strip() or self.own_key() or None
        return tru_remote.Target(host if '@' in host or not user else '%s@%s' % (user, host), None if password else key,
                                 self.port, password=password)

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
        remember_device(self.folder, target, end['key'] or target.key or '')
        self.close()
        self.window.use_device(target, end['key'] or target.key or '', password)
