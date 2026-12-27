#!/usr/bin/env python3
"""Guided install (install_dlc.py --wizard): the same steps on Windows, Linux and the Steam Deck.

  1. Python and the pinned modules      5. checks: game running (closed only after a question; --yes keeps it
                                           running and stops), ModLoader, tru.exe, ffmpeg with XMA, free space,
                                           the native library (tru_native.py)
  2. the game (Steam / GOG libraries)  6. extras, when the release offers some: what they do, defaults, cheats only when asked
  3. what to do (install / verify /    7. install_dlc.py --check-inputs, the install, --verify; the install record
     extras / restore)                    is written by install_dlc.py, and --restore undoes it
  4. the Xbox DLC folder and the kit
Every step runs install_dlc.py as a process with the options a player could type, so the wizard holds no install logic
of its own; it only finds, asks and explains. Every question has a flag (--game, --dlc, --kit, --extra, --action ...)
and --yes takes the default answer, so the wizard also runs unattended (tests, Steam Deck Game Mode scripts).

  python -I scripts/install_dlc.py --wizard [--game G] [--dlc D] [--kit K] [--action install|check|verify|extras|restore]
         [--extra ID] [--no-extra ID] [--allow-cheats] [--extras-dir DIR] [--jobs N] [--no-credits] [--ffmpeg F] [--yes]
         [--fetch-tools] [--offline] [--native-library ask|get|skip]
Missing tools (ffmpeg, Steamless, ModLoader, the native library): one table, one question; --yes downloads only together with --fetch-tools.
  python -I scripts/tru_wizard.py --selftest      end to end on a synthetic game, DLC, kit and extra (no game data)
"""
import argparse, json, os, subprocess, sys, textwrap

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tru_find as F  # noqa: E402
import tru_native  # noqa: E402

INSTALLER = os.path.join(HERE, 'install_dlc.py')
RECORD = 'trudlcport_install.json'
FREE_GB = 6


class Stop(Exception):
    pass


class Ui:
    """text questions; with yes=True every question takes its default (unattended)"""
    def __init__(self, yes=False, out=print, inp=input):
        self.yes, self.out, self.inp = yes, out, inp
        self.n = 0
        self.closed = False         # no more input (EOF): a question that is asked again until it is answered must stop

    def step(self, title):
        self.n += 1; self.out('\n== %d. %s' % (self.n, title))

    def say(self, text, indent='   '):
        for para in str(text).split('\n'):
            self.out(textwrap.fill(para, 100, initial_indent=indent, subsequent_indent=indent) if para else '')

    def ask(self, question, default=''):
        if self.yes:
            self.out('   %s [%s] -> %s (--yes)' % (question, default, default)); return default
        try: a = self.inp('   %s [%s]: ' % (question, default)).strip()
        except EOFError: a = ''; self.closed = True
        if len(a) > 1 and a[0] == a[-1] and a[0] in '"\'': a = a[1:-1].strip()      # "Copy as path" of the Explorer, a folder dragged into the window
        return a or default

    def yesno(self, question, default=True):
        return self.ask(question + ' (y/n)', 'y' if default else 'n').lower().startswith('y')

    def pick(self, question, options, default=1):
        """options: list of labels; returns the 0-based index, or None for 'other'"""
        for i, o in enumerate(options, 1): self.out('   %d) %s' % (i, o))
        while True:
            a = self.ask(question + ' (number, or a path)', str(default))
            if a.isdigit() and 1 <= int(a) <= len(options): return int(a) - 1
            return a


def run(args, ui, label):
    """install_dlc.py as a process, output shown live; returns the exit code"""
    cmd = [sys.executable, '-u', '-I', INSTALLER] + args
    ui.out('   > install_dlc.py %s' % ' '.join(('"%s"' % c if ' ' in c else c) for c in cmd[4:]))
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace')
    for ln in p.stdout: ui.out('   | ' + ln.rstrip())
    rc = p.wait()
    ui.say('%s: %s' % (label, 'OK' if rc == 0 else 'FAILED (exit %d)' % rc))
    return rc


def choose_game(a, ui):
    if a.game:
        if not F.is_game(a.game): raise Stop('Not a Tomb Raider: Underworld folder (tru.exe, bigfile.000, patch.000): %s' % a.game)
        return a.game
    found = F.games()
    if not found: ui.say('No Steam or GOG install found automatically.')
    labels = ['[%s] %s%s' % (g['store'], g['path'], ' (Proton)' if g['proton_prefix'] else '') for g in found]
    while True:
        r = ui.pick('Game folder', labels) if labels else ui.ask('Path of the game folder (with tru.exe)', '')
        g = found[r]['path'] if isinstance(r, int) else r
        if F.is_game(g): return g
        if ui.yes or not g: raise Stop('No game folder chosen (pass --game)')
        ui.say('That folder has no tru.exe / bigfile.000 / patch.000; try again.')


def choose_kit(a, ui):
    if a.kit: return a.kit
    import install_dlc
    if install_dlc.is_plan(install_dlc.PLAN): return install_dlc.PLAN      # the repository's build plan: no kit needed
    ks = F.kits()
    r = ui.pick('Kit folder (manifest.json + patches/)', ks) if ks else ui.ask('Path of the kit folder (manifest.json + patches/)', '')
    k = ks[r] if isinstance(r, int) else r
    if not k or not os.path.isfile(os.path.join(k, 'manifest.json')): raise Stop('No kit (folder with manifest.json) chosen: pass --kit')
    return k


def packed_files(d, found, game=None):
    """the Xbox files that are still in their packages go into found (the package as their path): ({name: text}, [notes]). The notes: what
    the install takes out and where to, and the packages that cannot be used with the reason"""
    import install_dlc, tru_packages as P
    roots = install_dlc.content_roots()
    for n, path in P.ready(d, None, game, F.DLC_FILES, roots).items(): found.setdefault(n, path)
    packages = P.search(P.package_folders(d, None, roots), [n for n in F.DLC_FILES if n not in found])
    texts = {n: 'in the Xbox package %s (%.0f MB)' % (s.path, s.files[n].size / 1e6) for n, s in packages.take.items()}
    found.update({n: s.path for n, s in packages.take.items()}); notes = ['NOTE: ' + P.bad_text(s) for s in packages.bad]
    if packages.take:
        places = P.places(d, game); place = P.room(places, packages.bytes())
        notes.append('The install takes the files out of the packages: %.1f GB into %s. The packages stay as they are.' % (packages.bytes() / 1e9, place)
                     if place else P.no_room(places, packages.bytes()))
    return texts, notes


def choose_dlc(a, ui, game=None):
    """(folder, {name: path}) with the Xbox files the install needs, unpacked or in their packages; asks again until they are there"""
    import install_dlc
    need = ['pack10.000'] + ([] if a.dlc1_only else ['pack11.000'])
    if not a.kit and install_dlc.is_plan(install_dlc.PLAN): need.append('TitleUpdate.000')     # a kit can do without it
    while True:
        d = a.dlc or ui.ask('Folder with the Xbox 360 files (paste its path; folders below it are searched too), q = quit', '')
        if not a.dlc and d.lower() == 'q': raise Stop('Nothing was changed')
        found = F.dlc_files(d)
        if d and os.path.isdir(d):
            packed, notes = packed_files(d, found, game)
            for n in F.DLC_FILES: ui.out('   %-17s %s' % (n, packed.get(n) or (
                ('%s (%.0f MB)' % (found[n], os.path.getsize(found[n]) / 1e6)) if n in found else '- ' + F.DLC_ROLE[n])))
            for note in notes: ui.say(note)
        miss = [n for n in need if n not in found]
        if not miss: return d, found
        why = ('Not found in %s: %s' % (d, ', '.join(miss)) if d and os.path.isdir(d) else 'This folder does not exist: %s' % d if d
               else 'The folder with %s is needed' % ', '.join(need))
        if a.dlc or ui.yes or ui.closed: raise Stop(why)
        ui.say(why + '. Try again.')


def builds_audio(man):
    """the install converts sounds: ffmpeg with the XMA decoder is needed"""
    return any('audio' in f.get('aux', ()) for f in (man or {}).get('files', ()))


def running_game(ui, g):
    """the 'game running' line (process list of tru_setup.py); True when tru.exe runs from the game folder g"""
    try:
        import tru_setup
    except ImportError as e:
        ui.say('Game running: cannot check (%s). Close the game before installing.' % e)
        return False
    procs = [p for p in tru_setup.list_processes(game=g) if p.under_game]
    if not procs:
        ui.say('Game running: no')
        return False
    for p in procs:
        ui.say('Game running: YES, PID %d (%s): its tru.exe cannot be replaced while it runs' % (p.pid, p.path))
    return True


def close_game(ui, g):
    """offer to close the game running from g (tru_setup.close_process: the window is asked to close, forcing only
    after a second question); --yes answers no. True when it no longer runs"""
    import tru_setup
    en = tru_setup.Texts('en')
    for p in [p for p in tru_setup.list_processes(game=g) if p.under_game]:
        try:
            state = tru_setup.close_process(p, tru_setup.ProcessGuard(), lambda key: ui.yesno(en.get(key), False))
        except tru_setup.RefusedError as e:
            ui.say('Not closed: %s' % e)
            return False
        ui.say('PID %d: %s' % (p.pid, state))
        if state not in ('closed', 'killed'):
            return False
    return True


def stop_if_running(ui, g):
    """Stop before a step that writes while the game runs from g (unless the player lets the wizard close it)"""
    if running_game(ui, g) and not close_game(ui, g):
        raise Stop('The game is running from %s: close it, then start again (nothing was changed)' % g)


def missing_rows(a, g, man=None, rec=None, pack11=None):
    """the downloads this run would need (tru_tools rows): ffmpeg when the install converts audio and none here fits, Steamless when
    the game folder has only the Steam tru.exe, ModLoader when the game folder has none, the
    native library (tru_native.py) when none works here and a release has it"""
    import tru_modloader, tru_tools as T
    rows = []
    if builds_audio(man) and not a.ffmpeg and not F.ffmpeg()[2]:
        tool = T.tool_for(T.FFMPEG)
        if tool: rows.append(T.tool_row(tool))
    x = (man or {}).get('exe')
    if x and not a.no_exe:
        way = unlock_plan(g, x, rec, pack11, True)
        if way and way['fetch']: rows.append(way['fetch'])
    if not F.modloader(g)[0] and not tru_modloader.cached(): rows.append(T.loader_row())
    library = tru_native.row() if a.native_library != 'skip' else None
    return rows + ([library] if library else [])


def unlock_plan(g, x, rec, pack11, fetch):
    """tru_tools.unlock_way when only Steamless opens the way to the kit exe x (install_dlc.unlocked_way), else None"""
    import install_dlc, tru_tools as T
    if install_dlc.exe_way(g, x, rec, run=False, say=lambda s: None, pack11=pack11)['kind']: return None
    if install_dlc.exe_plan(x, pack11)['code'] or T.steam_original(g) is None: return None
    return T.unlock_way(fetch)


def ask_download(a, ui, rows):
    """one question for all missing tools: a.fetch = they may be downloaded. --offline: never; --fetch-tools: yes; --yes alone
    does not download"""
    import tru_tools as T
    a.fetch = False
    if not rows: return
    ui.say('Missing here, a download can bring it (fixed releases, checked by SHA-256):')
    for ln in T.table(rows): ui.out('   ' + ln)
    if a.offline: ui.say('-> --offline: not downloaded')
    elif a.fetch_tools: a.fetch = True; ui.say('-> --fetch-tools: downloaded by the install')
    elif ui.yes: ui.say('-> not downloaded: --yes alone does not download, add --fetch-tools')
    else: a.fetch = ui.yesno('Download them?', True)


def space_needed(a, g):
    """GB the install should find free: less than FREE_GB for an update of the installed port (tru_setup.space_needed)"""
    from pathlib import Path
    import tru_setup
    return tru_setup.space_needed(Path(g), Path(a.kit) if a.kit else tru_setup.default_kit())


def checks(a, ui, g, man, writes=True):
    """environment checks before the install; returns False when something blocks (a running game only when the
    step writes)"""
    ok = True
    if running_game(ui, g) and writes and not close_game(ui, g):
        ui.say('-> close the game, then start again'); ok = False
    have, why = F.modloader(g)
    ui.say('ModLoader: %s' % why)
    if not have: ui.say('-> ' + ('the install adds it' if '--modloader' in common(a) else F.hint('modloader')))
    h, state = F.exe_state(g)
    ui.say('tru.exe: %s (md5 %s)' % (state, h))
    free = F.free_gb(g)
    if free is not None:
        need = FREE_GB if free >= FREE_GB else space_needed(a, g)
        ui.say('Free space on the game drive: %.1f GB%s' % (free, '' if free >= need else '  (LOW: about %g GB are needed)' % need))
    ff, ver, xma = F.ffmpeg(a.ffmpeg)
    need = builds_audio(man)
    ui.say('ffmpeg: %s%s' % ('%s (%s), XMA decoder %s' % (ff, ver.split(' Copyright')[0], 'yes' if xma else 'NO') if ff else 'not found',
                             '' if need else '  (not needed here)'))
    if need and not xma:
        import tru_tools
        if a.fetch and not a.ffmpeg and tru_tools.tool_for(tru_tools.FFMPEG): ui.say('-> downloaded by the install')
        else: ui.say('-> ' + F.hint('ffmpeg')); ok = False
    return ok


def kit_manifest(kit):
    """the kit's manifest.json (install_dlc.read_manifest: missing or unreadable = a clear stop, no traceback)"""
    sys.path.insert(0, HERE)
    import install_dlc
    try:
        return install_dlc.read_manifest(kit)
    except SystemExit as e:
        raise Stop(str(e))


def exe_way_ok(a, ui, g, man, rec, pack11=None):
    """the way to the kit's tru.exe, decided before the build like install_dlc.py does it (only planned here);
    False when there is none and --no-exe is not set (the install would stop before its build anyway); pack11 = the
    player's pack11.000 (None with --dlc1-only without it: the port's tru.exe takes a few values from it)"""
    x = man.get('exe')
    if not x: return True
    sys.path.insert(0, HERE)
    import install_dlc
    way = install_dlc.exe_way(g, x, rec, run=False, say=lambda s: None, pack11=pack11)
    if way['kind']:
        ui.say('Way to the port\'s tru.exe: %s' % way_text(way)); return True
    if a.no_exe:
        ui.say('Way to the port\'s tru.exe: none here; --no-exe: tru.exe stays as it is, only the DLC files are installed')
        return True
    if unlock_plan(g, x, rec, pack11, a.fetch):
        ui.say('Way to the port\'s tru.exe: the install unlocks a copy of the Steam tru.exe with Steamless'); return True
    ui.say('Way to the port\'s tru.exe: none here.\n-> %s\n-> Or start again with --no-exe: only the DLC files are installed, tru.exe '
           'stays as it is.' % way['problem'])
    return False


def way_text(way):
    """one line for a found exe way (install_dlc.exe_way)"""
    info = way['info'] or {}
    return dict(same='tru.exe is it already', source='made from the Steamless output %s' % way.get('file'),
                gog='made from the GOG exe %s (no Steamless needed)' % way.get('file'),
                migrate='migration of %s in %d step(s)' % (info.get('source'), len(info.get('steps', []))))[way['kind']]


def offered_extras(a, rec=None):
    """the extras to show: those this release offers, the installed ones and those named with --extra"""
    sys.path.insert(0, HERE)
    import tru_extras as X
    return X.offered(X.load(a.extras_manifests or X.EXTRAS), a.extras_manifests, set((rec or {}).get('extras', {})) | set(a.extra))


def has_extras(a, rec=None):
    try: return bool(offered_extras(a, rec))
    except Exception: return True                               # choose_extras says what is wrong


def choose_extras(a, ui, start=None, rec=None):
    """(rows, ids switched on) after showing the extras; start = the ids on at first (default: the "default": "on" ones),
    then --extra / --no-extra apply"""
    sys.path.insert(0, HERE)
    import tru_extras as X
    try:
        ex = offered_extras(a, rec)
    except Exception as e:
        ui.say('Extras not available (%s): the DLC installs without them.' % e); return [], set(start or ())
    rows = [r for r in X.rows(ex, None, None, a.extras_dir) if r['category'] != 'cheat' or a.allow_cheats]
    on = {r['id'] for r in rows if r['default'] == 'on'} if start is None else set(start)
    on = (on | set(a.extra)) - set(a.no_extra)
    while True:
        for i, r in enumerate(rows, 1):
            ui.out('   %2d) [%s] %-30s %-11s %s' % (i, 'x' if r['id'] in on else ' ', r['title'], r['category'], r['available']))
            ui.say(r['description'] + ' By %s.' % r['authors'], '          ')
        if not a.allow_cheats: ui.say('Cheat extras are hidden (start with --allow-cheats to see them).')
        r = ui.ask('Numbers to switch on / off (e.g. "2 5"), Enter to go on', '')
        if not r: break
        for t in r.replace(',', ' ').split():
            if t.isdigit() and 1 <= int(t) <= len(rows): on ^= {rows[int(t) - 1]['id']}
    return rows, on


def common(a):
    o = []
    for k in ('extras_dir', 'extras_manifests'):
        if getattr(a, k): o += ['--' + k.replace('_', '-'), getattr(a, k)]
    if a.allow_cheats: o.append('--allow-cheats')
    if a.offline: return o + ['--offline']
    import tru_modloader
    if a.fetch or tru_modloader.cached(): o.append('--modloader')      # ModLoader comes along where it is missing
    if a.native_library != 'ask': o += ['--native-library', a.native_library]
    return o + (['--fetch-tools'] if a.fetch else [])


def same_build_again(ui, g, build):
    """the kit's build is installed already: verify it; intact -> ask whether to install it again (default no).
    True = go on with the install (--reinstall), False = nothing to do"""
    ui.say('Build %s is already installed in %s.' % (build, g))
    if run(['--game', g, '--verify'], ui, 'Verify the installed files'):
        ui.say('-> some installed files differ: installing again repairs them')
        return True
    if ui.yesno('Already installed, same version, every file intact. Install it again anyway?', False): return True
    ui.say('Nothing to do: build %s stays as it is.' % build)
    return False


def credits_missing(g, dlc, dlc1_only):
    """an end credits movie is not there and can be made now"""
    import credits_convert as C
    return any(what in (C.MAKE, C.STAND_IN) for _, what, _ in C.plan(g, dlc, ('1',) if dlc1_only else ('1', '2')))


def wizard(a, ui):
    ui.out('Tomb Raider: Underworld - Xbox 360 DLC port, guided install')
    ui.step('Python')
    st = F.python_state()
    ui.say('Python %s (%s)' % (st['python'], st['executable']))
    miss = [m for m, (have, want) in st['modules'].items() if not have]
    for m, (have, want) in st['modules'].items(): ui.say('%-8s %s%s' % (m, have or 'MISSING', '' if have == want else ' (pinned %s)' % want))
    if miss: raise Stop('Missing modules %s: start the installer with install.bat (Windows) or install.sh (Linux / Steam Deck), '
                        'which sets them up, or run: python -m pip install --require-hashes -r scripts/requirements-installer.txt' % ', '.join(miss))
    ui.step('Game')
    g = choose_game(a, ui)
    rec = json.load(open(os.path.join(g, RECORD))) if os.path.isfile(os.path.join(g, RECORD)) else None
    ui.say('%s\ntru.exe: %s' % (g, F.exe_state(g, rec)[1]))
    ui.step('What to do')
    acts = ['install', 'check', 'verify', 'extras', 'restore', 'quit']
    texts = ['install (or install again)', 'check only (writes nothing)', 'verify the installed files',
             'add / remove extras', 'restore (undo the install)', 'quit']
    if not has_extras(a, rec) and a.action != 'extras': del texts[acts.index('extras')]; acts.remove('extras')
    if rec:
        ui.say('Installed: build %s%s' % (rec.get('build'), ', extras: %s' % ', '.join(sorted(rec['extras'])) if rec.get('extras') else ''))
    if a.action: act = a.action
    elif ui.yes: act = 'verify' if rec else 'install'
    else:
        r = ui.pick('Action', texts, 3 if rec else 1)
        act = acts[r] if isinstance(r, int) else r
    if act not in acts: raise Stop('Unknown action %r' % act)
    ui.say('-> %s' % act)
    if act == 'quit': return 0
    if act == 'verify': return run(['--game', g, '--verify'], ui, 'Verify')
    if act == 'restore':
        if not rec: raise Stop('Nothing to restore: no install record in %s' % g)
        if not ui.yesno('Undo the install (old mods/ and tru.exe back, extras out; nothing is deleted)?', True): return 0
        stop_if_running(ui, g)
        return run(['--game', g, '--restore'], ui, 'Restore')
    if act == 'extras':
        if not rec: raise Stop('Install the DLC first (no install record in %s)' % g)
        ui.step('Extras')
        installed = set(rec.get('extras', {}))
        if not has_extras(a, rec): ui.say('This release has no extras.'); return 0
        rows, on = choose_extras(a, ui, installed, rec)
        args = sum((['--extra', i] for i in sorted(on - installed)), []) + sum((['--no-extra', i] for i in sorted(installed - on)), [])
        if not args: ui.say('Nothing to change.'); return 0
        stop_if_running(ui, g)
        ask_download(a, ui, missing_rows(a, g) if on - installed else [])
        return run(['--game', g, '--extras-only'] + args + common(a) + (['--dlc', a.dlc] if a.dlc else []), ui, 'Extras')
    ui.step('Xbox 360 DLC files')
    dlc, found = choose_dlc(a, ui, g)
    kit = choose_kit(a, ui)
    man = kit_manifest(kit)
    ui.say('Build: %s, %d files%s' % (man.get('build'), len(man.get('files', [])), ' (kit: %s)' % kit if a.kit else ''))
    ui.step('Checks')
    ask_download(a, ui, missing_rows(a, g, man, rec, found.get('pack11.000')))
    if not checks(a, ui, g, man, writes=act != 'check'): raise Stop('Fix the problems above, then start again')
    if not exe_way_ok(a, ui, g, man, rec, found.get('pack11.000')): raise Stop('No way to the port\'s tru.exe (above); nothing was built or changed')
    rows, on = [], set()
    if has_extras(a):
        ui.step('Extras')
        rows, on = choose_extras(a, ui)
    xo = []
    for r in rows:
        if r['id'] in on and r['default'] != 'on': xo += ['--extra', r['id']]
        if r['id'] not in on and r['default'] == 'on': xo += ['--no-extra', r['id']]
    ui.step('Check, install, verify')
    base = ['--game', g, '--dlc', dlc, '--kit', kit] + (['--jobs', str(a.jobs)] if a.jobs else []) + xo + common(a)
    if a.ffmpeg: base += ['--ffmpeg', a.ffmpeg]
    if a.no_credits: base.append('--no-credits')
    if a.dlc1_only: base.append('--dlc1-only')
    if a.no_exe: base.append('--no-exe')
    import install_dlc
    if act == 'install' and install_dlc.record_is_kit(g, rec, man):
        if not same_build_again(ui, g, install_dlc.build_text(rec)):
            return 0 if a.no_credits or not credits_missing(g, dlc, a.dlc1_only) else run(base, ui, 'End credits')
        base.append('--reinstall')
    # before an install only the inputs: the build is made beside mods/ and goes live only when every file is right, so a full
    # --check would build everything twice
    if run(base + ['--check' if act == 'check' else '--check-inputs'], ui, 'Check (nothing written)'): raise Stop('The check found problems (listed above); nothing was changed')
    if act == 'check': return 0
    if not ui.yesno('Install into %s now (the old mods/ and tru.exe are kept)?' % g, True): return 0
    if run(base, ui, 'Install'): raise Stop('The install failed (see above)')
    rc = run(['--game', g, '--verify'], ui, 'Verify')
    ui.say('\nDone. Start the game from Steam / GOG as usual. To undo: run the installer again and choose "restore", or\n'
           '  python install_dlc.py --game "%s" --restore' % g)
    return rc


def parser():
    ap = argparse.ArgumentParser(prog='install_dlc.py --wizard', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--game'); ap.add_argument('--dlc'); ap.add_argument('--kit')
    ap.add_argument('--action', choices=('install', 'check', 'verify', 'extras', 'restore', 'quit'))
    ap.add_argument('--extra', action='append', default=[]); ap.add_argument('--no-extra', action='append', default=[])
    ap.add_argument('--allow-cheats', action='store_true'); ap.add_argument('--extras-dir'); ap.add_argument('--offline', action='store_true', help='never download')
    ap.add_argument('--fetch-tools', action='store_true', help='download missing tools (ffmpeg, Steamless, ModLoader) without the question; '
                    'with --yes nothing is downloaded without it')
    ap.add_argument('--extras-manifests', help=argparse.SUPPRESS)
    ap.add_argument('--jobs', type=int, default=0); ap.add_argument('--no-credits', action='store_true')
    ap.add_argument('--credits', action='store_true', help=argparse.SUPPRESS)   # what every install does
    ap.add_argument('--ffmpeg'); ap.add_argument('--dlc1-only', action='store_true')
    ap.add_argument('--no-exe', action='store_true', help='keep tru.exe as it is: only the DLC files are installed')
    ap.add_argument('--yes', action='store_true', help='take the default answer of every question (unattended)')
    ap.add_argument('--native-library', choices=('ask', 'get', 'skip'), default='ask', help='the ready-made native library of the release '
                    '(the install is many times faster with it): ask = with the other missing tools, get = without a question, skip = not in the question')
    ap.add_argument('--selftest', action='store_true')
    return ap


def main(argv=None):
    a = parser().parse_args(argv)
    if a.selftest: return selftest()
    ui = Ui(a.yes)
    try:
        return wizard(a, ui)
    except Stop as e:
        ui.out('\nSTOPPED: %s' % e); return 1
    except KeyboardInterrupt:
        ui.out('\nInterrupted: nothing more is written.'); return 1


# ------------------------------------------------------------------ self test (end to end, synthetic data)
@F.locked_test
def selftest():
    import hashlib, shutil, struct, tempfile, time
    import bsdiff4, tru_extras as X
    os.environ.setdefault('TRU_RUN_LOG', 'off')            # the install_dlc.py runs of the test write no run log
    ec = X._ec()
    fails = []
    md5 = lambda b: hashlib.md5(b).hexdigest()
    lines, log = [], []
    with tempfile.TemporaryDirectory() as tmp:
        g, dlc, kit, man_dir, local = (os.path.join(tmp, n) for n in ('game', 'dlc', 'kit', 'manifests', 'local'))
        for d in (g, os.path.join(dlc, 'Content', '534307EC', '00000002', 'A'), os.path.join(kit, 'patches'), os.path.join(man_dir, 'demo'), local):
            os.makedirs(d)
        X._bigfile(os.path.join(g, 'patch.000'), {}, '<'); X._bigfile(os.path.join(g, 'bigfile.000'), {}, '<')
        code_a = bytearray(0x100); code_a[0x40:0x42] = b'\x75\x12'
        code_b = bytearray(code_a); code_b[0x40:0x42] = b'\x74\x12'                     # the core patch makes the site the extra wants
        exe_a, exe_b = ec._synthetic_pe(bytes(code_a)), ec._synthetic_pe(bytes(code_b))
        open(os.path.join(g, 'tru.exe'), 'wb').write(b'steam-like original')
        open(os.path.join(g, 'tru.exe.unpacked.exe'), 'wb').write(exe_a)
        for n in ('ModLoader.asi', 'binkw32.dll'): open(os.path.join(g, n), 'wb').write(n.encode())
        os.makedirs(os.path.join(g, 'mods')); open(os.path.join(g, 'mods', 'old.txt'), 'wb').write(b'old mods')
        src = {'pack10.000': (b'dlc1 xbox' * 40, b'dlc1 pc' * 50, 'dlc1'), 'pack11.000': (b'dlc2 xbox' * 40, b'dlc2 pc' * 50, 'dlc2')}
        files = []
        for pack, (xs, pc, d) in src.items():
            X._bigfile(os.path.join(dlc, 'Content', '534307EC', '00000002', 'A', pack), {d + '.drm': (0xffffffff, xs)})
            open(os.path.join(kit, 'patches', d + '.bsdiff'), 'wb').write(bsdiff4.diff(xs, pc))
            files.append({'rel': 'pc-w/%s.drm' % d, 'md5': md5(pc), 'size': len(pc), 'mode': 'raw', 'aux': [], 'patch': 'patches/%s.bsdiff' % d, 'dlc': d,
                          'source': {'kind': 'xbox', 'archive': pack, 'name': d + '.drm', 'spec': 0xffffffff, 'md5': md5(xs)}})
        open(os.path.join(kit, 'patches', 'tru.exe.bsdiff'), 'wb').write(bsdiff4.diff(exe_a, exe_b))
        json.dump({'format': 3, 'build': 'SYNTH', 'files': files,
                   'exe': {'md5': md5(exe_b), 'source': {'md5': md5(exe_a)}, 'patch': 'patches/tru.exe.bsdiff'}}, open(os.path.join(kit, 'manifest.json'), 'w'))
        m = X._manifest('demo', default='on', sites=[{'va': '0x401040', 'len': 2, 'orig': '7412', 'writes': True}])
        json.dump(m, open(os.path.join(man_dir, 'demo', 'extra.json'), 'w'))
        for n in m['files']: open(os.path.join(local, n), 'wb').write(n.encode())
        open(os.path.join(g, 'TruDemo.ini'), 'wb').write(b'player settings')
        before = {n: md5(open(os.path.join(g, n), 'rb').read()) for n in ('tru.exe', 'TruDemo.ini')}

        def wiz(*args):
            ui = Ui(True, out=lambda t: (lines.append(t), log.append(t)))
            try: return wizard(parser().parse_args(list(args) + ['--extras-manifests', man_dir, '--extras-dir', local, '--offline']), ui)
            except Stop as e: lines.append('STOPPED: %s' % e); return 1

        # a pack with other bytes: the check stops it, nothing is written
        good = open(os.path.join(dlc, 'Content', '534307EC', '00000002', 'A', 'pack11.000'), 'rb').read()
        open(os.path.join(dlc, 'Content', '534307EC', '00000002', 'A', 'pack11.000'), 'wb').write(good[:2050] + b'!' + good[2051:])   # entry data
        if wiz('--game', g, '--dlc', dlc, '--kit', kit, '--jobs', '1') == 0 or os.path.isfile(os.path.join(g, RECORD)) \
                or not any('pack11.000' in ln and 'another version' in ln for ln in lines) or any('Processing' in ln for ln in lines):
            fails.append('a changed DLC pack must stop the install before anything is written')
        open(os.path.join(dlc, 'Content', '534307EC', '00000002', 'A', 'pack11.000'), 'wb').write(good)
        fails += _selftest_no_exe_way(wiz, lines, g, dlc, kit)
        fails += _selftest_choose_dlc(tmp, dlc, kit)
        fails += _selftest_download(tmp)
        lines.clear()
        rc = wiz('--game', g, '--dlc', dlc, '--kit', kit, '--jobs', '1')
        rec = json.load(open(os.path.join(g, RECORD))) if os.path.isfile(os.path.join(g, RECORD)) else {}
        if rc or sorted(rec.get('files', {})) != ['pc-w/dlc1.drm', 'pc-w/dlc2.drm'] or sorted(rec.get('extras', {})) != ['demo'] \
                or md5(open(os.path.join(g, 'tru.exe'), 'rb').read()) != md5(exe_b):
            fails.append('install (core + default extra): rc %s, record %s' % (rc, {k: rec.get(k) for k in ('files', 'extras')}))
        if not any('extra "Demo demo"' in ln and 'installed' in ln for ln in lines): fails.append('the extra install line is missing')
        if sum('Processing' in ln for ln in lines) != 1 or not any('Inputs OK' in ln and 'extras ready: demo' in ln for ln in lines):
            fails.append('an install checks the inputs and builds every file once: %s' % [ln for ln in lines if 'Processing' in ln or 'Inputs' in ln])
        if not any('Game running: no' in ln for ln in lines): fails.append('the checks step must say whether the game runs')
        if list(rec.get('extras', {}).get('demo', {}).get('backups', {})) != ['TruDemo.ini']:
            fails.append('the player ini must be kept as a backup')
        open(os.path.join(g, 'TruDemo.asi'), 'ab').write(b'!')
        lines.clear()
        if wiz('--game', g, '--action', 'verify') == 0 or not any('changed: TruDemo.asi' in ln for ln in lines):
            fails.append('verify must see a changed extra file')
        open(os.path.join(g, 'TruDemo.asi'), 'wb').write(b'TruDemo.asi')
        lines.clear()
        if wiz('--game', g, '--action', 'verify'): fails.append('verify after putting the file back: %s' % lines[-5:])
        time.sleep(1.1)                                                                       # time stamps in backup names
        if wiz('--game', g, '--action', 'extras', '--no-extra', 'demo') or json.load(open(os.path.join(g, RECORD))).get('extras'):
            fails.append('--action extras --no-extra must take the extra out: %s' % lines[-6:])
        if open(os.path.join(g, 'TruDemo.ini'), 'rb').read() != b'player settings': fails.append('removing the extra must put the player ini back')
        time.sleep(1.1)
        if wiz('--game', g, '--action', 'extras', '--extra', 'demo') or 'demo' not in json.load(open(os.path.join(g, RECORD))).get('extras', {}):
            fails.append('--action extras --extra must install it again')
        time.sleep(1.1)
        fails += _selftest_same_build(wiz, lines, (g, dlc, kit, man_dir, local))
        fails += _selftest_running(wiz, lines, g)
        lines.clear()
        if wiz('--game', g, '--action', 'restore'): fails.append('restore: %s' % lines[-6:])
        after = {n: md5(open(os.path.join(g, n), 'rb').read()) for n in ('tru.exe', 'TruDemo.ini')}
        if after != before or open(os.path.join(g, 'mods', 'old.txt'), 'rb').read() != b'old mods' or os.path.isfile(os.path.join(g, RECORD)) \
                or os.path.isfile(os.path.join(g, 'TruDemo.asi')):
            fails.append('restore must give the folder back (tru.exe, player ini, old mods/, no record, no plugin)')
    for f in fails: print('FAIL', f)
    if fails and os.environ.get('TRU_SELFTEST_LOG'):
        open(os.environ['TRU_SELFTEST_LOG'], 'w', encoding='utf-8').write('\n'.join(log))
    print('tru_wizard selftest', 'FAIL' if fails else 'pass')
    return 1 if fails else 0


def _selftest_no_exe_way(wiz, lines, g, dlc, kit):
    """without the Steamless output there is no way to the kit exe: the wizard stops before any install_dlc.py run,
    nothing is written"""
    unpacked = os.path.join(g, 'tru.exe.unpacked.exe')
    away = os.path.join(g, 'away.bin')                 # not tru.exe.*: every such file is found by its md5
    os.rename(unpacked, away)
    try:
        lines.clear()
        rc = wiz('--game', g, '--dlc', dlc, '--kit', kit, '--jobs', '1')
        if rc == 0 or os.path.isfile(os.path.join(g, RECORD)) or not any('No way to the port' in ln for ln in lines) \
                or any('install_dlc.py' in ln and '--check' in ln for ln in lines):
            return ['no exe way: the wizard must stop before install_dlc.py runs (rc %s): %s' % (rc, lines[-4:])]
    finally:
        os.rename(away, unpacked)
    return []


def _selftest_download(tmp):
    """the question before a download (nothing is downloaded here): one table with every missing tool; yes, no, --yes alone,
    --yes with --fetch-tools, --offline; what install_dlc.py gets from it"""
    import hashlib, tru_modloader, tru_tools as T
    g, kit, steam, fails = os.path.join(tmp, 'dl_game'), os.path.join(tmp, 'dl_kit'), b'made-up Steam exe', []
    for d in (g, kit): os.makedirs(d)
    open(os.path.join(g, 'tru.exe'), 'wb').write(steam)
    man = {'build': 'D', 'format': 3, 'exe': {'md5': 'f' * 32, 'source': {'md5': 'e' * 32}, 'patch': 'p'}, 'files': [{'aux': ['audio']}]}
    json.dump(man, open(os.path.join(kit, 'manifest.json'), 'w'))
    stand = [(T, 'STEAM_MD5', hashlib.md5(steam).hexdigest()), (T, 'tool_for', lambda name, *_a: T.TOOLS[(name, 'windows')]),
             (F, 'platform_key', lambda *_a: 'windows'), (F, 'ffmpeg', lambda *_a: (None, '', False)), (tru_modloader, 'cached', lambda: False),
             (tru_native, 'row', lambda *_a: T.row('trufast', 'v1', 194000, 'github.com/made-up'))]
    kept = [(owner, name, getattr(owner, name)) for owner, name, _value in stand]
    for owner, name, value in stand: setattr(owner, name, value)
    names = ['ffmpeg', 'Steamless', 'ModLoader', 'trufast']
    try:
        for flags, answer, want in (([], 'y', True), ([], 'n', False), (['--yes'], None, False), (['--yes', '--fetch-tools'], None, True),
                                    (['--fetch-tools', '--offline'], None, False)):
            a, said, asked = parser().parse_args(flags), [], []
            ui = Ui(a.yes, out=said.append, inp=lambda text: (asked.append(text), answer)[1])
            rows = missing_rows(a, g, man)
            ask_download(a, ui, rows)
            got = [flag in common(a) for flag in ('--fetch-tools', '--modloader')]
            if [r['name'] for r in rows] != names or a.fetch is not want or got != [want, want] or len(asked) != (answer is not None) \
                    or not all(any(n in ln and ' MB ' in ln for ln in said) for n in names):
                fails.append('download question %s, answer %s: %s, %s, %s' % (flags, answer, a.fetch, got, said))
            if [r['name'] for r in missing_rows(parser().parse_args(flags + ['--native-library', 'skip']), g, man)] != names[:3]: fails.append('--native-library skip must leave it out')
            if bool(unlock_plan(g, man['exe'], None, None, a.fetch)) is not want: fails.append('Steamless %s, answer %s' % (flags, answer))
    finally:
        for owner, name, value in kept: setattr(owner, name, value)
    return fails


def _selftest_same_build(wiz, lines, folders):
    """the same kit again: the wizard (--yes) and install_dlc.py both say "nothing to do", exit 0, the record stays"""
    g, dlc, kit, man_dir, local = folders
    stamp = json.load(open(os.path.join(g, RECORD)))['time']
    fails = []
    lines.clear()
    rc = wiz('--game', g, '--dlc', dlc, '--kit', kit, '--action', 'install', '--jobs', '1')
    if rc or not any('Nothing to do' in ln for ln in lines) or json.load(open(os.path.join(g, RECORD)))['time'] != stamp:
        fails.append('wizard, same build again: must verify and stop with nothing to do (rc %s): %s' % (rc, lines[-4:]))
    cmd = [sys.executable, '-I', INSTALLER, '--game', g, '--dlc', dlc, '--kit', kit, '--jobs', '1', '--offline',
           '--extras-manifests', man_dir, '--extras-dir', local]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode or 'nothing to do' not in p.stdout or json.load(open(os.path.join(g, RECORD)))['time'] != stamp:
        fails.append('install_dlc.py, same build again: rc %s, %s' % (p.returncode, (p.stdout + p.stderr)[-300:]))
    return fails + _selftest_check_says_so(g, cmd) + _selftest_new_kit(g, kit, cmd) + _selftest_fallback_input(g, dlc)


def _selftest_check_says_so(g, cmd):
    """--check-inputs over the same build says what the install would: nothing to do; the end credits when only they can be made; a
    build when a file is changed or missing, tru.exe is another one or --reinstall asks for it. It never writes"""
    import install_dlc
    movies, fails = os.path.join(g, 'Movies'), []

    def says(what, wanted, *more):
        p = subprocess.run(cmd + ['--check-inputs', *more], capture_output=True, text=True, encoding='utf-8', errors='replace')
        got = 'nothing' if install_dlc.NOTHING_TO_DO in p.stdout else 'credits' if 'an install only makes the end credits' in p.stdout else \
            'build' if 'files to build' in p.stdout else p.stdout[-300:]
        if p.returncode or got != wanted: fails.append('--check-inputs, %s: rc %s, %s instead of %s' % (what, p.returncode, got, wanted))

    def with_change(what, path, data):
        kept = open(path, 'rb').read(); before = os.stat(path)
        if data is None: os.remove(path)
        else: open(path, 'wb').write(data)
        try: says(what, 'build')
        finally:
            open(path, 'wb').write(kept); os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
    record = open(os.path.join(g, RECORD), 'rb').read()
    says('the same build', 'nothing')
    says('the same build without the credits', 'nothing', '--no-credits')
    says('--reinstall', 'build', '--reinstall')
    with_change('a changed file', os.path.join(g, 'mods', 'pc-w', 'dlc1.drm'), b'changed')
    with_change('a missing file', os.path.join(g, 'mods', 'pc-w', 'dlc2.drm'), None)
    if not os.path.isdir(movies):                          # the main game's credits stand in for the ones of the DLCs
        os.makedirs(movies); open(os.path.join(movies, 'credits.bik'), 'wb').write(b'BIKi' * 20)
        says('the credits are missing', 'credits')
        says('the credits are missing, --no-credits', 'nothing', '--no-credits')
        os.remove(os.path.join(movies, 'credits.bik')); os.rmdir(movies)
    if open(os.path.join(g, RECORD), 'rb').read() != record: fails.append('--check-inputs changed the install record')
    return fails


def _selftest_new_kit(g, kit, cmd):
    """another kit with the same name: it is installed, what it did not change is taken over;
    then a record as an older installer wrote it, without the id: the same kit again is "nothing to do", another one not"""
    import hashlib, time, bsdiff4
    path, fails = os.path.join(kit, 'manifest.json'), []
    record = lambda: json.load(open(os.path.join(g, RECORD)))

    def change_kit(data):
        man = json.load(open(path)); f = man['files'][0]
        open(os.path.join(kit, f['patch']), 'wb').write(bsdiff4.diff(b'dlc1 xbox' * 40, data))
        f.update(md5=hashlib.md5(data).hexdigest(), size=len(data)); json.dump(man, open(path, 'w'))

    def run_kit(what, data, new):
        time.sleep(1.1)                                    # time stamps in backup names
        p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
        got = open(os.path.join(g, 'mods', 'pc-w', 'dlc1.drm'), 'rb').read()
        if p.returncode or got != data or ('nothing to do' in p.stdout) == new or not record().get('build_id') \
                or new and '1 of 2 files already there' not in p.stdout:
            fails.append('%s: rc %s, the right file %s, %s' % (what, p.returncode, got == data, (p.stdout + p.stderr)[-400:]))

    def forget_id():
        rec = record(); del rec['build_id']; json.dump(rec, open(os.path.join(g, RECORD), 'w'))

    first, second = b'dlc1 pc, new kit' * 30, b'dlc1 pc, newest!' * 30        # the same size on purpose
    change_kit(first); run_kit('a new kit with the same name', first, True)
    forget_id(); run_kit('a record without an id, the same kit', first, False)
    forget_id(); change_kit(second); run_kit('a record without an id, a new kit with the same name', second, True)
    return fails


def _selftest_fallback_input(g, dlc):
    """same build, but a part was built without the TU last time and the TU is there now: not "the same install" """
    import types, install_dlc
    a = types.SimpleNamespace(dlc1_only=False, extra=[], no_extra=[], exe_source=None, no_extras=False, no_exe=False,
                              xbox_tu=None, dlc=dlc)
    man = {'build': 'B', 'files': [{'rel': 'x.drm', 'fallback': {'needs': ['TitleUpdate.000']}}]}
    rec = {'build': 'B', 'build_id': install_dlc.build_id(man), 'files': {}, 'extra': {}, 'fallback': ['x.drm']}
    fails = []
    if not install_dlc.same_install(a, man, rec, set(), g): fails.append('same_install without the TU must be True')
    for had, asked, same in (([], {'EN'}, False), (['EN'], {'EN'}, True), (['EN'], set(), False)):
        if install_dlc.same_install(a, man, dict(rec, languages=had), asked, g) is not same:
            fails.append('same_install, languages %s installed, %s asked for: must be %s' % (had, asked, same))
    tu = os.path.join(dlc, 'TitleUpdate.000')
    open(tu, 'wb').write(b'tu')
    try:
        if install_dlc.same_install(a, man, rec, set(), g): fails.append('same_install: the TU is there now, must be False')
    finally:
        os.remove(tu)
    return fails


def _selftest_choose_dlc(tmp, dlc, kit):
    """the question for the Xbox files: asked again after Enter, a wrong path and an empty folder; quotes around a path are fine"""
    fails = []; empty = os.path.join(tmp, 'empty'); os.makedirs(empty, exist_ok=True)

    def asked(answers, *args):
        lines, it = [], iter(answers)
        def inp(_):
            try: return next(it)
            except StopIteration: raise EOFError
        try: r = choose_dlc(parser().parse_args(list(args)), Ui(out=lines.append, inp=inp))[0]
        except Stop as e: r = 'STOPPED: %s' % e
        return r, ' '.join(' '.join(lines).split()), len(list(it))
    r, text, left = asked(['', os.path.join(tmp, 'nowhere'), empty, '"%s"' % dlc, 'x'], '--kit', kit)
    if r != dlc or left != 1 or text.count('Try again') != 3 or 'does not exist' not in text: fails.append('the DLC folder question: %s, %s' % (r, text))
    if not asked(['', 'q'], '--kit', kit)[0].startswith('STOPPED: Nothing'): fails.append('q must leave the DLC folder question')
    if not asked([''], '--kit', kit)[0].startswith('STOPPED'): fails.append('no more input must stop the DLC folder question')
    if not asked([], '--kit', kit, '--dlc', empty)[0].startswith('STOPPED: Not found'): fails.append('--dlc with a wrong folder must stop, not ask')
    r = asked(['q'], '--dlc', dlc)[0]                                    # without a kit: the build plan of the repository
    import install_dlc
    if install_dlc.is_plan(install_dlc.PLAN) and not ('STOPPED' in r and 'TitleUpdate.000' in r): fails.append('the build plan needs TitleUpdate.000: %s' % r)
    return fails


def _selftest_running(wiz, lines, g):
    """a (pretend) game running from g: restore must stop before anything is written. The process list is replaced by
    a fake entry and the guard runs in test mode, so no real process is ever asked to close."""
    import tru_setup
    fake = tru_setup.Proc(pid=999999, name='tru.exe', path=os.path.join(g, 'tru.exe'), under_game=True)
    real_list, real_mode = tru_setup.list_processes, os.environ.get('TRU_SETUP_TEST_MODE')
    tru_setup.list_processes = lambda names=('tru.exe',), game=None, proc_root='/proc': [fake]
    os.environ['TRU_SETUP_TEST_MODE'] = '1'
    try:
        lines.clear()
        rc = wiz('--game', g, '--action', 'restore')
    finally:
        tru_setup.list_processes = real_list
        if real_mode is None: os.environ.pop('TRU_SETUP_TEST_MODE', None)
        else: os.environ['TRU_SETUP_TEST_MODE'] = real_mode
    fails = []
    if rc != 1 or not os.path.isfile(os.path.join(g, RECORD)):
        fails.append('restore while the game runs must stop and keep the record (rc %s)' % rc)
    if not any('Game running: YES, PID 999999' in ln for ln in lines) or not any('STOPPED' in ln for ln in lines):
        fails.append('the running game must be named and the wizard must stop: %s' % lines[-4:])
    return fails


if __name__ == '__main__':
    sys.exit(main())
