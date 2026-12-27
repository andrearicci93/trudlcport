#!/usr/bin/env python3
"""Self test of tru_setup.py (python -I scripts/tru_setup.py --selftest): synthetic trees only, no game data, no
network.

Covered: Steam on Windows (libraryfolders.vdf with escaped paths), Linux (~/.local/share/Steam with Proton prefix),
Flatpak, SD cards (SteamOS 3.5+ /run/media/<user>/<label> and the old /run/media/mmcblk0p1), GOG through Heroic,
the Xenia layout and plain DLC folders (size / md5 / missing), EmuDeck's content folder, both exe hash lists and the
kit relation (newer / older / same / original / branch), the install record (ok / changed / missing), extras with
cheats hidden, a fake /proc with a Proton tru.exe, the process guard, a dummy process closed by its window message or
signal and forced after the second question (the dummy is started by this test and ends itself after 40 s), the
build-for-another-machine staging with a fake installer, the three language files, and the notes for
a missing numpy or ffmpeg; the exe way before
the build (check problem / --no-exe note, build-copy stop before staging, install_dlc.py stop before its build, a way
writes the kit exe), a kit folder without a readable manifest.json, and the verdict (READY / READY AFTER SETUP / NOT
READY, ffmpeg a problem when the kit converts audio); the no-way messages translated in the check (code + args,
English in the JSON), the migration note only where the install starts from the original exe, missing numpy only as
the launcher's module.
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict
from pathlib import Path
from typing import Callable

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import tru_packages  # noqa: E402
import tru_setup as S  # noqa: E402
from tru_packages_selftest import make_package  # noqa: E402

GAME_NAME = 'Tomb Raider Underworld'
DUMMY = '''import os, signal, sys, time
mode, ready = sys.argv[1:3]
if os.name == "nt":
    import tkinter as tk
    root = tk.Tk()
    root.title("tru_setup selftest dummy (" + mode + ")")
    root.geometry("260x60+40+40")
    tk.Label(root, text="tru_setup selftest dummy").pack()
    if mode == "stubborn":
        root.protocol("WM_DELETE_WINDOW", lambda: None)
    root.after(40000, root.destroy)
    root.wait_visibility()
    open(ready, "w").close()
    root.mainloop()
else:
    if mode == "stubborn":
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
    open(ready, "w").close()
    end = time.time() + 40
    while time.time() < end:
        time.sleep(0.2)
'''


class Checks:
    """counts checks and failures"""

    def __init__(self) -> None:
        """no checks yet"""
        self.count = 0
        self.fails: list[str] = []

    def ok(self, condition: bool, what: str) -> None:
        """one check"""
        self.count += 1
        if not condition:
            self.fails.append(what)
            print('FAIL', what)


def make_game(folder: Path, exe: bytes = b'x') -> Path:
    """a synthetic game folder (tru.exe, bigfile.000, patch.000)"""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'tru.exe').write_bytes(exe)
    for name in ('bigfile.000', 'patch.000'):
        (folder / name).write_bytes(b'archive ' + name.encode())
    return folder


def make_library(lib: Path, appid: str = S.APP_ID, prefix: bool = False) -> Path:
    """a Steam library with the game and its appmanifest"""
    game = make_game(lib / 'steamapps' / 'common' / GAME_NAME)
    (lib / 'steamapps' / ('appmanifest_%s.acf' % appid)).write_text(
        '"AppState"\n{\n "appid" "%s"\n "installdir" "%s"\n}\n' % (appid, GAME_NAME), encoding='utf-8')
    if prefix:
        (lib / 'steamapps' / 'compatdata' / appid / 'pfx').mkdir(parents=True)
    return game


def test_discovery(tmp: Path, c: Checks) -> None:
    """Windows, Linux, Flatpak, SD card and GOG layouts"""
    win_steam = tmp / 'win' / 'Steam'
    second = tmp / 'win' / 'D_Games' / 'SteamLibrary'
    (win_steam / 'steamapps').mkdir(parents=True)
    escaped = str(second).replace('\\', '\\\\')
    (win_steam / 'steamapps' / 'libraryfolders.vdf').write_text(
        '"libraryfolders"\n{\n "0"\n {\n  "path"\t\t"%s"\n }\n}\n' % escaped, encoding='utf-8')
    make_library(second)
    got = S.find_games(home=str(tmp / 'win' / 'nohome'), os_name='posix', mounts=[], extra_roots=[str(win_steam)])
    c.ok([(g.store, g.appid, Path(g.path).name) for g in got] == [('steam', '8140', GAME_NAME)],
         'Windows layout via libraryfolders.vdf: %s' % got)
    c.ok(got[0].proton_prefix is None and got[0].prefix_from is None, 'no prefix anywhere: none reported')
    (win_steam / 'steamapps' / 'compatdata' / S.APP_ID / 'pfx').mkdir(parents=True)
    got = S.find_games(home=str(tmp / 'win' / 'nohome'), os_name='posix', mounts=[], extra_roots=[str(win_steam)])
    c.ok(got[0].prefix_from == 'steam_root' and Path(got[0].proton_prefix).parts[-5:-3] == ('Steam', 'steamapps'),
         'prefix only under the Steam root (I1): %s' % got)

    home = tmp / 'linux'
    make_library(home / '.local' / 'share' / 'Steam', prefix=True)
    got = S.find_games(home=str(home), os_name='posix', mounts=[])
    c.ok(len(got) == 1 and got[0].proton_prefix is not None and not got[0].sd_card, 'Linux layout + Proton: %s' % got)
    test_discovery_more(tmp, c, home)
    test_two_prefixes(tmp / 'moved', c)


def test_two_prefixes(tmp: Path, c: Checks) -> None:
    """a game moved to another library (measured 21.12.2026): the old prefix next to the game, the new one under the
    Steam root; the one Steam used (or made) last is taken, a note says what the player meets"""
    root, card = tmp / 'Steam', tmp / 'card'
    (root / 'steamapps').mkdir(parents=True)
    escaped = str(card).replace('\\', '\\\\')
    (root / 'steamapps' / 'libraryfolders.vdf').write_text(
        '"libraryfolders"\n{\n "0"\n {\n  "path"\t\t"%s"\n }\n}\n' % escaped, encoding='utf-8')
    make_library(card, prefix=True)
    old = card / 'steamapps' / 'compatdata' / S.APP_ID
    new = root / 'steamapps' / 'compatdata' / S.APP_ID
    (new / 'pfx').mkdir(parents=True)
    saves = old / 'pfx' / Path(*S.SAVE_FOLDER)
    saves.mkdir(parents=True)
    for name in ('Autosave.TRUSave', 'Autosave_DLC2.TRUSave', 'notes.txt'):
        (saves / name).write_bytes(b'x')
    for folder, names, when in ((old, ('pfx.lock', 'tracked_files', 'version', 'config_info'), 1000000000),
                                (new, ('config_info',), 1000000180)):
        for name in names:
            (folder / name).write_bytes(b'')
            os.utime(folder / name, (when, when))
    args = dict(home=str(tmp / 'nohome'), os_name='posix', mounts=[], extra_roots=[str(root)])
    got = S.find_games(**args)
    c.ok(len(got) == 1 and len(got[0].prefixes) == 2 and Path(got[0].proton_prefix) == new / 'pfx'
         and got[0].prefix_from == 'steam_root', 'two prefixes: the one Steam made last (config_info) wins: %s' % (
             [(p['origin'], p['used'], p['started']) for p in got[0].prefixes] if got else got))
    found = S.prefix_findings(got[0])
    c.ok(len(found) == 1 and found[0].code == 'prefix_two' and found[0].args[2:] == [2, 0]
         and 'DirectX' in found[0].text and 'nothing was copied' in found[0].text,
         'two prefixes: note with DirectX step and save counts (old 2, new 0): %s' % (found[0].args if found else found))
    for name, when in (('pfx.lock', 1000000300),):
        (old / name).write_bytes(b'')
        os.utime(old / name, (when, when))
    got = S.find_games(**args)
    c.ok(Path(got[0].proton_prefix) == old / 'pfx' and got[0].prefix_from == 'library',
         'the old prefix started again later: it wins (pfx.lock newest)')
    for code in S.LANGUAGES:
        text = S.finding_text(S.asdict(found[0]), S.Texts(code))
        c.ok('DirectX' in text and str(new / 'pfx') in text, 'prefix_two text in %s' % code)
    single = S.find_games(home=str(tmp / 'nohome2'), os_name='posix', mounts=[], extra_roots=[])
    c.ok(single == [] or not S.prefix_findings(single[0]), 'one prefix: no note')


def test_discovery_more(tmp: Path, c: Checks, home: Path) -> None:
    """Flatpak, SD card and GOG layouts, the Proton launch option"""
    flat = tmp / 'flatpak'
    make_library(flat / '.var' / 'app' / 'com.valvesoftware.Steam' / '.local' / 'share' / 'Steam')
    got = S.find_games(home=str(flat), os_name='posix', mounts=[])
    c.ok(len(got) == 1 and 'com.valvesoftware.Steam' in got[0].path, 'Flatpak layout: %s' % got)
    c.ok(S.flatpak_steam(str(flat)) and not S.flatpak_steam(str(home)), 'Flatpak Steam recognised (I6)')
    steam_game = S.Game('g', 'steam')
    c.ok(S.proton_launch('g', [steam_game], 'Linux') == S.PROTON_LAUNCH_OPTION
         and S.proton_launch('g', [steam_game], 'Windows') is None
         and S.proton_launch('g', [S.Game('g', 'gog')], 'Linux') is None, 'Proton launch option on Linux Steam (I4)')

    media = tmp / 'media'
    new_card = media / 'deck' / 'SD_MMC CRW'
    old_card = media / 'mmcblk0p1'
    make_library(new_card, prefix=True)
    make_library(old_card / 'SteamLibrary')
    (media / 'deck' / 'emptystick').mkdir(parents=True)
    mounts = S.sd_mounts([str(media)])
    c.ok(sorted(m.name for m in mounts) == ['SD_MMC CRW', 'mmcblk0p1'], 'SD card mounts: %s' % mounts)
    got = S.find_games(home=str(tmp / 'nohome'), os_name='posix', mounts=mounts)
    c.ok(len(got) == 2 and all(g.sd_card for g in got), 'SD card libraries (new and old mount): %s' % got)
    c.ok(any(g.proton_prefix for g in got), 'SD card Proton prefix')

    gog_home = tmp / 'gog'
    heroic = make_game(gog_home / 'Games' / 'Heroic' / GAME_NAME)
    cfg = gog_home / '.config' / 'heroic' / 'gog_store'
    cfg.mkdir(parents=True)
    (cfg / 'installed.json').write_text(json.dumps({'installed': [{'install_path': str(heroic)}]}), encoding='utf-8')
    got = S.find_games(home=str(gog_home), os_name='posix', mounts=[])
    c.ok([g.store for g in got] == ['gog'], 'GOG through Heroic: %s' % got)


def test_dlc(tmp: Path, c: Checks) -> None:
    """Xenia and plain layouts, size / md5 / missing, EmuDeck content folder"""
    data = {'pack10.000': b'dlc one' * 10, 'pack11.000': b'dlc two' * 12, 'credits_DLC1.wmv': b'c1'}
    saved = dict(S.DLC_REFERENCE)
    for name, blob in data.items():
        S.DLC_REFERENCE[name] = (len(blob), hashlib.md5(blob).hexdigest())
    try:
        content = tmp / 'Emulation' / 'roms' / 'xbox360' / 'content'
        package = content / '0000000000000000' / S.XENIA_TITLE / S.XENIA_CONTENT_TYPE / 'ABCDEF'
        package.mkdir(parents=True)
        for name, blob in data.items():
            (package / name.upper()).write_bytes(blob)
        rep = S.dlc_report(content)
        c.ok(rep['layout'] == 'xenia' and rep['required_ok'], 'Xenia layout: %s' % rep)
        c.ok(rep['files']['pack10.000']['state'] == 'ok' and rep['files']['pack1.000']['state'] == 'missing',
             'Xenia states: %s' % {k: v['state'] for k, v in rep['files'].items()})
        (package / 'PACK11.000').write_bytes(b'dlc twx' + data['pack11.000'][7:])
        rep = S.dlc_report(content)
        c.ok(rep['files']['pack11.000']['state'] == 'md5' and not rep['required_ok'], 'changed pack is md5 state')
        rep = S.dlc_report(content, hashed=False)
        c.ok(rep['files']['pack11.000']['state'] == 'found', 'quick mode does not hash: found')
        plain = tmp / 'plain'
        plain.mkdir()
        (plain / 'pack10.000').write_bytes(data['pack10.000'][:-1])
        rep = S.dlc_report(plain)
        c.ok(rep['layout'] == 'folder' and rep['files']['pack10.000']['state'] == 'size'
             and rep['files']['pack11.000']['state'] == 'missing', 'plain folder: size / missing')
        tu_dir = tmp / 'tu'
        tu_dir.mkdir()
        (tu_dir / 'titleupdate.000').write_bytes(b'tu')
        rep = S.dlc_report(plain, tu=tu_dir)
        c.ok(rep['files'][S.TITLE_UPDATE]['state'] == 'size' and rep['files']['pack20.000']['state'] == 'missing',
             '--tu folder: title update found (other size), pack20 missing: %s' % rep['files'][S.TITLE_UPDATE])
        (plain / 'Pack20.000').write_bytes(b'p20')
        rep = S.dlc_report(plain, tu=tu_dir / 'titleupdate.000')
        c.ok(rep['files']['pack20.000']['path'] is not None and rep['files'][S.TITLE_UPDATE]['path'] is not None,
             'pack20 under --dlc, --tu as a file')
    finally:
        S.DLC_REFERENCE.clear()
        S.DLC_REFERENCE.update(saved)
    home = tmp / 'emuhome'
    card = tmp / 'card'
    (home / '.config' / 'EmuDeck').mkdir(parents=True)
    (home / '.config' / 'EmuDeck' / 'settings.sh').write_text('romsPath="%s"\n' % (card / 'Emulation' / 'roms'),
                                                              encoding='utf-8')
    (card / 'Emulation' / 'roms' / 'xbox360' / 'content').mkdir(parents=True)
    (home / 'Emulation' / 'roms' / 'xbox360' / 'content').mkdir(parents=True)
    got = S.emudeck_paths(str(home), [card])
    c.ok(len(got) == 2 and got[0].parts[-5:-3] == ('card', 'Emulation'), 'EmuDeck content folders: %s' % got)
    test_xenia_tu(tmp, c, got[0])


def test_xenia_tu(tmp: Path, c: Checks, emudeck_content: Path) -> None:
    """I2: the TU in Xenia's 000B0000 folder; I3: files that are still in their Xbox packages, and packages that cannot be used"""
    content = tmp / 'xenia' / 'content'
    title = content / '0000000000000000' / S.XENIA_TITLE
    dlc_package = title / S.XENIA_CONTENT_TYPE / 'ABCDEF'
    dlc_package.mkdir(parents=True)
    (dlc_package / 'pack10.000').write_bytes(b'x')
    (title / S.XENIA_TU_TYPE / 'TU_PACKAGE').mkdir(parents=True)
    (title / S.XENIA_TU_TYPE / 'TU_PACKAGE' / 'TitleUpdate.000').write_bytes(b'tu')
    rep = S.dlc_report(dlc_package, hashed=False)
    c.ok(rep['files'][S.TITLE_UPDATE]['path'] is not None and rep['packed'] == [] and rep['unpack'] is None and rep['bad'] == [],
         'TU found in 000B0000 next to the DLC package (I2): %s' % rep['files'][S.TITLE_UPDATE])
    emu_title = emudeck_content / '0000000000000000' / S.XENIA_TITLE / S.XENIA_TU_TYPE / 'P'
    emu_title.mkdir(parents=True)
    (emu_title / 'titleupdate.000').write_bytes(b'tu')
    plain = tmp / 'plain_no_tu'
    plain.mkdir()
    rep = S.dlc_report(plain, hashed=False, content_roots=[emudeck_content])
    c.ok(rep['files'][S.TITLE_UPDATE]['path'] is not None, 'TU found in the EmuDeck content folder (I2)')
    package, name = title / S.XENIA_CONTENT_TYPE / '600A1264ABCD', 'pack11.000'
    (title / S.XENIA_CONTENT_TYPE / 'notes.txt').write_bytes(b'text')

    def findings(hashed: bool = True, installed: bool = False) -> tuple[dict, list[str], list[str]]:
        """(the report, codes of the problems, codes of the notes); pack10.000 is there unpacked"""
        rep = S.dlc_report(content, hashed=hashed, tu=title / S.XENIA_TU_TYPE)
        problems, notes = [], []
        S._dlc_findings(rep, S.kit_inputs(None), problems, notes)
        S._package_findings(rep, S.kit_inputs(None), installed, problems, notes)
        english = S.Texts('en')
        c.ok(all('{' not in S.finding_text(asdict(f), english) for f in problems + notes), 'every {n} of the texts is filled in')
        return rep, [p.code for p in problems if p.code != 'dlc_size'], [n.code for n in notes if n.code != 'dlc_size']
    saved, data = dict(S.DLC_REFERENCE), b'pack eleven' * 900
    try:
        S.DLC_REFERENCE['pack10.000'], S.DLC_REFERENCE[name] = (1, None), (len(data), hashlib.md5(data).hexdigest())
        make_package(package, [('spa.bin', b'x'), (name, data)])
        for hashed, state in ((True, 'ok'), (False, 'found')):
            rep, problems, notes = findings(hashed)
            c.ok(rep['files'][name]['state'] == state and rep['packed'] == [str(package)] and rep['required_ok'] and rep['unpack']['names'] == [name]
                 and problems == [] and notes == ['dlc_packed'], 'a file in a package counts, %s: %s %s %s' % (state, rep['files'][name], problems, notes))
            c.ok(rep['unpack']['place'] == str(content / tru_packages.FOLDER) and not (content / tru_packages.FOLDER).exists(), 'the check only says where to')
        free, tru_packages.free_bytes = tru_packages.free_bytes, lambda folder: 0
        try:
            c.ok(findings()[1:] == (['pkg_space'], []) and findings(installed=True)[1:] == ([], ['pkg_space']), 'no room to unpack: a problem before an install')
        finally:
            tru_packages.free_bytes = free
        make_package(package, [(name, b'!' + data[1:])])
        rep, problems, notes = findings()
        c.ok(rep['files'][name]['state'] == 'version' and rep['required_ok'] and problems == [] and notes == ['dlc_version', 'dlc_packed'],
             'another version is no damaged one: %s %s' % (problems, notes))
        raw = package.read_bytes()
        package.write_bytes(raw[:-9])
        c.ok(findings()[1] == ['pkg_cut', 'dlc_missing'], 'a package that is cut off is the first problem: %s' % findings()[1])
        package.write_bytes(raw[:-9000] + b'!' + raw[-8999:])
        c.ok(findings()[1] == ['pkg_damaged', 'dlc_missing'] and findings(hashed=False)[1] == [], 'a damaged one: seen when every byte is read')
        (package.parent / 'unpacked').mkdir()
        (package.parent / 'unpacked' / name).write_bytes(data)
        package.write_bytes(raw[:-9])
        c.ok(findings()[1:] == ([], ['pkg_cut']), 'the file is there unpacked: the bad package is only a note')
    finally:
        S.DLC_REFERENCE.clear()
        S.DLC_REFERENCE.update(saved)


def test_tu_near(tmp: Path, c: Checks) -> None:
    """the title update near the DLC folder: under it, its parent, siblings down to two folders; only by name; only
    a find that passes the size / md5 check is taken, the others are named"""
    good = b'title update stand-in'
    probe = tmp / 'probe.bin'
    probe.write_bytes(good)
    reference = (len(good), S.md5_file(probe))
    parent = tmp / 'downloads'
    dlc = parent / 'TRU DLC'
    (dlc / 'packs').mkdir(parents=True)
    none = S.find_title_update(dlc, reference)
    c.ok(none == dict(path=None, valid=[], other=[]), 'no TU near the DLC folder: nothing found')
    deep = parent / 'Title Update' / 'a' / 'b'
    deep.mkdir(parents=True)
    (deep / 'TITLEUPDATE.000').write_bytes(good)            # sibling, two folders below it: found (name any case)
    too_deep = parent / 'Other' / 'a' / 'b' / 'c'
    too_deep.mkdir(parents=True)
    (too_deep / 'TitleUpdate.000').write_bytes(good)        # three folders below a sibling: not looked at
    (parent / 'TitleUpdate.000').write_bytes(b'wrong bytes')  # the parent itself: found, fails the check
    (parent / 'TitleUpdate.000.bak').write_bytes(good)      # another name: not looked at
    near = S.find_title_update(dlc, reference)
    c.ok(near['path'] == str(deep / 'TITLEUPDATE.000') and near['valid'] == [near['path']],
         'TU in a sibling two folders down found and taken: %s' % near['path'])
    c.ok(near['other'] == [[str(parent / 'TitleUpdate.000'), 'size']],
         'TU in the parent with other bytes: named, not taken (%s)' % near['other'])
    (dlc / 'packs' / 'titleupdate.000').write_bytes(good)
    inside = S.find_title_update(dlc, reference)
    c.ok(inside['path'] == str(dlc / 'packs' / 'titleupdate.000') and len(inside['valid']) == 2,
         'TU under the DLC folder comes first, the sibling one is named as a further find: %s' % inside['valid'])


def test_inputs(tmp: Path, c: Checks) -> None:
    """what a kit needs (xdrm = TU required, fallback needs = optional) and the findings that follow"""
    xdrm_kit = tmp / 'xdrm'
    fallback_kit = tmp / 'fallback'
    for kit, files in ((xdrm_kit, [dict(aux=['xdrm']), dict(aux=[], fallback=dict(needs=['pack1.000']))]),
                       (fallback_kit, [dict(aux=['tex'], fallback=dict(needs=[S.TITLE_UPDATE]))])):
        kit.mkdir()
        (kit / 'manifest.json').write_text(json.dumps(dict(files=files)), encoding='utf-8')
    strict = S.kit_inputs(xdrm_kit)
    loose = S.kit_inputs(fallback_kit)
    c.ok(strict == dict(required=['pack10.000', 'pack11.000', S.TITLE_UPDATE], optional=['pack1.000']),
         'xdrm kit needs the TU: %s' % strict)
    c.ok(loose == dict(required=['pack10.000', 'pack11.000'], optional=[S.TITLE_UPDATE]), 'fallback TU: %s' % loose)
    c.ok(S.kit_inputs(None)['optional'] == [], 'no kit: nothing optional')
    files = {name: dict(state='ok') for name in S.DLC_REFERENCE}
    files[S.TITLE_UPDATE]['state'] = 'missing'
    files['pack20.000']['state'] = 'md5'
    for needs, want_problems, want_notes in ((strict, ['tu_missing'], ['dlc_md5']),
                                             (loose, [], ['dlc_md5', 'tu_optional'])):
        problems: list[S.Finding] = []
        notes: list[S.Finding] = []
        S._dlc_findings(dict(files=files), needs, problems, notes)
        got = ([p.code for p in problems], sorted(n.code for n in notes))
        c.ok(got == (want_problems, want_notes), 'TU findings %s: %s' % (needs['required'], got))


def write_lists(tmp: Path, md5s: dict[str, str]) -> S.ExeHashes:
    """synthetic hash lists: upstream (stages 35 and 52, a mask) and known (kit, no-realign, fork)"""
    main = tmp / 'main.tsv'
    known = tmp / 'known.tsv'
    head = 'md5\tstage\tchain_or_branch\tcommit\tdate\tinput_md5\tscript\tnote\n'
    rows = ['%s\t35 cs2\t-\t-\t-\t-\ts\t-' % md5s['s35'], '%s\t52 veincam\t-\t-\t-\t-\ts\t-' % md5s['s52'],
            '%s\t52 other\t-\t-\t-\t-\ts\t-' % md5s['s52b'], '%s\tmask\t-\t-\t-\t%s\tmask word\t-' % (
                md5s['mask'], md5s['s35'])]
    main.write_text(head + '\n'.join(rows) + '\n', encoding='utf-8')
    known.write_text('md5\tkind\tstage\tlabel\tsource\tstatus\n'
                     '%s\tsteamless_norealign\t-\tno realign\tmeasured\tmeasured\n'
                     '%s\tfork\t-\tfork exe\tbackups\tunsure\n' % (md5s['norealign'], md5s['fork']), encoding='utf-8')
    return S.ExeHashes(main, known)


def test_stages(tmp: Path, c: Checks) -> None:
    """hash lists, kit relation, backups, install record"""
    blobs = {k: k.encode() * 3 for k in ('s35', 's52', 's52b', 'mask', 'norealign', 'fork', 'unknown')}
    md5s = {k: hashlib.md5(v).hexdigest() for k, v in blobs.items()}
    hashes = write_lists(tmp, md5s)
    info = {k: hashes.classify(k, v) for k, v in md5s.items()}
    c.ok(info['s52'].kind == 'stage' and info['s52'].stage_no == 52, 'stage 52 classified: %s' % info['s52'])
    c.ok(info['mask'].kind == 'mask' and info['norealign'].kind == 'steamless_norealign', 'mask / no realign')
    c.ok(info['fork'].status == 'unsure' and info['unknown'].kind == 'unknown', 'fork unsure / unknown')
    steam = hashes.classify('tru.exe', 'b36da327a320eab8b5c8464b27685840')
    c.ok(steam.kind == 'steam_original', 'builtin Steam original')
    rel = {k: S.kit_relation(info[k], info['s35']) for k in ('s52', 's35', 'fork')}
    rel['original'] = S.kit_relation(steam, info['s35'])
    rel['older'] = S.kit_relation(info['s35'], info['s52'])
    rel['branch'] = S.kit_relation(info['s52b'], info['s52'])
    c.ok(rel == {'s52': 'newer', 's35': 'same', 'fork': 'unknown', 'original': 'original', 'older': 'older',
                 'branch': 'branch'}, 'kit relations: %s' % rel)
    game = make_game(tmp / 'game', blobs['s52'])
    (game / 'tru.exe.steam_original').write_bytes(blobs['s35'])
    (game / 'mods' / 'pc-w').mkdir(parents=True)
    (game / 'mods' / 'pc-w' / 'a.drm').write_bytes(b'aaa')
    (game / 'mods' / 'pc-w' / 'b.drm').write_bytes(b'bbb')
    (game / 'TruX.asi').write_bytes(b'asi')
    record = dict(build='B999', time='t', files={'pc-w/a.drm': hashlib.md5(b'aaa').hexdigest(),
                                                 'pc-w/b.drm': hashlib.md5(b'bbb').hexdigest()},
                  extra={}, extras={'x': {'files': {'TruX.asi': hashlib.md5(b'asi').hexdigest()}}})
    (game / S.RECORD).write_text(json.dumps(record), encoding='utf-8')
    kit = tmp / 'kit'
    kit.mkdir()
    (kit / 'manifest.json').write_text(json.dumps({'build': 'K1', 'format': 3, 'files': [], 'exe': {
        'md5': md5s['s35']}}), encoding='utf-8')
    rep = S.stages_report(game, kit, hashes)
    c.ok(rep['exe']['stage'] == '52 veincam' and rep['kit']['relation'] == 'newer', 'stages: newer than the kit')
    c.ok([b['kind'] for b in rep['backups']] == ['stage'] and rep['record']['ok'] == 3, 'backups + record ok')
    _kit_installed_cases(game, kit, record, hashes, c)
    (game / 'mods' / 'pc-w' / 'a.drm').write_bytes(b'changed')
    (game / 'TruX.asi').unlink()
    rec = S.read_record(game)
    c.ok((rec['ok'], rec['changed'], rec['missing']) == (1, 1, 1), 'record changed / missing: %s' % rec)
    rec = S.read_record(game, hashed=False)
    c.ok((rec['ok'], rec['missing'], rec['hashed']) == (2, 1, False), 'record quick mode')
    real = S.ExeHashes()
    c.ok(real.classify('a', 'c2b13f5faef10b10eae89ae202085c47').stage_no == 52, 'real list: stage 52')
    c.ok(real.classify('a', '2d3d469ffad728a7e03efe0c33f2c274').kind == 'steamless_norealign', 'known list read')
    test_exe_by_md5(tmp, c, blobs, md5s)


def _kit_installed_cases(game: Path, kit: Path, record: dict, hashes: S.ExeHashes, c: Checks) -> None:
    """is the installed build this kit's: by its content, with the same name everywhere; records with and without an id"""
    def answer(man: dict, rec: dict) -> bool | None:
        kit_folder = kit.parent / ('kit_%d' % len(list(kit.parent.iterdir())))
        kit_folder.mkdir()
        (kit_folder / 'manifest.json').write_text(json.dumps(man), encoding='utf-8')
        (game / S.RECORD).write_text(json.dumps(rec), encoding='utf-8')
        return S.stages_report(game, kit_folder, hashes)['kit']['installed']

    files = [dict(rel=rel, md5=md5) for rel, md5 in record['files'].items()]
    same = dict(build='B999', format=3, files=files)
    other = dict(same, files=[dict(files[0], md5='0' * 32), files[1]])
    ident = S._installer().build_id(same)
    got = [answer(man, rec) for man, rec in ((same, record), (other, record), (same, dict(record, build_id=ident)),
                                             (other, dict(record, build_id=ident)), (same, dict(build='B999')))]
    c.ok(got == [True, False, True, False, None], 'the installed build is this kit\'s, by content and not by name: %s' % got)
    (game / S.RECORD).write_text(json.dumps(record), encoding='utf-8')


def test_exe_by_md5(tmp: Path, c: Checks, blobs: dict[str, bytes], md5s: dict[str, str]) -> None:
    """every .exe of the game folder by its md5, not by its name; migration steps from a chain stage"""
    known = tmp / 'known2.tsv'
    steam_blob = b'steam original stand-in'
    known.write_text('md5\tkind\tstage\tlabel\tsource\tstatus\n%s\tsteam_original\tinput\tSteam original\tm\tmeasured\n'
                     % hashlib.md5(steam_blob).hexdigest(), encoding='utf-8')
    write_lists(tmp, md5s)
    hashes = S.ExeHashes(tmp / 'main.tsv', known)
    game = make_game(tmp / 'game_md5', blobs['s52'])
    (game / 'tru_steam_b36da327.exe').write_bytes(steam_blob)     # the notebook's name pattern <name>_steam_<md5-8>
    (game / 'older_port.exe').write_bytes(blobs['s35'])
    (game / 'unins000.exe').write_bytes(b'an uninstaller')
    rep = S.stages_report(game, None, hashes)
    got = sorted((b['name'], b['kind']) for b in rep['backups'])
    c.ok(got == [('older_port.exe', 'stage'), ('tru_steam_b36da327.exe', 'steam_original')],
         'every .exe by md5: Steam original and a chain stage found by md5, the unknown .exe left out: %s' % got)
    infos = [S.ExeInfo('tru.exe', '817b2ddc362bb9adc85177b892589704', 'stage', '49 mission', 49)]
    mig = S.migration_report(infos, 'c2b13f5faef10b10eae89ae202085c47')
    c.ok(mig is not None and mig['steps'] == ['50 continue', '51 threadcap', '52 veincam']
         and (mig['ready'] or 'clang' in mig['reason']), 'migration 49 -> kit 52: 3 steps (%s)' % (
             mig and (mig['ready'] or mig['reason'])))
    mig = S.migration_report(infos, None)
    c.ok(mig is not None and mig['target_from'] == 'newest chain stage' and mig['steps'][:3] == ['50 continue', '51 threadcap', '52 veincam']
         and mig['steps'] == sorted(mig['steps'], key=lambda s: int(s.split()[0])), 'without a kit: target = the newest chain stage')
    mig = S.migration_report([S.ExeInfo('tru.exe', 'c2b13f5faef10b10eae89ae202085c47', 'stage', '52 veincam', 52)],
                             '817b2ddc362bb9adc85177b892589704')
    c.ok(mig is not None and not mig['ready'] and 'no path' in mig['reason'], 'no step back: 52 -> 49 not ready')
    c.ok(S.migration_report([S.ExeInfo('tru.exe', md5s['unknown'])], None) is None, 'no chain-stage exe: no migration')


def test_extras(tmp: Path, c: Checks) -> None:
    """available / installed extras, cheats hidden"""
    folder = tmp / 'extras'
    for ident, cat, default in (('fps', 'qol', 'on'), ('god', 'cheat', 'off')):
        (folder / ident).mkdir(parents=True)
        (folder / ident / 'extra.json').write_text(json.dumps(dict(id=ident, title=ident.upper(), category=cat,
                                                                   default=default)), encoding='utf-8')
    rep = S.extras_report({'extras': ['fps']}, False, folder)
    c.ok([r['id'] for r in rep['available']] == ['fps'] and rep['cheats_hidden'] == 1 and rep['available'][0][
        'installed'], 'extras with cheats hidden: %s' % rep)
    rep = S.extras_report(None, True, folder)
    c.ok(len(rep['available']) == 2 and rep['cheats_hidden'] == 0, 'extras with --allow-cheats')


def test_proc(tmp: Path, c: Checks) -> None:
    """fake /proc (Proton), the guard"""
    proc = tmp / 'proc'
    game = '/home/deck/.local/share/Steam/steamapps/common/' + GAME_NAME
    for pid, args in (('123', ['Z:\\home\\deck\\.local\\share\\Steam\\steamapps\\common\\%s\\tru.exe' % GAME_NAME]),
                      ('456', ['/usr/bin/bash']), ('789', ['C:\\other\\tru.exe']), ('self', ['x'])):
        (proc / pid).mkdir(parents=True)
        (proc / pid / 'cmdline').write_bytes(b'\0'.join(a.encode() for a in args) + b'\0')
    got = sorted((p.pid, p.under_game) for p in S.list_processes(game=game, proc_root=str(proc)))
    c.ok(got == [(123, True), (789, False)], 'fake /proc with a Proton tru.exe: %s' % got)
    guard = S.ProcessGuard(test_mode=True)
    asked: list[str] = []
    try:
        S.close_process(S.Proc(os.getpid(), 'python.exe', sys.executable, True), guard, lambda q: asked.append(q) or 1)
        refused = False
    except S.RefusedError:
        refused = True
    c.ok(refused and not asked, 'test mode refuses a process it did not start, before any question')
    live = S.ProcessGuard(test_mode=False)
    try:
        live.check(S.Proc(1, 'python.exe', '/x', True))
        refused = False
    except S.RefusedError:
        refused = True
    c.ok(refused, 'outside test mode only tru.exe from the game folder')


def start_dummy(tmp: Path, mode: str, guard: S.ProcessGuard) -> subprocess.Popen:
    """the dummy process (ends itself after 40 s), started and ready to be closed (its window is there / its signal
    handler is set); its PID goes into the guard"""
    script = tmp / 'dummy.py'
    script.write_text(DUMMY, encoding='utf-8')
    exe = getattr(sys, '_base_executable', sys.executable)
    ready = tmp / ('ready_' + mode)
    child = subprocess.Popen([exe, '-I', str(script), mode, str(ready)])
    guard.owned.add(child.pid)
    end = time.monotonic() + 20
    while not ready.exists() and child.poll() is None and time.monotonic() < end:
        time.sleep(0.05)
    return child


def find_dummy(child: subprocess.Popen, tmp: Path) -> S.Proc | None:
    """the dummy in the process list (Windows: full image path through the API)"""
    name = Path(getattr(sys, '_base_executable', sys.executable)).name
    for _ in range(50):
        for proc in S.list_processes(names=(name,)):
            if proc.pid == child.pid:
                proc.under_game = True
                return proc
        time.sleep(0.1)
    return None


def test_dummy(tmp: Path, c: Checks) -> None:
    """close a dummy by window message / SIGTERM, then force a stubborn one after the second question"""
    if os.name == 'nt' and S.tk_state().startswith('no'):
        print('skip: no tkinter for the dummy window')
        return
    guard = S.ProcessGuard(test_mode=True)
    children = []
    try:
        polite = start_dummy(tmp, 'polite', guard)
        children.append(polite)
        proc = find_dummy(polite, tmp)
        c.ok(proc is not None and Path(proc.path).name.lower() == Path(sys.executable).name.lower()
             or proc is not None and os.name != 'nt', 'dummy found in the process list: %s' % proc)
        answers: list[str] = []
        result = S.close_process(proc, guard, lambda q: answers.append(q) or True, wait_s=10) if proc else 'none'
        c.ok(result == 'closed' and answers == ['Setup.CloseAsk'], 'polite dummy closed: %s %s' % (result, answers))
        stubborn = start_dummy(tmp, 'stubborn', guard)
        children.append(stubborn)
        proc = find_dummy(stubborn, tmp)
        result = S.close_process(proc, guard, lambda q: q == 'Setup.CloseAsk', wait_s=3) if proc else 'none'
        c.ok(result == 'running' and stubborn.poll() is None, 'stubborn dummy kept after "no" to force: %s' % result)
        result = S.close_process(proc, guard, lambda q: True, wait_s=3) if proc else 'none'
        c.ok(result == 'killed', 'stubborn dummy forced after the second question: %s' % result)
    finally:
        for child in children:
            child.wait(timeout=60)


def test_build_copy(tmp: Path, c: Checks) -> None:
    """staging: the game folder stays untouched, the fake installer writes into the copy"""
    game = make_game(tmp / 'bgame', b'original exe')
    (game / 'bigfile.001').write_bytes(b'part 1')
    (game / 'savegame.dat').write_bytes(b'not copied')
    (game / 'binkw32.dll').write_bytes(b'proxy dll')
    (game / 'ModLoader.asi').write_bytes(b'loader asi')
    kit = tmp / 'bkit'                                 # build-copy reads the kit before it stages anything
    kit.mkdir()
    (kit / 'manifest.json').write_text(json.dumps({'build': 'F1', 'format': 3, 'files': []}), encoding='utf-8')
    fake = tmp / 'fake_install.py'
    fake.write_text(
        'import hashlib, json, os, sys\n'
        'g = sys.argv[sys.argv.index("--game") + 1]\n'
        'os.makedirs(os.path.join(g, "mods", "pc-w"))\n'
        'open(os.path.join(g, "mods", "pc-w", "x.drm"), "wb").write(b"new")\n'
        'open(os.path.join(g, "tru.exe"), "wb").write(b"patched")\n'
        'rec = {"build": "F1", "files": {"pc-w/x.drm": hashlib.md5(b"new").hexdigest()},\n'
        '       "extra": {"tru.exe": hashlib.md5(b"patched").hexdigest()}, "extras": {}}\n'
        'json.dump(rec, open(os.path.join(g, "trudlcport_install.json"), "w"))\n'
        'print("INSTALL-OUT \\u00e4 done")\n'
        'sys.stderr.write("INSTALL-ERR line\\n")\n', encoding='utf-8')
    out = tmp / 'bout'
    before = {p.name: p.read_bytes() for p in game.iterdir()}
    shown = io.StringIO()
    with contextlib.redirect_stdout(shown):
        rc = S.build_copy(game, tmp, kit, out, installer=fake)
    after = {p.name: p.read_bytes() for p in game.iterdir()}
    c.ok(rc == 0 and before == after, 'build-copy leaves the game folder as it was (rc %s)' % rc)
    c.ok('INSTALL-OUT ä done' in shown.getvalue() and 'INSTALL-ERR line' in shown.getvalue(),
         'the installer output (stdout + stderr) goes through this process, so into its log: %r' % shown.getvalue()[-200:])
    listing = (out / 'COPY_TO_GAME.txt').read_text(encoding='utf-8') if (out / 'COPY_TO_GAME.txt').is_file() else ''
    c.ok('mods/' in listing and 'tru.exe' in listing and not (out / 'savegame.dat').exists(),
         'COPY_TO_GAME.txt lists mods/ and tru.exe; other files not staged')
    c.ok((out / 'bigfile.001').is_file() and (out / 'tru.exe').read_bytes() == b'patched',
         'archives linked, exe copied')
    test_copy_list(tmp, out, kit, game, fake, c)
    test_own_original(tmp, out, kit, game, fake, c)
    lines = S.stage_game(game, out)
    c.ok(lines[0].startswith('again:') and (out / 'mods' / 'pc-w' / 'x.drm').read_bytes() == b'new'
         and (out / 'tru.exe').read_bytes() == b'original exe' and any(ln == 'kept bigfile.001' for ln in lines),
         'an earlier build-copy folder is used again: mods/ kept, exe copied again, archives kept')
    other = tmp / 'bother'
    other.mkdir()
    (other / 'something.txt').write_bytes(b'x')
    try:
        S.stage_game(game, other)
        refused = False
    except RuntimeError:
        refused = True
    c.ok(refused, 'staging refuses a folder that is not empty and holds no earlier build')


def test_own_original(tmp: Path, out: Path, kit: Path, game: Path, fake: Path, c: Checks) -> None:
    """a build for a device takes the player's own exe along under the name the install looks for, wherever it was"""
    own = b'unlocked exe stand-in'
    real, S.accepted_originals = S.accepted_originals, lambda: ['0' * 32, hashlib.md5(own).hexdigest()]
    try:
        c.ok(S.own_original(game) is None and S.keep_original(out, game) is None and not (out / S.OWN_EXE).exists(),
             'own exe: none here, nothing taken along')
        given = tmp / 'elsewhere.exe'
        given.write_bytes(own)
        c.ok(S.keep_original(out, game, str(given)) and (out / S.OWN_EXE).read_bytes() == own, 'own exe: the file of --exe-source')
        c.ok(S.keep_original(out, game, str(given)) is None and any(S.OWN_EXE in line for line in S.copy_list(out, 'g')),
             'own exe: there already; COPY_TO_GAME.txt lists it')
        (out / S.OWN_EXE).unlink()
        other = make_game(tmp / 'own_game', b'original exe')
        (other / 'other name.unpacked.exe').write_bytes(own)
        with contextlib.redirect_stdout(io.StringIO()) as shown:
            rc = S.build_copy(other, tmp, kit, tmp / 'own_out', installer=fake)
        c.ok(rc == 0 and (tmp / 'own_out' / S.OWN_EXE).read_bytes() == own and S.OWN_EXE in shown.getvalue(),
             'own exe: build-copy takes it along (rc %s)' % rc)
    finally:
        S.accepted_originals = real


def test_copy_list(tmp: Path, out: Path, kit: Path, game: Path, fake: Path, c: Checks) -> None:
    """COPY_TO_GAME.txt by the measured state of the target (21.12.2026: the source exe was the kit exe, the Steam
    Machine had the Steam tru.exe and the RAD binkw32.dll)"""
    md5 = lambda data: hashlib.md5(data).hexdigest()   # noqa: E731
    lines = '\n'.join(S.copy_list(out, 'g'))
    c.ok(all('  %s' % n in lines for n in ('mods/', S.RECORD, 'tru.exe', 'binkw32.dll', 'ModLoader.asi'))
         and 'not measured' in lines, 'target not measured: tru.exe, binkw32.dll, ModLoader.asi listed, said so')
    machine = {'tru.exe': 'b36da327a320eab8b5c8464b27685840', 'binkw32.dll': '2f912c88c18c4aa65b2153339482f320',
               'ModLoader.asi': md5(b'loader asi')}
    lines = S.copy_list(out, 'g', machine)
    text = '\n'.join(lines)
    c.ok('tru.exe  (target: b36da327, the Steam original)' in text and 'binkw32.dll  (target: 2f912c88, the RAD' in text
         and not any(line.startswith('  ModLoader.asi') for line in lines) and 'not listed: ModLoader.asi' in text,
         'target Steam tru.exe + RAD binkw32.dll: both listed with the reason, ModLoader.asi the same: not listed')
    same = {'tru.exe': md5(b'patched'), 'binkw32.dll': md5(b'proxy dll'), 'ModLoader.asi': md5(b'loader asi')}
    lines = S.copy_list(out, 'g', same)
    c.ok([line.strip() for line in lines[1:3]] == ['mods/', S.RECORD] and len(lines) == 4,
         'target already has the same three: only mods/ and the record (%s)' % lines)
    lines = S.copy_list(out, 'g', {'tru.exe': md5(b'patched')})
    c.ok(any('binkw32.dll  (missing in the target)' in line for line in lines), 'a file missing in the target is listed')
    state = tmp / 'target_state.json'
    state.write_text(json.dumps({'files': machine}), encoding='utf-8')
    c.ok(S.read_target_state(state) == machine and S.read_target_state(None) is None, 'target state file read')
    state.write_text('{"no": 1}', encoding='utf-8')
    shown = io.StringIO()
    with contextlib.redirect_stdout(shown):
        rc = S.build_copy(game, tmp, kit, tmp / 'bout_bad', installer=fake, target_state=state)
    c.ok(rc == 2 and 'target-state' in shown.getvalue() and not (tmp / 'bout_bad').exists(),
         'a target state without "files": exit 2 before anything is staged')


def make_exe_kit(tmp: Path) -> tuple[Path, bytes, bytes] | None:
    """a kit with no files and an exe entry (source exe_a -> kit exe exe_b by a bsdiff4 patch); None without bsdiff4"""
    try:
        import bsdiff4
    except ImportError:
        return None
    exe_a, exe_b = b'steamless output stand-in ' * 40, b'kit exe stand-in ' * 60
    kit = tmp / 'xkit'
    (kit / 'patches').mkdir(parents=True)
    (kit / 'patches' / 'tru.exe.bsdiff').write_bytes(bsdiff4.diff(exe_a, exe_b))
    (kit / 'manifest.json').write_text(json.dumps({'build': 'X1', 'format': 3, 'files': [], 'exe': {
        'md5': hashlib.md5(exe_b).hexdigest(), 'source': {'md5': hashlib.md5(exe_a).hexdigest()},
        'patch': 'patches/tru.exe.bsdiff'}}), encoding='utf-8')
    return kit, exe_a, exe_b


def run_installer(*args: str) -> tuple[int, str, float]:
    """install_dlc.py as a process (no run log): exit code, stdout + stderr, seconds"""
    env = dict(os.environ, TRU_RUN_LOG='off')
    start = time.time()
    done = subprocess.run([sys.executable, '-I', '-X', 'utf8', str(HERE / 'install_dlc.py')] + list(args),
                          capture_output=True, text=True, encoding='utf-8', errors='replace', env=env)
    return done.returncode, done.stdout + done.stderr, time.time() - start


def test_exe_way(tmp: Path, c: Checks) -> None:
    """the exe way is decided before the build (install_dlc.exe_way): no way = check problem (note with --no-exe),
    build-copy stops before staging, install_dlc.py stops before its build in seconds; a way gives the kit exe; a kit
    folder without a readable manifest.json is a clear message, no traceback"""
    made = make_exe_kit(tmp)
    if made is None:
        print('  (bsdiff4 missing: exe-way tests skipped)')
        return
    kit, exe_a, exe_b = made
    import tru_extras                                  # its synthetic bigfile writer (empty archives)
    dlc = tmp / 'xdlc'
    dlc.mkdir()
    for name in ('pack10.000', 'pack11.000'):
        tru_extras._bigfile(str(dlc / name), {})
    game = make_game(tmp / 'xgame', b'a Steam original stand-in')
    for name in ('bigfile.000', 'patch.000'):
        tru_extras._bigfile(str(game / name), {}, '<')
    way = S.exe_way_report(game, kit)
    c.ok(way is not None and way['kind'] is None and 'Steamless' in (way['problem'] or ''),
         'no Steamless output: no way, the message names Steamless: %s' % way)
    report = S.check(str(game), None, str(kit), discover=False)
    codes = [p['code'] for p in report['problems']]
    c.ok('exe_no_way' in codes and not report['ready'], 'check: no exe way is a problem: %s' % codes)
    report = S.check(str(game), None, str(kit), discover=False, no_exe=True)
    c.ok('exe_no_way' not in [p['code'] for p in report['problems']]
         and 'exe_no_way_skipped' in [n['code'] for n in report['notes']], 'check --no-exe: a note, not a problem')
    out = tmp / 'xout'
    stop = S.build_copy_stop(game, kit, out, [])
    c.ok(stop is not None and 'before the build' in stop and not out.exists(), 'build-copy stops before staging')
    c.ok(S.build_copy_stop(game, kit, out, ['--no-exe']) is None, 'build-copy --no-exe goes on')
    rc, text, secs = run_installer('--game', str(game), '--dlc', str(dlc), '--kit', str(kit), '--no-extras', '--jobs', '1')
    stages = [p.name for p in game.iterdir() if p.name.startswith('mods')]
    c.ok(rc == 1 and 'PROBLEMS before the build (nothing was built' in text and not stages and secs < 30
         and not (game / S.RECORD).exists(), 'install without a way: stop before the build in %.1f s, nothing written '
         '(rc %s, %s)' % (secs, rc, text[-300:]))
    rc, text, _secs = run_installer('--game', str(game), '--dlc', str(dlc), '--kit', str(kit), '--no-extras', '--jobs', '1',
                                    '--no-exe')
    c.ok(rc == 0 and (game / 'tru.exe').read_bytes() == b'a Steam original stand-in' and (game / S.RECORD).is_file(),
         'install --no-exe goes on, tru.exe kept (rc %s, %s)' % (rc, text[-300:]))
    (game / 'tru.exe.unpacked.exe').write_bytes(exe_a)
    c.ok(S.exe_way_report(game, kit)['kind'] == 'source', 'the Steamless output by md5: way "source"')
    rc, text, _secs = run_installer('--game', str(game), '--dlc', str(dlc), '--kit', str(kit), '--no-extras', '--jobs', '1',
                                    '--reinstall')
    c.ok(rc == 0 and (game / 'tru.exe').read_bytes() == exe_b, 'with a way: the kit exe is written (rc %s, %s)' % (
        rc, text[-300:]))
    c.ok(S.exe_way_report(game, kit)['kind'] == 'same', 'tru.exe is the kit exe: way "same"')
    record = (game / S.RECORD).read_bytes()
    rc, text, _secs = run_installer('--game', str(game), '--extras-only', '--extra', 'x', '--no-extras')
    c.ok(rc == 1 and 'do not go together' in text and 'Traceback' not in text and (game / S.RECORD).read_bytes() == record,
         '--extras-only with --no-extras: a message, nothing changed (rc %s, %s)' % (rc, text[-300:]))
    test_kit_manifest(tmp, c, game, dlc)
    test_exe_message_language(tmp, c, kit)
    test_steam_original_staged(tmp, c, kit, exe_a)


class FakeBook:
    """an exe catalogue for the tests: one profile, made from the Steamless stand-in by a prefix and a byte of pack11"""

    def __init__(self, unpacked: bytes, target: bytes) -> None:
        """unpacked = the only input, target = what build() returns"""
        self.unpacked, self.target, self.built = unpacked, target, 0

    def profile(self, target_md5: str) -> str | None:
        """'t1' for the md5 of the target"""
        return 't1' if target_md5 == hashlib.md5(self.target).hexdigest() else None

    def needs_pack11(self, _profile: str) -> bool:
        """as the real recipe: a few values come from pack11.000"""
        return True

    def build(self, data: bytes, _profile: str, pack11: str | None) -> bytes:
        """the target from the stand-in; a damaged pack11.000 (stand-in: empty file) is a BuildError"""
        self.built += 1
        if data != self.unpacked or not pack11 or not os.path.getsize(pack11):
            raise ValueError('pack11.000 cannot be read')
        return self.target


def test_exe_catalogue(tmp: Path, c: Checks) -> None:
    """a kit without an exe patch: tru.exe from the player's exe with the exe catalogue and recipe (stand-ins), the
    kit's own patch only when the catalogue does not know the exe or pack11.000 is not there; every no-way message; the
    real catalogue knows its own exes"""
    import types
    import install_dlc as I
    real = I.exe_book()[1]
    c.ok(real is not None and real.profile('c2b13f5faef10b10eae89ae202085c47') == 'b318' and real.needs_pack11('b318')
         and real.profile('0' * 32) is None, 'the catalogue of this checkout: c2b13f5f = profile b318, takes values from pack11.000')
    steam, gog, unpacked, plain, port = (word.encode() * 30 for word in ('steam', 'gog', 'unpacked', 'plain', 'port'))
    md5 = {name: hashlib.md5(data).hexdigest() for name, data in dict(
        steam=steam, gog=gog, unpacked=unpacked, plain=plain, port=port).items()}
    book = FakeBook(unpacked, port)
    tool = types.SimpleNamespace(INPUTS=(md5['unpacked'], md5['gog'], md5['plain']), STEAMLESS_MD5=md5['unpacked'], BuildError=ValueError,
                                 normalise=lambda data: (unpacked, 'x') if data in (unpacked, gog, plain) else (data, '?'))
    saved = dict(I._BOOK), I.STEAM_EXE_MD5, I.GOG_EXE_MD5
    pack11 = tmp / 'pack11.000'
    pack11.write_bytes(b'x')
    x = dict(rel='tru.exe', md5=md5['port'], size=len(port), profile='t1')
    try:
        I._BOOK.update(book=(tool, book), why='')
        I.STEAM_EXE_MD5, I.GOG_EXE_MD5 = md5['steam'], md5['gog']
        _catalogue_ways(tmp, c, I, x, dict(steam=steam, gog=gog, unpacked=unpacked, plain=plain, port=port), str(pack11))
        _catalogue_no_ways(tmp, c, I, x, dict(steam=steam, gog=gog, port=port), str(pack11))
        _catalogue_patch(tmp, c, I, x, unpacked, port)
        _catalogue_check(tmp, c, x, steam, unpacked)
    finally:
        I._BOOK.clear()
        I._BOOK.update(saved[0])
        I.STEAM_EXE_MD5, I.GOG_EXE_MD5 = saved[1:]


def _exe_folder(tmp: Path, name: str, files: dict[str, bytes]) -> str:
    """a game folder stand-in with these files"""
    folder = make_game(tmp / name, files['tru.exe'])
    for rel, data in files.items():
        (folder / rel).write_bytes(data)
    return str(folder)


def _catalogue_ways(tmp: Path, c: Checks, I: object, x: dict, exe: dict[str, bytes], pack11: str) -> None:
    """every usable exe gives the port exe; the file names in the way; the original wins over a migration"""
    cases = {
        'unpacked': ({'tru.exe': exe['steam'], 'tru.exe.unpacked.exe': exe['unpacked']}, 'source', 'tru.exe.unpacked.exe'),
        'default': ({'tru.exe': exe['steam'], 'tru.exe.unpacked.exe': exe['plain']}, 'source', 'tru.exe.unpacked.exe'),
        'in_place': ({'tru.exe': exe['plain']}, 'source', 'tru.exe'),
        'gog': ({'tru.exe': exe['gog']}, 'gog', 'tru.exe'),
        'gog_backup': ({'tru.exe': b'older port', 'tru.exe.before_trudlcport_1': exe['gog']}, 'gog', 'tru.exe.before_trudlcport_1'),
        'best_first': ({'tru.exe': exe['plain'], 'tru.exe.unpacked.exe': exe['unpacked']}, 'source', 'tru.exe.unpacked.exe')}
    for name, (files, kind, used) in cases.items():
        lines: list[str] = []
        way = I.exe_way(_exe_folder(tmp, 'w_' + name, files), x, run=False, say=lines.append, pack11=pack11)
        made, why = I.make_kit_exe(way, x, 'no kit', pack11) if way['kind'] else (None, way['problem'])
        c.ok((way['kind'], way['file'], way['how'], way['profile']) == (kind, used, 'catalogue', 't1') and made == exe['port']
             and any('exe catalogue and recipe (profile t1)' in line for line in lines),
             'kit without an exe patch, %s: the port exe from %s (%s, %s, %s)' % (name, used, way['kind'], way['file'], why))
    same = I.exe_way(_exe_folder(tmp, 'w_same', {'tru.exe': exe['port']}), x, run=False, say=lambda line: None, pack11=pack11)
    c.ok(same['kind'] == 'same', 'tru.exe is the port exe already: way "same"')
    saved = I.migrate_exe
    asked: list[int] = []
    I.migrate_exe = lambda *_a, **_k: (asked.append(1), (None, None, 'none'))[1]
    try:
        way = I.exe_way(_exe_folder(tmp, 'w_order', {'tru.exe': b'older port', 'tru.exe.steamless_original': exe['unpacked']}), x,
                        say=lambda line: None, pack11=pack11)
    finally:
        I.migrate_exe = saved
    c.ok(way['kind'] == 'source' and not asked, 'an original next to an older port exe: built from it, no migration asked')


def _catalogue_no_ways(tmp: Path, c: Checks, I: object, x: dict, exe: dict[str, bytes], pack11: str) -> None:
    """no way: the code of the message for each case, and a build that fails is a message, no traceback"""
    changed = b'!' + exe['steam'][1:]
    cases = {
        'steam': ({'tru.exe': exe['steam']}, x, pack11, None),
        'other': ({'tru.exe': changed}, x, pack11, None),
        'other_gog': ({'tru.exe': b'!' + exe['gog'][1:], 'goggame-1.info': b'{}'}, x, pack11, None),
        'unpacked_bad': ({'tru.exe': exe['steam'], 'tru.exe.unpacked.exe': b'cut off'}, x, pack11, None),
        'exe_source': ({'tru.exe': exe['steam']}, x, pack11, 'nothing_here.exe'),
        'no_pack11': ({'tru.exe': exe['gog']}, x, None, None),
        'kit_unknown': ({'tru.exe': exe['gog']}, dict(x, md5='0' * 32), pack11, None)}
    for name, (files, entry, pack, source) in cases.items():
        way = I.exe_way(_exe_folder(tmp, 'n_' + name, files), entry, exe_source=source, run=False, say=lambda line: None,
                        pack11=pack)
        c.ok(way['kind'] is None and way['msg']['code'] == name and way['problem'].startswith('tru.exe: ')
             and '{' not in way['problem'], 'no way, %s: %s' % (name, way['msg']))
    game = _exe_folder(tmp, 'n_later', {'tru.exe': exe['gog']})
    c.ok(I.exe_way(game, x, run=False, say=lambda line: None)['kind'] == 'gog',
         'pack11.000 not looked for yet (check): the exe way itself is fine')
    empty = tmp / 'empty11'
    empty.write_bytes(b'')
    way = I.exe_way(game, x, run=False, say=lambda line: None, pack11=str(empty))
    made, why = I.make_kit_exe(way, x, 'no kit', str(empty))
    c.ok(made is None and 'could not be made' in why and 'pack11.000 cannot be read' in why, 'a damaged pack11.000: %s' % why)


def _catalogue_patch(tmp: Path, c: Checks, I: object, x: dict, unpacked: bytes, port: bytes) -> None:
    """a kit with its own exe patch: the catalogue first, the patch without pack11.000 and for an unknown exe"""
    try:
        import bsdiff4
    except ImportError:
        print('  (bsdiff4 missing: kit patch tests skipped)')
        return
    kit = tmp / 'pkit'
    (kit / 'patches').mkdir(parents=True)
    other = b'an exe the catalogue does not know ' * 9
    (kit / 'patches' / 'tru.exe.bsdiff').write_bytes(bsdiff4.diff(unpacked, port))
    (kit / 'patches' / 'other.bsdiff').write_bytes(bsdiff4.diff(unpacked, other))
    source = dict(md5=hashlib.md5(unpacked).hexdigest())
    known = dict(x, patch='patches/tru.exe.bsdiff', source=source)
    unknown = dict(rel='tru.exe', md5=hashlib.md5(other).hexdigest(), patch='patches/other.bsdiff', source=source)
    game = _exe_folder(tmp, 'p_game', {'tru.exe': unpacked})
    for label, entry, pack, how, want in (('known exe', known, str(tmp / 'pack11.000'), 'catalogue', port),
                                          ('known exe, no pack11.000', known, None, 'patch', port),
                                          ('unknown exe', unknown, str(tmp / 'pack11.000'), 'patch', other)):
        lines: list[str] = []
        way = I.exe_way(game, entry, run=False, say=lines.append, pack11=pack)
        made, why = I.make_kit_exe(way, entry, str(kit), pack)
        c.ok(way['how'] == how and made == want and any(('exe patch of the kit (' in line) == (how == 'patch') and 'made from' in line
                                                       for line in lines), 'kit with a patch, %s: %s (%s, %s)' % (label, how, lines, why))
    made, why = I.make_kit_exe(way, dict(unknown, patch='patches/gone.bsdiff'), str(kit), None)
    c.ok(made is None and 'gone.bsdiff' in why, 'a missing patch file is a message: %s' % why)


def _catalogue_check(tmp: Path, c: Checks, x: dict, steam: bytes, unpacked: bytes) -> None:
    """the check with a kit without an exe patch: way and source file in the report, --dlc1-only without pack11.000"""
    kit = tmp / 'ckit'
    kit.mkdir()
    (kit / 'manifest.json').write_text(json.dumps({'build': 'C1', 'format': 4, 'files': [], 'exe': x}), encoding='utf-8')
    game = _exe_folder(tmp, 'c_game', {'tru.exe': steam})
    source = tmp / 'elsewhere.exe'
    source.write_bytes(unpacked)
    nothing = tmp / 'no_dlc'
    nothing.mkdir()

    def codes(**options: object) -> tuple[dict, list[str]]:
        """the exe way and the problem codes of a check"""
        report = S.check(game, str(nothing), str(kit), discover=False, **options)
        return report['stages']['exe_way'], [p['code'] for p in report['problems']]
    way, found = codes()
    c.ok(way['msg']['code'] == 'steam' and 'exe_no_way' in found, 'check: the Steam original alone is NOT READY (%s)' % found)
    way, found = codes(more=['--exe-source', str(source)])
    c.ok((way['kind'], way['source'], way['how']) == ('source', 'elsewhere.exe', 'catalogue') and 'exe_no_way' not in found
         and 'dlc_missing' in found, 'check with the exe source of the settings: a way (%s, %s)' % (way, found))
    way, found = codes(more=['--dlc1-only', '--exe-source', str(source)])
    c.ok(way['msg']['code'] == 'no_pack11' and found.count('dlc_missing') == 1,
         'check --dlc1-only without pack11.000: said by the exe way, only pack10.000 reported missing (%s)' % found)
    stop = S.build_copy_stop(Path(game), kit, tmp / 'c_out', ['--dlc1-only', '--exe-source', str(source)], nothing)
    c.ok(stop is not None and 'pack11.000' in stop, 'build-copy --dlc1-only without pack11.000 stops before staging')
    info = S.ExeInfo('tru.exe', 'm')
    info.kind = 'steamless_norealign'
    problems: list = []
    notes: list = []
    S._stage_findings(dict(exe=S.asdict(info)), problems, notes)
    c.ok(not problems and [n.code for n in notes] == ['norealign'] and S.kit_relation(info, S.ExeInfo('k', 'k')) == 'original',
         'the Steamless output of the default options: a note, an original for the kit relation')


def test_steam_original_staged(tmp: Path, c: Checks, kit: Path, exe_a: bytes) -> None:
    """build-copy stages the Steam original under another name (by md5) and its Steamless output, hard-linked (a copy
    with --link-mode copy), so the staged folder gives the same exe way and message as the game folder (V4)"""
    import install_dlc as I
    steam = b'Steam original stand-in'
    saved = I.STEAM_EXE_MD5
    I.STEAM_EXE_MD5 = hashlib.md5(steam).hexdigest()   # the stand-in counts as the Steam original
    try:
        game = make_game(tmp / 'sgame', b'port exe stand-in')
        (game / 'tru_steam_b36da327.exe').write_bytes(steam)
        (game / 'uninstall.exe').write_bytes(b'not ours')
        c.ok(S.staged_exe_names(game) == {'tru.exe', 'tru_steam_b36da327.exe'},
             'staged exe names: tru.exe + the Steam original by md5, not other exes: %s' % S.staged_exe_names(game))
        direct = S.exe_way_report(game, kit)
        stop = S.build_copy_stop(game, kit, tmp / 'sout_stop', [])
        c.ok(direct['msg']['code'] == 'steam_named' and stop is not None and direct['problem'] in stop
             and not (tmp / 'sout_stop').exists(),
             'build-copy stops with the same message as the game folder (Steam original named): %s' % stop)
        out = tmp / 'sout'
        lines = S.stage_game(game, out, 'hardlink')
        linked = out / 'tru_steam_b36da327.exe'
        c.ok(linked.read_bytes() == steam and os.path.samefile(linked, game / 'tru_steam_b36da327.exe')
             and 'hardlink tru_steam_b36da327.exe (Steam original by md5)' in lines and not (out / 'uninstall.exe').exists(),
             'Steam original staged as a hard link, other exes not: %s' % lines)
        staged = S.exe_way_report(out, kit)
        c.ok(staged['problem'] == direct['problem'].replace(str(game), str(out)),
             'staged folder: the same exe message as the game folder')
        (out / 'mods').mkdir()                         # as an earlier build-copy left it
        again = S.stage_game(game, out, 'hardlink')
        c.ok('kept tru_steam_b36da327.exe' in again, 'an earlier build-copy folder keeps the linked Steam original')
        copied = S.stage_game(game, tmp / 'sout_copy', 'copy')
        c.ok('copy tru_steam_b36da327.exe (Steam original by md5)' in copied
             and not os.path.samefile(tmp / 'sout_copy' / 'tru_steam_b36da327.exe', game / 'tru_steam_b36da327.exe'),
             '--link-mode copy: the Steam original as a copy')
        (game / 'tru_steam_b36da327.unpacked.exe').write_bytes(exe_a)          # its Steamless output = the kit source
        c.ok(S.build_copy_stop(game, kit, tmp / 'sout_way', []) is None
             and 'tru_steam_b36da327.unpacked.exe' in S.staged_exe_names(game),
             'with its Steamless output there is a way among the staged files, and the output is staged')
        S.stage_game(game, tmp / 'sout_way', 'hardlink')
        c.ok(S.exe_way_report(tmp / 'sout_way', kit)['kind'] == 'source', 'staged folder: way "source" as in the game folder')
    finally:
        I.STEAM_EXE_MD5 = saved


def test_exe_message_language(tmp: Path, c: Checks, kit: Path) -> None:
    """install_dlc.py's message without an exe way: English in its own output and in the JSON, translated in the
    check's text output (md5 values and file names unchanged), the same in a German and an Italian check"""
    game = make_game(tmp / 'lgame', b'another exe stand-in')
    report = S.check(str(game), None, str(kit), discover=False)
    problem = next(p for p in report['problems'] if p['code'] == 'exe_no_way')
    way = report['stages']['exe_way']
    c.ok(way['msg']['code'] == 'other' and problem['args'] == [way['problem']] and 'Your tru.exe is' in problem['text'],
         'JSON: the English message in args and text, its code in exe_way.msg: %s' % way['msg'])
    current = hashlib.md5(b'another exe stand-in').hexdigest()
    lines = {code: '\n'.join(S.render(report, S.Texts(code))) for code in S.LANGUAGES}
    c.ok('Deine tru.exe ist %s' % current in lines['de'] and 'Your tru.exe is' not in lines['de']
         and 'tru.exe.unpacked.exe' in lines['de'], 'German check: the exe message in German, md5 kept')
    c.ok('Il tuo tru.exe è %s' % current in lines['it'] and 'Your tru.exe is' not in lines['it'],
         'Italian check: the exe message in Italian')
    c.ok(way['problem'] in lines['en'], 'English check: install_dlc.py\'s message word for word')
    noexe = S.check(str(game), None, str(kit), discover=False, no_exe=True)
    c.ok(noexe['no_exe'] is True and 'Deine tru.exe ist' in '\n'.join(S.render(noexe, S.Texts('de'))),
         'check --no-exe: the note shows the German message too, report no_exe = true')


def test_exe_messages(tmp: Path, c: Checks) -> None:
    """the no-way messages (install_dlc.EXE_MESSAGES): the English language file has the same text for every code,
    the codes are chosen as before (older build, Steam original under another name with / without the clang hint,
    Steam original, a chain-stage exe that only lacks clang, any other exe); the migration note only where the
    install really starts from the original exe (V2); missing numpy only as the launcher's module (V1)"""
    import install_dlc as I
    english = S.Texts('en')
    differ = [code for code, text in I.EXE_MESSAGES.items() if english.get('Setup.ExeMsg.' + code) != text]
    c.ok(not differ, 'Setup.ExeMsg.<code> (en) = install_dlc.EXE_MESSAGES word for word: %s' % differ)
    x = dict(md5='k' * 32, source=dict(md5='s' * 32))
    folder = str(tmp)
    nowhere = lambda path: False                       # noqa: E731  (no tru.exe.steam_original here)
    blocked = dict(source='tru.exe', label='49 mission', reason='clang is needed', clang_stages=['50 continue', '52 veincam'])
    cases = {
        'steam': (I.STEAM_EXE_MD5, [], None),
        'other': ('o' * 32, [], None),
        'chain_clang': ('o' * 32, [], blocked),
        'steam_named': ('o' * 32, [os.path.join(folder, 'tru_steam_b36da327.exe')], None),
        'steam_named_clang': ('o' * 32, [os.path.join(folder, 'tru_steam_b36da327.exe')], blocked),
        'other_blocked': ('o' * 32, [], dict(blocked, clang_stages=[]))}
    for name, (cur, named, block) in cases.items():
        code, args = I.no_way_message(folder, x, cur, nowhere, named, block)
        c.ok(code == name.replace('_blocked', ''), 'no-way message %s: code %s' % (name, code))
    kept = lambda path: path.endswith('tru.exe.steam_original')      # noqa: E731
    code, args = I.no_way_message(folder, x, 'o' * 32, kept, [], blocked)
    c.ok(code == 'older_build' and args == ['o' * 32, 's' * 32], 'tru.exe.steam_original kept: older build')
    code, args = I.no_way_message(folder, x, 'o' * 32, nowhere, [], blocked)
    text = I.EXE_MESSAGES[code].format(*args)
    c.ok('49 mission' in text and '50 continue, 52 veincam' in text and I.STEAM_EXE_MD5 in text
         and text.startswith('tru.exe: need the Steamless-unpacked v1.1 exe'),
         'chain stage without clang: names clang and the Steam original, same first words: %s' % text)
    mig = dict(source='tru.exe', source_stage='49 mission', target='t' * 32, target_label='52 veincam', ready=False,
               reason='clang is needed (stages 50 continue) and was not found: --clang DIR or CLANG_DIR', steps=['50 continue'],
               clang_stages=['50 continue'])
    for kind, shown in ((None, False), ('source', True), ('gog', True), ('migrate', False)):
        notes: list = []
        S._stage_findings(dict(migration=mig, exe_way=dict(kind=kind)), [], notes)
        c.ok(('exe_migrate_no' in [n.code for n in notes]) == shown,
             'migration note "starts from the original exe" with way %s: %s' % (kind, 'shown' if shown else 'not shown'))
    notes = []
    S._stage_findings(dict(migration=mig, exe_way=None), [], notes)
    note = S.asdict(notes[0]) if notes else None
    c.ok(note is not None and 'clang wird gebraucht (Stufen 50 continue)' in S.finding_text(note, S.Texts('de'))
         and note['text'].endswith('CLANG_DIR); the install starts from the original exe'),
         'no kit (way unknown): note kept, reason translated, JSON text English: %s' % note)
    env = _env(False, 'none', 'ff', 'steamos')
    env['ffmpeg']['xma'] = True
    problems: list = []
    notes = []
    S._env_findings(env, problems, notes)
    c.ok([n.code for n in notes] == ['modules'] and not problems, 'numpy missing: only the modules note (the launcher sets it '
         'up), no "stops before the build": %s' % [n.code for n in notes])
    texts = S.Texts('en')
    shown = [S.native_text(state, texts) for state in (dict(env['native'], native=True, md5='a5e8556d00'), env['native'])]
    c.ok('launcher' in shown[0] and 'a5e8556d' in shown[0] and 'launcher' in shown[1] and 'cannot run' not in ''.join(shown),
         'conversion line without numpy: after the launcher\'s setup, native when the library loads: %s' % shown)
    broken = dict(_env(True, 'none', 'ff', 'steamos'))
    problems, notes = [], []
    S._env_findings(broken, problems, notes)
    c.ok('no_numpy' in [n.code for n in notes], 'numpy there but the converters cannot run: no_numpy stays')


def test_kit_manifest(tmp: Path, c: Checks, game: Path, dlc: Path) -> None:
    """a kit folder without manifest.json, with broken JSON or with JSON that is no kit: one message with the path,
    exit 1, no traceback (install_dlc.py and build-copy)"""
    cases = {'nokit': None, 'badkit': '{"build": "X1", "files": [', 'listkit': '[1, 2]'}
    for name, content in cases.items():
        folder = tmp / name
        folder.mkdir()
        if content is not None:
            (folder / 'manifest.json').write_text(content, encoding='utf-8')
        rc, text, _secs = run_installer('--game', str(game), '--dlc', str(dlc), '--kit', str(folder), '--no-extras')
        c.ok(rc == 1 and 'Traceback' not in text and str(folder) in text and 'manifest.json' in text
             and 'nothing was built' in text, '%s: install_dlc.py message, exit 1 (rc %s, %s)' % (name, rc, text[-300:]))
        stop = S.build_copy_stop(game, folder, tmp / (name + '_out'), [])
        c.ok(stop is not None and 'manifest.json' in stop and not (tmp / (name + '_out')).exists(),
             '%s: build-copy stops before staging: %s' % (name, stop))


def test_missing_packs(tmp: Path, c: Checks) -> None:
    """a package the kit's files are made from and that is not there is named before the build"""
    import install_dlc as I
    files = [dict(rel='a.drm', source=dict(archive='pack10.000')), dict(rel='b.drm', source=dict(archive='pack11.000')), dict(rel='f.drm', source=dict(archive='pack2.000')),
             dict(rel='c.drm', source=dict(archive='pack99.000')), dict(rel='d.drm', source=dict(archive='patch.000')),
             dict(rel='e.txt', source=None)]
    lines = I.missing_packs(files, {'pack10.000': 'x'}, 'DLCDIR')
    c.ok(len(lines) == 2 and lines[0].startswith('pack11.000: 1 file(s)') and 'b.drm' in lines[0] and 'DLCDIR' in lines[0]
         and lines[1].startswith('pack99.000: 1 file(s)') and 'does not know' in lines[1], 'missing packages: %s' % lines)
    c.ok(I.missing_packs([f for f in files if f['rel'] not in ('b.drm', 'c.drm')], {'pack10.000': 'x'}, 'DLCDIR') == [], 'all packages there: nothing said')
    saved = I.avail_ram_mb, I.physical_cores
    try:
        I.physical_cores = lambda: 6
        jobs = {}
        for ram in (600, 900, 2450, 16000):
            I.avail_ram_mb = lambda ram=ram: ram
            jobs[ram] = I.auto_jobs(494)[0]
    finally:
        I.avail_ram_mb, I.physical_cores = saved
    c.ok(jobs == {600: 1, 900: 2, 2450: 6, 16000: 6}, 'worker processes on 6 cores by free RAM: %s' % jobs)


def test_verdict(tmp: Path, c: Checks) -> None:
    """READY only when a build can run here: modules missing = READY AFTER SETUP (the launcher sets them up), ffmpeg
    without XMA is a problem when the kit converts audio"""
    env = _env(False, 'none', 'ff', 'windows')
    problems: list = []
    notes: list = []
    S._env_findings(env, problems, notes, audio=True)
    c.ok([p.code for p in problems] == ['no_xma'] and 'modules' in [n.code for n in notes],
         'kit with audio, ffmpeg without XMA: a problem; modules a note: %s / %s' % (problems, notes))
    base = dict(ready=True, launcher_sets_up=['bsdiff4', 'numpy'])
    c.ok(S.verdict(base) == ('Setup.Verdict.after_setup', ['bsdiff4, numpy']), 'modules missing: READY AFTER SETUP')
    c.ok(S.verdict(dict(base, launcher_sets_up=[])) == ('Setup.Verdict.ready', []), 'nothing missing: READY')
    c.ok(S.verdict(dict(base, ready=False))[0] == 'Setup.Verdict.not_ready', 'a problem: NOT READY')
    kit = tmp / 'akit'
    kit.mkdir()
    (kit / 'manifest.json').write_text(json.dumps({'files': [{'aux': ['audio']}]}), encoding='utf-8')
    c.ok(S.kit_builds_audio(kit) is True and S.kit_builds_audio(None) is None, 'kit with audio parts found')
    report = S.check(None, None, str(kit), discover=False)
    c.ok(report['build_ready'] == (report['ready'] and not report['launcher_sets_up'])
         and isinstance(report['launcher_sets_up'], list), 'report: build_ready and launcher_sets_up')


def test_texts(tmp: Path, c: Checks) -> None:
    """every key of the English file in every other language with the same placeholders, no key English does not have;
    a flag; render() without gaps; a text missing in one language is the English one; the language of the system"""
    english = S.Texts('en')
    wanted = english.table.get('texts', {})
    c.ok(sorted(english.available()) == sorted(S.LANGUAGES), 'a file for every language: %s' % english.available())
    for code in S.LANGUAGES[1:]:
        other = S.Texts(code)
        c.ok(other.code == code == other.meta('code') and other.meta('name') and other.table.get('flag', {}).get('colors'),
             'language file %s present, with its name and flag' % code)
        texts = other.table.get('texts', {})
        missing, unknown = sorted(set(wanted) - set(texts)), sorted(set(texts) - set(wanted))
        c.ok(not missing and not unknown, '%s: keys missing: %s, not in English: %s' % (code, missing[:8], unknown[:8]))
        wrong = [k for k, v in wanted.items() if k in texts and _placeholders(v) != _placeholders(texts[k])]
        c.ok(not wrong, '%s: placeholders differ: %s' % (code, wrong[:8]))
        dashes = [k for k, v in texts.items() if chr(0x2013) in v or chr(0x2014) in v]
        c.ok(not dashes, '%s: no long dashes: %s' % (code, dashes[:8]))
        names = _named_buttons(texts)
        c.ok(not names, '%s: a text names a button that is called something else: %s' % (code, names[:8]))
        other.table = dict(other.table, texts={k: v for k, v in texts.items() if k != 'Check'})
        c.ok(other.get('Check') == wanted['Check'] and other.get('Close') == texts['Close'], '%s: a missing text is the English one' % code)
    _system_language(c)
    report = sample_report()
    for code in S.LANGUAGES:
        tr = S.Texts(code)
        lines = S.render(report, tr)
        c.ok(len(lines) > 20 and not tr.missing, '%s render: missing keys %s' % (code, sorted(tr.missing)[:8]))


# texts that tell the player to use a button or a section, and the text of that button: (key, key of what it names)
NAMED = (('Idle', 'Check'), ('Gui.ConfirmInstall', 'Restore'), ('Gui.NeedKit', 'Check'), ('Gui.DlcNotFound', 'Gui.Change'),
         ('Gui.GameNotFound', 'Gui.Change'), ('Gui.Problem.no_dlc', 'Gui.Change'), ('Gui.Problem.no_dlc', 'Gui.DlcSection'),
         ('Gui.Problem.no_game', 'Gui.Change'), ('Gui.Problem.no_game', 'Gui.GameSection'), ('Gui.Tools.Hint', 'Gui.Install'),
         ('Gui.Tools.Off', 'Gui.Tools.Section'), ('Gui.Reason.ffmpeg', 'Gui.SettingsTitle'), ('Gui.Reason.ffmpeg', 'Gui.Tab.tools'),
         ('Gui.Reason.dlc', 'Gui.DlcSection'), ('Gui.Dev.NoHost', 'Gui.Con.Title'), ('Gui.Dev.Note', 'Gui.Con.Title'),
         ('Gui.ExeMsg.exe_source', 'Gui.Set.Tool.gui_exe_source'), ('Gui.ExeMsg.steam', 'Check'), ('Gui.WhereWhy.no_pc', 'Check'),
         ('Gui.Tu.None', 'Gui.More'), ('Gui.Problem.tu_missing', 'Gui.More'), ('Gui.Why.more', 'Gui.More'))


def _named_buttons(texts: dict) -> list[str]:
    """the entries of NAMED whose text does not hold the name of the button as this language writes it (its arrow left out)"""
    return ['%s: %s' % (key, texts[name]) for key, name in NAMED if key in texts and name in texts
            and texts[name].rstrip(' ▾▴').lower() not in texts[key].lower()]


def _system_language(c: Checks) -> None:
    """the language of the environment before the one of Windows; a language without a file is English"""
    names = ('TRU_LANG', 'LC_ALL', 'LC_MESSAGES', 'LANG')
    kept = {name: os.environ.pop(name) for name in names if name in os.environ}
    try:
        for value, code in (('fr_FR.UTF-8', 'fr'), ('es_MX.UTF-8', 'es'), ('de_AT', 'de'), ('it', 'it'), ('en_GB.UTF-8', 'en')):
            os.environ['LANG'] = value
            c.ok(S.system_language() == code, 'LANG=%s: %s' % (value, S.system_language()))
    finally:
        os.environ.pop('LANG', None)
        os.environ.update(kept)
    found = [S.windows_language(lang_id) for lang_id in (0x040c, 0x0c0c, 0x0c0a, 0x080a, 0x0407, 0x0410, 0x0809, 0x0415)]
    c.ok(found == ['fr', 'fr', 'es', 'es', 'de', 'it', 'en', 'en'], 'the language of Windows, any region: %s' % found)


def _env(numpy_ok: bool, runs: str, ffmpeg_path: str | None, platform_key: str) -> dict:
    """an environment dict for _env_findings"""
    state = dict(native=runs == 'native', path='p', md5=None, reason='no library at p', numpy=numpy_ok, runs=runs)
    return dict(modules={'bsdiff4': ['1', '1'], 'numpy': ['2' if numpy_ok else None, '2']}, tkinter='yes',
                ffmpeg=dict(path=ffmpeg_path, version='', xma=False), native=state, platform_key=platform_key)


def _codes(env: dict) -> list[str]:
    """finding codes of _env_findings (problems must stay empty: the environment only gives notes)"""
    problems: list = []
    notes: list = []
    S._env_findings(env, problems, notes)
    return ['PROBLEM'] * len(problems) + [n.code for n in notes]


def _number_in(path: Path, pattern: str) -> str | None:
    """the number a pattern finds in a source file"""
    import re
    found = re.search(pattern, path.read_text(encoding='utf-8'), re.M)
    return found.group(1) if found else None


def test_native(tmp: Path, c: Checks) -> None:
    """numpy / ffmpeg missing give notes with the vendor way; the ABI number is the same in the library's source, in
    trufast.py and in the check (standard library)"""
    codes = _codes(_env(False, 'none', None, 'windows'))
    c.ok(codes == ['modules', 'no_ffmpeg', 'ffmpeg_way_windows'], 'no numpy, no ffmpeg (numpy only as a module the '
         'launcher sets up): %s' % codes)
    codes = _codes(_env(True, 'numpy', 'ff', 'steamos'))
    c.ok(codes == ['no_xma', 'ffmpeg_way_steamos', 'native_missing'], 'ffmpeg without XMA, no library: %s' % codes)
    codes = _codes(dict(_env(True, 'native', None, 'macos'), ffmpeg=dict(path='ff', version='', xma=True)))
    c.ok(codes == [], 'all there: %s' % codes)
    text = S.Texts('en').get('Setup.Problem.ffmpeg_way_windows')
    c.ok('winget install Gyan.FFmpeg' in text and 'gyan.dev' in text, 'Windows way names winget and gyan.dev')
    tools = HERE.parent / 'tools'
    abis = (_number_in(tools / 'trufast.py', r'^ABI = (\d+)'), _number_in(tools / 'native' / 'trufast.c', r'^#define TF_ABI (\d+)'))
    c.ok(set(abis) == {str(S.tru_find.NATIVE_ABI)}, 'the ABI is the same in trufast.py, trufast.c and the check: %s' % (abis,))


# test_native_rule: case -> (what lies in tools/ and in tools/native/, environment, ABI of this port, native or not). 'real' = a
# copy of the library, 'junk' = no library, 'other' = a library without tf_abi
NATIVE_CASES = {
    'tools': (('real', None), {}, 1, True),
    'native': ((None, 'real'), {}, 1, True),
    'both': (('real', 'real'), {}, 1, True),
    'none': ((None, None), {}, 1, False),
    'junk': (('junk', None), {}, 1, False),
    'junk_first': (('junk', 'real'), {}, 1, True),
    'other': ((None, 'other'), {}, 1, False),
    'abi': ((None, 'real'), {}, 2, False),
    'off': ((None, 'real'), {'TRU_NO_NATIVE': '1'}, 1, False),
}


def _library() -> Path | None:
    """the native library of this checkout, None when it is not built"""
    return next((Path(p) for p in S.tru_find.native_places() if Path(p).is_file()), None)


def build_native_trees(root: Path, library: Path) -> None:
    """one tree per case: tools/trufast.py of this checkout (with the ABI of the case) and the libraries"""
    import _ctypes
    other = getattr(_ctypes, '__file__', None)             # any other library of this Python
    content = {'real': library.read_bytes(), 'junk': b'not a library', 'other': Path(other).read_bytes() if other else b''}
    source = (HERE.parent / 'tools' / 'trufast.py').read_text(encoding='utf-8')
    for case, (places, _env_, abi, _native) in NATIVE_CASES.items():
        tools = root / case / 'tools'
        (tools / 'native').mkdir(parents=True)
        (tools / 'trufast.py').write_text(source.replace('\nABI = 1\n', '\nABI = %d\n' % abi), encoding='utf-8')
        for folder, what in zip((tools, tools / 'native'), places):
            if what:
                (folder / S.tru_find.NATIVE_NAME).write_bytes(content[what])


def native_probe(root: Path) -> int:
    """child process of test_native_rule (the libraries stay loaded until it ends): per case the check's answer
    (tru_find.native_state), the hardware JSON's (tru_platform.expected_backend) and the library trufast.py loaded, as
    JSON lines"""
    import importlib.util
    import tru_platform as P
    for case, (_places, env, abi, _native) in NATIVE_CASES.items():
        os.environ.pop(S.tru_find.NATIVE_OFF, None)
        os.environ.update(env)
        S.tru_find.NATIVE_ABI = abi
        tools = root / case / 'tools'
        spec = importlib.util.spec_from_file_location('trufast_' + case, tools / 'trufast.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        print(json.dumps(dict(case=case, check=S.tru_find.native_state(os.environ, True, tools=str(tools)),
                              expected=P.expected_backend(tools), loaded=module.lib._name if module.lib else None)), flush=True)
    return 0


def test_native_rule(tmp: Path, c: Checks) -> None:
    """one search rule for the native library: in every case the check, the hardware JSON and trufast.py itself give the
    same answer and the same file; without it the reason names both places"""
    library = _library()
    if not S.tru_find.numpy_present() or library is None:
        print('  (numpy or the native library missing: the search rule is not compared)')
        return
    build_native_trees(tmp, library)
    env = {k: v for k, v in os.environ.items() if k != S.tru_find.NATIVE_OFF}
    probe = subprocess.run([sys.executable, '-I', str(Path(__file__).resolve()), '--native-probe', str(tmp)],
                           capture_output=True, text=True, timeout=300, env=env)
    rows = [json.loads(line) for line in probe.stdout.splitlines() if line.startswith('{')]
    c.ok(probe.returncode == 0 and len(rows) == len(NATIVE_CASES), 'native probe ran: exit %d, %d rows, %s' % (
        probe.returncode, len(rows), probe.stderr[-400:]))
    for row in rows:
        want, check = NATIVE_CASES[row['case']][3], row['check']
        same = os.path.normcase(row['loaded'] or '') == (os.path.normcase(check['path']) if want else '')
        c.ok(check['native'] == want and (row['expected'] == 'native') == want and same, '%s: %s' % (row['case'], row))
        if row['case'] == 'none':
            c.ok(check['reason'].startswith('no library at') and check['reason'].count(' or ') == 1, 'none: both places named: %s' % check['reason'])


def test_reason_texts(tmp: Path, c: Checks) -> None:
    """the last English parts of a German / Italian check: the ModLoader state, the migration reasons other than clang
    (the patterns match the texts of tools/exe_migrate.py), tkinter yes / no - English word for word as before"""
    reasons = {
        'unknown': 'the input md5 0123456789abcdef0123456789abcdef is not in the hash list',
        'blocked': 'a path exists, but 1 step(s) cannot run from this checkout: 53 x: placeholder script',
        'no_path': 'no path from 817b2ddc (49 mission) to c2b13f5f (52 veincam): newer, on another branch, or not linked by '
                   'input_md5',
    }
    source = (HERE.parent / 'tools' / 'exe_migrate.py').read_text(encoding='utf-8')
    for literal in ("'the input md5 %s is not in the hash list'", "'a path exists, but %d step(s) cannot run from this "
                    "checkout: %s'", "'no path from %s (%s) to %s (%s): newer, on another branch, or not linked by "
                    "input_md5'"):
        c.ok(literal in source, 'tools/exe_migrate.py still has the reason %s' % literal)
    en, de, it = S.Texts('en'), S.Texts('de'), S.Texts('it')
    for code, reason in reasons.items():
        part = S.migration_reason_part(dict(reason=reason, clang_stages=[]))
        c.ok(isinstance(part, dict) and part['key'] == 'Setup.MigReason.' + code and S.part_text(part, en) == reason and
             S.part_text(part, de) != reason and S.part_text(part, it) != reason,
             'migration reason %s: English word for word, German / Italian translated (%s / %s)' % (
                 code, S.part_text(part, de) if isinstance(part, dict) else part, S.part_text(part, it) if isinstance(
                     part, dict) else part))
    c.ok(S.migration_reason_part(dict(reason='something new', clang_stages=[])) == 'something new',
         'an unknown migration reason stays English')
    game = tmp / 'game'
    game.mkdir()
    states = []
    for setup in ('none', 'rad', 'proxy', 'asi'):
        if setup == 'rad':
            (game / 'binkw32.dll').write_bytes(b'')
        if setup == 'proxy':
            (game / 'binkw32.dll').write_bytes(b'proxy')
        if setup == 'asi':
            (game / 'ModLoader.asi').write_bytes(b'asi')
        states.append(S.tru_find.modloader_state(str(game)))
    c.ok([code for _ok, code in states] == ['no_bink', 'no_asi', 'no_asi', 'found'] and states[-1][0],
         'ModLoader states: %s' % states)
    finding = dict(code='modloader', args=['binkw32.dll missing'], parts=[S.modloader_part('no_bink')])
    c.ok(S.finding_text(finding, en) == en.get('Setup.Problem.modloader', 'binkw32.dll missing') and
         'binkw32.dll fehlt' in S.finding_text(finding, de) and 'manca binkw32.dll' in S.finding_text(finding, it),
         'ModLoader note: English as before, German / Italian translated')
    for code, text in S.tru_find.MODLOADER_TEXTS.items():
        c.ok(en.get('Setup.ModLoader.' + code) == text and S.tru_find.modloader(str(game))[1] in
             S.tru_find.MODLOADER_TEXTS.values(), 'ModLoader %s: the English text is tru_find\'s' % code)
    c.ok(S.yes_no_text('yes (Tk 9.0)', en) == 'yes (Tk 9.0)' and S.yes_no_text('yes (Tk 9.0)', de) == 'ja (Tk 9.0)' and
         S.yes_no_text('no (No module named tkinter)', it) == 'no (No module named tkinter)' and
         S.yes_no_text('nothing', de) == 'nothing', 'tkinter yes / no in the language of the check')


def _placeholders(text: str) -> list[str]:
    """the {0}, {1} ... of a text, sorted"""
    import re
    return sorted(re.findall(r'\{\d+\}', text))


def sample_report() -> dict:
    """a report that touches every text branch"""
    exe = dict(name='tru.exe', md5='c2b1', kind='stage', stage='52 veincam', stage_no=52, label='x', status='list')
    backup = dict(exe, name='tru.exe.ours', kind='fork', stage='-', status='unsure')
    finding_codes = ('not_game', 'no_game', 'norealign', 'exe_unknown', 'exe_newer', 'exe_no_way',
                     'exe_no_way_skipped', 'record_bad', 'running',
                     'no_dlc', 'dlc_size', 'dlc_md5', 'dlc_missing', 'low_space', 'modules', 'no_ffmpeg', 'no_xma',
                     'no_tk', 'modloader', 'tu_missing', 'tu_optional', 'dlc_packed', 'dlc_version', 'pkg_cut', 'pkg_damaged', 'pkg_prototype',
                     'pkg_title', 'pkg_space', 'proton_launch',
                     'flatpak_cards', 'no_numpy', 'native_missing',
                     'ffmpeg_way_windows', 'ffmpeg_way_steamos', 'ffmpeg_way_linux', 'ffmpeg_way_macos')
    findings = [dict(code=code, args=['a', 'b'], text='') for code in finding_codes]
    import install_dlc
    findings += [dict(code='exe_no_way', args=['m'], text='', parts=[dict(key='Setup.ExeMsg.' + code, args=list(
        'abcdefg'), text='m')]) for code in install_dlc.EXE_MESSAGES]          # every translated no-way message
    findings.append(dict(code='exe_migrate_no', args=['a', 'b', 'c', 'd'], text='', parts=['a', 'b', 'c', dict(
        key='Setup.MigReason.clang', args=['50'], text='d')]))
    files = {n: dict(path='p' if s != 'missing' else None, size=1, md5=None, state=s, packed=s == 'version') for n, s in zip(
        S.DLC_REFERENCE, ('ok', 'size', 'md5', 'found', 'missing', 'version', 'ok', 'missing'))}
    return dict(platform=dict(system='Linux', machine='x86_64', steam_deck=True),
                environment=dict(python='3.13', executable='py', venv=True, tkinter='yes', modules={
                    'numpy': [None, '2']}, ffmpeg=dict(path='ff', version='v', xma=False), native=dict(
                        native=True, path='a', md5='0123456789', reason=None, numpy=False, runs='none')),
                games=[dict(store='steam', path='g', proton_prefix='p', sd_card=True),
                       dict(store='steam', path='h', proton_prefix='q', sd_card=False, prefix_from='steam_root')],
                game='g', proton_launch='option',
                stages=dict(exe=exe, backups=[backup], kit=dict(path='k', build='B', exe_stage='35 cs2',
                                                                 relation='newer'),
                            record=dict(build='B', files=3, ok=1, missing=1, changed=1, hashed=False),
                            exe_way=dict(kind='migrate', tru_exe='m', source='tru.exe', steps=['50', '51'], problem=None)),
                running=[dict(pid=1, path='p')], dlc=dict(folder='d', layout='xenia', files=files, packed=['x']),
                extras=dict(available=[dict(title='T', category='qol', default='on', installed=True)],
                            cheats_hidden=1, installed=['x']),
                free_gb=dict(game=1.0, out=2.0), problems=findings, notes=findings[:2], ready=False)


def test_steam_restored(tmp: Path, c: Checks) -> None:
    """Steam put its files back over an install (game moved to another library, or files verified): tru.exe other
    than the recorded one, binkw32.dll the RAD original next to ModLoader.asi -> problem steam_restored first (fake
    files; the RAD state comes as the code modloader_state gives for the RAD md5)"""
    game = make_game(tmp / 'game', b'patched exe stand-in')
    (game / 'mods').mkdir()
    (game / 'mods' / 'a.drm').write_bytes(b'aaa')
    record = dict(build='B1', time='t', files={'a.drm': hashlib.md5(b'aaa').hexdigest()},
                  extra={'tru.exe': hashlib.md5(b'patched exe stand-in').hexdigest()})
    (game / S.RECORD).write_text(json.dumps(record), encoding='utf-8')
    (game / 'ModLoader.asi').write_bytes(b'asi stand-in')
    c.ok(S.steam_restored(game, S.read_record(game), 'found') == [], 'restored: nothing put back')
    c.ok(S.steam_restored(game, S.read_record(game), 'rad_bink') == ['binkw32.dll'],
         'restored: binkw32.dll the RAD original next to ModLoader.asi')
    (game / 'tru.exe').write_bytes(b'steam original stand-in')
    c.ok(S.steam_restored(game, S.read_record(game), 'rad_bink') == ['tru.exe', 'binkw32.dll'],
         'restored: tru.exe and binkw32.dll')
    c.ok(S.steam_restored(game, S.read_record(game), 'no_bink') == ['tru.exe'], 'restored: tru.exe only')
    c.ok(S.steam_restored(game, None, 'rad_bink') == [], 'restored: no record of the port, nothing to say')
    (game / 'ModLoader.asi').unlink()
    c.ok(S.steam_restored(game, S.read_record(game), 'rad_bink') == ['tru.exe'],
         'restored: RAD binkw32.dll without ModLoader.asi is not a port install of the loader')
    report = S.check(game=str(game), discover=False, hashed=True)
    codes = [p['code'] for p in report['problems']]
    c.ok(codes[:1] == ['steam_restored'] and report['problems'][0]['args'] == ['tru.exe'] and 'record_bad' in codes,
         'check: steam_restored is the first problem (record_bad stays): %s' % codes)
    for code in S.LANGUAGES:
        text = S.finding_text(report['problems'][0], S.Texts(code))
        c.ok('tru.exe' in text and not text.startswith('Setup.'), '%s: steam_restored text: %s' % (code, text))


class FakeRad:
    """a RAD process stand-in: ends on WM_CLOSE (hwnd given) or only when terminated"""

    def __init__(self, stubborn: bool) -> None:
        """still running"""
        self.stubborn, self.returncode, self.terminated = stubborn, None, False

    def poll(self) -> int | None:
        """the exit code, None while it runs"""
        return self.returncode

    def wait(self, timeout: float) -> int:
        """ends at once, or runs into the timeout"""
        if self.stubborn and not self.terminated:
            raise subprocess.TimeoutExpired('rad', timeout)
        self.returncode = 0
        return 0

    def terminate(self) -> None:
        """noted"""
        self.terminated = True


def test_plan(tmp: Path, c: Checks) -> None:
    """what an install is built by: the kit named, else the build plan of the checkout or a kit near it, else the place where a kit
    belongs, and that says it is not there"""
    installer, kits = S._installer(), S.tru_find.kits
    plan, near = installer.PLAN, tmp / 'near'
    for folder, name in ((near, 'manifest.json'), (tmp / 'plan', 'plan.json')):
        folder.mkdir()
        (folder / name).write_text('{}', encoding='utf-8')
    try:
        installer.PLAN, S.tru_find.kits = str(tmp / 'gone'), lambda *_a, **_kw: []
        c.ok(S.recipe_folder() == str(S.REPO / 'kit') and not S.recipe_there(str(tmp / 'gone')), 'no plan, no kit: where the kit belongs')
        S.tru_find.kits = lambda *_a, **_kw: [str(near)]
        c.ok(S.recipe_folder() == str(near) and S.recipe_there(S.recipe_folder()), 'no plan: the kit near the checkout')
        installer.PLAN = str(tmp / 'plan')
        c.ok(S.recipe_folder() == installer.PLAN and S.recipe_there(installer.PLAN), 'the build plan before a kit nobody named')
        c.ok(S.recipe_folder('named') == 'named' and not S.recipe_there('named'), 'a named kit first')
    finally:
        installer.PLAN, S.tru_find.kits = plan, kits


def test_space(tmp: Path, c: Checks) -> None:
    """the room an install needs: a whole build without the port, by the files that change with it, a whole build again whenever it cannot
    be sure; the check then has the problem low_space with that number, or none"""
    game, kit = make_game(tmp / 'game'), tmp / 'kit'
    data = {'a.drm': b'a' * 100, 'b.drm': b'b' * 100}
    (game / 'mods').mkdir()
    kit.mkdir()
    for name, content in data.items():
        (game / 'mods' / name).write_bytes(content)
    files = {name: hashlib.md5(content).hexdigest() for name, content in data.items()}

    def write_kit(**changed: tuple) -> None:
        """the kit: these files with another md5 and this many MB"""
        rows = [dict(rel=rel, md5=changed.get(rel[0], (md5, 0))[0], size=changed.get(rel[0], (md5, 0))[1] * 10**6 or 100) for rel, md5 in files.items()]
        (kit / 'manifest.json').write_text(json.dumps(dict(build='K', format=3, files=rows)), encoding='utf-8')

    def write_record(**more: object) -> None:
        """the install record"""
        (game / S.RECORD).write_text(json.dumps(dict(dict(build='J', files=files, extra={}), **more)), encoding='utf-8')
    write_kit(b=('1' * 32, 400))
    c.ok(S.space_needed(game, kit) == S.FREE_GB_NEEDED, 'room: not installed yet: a whole build')
    write_record()
    c.ok(S.hard_links(game), 'the drive of the test folder gives a file two names')
    base = tmp.as_posix()
    table = 'a {0} btrfs rw 0 0\nb {0}/disk ext4 rw 0 0\nc {0}/my\\040card exfat rw 0 0\n'.format(base.replace(' ', '\\040'))
    places = [('disk', 'game'), ('disks',), ('my card', 'game'), ('disk',)]
    got = [S.drive_type('/'.join((base, *names)), table) for names in places] + [S.drive_type(base, '')]
    c.ok(got ==['ext4', 'btrfs', 'exfat', 'ext4', ''] and 'exfat' not in S.LINK_DRIVES, 'the file system of a folder: %s' % got)
    got = [S.space_needed(game, kit), S.space_needed(game, None)]
    c.ok(got == [1.8, S.FREE_GB_NEEDED], 'room: one file of 400 MB changes; without a kit a whole build: %s' % got)
    kept, S.hard_links = S.hard_links, lambda _folder: False
    got = S.space_needed(game, kit)
    S.hard_links = kept
    c.ok(got == S.FREE_GB_NEEDED, 'room: a drive without hard links: every file is copied: %s' % got)
    (game / 'mods' / 'a.drm').unlink()
    write_kit(a=(files['a.drm'], 300), b=('1' * 32, 400))
    c.ok(S.space_needed(game, kit) == 2.4, 'room: a file that is gone is built too: %s' % S.space_needed(game, kit))
    write_kit(a=('2' * 32, 2000), b=('1' * 32, 2000))
    c.ok(S.space_needed(game, kit) == S.FREE_GB_NEEDED, 'room: never more than for a whole build')
    write_kit(b=('1' * 32, 400))
    kept, answers = S.free_gb, []
    try:
        for free in (7.0, 4.9, 1.7):
            S.free_gb = lambda _path, value=free: value
            report = S.check(str(game), None, str(kit), discover=False, no_exe=True)
            answers.append([p['args'] for p in report['problems'] if p['code'] == 'low_space'])
        (game / S.RECORD).unlink()
        S.free_gb = lambda _path: 4.9
        report = S.check(str(game), None, str(kit), discover=False, no_exe=True)
        answers.append([p['args'] for p in report['problems'] if p['code'] == 'low_space'])
    finally:
        S.free_gb = kept
    c.ok(answers == [[], [], [[1.7, 1.8]], [[4.9, 6.0]]], 'check: 4.9 GB are enough for an update, 1.7 are not, and not for a first install: %s' % answers)


@S.tru_find.locked_test
def run() -> int:
    """all tests; exit code 1 on a failure"""
    c = Checks()
    tests: list[Callable[[Path, Checks], None]] = [test_discovery, test_dlc, test_tu_near, test_inputs, test_stages,
                                                   test_extras,
                                                   test_proc, test_dummy, test_build_copy, test_exe_way,
                                                   test_exe_catalogue, test_missing_packs, test_verdict, test_texts, test_native, test_native_rule, test_exe_messages,
                                                   test_reason_texts, test_steam_restored, test_plan, test_space]
    with tempfile.TemporaryDirectory() as tmp_name:
        for test in tests:
            folder = Path(tmp_name) / test.__name__
            folder.mkdir()
            before = c.count
            test(folder, c)
            print('  %-18s %d checks' % (test.__name__, c.count - before))
    print('tru_setup selftest: %d checks, %d failed -> %s' % (c.count, len(c.fails), 'FAIL' if c.fails else 'pass'))
    return 1 if c.fails else 0


if __name__ == '__main__':
    if sys.argv[1:2] == ['--native-probe']:
        sys.exit(native_probe(Path(sys.argv[2])))
    sys.exit(run())
