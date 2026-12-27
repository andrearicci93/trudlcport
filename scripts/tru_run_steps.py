#!/usr/bin/env python3
"""The steps of one install run for the installer window (scripts/tru_setup_gui.py): which steps a run has, which one
runs, how long each took, how far the whole run is and what stopped it - read from the output lines of the run
(install_dlc.py, tru_setup.py build-copy, tru_remote.py, credits_convert.py). Standard library only, no window code: the
window asks for rows() / percent() / left() and shows them with its own texts (Gui.Step.<code>).

  run_steps(kind, ...)    the steps of "this" (install here), "pc_copy" (this PC builds, copies), "device" (builds itself)
  steps.feed(line)        one output line; True when it changed something
  steps.begin(code)       a step starts (the ones before it are done, left out ones "skipped"); never goes back
  steps.finish(ok)        the end: the running step done / failed, the open ones skipped after a good end
  reason(lines)           why a run stopped, from its last output lines (a code for the window's text, and the line)
  clock(seconds)          'mm:ss', from an hour on 'h:mm:ss' (every time the window shows)
"""
from __future__ import annotations

import re
import time
from typing import Callable

OPEN, RUNNING, DONE, FAILED, SKIPPED = 'open', 'running', 'done', 'failed', 'skipped'
# tools: the downloads of missing tools. They come where the installer needs them: here in the check before the install and at the start of
# the install (ModLoader), in the two other runs after the build has started. The step lasts from the first one to the next real step
# unpack: the files come out of the Xbox packages (tru_packages.py), like the tools here in the check
KINDS = {
    'this': ('check', 'tools', 'unpack', 'prepare', 'files', 'credits', 'final', 'verify'),
    'pc_copy': ('state', 'prepare', 'tools', 'unpack', 'files', 'credits', 'final', 'export', 'copy', 'finish'),
    'device': ('state', 'xbox', 'send', 'prepare', 'tools', 'unpack', 'files', 'credits', 'final', 'finish'),
}
# seconds of the short steps for the share of the whole run (a player's run 2026-12-21: 942 s; the build's own parts
# come from the estimate). They only weigh the progress bar and the time left
SECONDS = dict(check=8, prepare=5, final=6, verify=8, state=10, export=20, finish=75, xbox=60, send=30, unpack=20)
CREDITS_S = 49                                        # both end credits (credits_convert.py, measured 2026-12-24)
STARTS = (('[1/5]', 'state'), ('[2/5]', 'prepare'), ('[3/5]', 'export'), ('[4/5]', 'copy'), ('[5/5]', 'finish'),
          ('the Xbox files of this PC ->', 'xbox'), ('device: the installer (', 'send'),
          ('device: install.sh', 'prepare'), ('device: setup check', 'finish'), ('Processing ', 'files'),
          ('End credits: making', 'credits'),
          ('Installed: ', 'final'), ('Final check of the installed files', 'final'), ('Installed build ', 'verify'),
          ('Unpacking the Xbox packages', 'unpack'))
FILES = re.compile(r'(\d+)/(\d+) files\s+(\d+)% of the work')
COPY = re.compile(r'sent (\d+) MB of (\d+) MB(?:, ([\d.]+) MB/s)?')
TOOLS = re.compile(r'(?:ffmpeg|Steamless) \S+: https?://|The release has it ready: |ModLoader \S+ from |Downloading ')     # a tool comes
LOADER_IN = re.compile(r'ModLoader: (?:\S+ installed \(|there already)')     # in a run on this PC the last tool
UNPACK = re.compile(r'Unpacking: (\d+) of (\d+) MB')
LOAD_MB_S = 8                                         # for the time a download of tools is given in the bar
FETCH = re.compile(r'Downloading (\S+ \S+): (\d+) of (\d+) MB')
THERE = re.compile(r'(\d+) of (\d+) files already on the device')
CREDITS_FAILED = re.compile(r'NOTE: credits_DLC(\d)\.bik is missing|End credits not made:|End credits: ffmpeg not found')
NOTHING = 'an install has nothing to do'              # install_dlc.NOTHING_TO_DO: the last line of a check of the same build
PREFIX = re.compile(r'^\s*(?:device:\s{0,3}(?=\S)(?!the installer|install\.sh|setup check))?\s*')
# the reasons a run stops for that the window says in the player's language (Gui.Reason.<code>); the first hit counts
REASONS = (('unlock', re.compile(r'still locked by Steam')),
           ('update', re.compile(r'title update\) is neither on this PC')),
           ('kit', re.compile(r'build plan docs|kit manifest|No manifest\.json|kits of format|This kit needs a newer|made with another docs/data', re.I)),
           ('modules', re.compile(r'Missing module|does not load', re.I)),
           ('ffmpeg', re.compile(r'needs ffmpeg|no ffmpeg|xma decoder', re.I)),
           ('package', re.compile(r'(?:is (?:cut off|damaged|a prototype)|cannot be unpacked) \(')),
           ('dlc', re.compile(r'pack1[01]\.000.*not found', re.I)),
           ('space', re.compile(r'No space left|not enough (?:free )?space|WinError 112', re.I)),
           ('access', re.compile(r'Permission denied|Access is denied|WinError 5\b|WinError 32\b', re.I)),
           ('network', re.compile(r'ssh connection|Connection (?:reset|closed|refused|timed out)|no byte moved', re.I)),
           ('exe', re.compile(r'tru\.exe', re.I)))
NOTE_LINES = 60                                       # so many last lines are looked at for the reason


def clock(seconds: float) -> str:
    """'mm:ss', from an hour on 'h:mm:ss' (whole seconds, never negative)"""
    whole = max(0, int(round(seconds)))
    if whole >= 3600:
        return '%d:%02d:%02d' % (whole // 3600, whole // 60 % 60, whole % 60)
    return '%02d:%02d' % (whole // 60, whole % 60)


def step_seconds(kind: str, build_s: float = 0, copy_s: float = 0, load_mb: float = 0) -> dict[str, float]:
    """the estimated seconds of every step of a run: build_s = the build estimate, copy_s = the copy to the device, load_mb = the
    downloads of tools"""
    out = {code: float(SECONDS.get(code, 0)) for code in KINDS[kind]}
    out['tools'] = 2 + load_mb / LOAD_MB_S
    out['files'] = build_s or 600                      # the DLC files, the language files among them
    if 'credits' in out:
        out['credits'] = CREDITS_S
    if 'copy' in out:
        out['copy'] = copy_s or 270
    if kind == 'device' and copy_s:
        out['xbox'] = copy_s
    return out


def run_steps(kind: str, build_s: float = 0, copy_s: float = 0, leave_out: tuple[str, ...] = (),
              now: Callable[[], float] = time.monotonic, load_mb: float = 0) -> 'RunSteps':
    """the steps of a run without the ones that do not apply (credits off, Xbox files there, no tool to download)"""
    seconds = step_seconds(kind, build_s, copy_s, load_mb)
    return RunSteps(kind, [(code, seconds[code]) for code in KINDS[kind] if code not in leave_out], now)


class RunSteps:
    """the state of one run's steps; times are taken when a step starts and ends"""

    def __init__(self, kind: str, steps: list[tuple[str, float]], now: Callable[[], float] = time.monotonic) -> None:
        """every step open; the run starts now"""
        self.kind = kind
        self.now = now
        self.start = now()
        self.seconds: float | None = None              # the whole run, set by finish
        self.ok: bool | None = None
        self.steps = [dict(code=code, state=OPEN, expected=max(1.0, expected), start=None, seconds=None)
                      for code, expected in steps]
        self.current = -1
        self.part: dict = {}                           # what the running step says about itself (files, copy, credits)
        self.best = 0                                  # the bar never goes back
        self.checking = False                          # the check before an install here runs
        self.no_credits: set[int] = set()              # the DLC numbers without end credits at the end

    # ---------------------------------------------------------- what happens
    def begin(self, code: str) -> bool:
        """the window starts the step code (a new program); False when it is not in this run or not after the running one"""
        self.checking = code == 'check'
        if code == 'tools' and self.running() == 'unpack':     # the check unpacked: the tool that comes now belongs to the next step
            return self._begin('prepare')
        return self._begin(code)

    def _begin(self, code: str) -> bool:
        """the step code starts. The lines of the check can only start the downloads and the unpacking, not a step of the build"""
        if self.checking and code not in ('check', 'tools', 'unpack'):
            self.part = {}
            return False
        index = next((i for i, step in enumerate(self.steps) if step['code'] == code), None)
        if index is None or index <= self.current or self.ok is not None:
            return False
        self._end_current(DONE)
        for step in self.steps[self.current + 1:index]:
            step['state'] = SKIPPED
        self.steps[index].update(state=RUNNING, start=self.now())
        self.current, self.part = index, {}
        return True

    def _end_current(self, state: str) -> None:
        """the running step ends (one that failed on the way - the credits - keeps that)"""
        if self.current < 0:
            return
        step = self.steps[self.current]
        if step['state'] == RUNNING:
            step['state'] = state
        step['seconds'] = self.now() - step['start']

    def finish(self, ok: bool) -> None:
        """the run ended"""
        if self.ok is not None:
            return
        self._end_current(DONE if ok else FAILED)
        for step in self.steps:
            if ok and step['state'] == OPEN:
                step['state'] = SKIPPED
        self.ok, self.seconds = ok, self.now() - self.start

    def feed(self, line: str) -> bool:
        """one output line of the run: the next step, how far the running one is, a failed credits movie"""
        text = PREFIX.sub('', line, count=1)
        if not text:
            return False
        moved = self._begin('tools') if TOOLS.match(text) else self._begin('prepare') if LOADER_IN.match(text) else False
        part = self._part(text)
        if part:
            self.part = part
        if part or moved:
            return True
        failed = CREDITS_FAILED.search(text)
        if failed:
            self.no_credits |= {int(failed.group(1))} if failed.group(1) else {1, 2}
            for step in self.steps:
                if step['code'] == 'credits':
                    step['state'] = FAILED
            return True
        code = next((code for start, code in STARTS if text.startswith(start)), None)
        return code is not None and self._begin(code)

    def _part(self, text: str) -> dict | None:
        """how far the running step is, from a line that belongs to it"""
        running = self.steps[self.current]['code'] if self.current >= 0 else ''
        found = FILES.search(text)
        if found and running == 'files':
            return dict(kind='files', done=int(found.group(1)), total=int(found.group(2)), share=int(found.group(3)) / 100)
        found = COPY.search(text)
        if found and running in ('copy', 'xbox', 'send'):
            done, total = int(found.group(1)), int(found.group(2))
            return dict(kind='copy', done=done, total=total, mb_s=float(found.group(3) or 0), share=done / max(1, total))
        found = UNPACK.search(text)
        if found and running == 'unpack':
            done, total = int(found.group(1)), int(found.group(2))
            return dict(kind='unpack', done=done, total=total, share=done / max(1, total))
        found = FETCH.search(text)                     # a tool the install downloads (tru_tools.progress_line)
        if found:
            return dict(kind='fetch', name=found.group(1), done=int(found.group(2)), total=int(found.group(3)))
        found = THERE.search(text)
        if found and running in ('copy', 'xbox', 'send'):
            return dict(kind='there', done=int(found.group(1)), total=int(found.group(2)))
        return None

    # ---------------------------------------------------------- what the window shows
    def rows(self) -> list[dict]:
        """code, state and seconds (None = not started) of every step; the running one counts"""
        out = []
        for step in self.steps:
            seconds = step['seconds']
            if step['state'] == RUNNING:
                seconds = self.now() - step['start']
            out.append(dict(code=step['code'], state=step['state'], seconds=seconds))
        return out

    def running(self) -> str:
        """the code of the running step, else of the one the run stopped in ('' before the first)"""
        return self.steps[self.current]['code'] if self.current >= 0 else ''

    def elapsed(self) -> float:
        """seconds of the whole run (so far)"""
        return self.seconds if self.seconds is not None else self.now() - self.start

    def _share(self) -> float:
        """0..1 of the running step: as its lines say, else its time against the expected one (at most 0.95)"""
        if self.current < 0:
            return 0.0
        if 'share' in self.part:
            return min(1.0, self.part['share'])
        step = self.steps[self.current]
        return min(0.95, (self.now() - step['start']) / step['expected'])

    def percent(self) -> int:
        """of the whole run, weighted by the expected seconds of its steps; never goes back"""
        if self.ok:
            return 100
        steps = [step for step in self.steps if step['state'] != SKIPPED]
        done = sum(step['expected'] for index, step in enumerate(self.steps)
                   if index < self.current and step['state'] != SKIPPED)
        if self.current >= 0:
            done += self.steps[self.current]['expected'] * self._share()
        self.best = max(self.best, min(99, int(100 * done / sum(step['expected'] for step in steps))))
        return self.best

    def left(self) -> float | None:
        """estimated seconds to the end: the rest of the running step (from its own progress once it is some way in)
        and the expected seconds of the open ones; None before the first step and after the end"""
        if self.current < 0 or self.ok is not None:
            return None
        step = self.steps[self.current]
        elapsed, share = self.now() - step['start'], self._share()
        rest = max(0.0, step['expected'] - elapsed)
        if 'share' in self.part and share >= 0.1:
            rest = elapsed * (1 - share) / share
        return rest + sum(s['expected'] for s in self.steps[self.current + 1:] if s['state'] == OPEN)

    def failed_credits(self) -> list[int]:
        """the DLC numbers whose end credits were not built although the run went on"""
        return sorted(self.no_credits)


def reason(output: list[str]) -> tuple[str, str]:
    """why a run stopped, from its last output lines (NOTE_LINES): (code of REASONS or '', the line that says it): the
    lines under PROBLEMS first, else the last line that names a known reason, else the last line of the program"""
    lines = [PREFIX.sub('', line, count=1).rstrip() for line in output[-NOTE_LINES:]]
    lines = [text for text in lines if text and not re.match(r'(> |\+ |Log|=+$)', text)]
    start = next((i for i in range(len(lines) - 1, -1, -1) if lines[i].startswith('PROBLEMS')), None)
    candidates = lines[start + 1:start + 4] if start is not None else list(reversed(lines[-12:]))
    for text in candidates:
        code = next((code for code, pattern in REASONS if pattern.search(text)), '')
        if code:
            return code, text
    return '', candidates[0] if candidates else ''
