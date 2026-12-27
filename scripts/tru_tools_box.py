"""The section "Tools" of the installer window (tru_setup_gui.py): which tools the install needs, which are there, a tick for each
missing one and "Install now" for the ticked ones of this PC.

A tick also counts for Install: a tool without it is not downloaded. The files come from tru_tools.py, tru_native.py and
tru_modloader.py, which know their size and SHA-256; nothing is loaded without a click."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Callable

import tru_find
import tru_modloader
import tru_native
import tru_run_steps
import tru_tools

try:
    from tkinter import ttk
except ImportError:                                    # the main window says so
    ttk = None                                         # type: ignore[assignment]

CODES = ('ffmpeg', 'steamless', 'native', 'loader')
NEEDED = ('ffmpeg', 'steamless')                       # without them the install stops
HERE, MISSING, MANUAL, UNNEEDED, UNKNOWN = 'here', 'missing', 'manual', 'unneeded', 'unknown'
PROBLEMS = (tru_tools.Problem, tru_native.Problem, tru_modloader.Problem, OSError, ValueError, RuntimeError)
VERSION = re.compile(r'version n?(\d[\d.]*\d|\S+)')
FFMPEG_PAGE = 'ffmpeg.org/download.html'
TICK, CROSS = '\u2714', '\u2716'


def fetch(code: str, game: str, say: Callable[[str], None]) -> None:
    """one tool for this PC, its SHA-256 checked; raises one of PROBLEMS"""
    if code == 'native':
        say('trufast: %s' % tru_native.get(tru_native.state()))
    elif code == 'loader':
        for line in tru_modloader.add(game):
            say(line)
    else:
        tool = tru_tools.tool_for(tru_tools.FFMPEG if code == 'ffmpeg' else tru_tools.STEAMLESS)
        if tool is None:
            raise tru_tools.Problem('%s: no release for this system' % code)
        say('%s: %s' % (tool.name, tru_tools.fetch(tool, say=say)))


class ToolBox:
    """the rows, their ticks and the button; window = SetupWindow"""

    def __init__(self, window: object, box: 'ttk.LabelFrame', ticks: dict) -> None:
        """every row built once and hidden; refresh shows the ones that apply. ticks: code -> BooleanVar"""
        self.window, self.ticks = window, ticks
        self.errors: dict[str, str] = {}               # code: why it could not be installed the last time
        self.progress = ''
        self.rows: list[dict] = []
        widgets = window.widgets
        window.label(box, '', 'TLabel', 'tools_line', pack=False)
        for code in CODES:
            tick = ttk.Checkbutton(box, variable=ticks[code], command=lambda c=code: self.on_tick(c))
            widgets['tool_tick_' + code] = tick
            window.label(box, '', 'TLabel', 'tool_text_' + code, pack=False)
            window.label(box, '', 'Muted.TLabel', 'tool_note_' + code, pack=False)
        widgets['tools_button'] = ttk.Button(box, command=self.install)
        window.label(box, '', 'Muted.TLabel', 'tools_hint', pack=False)
        window.label(box, '', 'Ok.TLabel', 'tools_here', pack=False)

    # ---------------------------------------------------------- what is there
    def wanted(self, code: str) -> bool:
        """the player wants a missing tool downloaded"""
        return bool(self.ticks[code].get())

    def name(self, code: str) -> str:
        """the tool's name for the player"""
        return {'ffmpeg': 'ffmpeg', 'steamless': 'Steamless', 'loader': 'ModLoader'}.get(code) or self.window.tr.get('Gui.Tools.native')

    def read(self) -> list[dict]:
        """one dict(code, state, detail, fetch, remote) for each tool of the PC or device that builds; [] before a check.
        fetch = its tru_tools row, remote = it goes onto the device with the install"""
        window = self.window
        if window.report is None:
            return []
        remote = window.prefs['gui_target'] == 'ssh'
        there = remote and (window.way.get() or window.default_way()) == 'device'
        found = [self.ffmpeg(there), self.steamless(there), self.native(there), self.loader(remote)]
        for code, row in zip(CODES, found):
            row.update(code=code, remote=(there and code != 'steamless') or (remote and code == 'loader'))
        return found

    @staticmethod
    def row(state: str, detail: str = '', fetch: dict | None = None) -> dict:
        """what read() says about one tool"""
        return dict(state=state, detail=detail, fetch=fetch)

    def missing(self, name: str, there: bool) -> dict | None:
        """the download of ffmpeg / Steamless the check named, ticked or not"""
        return next((r for r in self.window.tool_rows_open('device' if there else '') if r['name'].lower() == name), None)

    def ffmpeg(self, there: bool) -> dict:
        """an ffmpeg that reads the Xbox sound"""
        window, row = self.window, self.missing('ffmpeg', there)
        if row:
            return self.row(MISSING, fetch=row)
        if there:
            return self.row(MANUAL if window.prefs['gui_offline'] and not window.device_ffmpeg() else HERE, FFMPEG_PAGE)
        state = window.report['environment']['ffmpeg']
        if state.get('xma'):
            found = VERSION.search(state.get('version') or '')
            return self.row(HERE, found.group(1).split('-')[0] if found else '')
        tool = tru_tools.tool_for(tru_tools.FFMPEG)
        return self.row(MANUAL, tool.source if tool else FFMPEG_PAGE)

    def steamless(self, there: bool) -> dict:
        """only for a Steam tru.exe that nobody has unlocked yet. It always runs on this PC: a device that builds itself gets the
        unlocked exe of this PC, unless the QuickCheck saw one there"""
        window, row = self.window, self.missing('steamless', there)
        if row:
            return self.row(MISSING, fetch=row)
        way = (window.report.get('stages') or {}).get('exe_way') or {}
        if (there and window.device_exe()) or way.get('kind') not in (None, 'steamless') or not way:
            return self.row(UNNEEDED)
        if way['kind'] == 'steamless':
            return self.row(HERE)
        steam = (way.get('msg') or {}).get('code') == 'steam' and not window.report.get('no_exe')
        tool = tru_tools.tool_for(tru_tools.STEAMLESS, 'windows', 'amd64')
        return self.row(MANUAL, tool.source) if steam else self.row(UNNEEDED)

    def native(self, there: bool) -> dict:
        """the native library: many times faster, the same files"""
        window = self.window
        if window.prefs['gui_conversion'] == 'numpy':
            return self.row(UNNEEDED)
        row = window.library_row()
        if row:
            return self.row(MISSING, fetch=row)
        if window.device_library() if there else window.report['environment']['native'].get('native'):
            return self.row(HERE)
        known = tru_native.release_row(window.device_platform) if there else window.report.get('library')
        return self.row(MANUAL, known['source'] + '/releases' if known else '')

    def loader(self, remote: bool) -> dict:
        """ModLoader in the game folder the install goes into"""
        window = self.window
        code = 'found' if remote and window.installed else window.loader_code()
        if code in (None, 'found'):
            return self.row(UNKNOWN if code is None else HERE)
        if window.prefs['gui_offline']:
            return self.row(MANUAL, tru_find.MODLOADER_URL)
        return self.row(MISSING, fetch=tru_tools.loader_row())

    # ---------------------------------------------------------- what the rest of the window asks
    def left_out(self) -> list[str]:
        """tools the install cannot do without that are missing and not ticked"""
        there = self.window.prefs['gui_target'] == 'ssh' and (self.window.way.get() or self.window.default_way()) == 'device'
        return [code for code in NEEDED if self.missing(code, there) and not self.wanted(code)]

    def no_loader(self) -> bool:
        """the game will not show the DLC: ModLoader is missing and the install does not add it"""
        row = next((r for r in self.rows if r['code'] == 'loader'), None)
        return bool(row) and (row['state'] == MANUAL or (row['state'] == MISSING and not self.wanted('loader')))

    def picked(self) -> list[str]:
        """what "Install now" installs: ticked, missing, for this PC"""
        return [r['code'] for r in self.rows if r['state'] == MISSING and not r['remote'] and self.wanted(r['code'])]

    def coming(self) -> tuple[bool, float, bool]:
        """what Install itself brings: (any ticked tool, the MB to download, ModLoader among them)"""
        rows = [r for r in self.read() if r['state'] == MISSING and self.wanted(r['code'])]
        size = sum(r['fetch']['size'] for r in rows if not self.loaded(r))
        return bool(rows), size / 1e6, any(r['code'] == 'loader' for r in rows)

    # ---------------------------------------------------------- on the screen
    def refresh(self) -> None:
        """the rows in place: one short line when everything is there; else first what is missing with how much is to be downloaded, the
        button, and last what is there already"""
        window, tr = self.window, self.window.tr
        self.rows = self.read()
        widgets, shown = window.widgets, []
        open_rows = [r for r in self.rows if r['state'] in (MISSING, MANUAL)]
        if not open_rows:
            text = tr.get('Gui.Tools.AllHere', ', '.join(self.said(r) for r in self.rows)) if self.rows else tr.get('Gui.Checking')
            window.set_text('tools_line', '%s %s' % (TICK, text) if self.rows else text, 'Ok.TLabel' if self.rows else 'Muted.TLabel')
            window.arrange('tools', [widgets['tools_line']])
            return
        size = sum(r['fetch']['size'] for r in open_rows if r['state'] == MISSING and self.wanted(r['code']) and not self.loaded(r))
        window.set_text('tools_line', tr.get('Gui.Tools.Head', len(open_rows), window.number(size / 1e6)) if size else
                        tr.get('Gui.Tools.HeadNone', len(open_rows)), 'WarnText.TLabel')
        shown.append(widgets['tools_line'])
        for row in open_rows:
            shown += self.lines(row)
        if any(r['state'] == MISSING and not r['remote'] for r in self.rows):
            shown.append((widgets['tools_button'], dict(fill='none', anchor='w', pady=(6, 2))))
            window.set_text('tools_hint', tr.get('Gui.Tools.Hint'))
            shown.append(widgets['tools_hint'])
        rest = [r for r in self.rows if r not in open_rows]
        if rest:
            window.set_text('tools_here', '%s %s' % (TICK, tr.get('Gui.Tools.Here', ', '.join(self.said(r) for r in rest))), 'Ok.TLabel')
            shown.append((widgets['tools_here'], dict(pady=(4, 0))))
        window.arrange('tools', shown)

    @staticmethod
    def loaded(row: dict) -> bool:
        """ModLoader was downloaded before: it only has to go into the game folder"""
        return row['code'] == 'loader' and tru_modloader.cached()

    def offer(self, row: dict) -> str:
        """the text beside the tick of a missing tool: what the tick does"""
        tr, fetch_row = self.window.tr, row['fetch']
        name = '%s %s' % (self.name(row['code']), fetch_row['version'])
        size, source = self.window.number(fetch_row['size'] / 1e6), fetch_row['source']
        if not self.wanted(row['code']):
            return tr.get('Gui.Tools.Not', name, size, source)
        return tr.get('Gui.Tools.Loaded', name) if self.loaded(row) else tr.get('Gui.Tools.Missing', name, size, source)

    def said(self, row: dict) -> str:
        """a tool in the short form: 'ffmpeg 9.1', 'Steamless not needed'"""
        tr, name = self.window.tr, self.name(row['code'])
        if row['state'] == UNNEEDED:
            return tr.get('Gui.Tools.Unneeded', name)
        if row['state'] == UNKNOWN:
            return tr.get('Gui.Tools.AfterQuick', name, tr.get('Gui.Dev.QuickCheck'))
        return ('%s %s' % (name, row['detail'])).strip() if row['code'] == 'ffmpeg' and row['detail'] != FFMPEG_PAGE else name

    def lines(self, row: dict) -> list:
        """the widgets of one tool that is not there: the tick or a sign with its text, under it what it is for or what went wrong"""
        window, tr, code = self.window, self.window.tr, row['code']
        text, tick, note = ('tool_%s_%s' % (part, code) for part in ('text', 'tick', 'note'))
        why = tr.get('Gui.Tools.For.' + code)
        if row['state'] == MANUAL:
            window.set_text(text, '%s %s' % (CROSS, tr.get('Gui.Tools.Manual', self.name(code), row['detail']) if row['detail'] else
                                             tr.get('Gui.Tools.NoRelease', self.name(code))), 'WarnText.TLabel')
            window.set_text(note, why, 'Muted.TLabel')
            return [window.widgets[text], (window.widgets[note], dict(padx=(18, 0)))]
        window.set_text(tick, self.offer(row))
        if row['remote']:
            why = '%s %s' % (why, tr.get('Gui.Tools.OnDevice'))
        elif code == 'steamless' and window.prefs['gui_target'] == 'ssh':
            why = '%s %s' % (why, tr.get('Gui.Tools.ForDevice'))
        failed = self.errors.get(code) if not row['remote'] else None
        window.set_text(note, tr.get('Gui.Tools.Failed', failed) if failed else why, 'Bad.TLabel' if failed else 'Muted.TLabel')
        return [(window.widgets[tick], dict(fill='none')), (window.widgets[note], dict(padx=(22, 0)))]

    # ---------------------------------------------------------- the clicks
    def on_tick(self, code: str) -> None:
        """remembered; the estimate and the status follow"""
        window = self.window
        if code == 'native':
            window.on_library()
            return
        window.remember(gui_tools_off=','.join(c for c in CODES if c != 'native' and not self.wanted(c)))
        window.refresh()

    def install(self) -> None:
        """the ticked tools of this PC, one after the other; one that fails does not stop the others. Then a new check"""
        window, codes = self.window, self.picked()
        if window.busy:
            window.busy_message('tools')
            return
        if not codes or ('loader' in codes and not window.game_closed()):
            return
        game = str(Path(window.report['game'])) if window.report.get('game') else ''
        names = {code: self.name(code) for code in codes}
        self.progress = ''

        def work() -> Callable[[], str]:
            """off the window thread"""
            failed: dict[str, str] = {}
            for code in codes:
                try:
                    fetch(code, game, self.say)
                except PROBLEMS as exc:
                    failed[code] = str(exc)
                    window.write('%s: %s' % (names[code], exc))
            window.call_soon(lambda: self.after(codes, failed))
            bad = ', '.join(names[code] for code in codes if code in failed)
            return (lambda: window.tr.get('Gui.Tools.FailedEnd', bad)) if failed else (lambda: window.tr.get('Gui.Act.Ok'))
        if window.run_async(work, 'tools', 'tools_button'):
            window.pending_check = True                # end_run starts it

    def say(self, line: str) -> None:
        """a line for the log; how far a download is also stands above the buttons"""
        found = tru_run_steps.FETCH.search(line)
        self.progress = '%s: %s / %s MB' % found.groups() if found else ''
        self.window.write(line)

    def after(self, codes: list[str], failed: dict[str, str]) -> None:
        """what went wrong stands under its tool until it works"""
        self.progress = ''
        self.errors = {**{c: t for c, t in self.errors.items() if c not in codes}, **failed}
