#!/usr/bin/env python3
"""Self test of tru_setup.py (python -I scripts/tru_setup.py --selftest): synthetic trees only, no game data, no
network.

Covered: Steam on Windows (libraryfolders.vdf with escaped paths), Linux (~/.local/share/Steam with Proton prefix),
Flatpak, SD cards (SteamOS 3.5+ /run/media/<user>/<label> and the old /run/media/mmcblk0p1), GOG through Heroic,
the Xenia layout and plain DLC folders (size / md5 / missing), EmuDeck's content folder, both exe hash lists and the
kit relation (newer / older / same / original / branch), the install record (ok / changed / missing), extras with
cheats hidden, a fake /proc with a Proton tru.exe, the process guard, a dummy process closed by its window message or
signal and forced after the second question (the dummy is started by this test and ends itself after 40 s), the
build-for-another-machine staging with a fake installer, the three language files, and the notes / encoder probe for
a missing numpy, ffmpeg or native library (compared with the encoder modules when numpy is there); the exe way before
the build (check problem / --no-exe note, build-copy stop before staging, install_dlc.py stop before its build, a way
writes the kit exe), a kit folder without a readable manifest.json, and the verdict (READY / READY AFTER SETUP / NOT
READY, ffmpeg a problem when the kit converts audio); the no-way messages translated in the check (code + args,
English in the JSON), the migration note only where the install starts from the original exe, missing numpy only as
the launcher's module; the one search rule of the native libraries (test_encoder_rule: library in scripts/, in
tools/, missing, not a library, the other encoder's library, another ABI, switched off, path variable - check,
hardware JSON and both tex_convert.py copies say the same; a child process --encoder-probe loads the libraries).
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
from pathlib import Path
from typing import Callable

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import tru_setup as S  # noqa: E402

GAME_NAME = 'Tomb Raider Underworld'
DUMMY = '''import os, signal, sys, time
mode = sys.argv[1]
if os.name == "nt":
    import tkinter as tk
    root = tk.Tk()
    root.title("tru_setup selftest dummy (" + mode + ")")
    root.geometry("260x60+40+40")
    tk.Label(root, text="tru_setup selftest dummy").pack()
    if mode == "stubborn":
        root.protocol("WM_DELETE_WINDOW", lambda: None)
    root.after(40000, root.destroy)
    root.mainloop()
else:
    if mode == "stubborn":
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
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
    for code in ('en', 'de', 'it'):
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
    """I2: the TU in Xenia's 000B0000 folder; I3: packages Xenia copied without extracting"""
    content = tmp / 'xenia' / 'content'
    title = content / '0000000000000000' / S.XENIA_TITLE
    dlc_package = title / S.XENIA_CONTENT_TYPE / 'ABCDEF'
    dlc_package.mkdir(parents=True)
    (dlc_package / 'pack10.000').write_bytes(b'x')
    (title / S.XENIA_TU_TYPE / 'TU_PACKAGE').mkdir(parents=True)
    (title / S.XENIA_TU_TYPE / 'TU_PACKAGE' / 'TitleUpdate.000').write_bytes(b'tu')
    rep = S.dlc_report(dlc_package, hashed=False)
    c.ok(rep['files'][S.TITLE_UPDATE]['path'] is not None and rep['packed'] == [],
         'TU found in 000B0000 next to the DLC package (I2): %s' % rep['files'][S.TITLE_UPDATE])
    emu_title = emudeck_content / '0000000000000000' / S.XENIA_TITLE / S.XENIA_TU_TYPE / 'P'
    emu_title.mkdir(parents=True)
    (emu_title / 'titleupdate.000').write_bytes(b'tu')
    plain = tmp / 'plain_no_tu'
    plain.mkdir()
    rep = S.dlc_report(plain, hashed=False, content_roots=[emudeck_content])
    c.ok(rep['files'][S.TITLE_UPDATE]['path'] is not None, 'TU found in the EmuDeck content folder (I2)')
    (title / S.XENIA_CONTENT_TYPE / '600A1264ABCD').write_bytes(b'LIVE' + bytes(60))
    (title / S.XENIA_TU_TYPE / 'TU_RAW').write_bytes(b'CON ' + bytes(60))
    (title / S.XENIA_CONTENT_TYPE / 'notes.txt').write_bytes(b'text')
    rep = S.dlc_report(content, hashed=False)
    c.ok(sorted(Path(p).name for p in rep['packed']) == ['600A1264ABCD', 'TU_RAW'],
         'unextracted packages LIVE / CON found, other files not (I3): %s' % rep['packed'])
    problems: list[S.Finding] = []
    notes: list[S.Finding] = []
    S._dlc_findings(rep, S.kit_inputs(None), problems, notes)
    c.ok('dlc_packed' in [p.code for p in problems], 'packed packages and a missing pack11: a problem')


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
    c.ok(mig is not None and mig['target_from'] == 'newest chain stage' and mig['steps'][-1:] == ['52 veincam'],
         'without a kit: target = the newest chain stage')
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
    """the dummy process (ends itself after 40 s); its PID goes into the guard"""
    script = tmp / 'dummy.py'
    script.write_text(DUMMY, encoding='utf-8')
    exe = getattr(sys, '_base_executable', sys.executable)
    child = subprocess.Popen([exe, '-I', str(script), mode])
    guard.owned.add(child.pid)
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
        time.sleep(2.0)
        proc = find_dummy(polite, tmp)
        c.ok(proc is not None and Path(proc.path).name.lower() == Path(sys.executable).name.lower()
             or proc is not None and os.name != 'nt', 'dummy found in the process list: %s' % proc)
        answers: list[str] = []
        result = S.close_process(proc, guard, lambda q: answers.append(q) or True, wait_s=10) if proc else 'none'
        c.ok(result == 'closed' and answers == ['Setup.CloseAsk'], 'polite dummy closed: %s %s' % (result, answers))
        stubborn = start_dummy(tmp, 'stubborn', guard)
        children.append(stubborn)
        time.sleep(2.0)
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
    test_kit_manifest(tmp, c, game, dlc)
    test_exe_message_language(tmp, c, kit)
    test_steam_original_staged(tmp, c, kit, exe_a)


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
    code, args = I.no_way_message(folder, x, 'o' * 32, lambda path: True, [], blocked)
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
    env['encoders']['audio'] = dict(env['encoders']['audio'], native=True, md5='a5e8556d00')
    problems: list = []
    notes = []
    S._env_findings(env, problems, notes)
    c.ok([n.code for n in notes] == ['modules'] and not problems, 'numpy missing: only the modules note (the launcher sets it '
         'up), no "stops before the build": %s' % [n.code for n in notes])
    texts = S.Texts('en')
    shown = [S.encoder_text(env['encoders'][kind], texts) for kind in ('audio', 'texture')]
    c.ok('launcher' in shown[0] and 'a5e8556d' in shown[0] and 'launcher' in shown[1] and 'cannot run' not in ''.join(shown),
         'encoder line without numpy: after the launcher\'s setup, native when the library loads: %s' % shown)
    broken = dict(_env(True, 'none', 'ff', 'steamos'))
    problems, notes = [], []
    S._env_findings(broken, problems, notes)
    c.ok('encoder_none' in [n.code for n in notes], 'numpy there but encoders cannot run: encoder_none stays')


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
    """every key of the English file in German and Italian with the same placeholders; render() without gaps"""
    english = S.Texts('en')
    for code in ('de', 'it'):
        other = S.Texts(code)
        c.ok(other.code == code, 'language file %s present' % code)
        texts = other.table.get('texts', {})
        missing = sorted(set(english.table.get('texts', {})) - set(texts))
        c.ok(not missing, '%s: keys missing: %s' % (code, missing[:8]))
        wrong = [k for k, v in english.table.get('texts', {}).items()
                 if k in texts and _placeholders(v) != _placeholders(texts[k])]
        c.ok(not wrong, '%s: placeholders differ: %s' % (code, wrong[:8]))
    report = sample_report()
    for code in S.LANGUAGES:
        tr = S.Texts(code)
        lines = S.render(report, tr)
        c.ok(len(lines) > 20 and not tr.missing, '%s render: missing keys %s' % (code, sorted(tr.missing)[:8]))


def _env(numpy_ok: bool, runs: str, ffmpeg_path: str | None, platform_key: str) -> dict:
    """an environment dict for _env_findings"""
    state = dict(native=runs == 'native', path='p', md5=None, reason='no library at p', numpy=numpy_ok, runs=runs)
    return dict(modules={'bsdiff4': ['1', '1'], 'numpy': ['2' if numpy_ok else None, '2']}, tkinter='yes',
                ffmpeg=dict(path=ffmpeg_path, version='', xma=False), encoders=dict(audio=state, texture=dict(state)),
                platform_key=platform_key)


def _codes(env: dict) -> list[str]:
    """finding codes of _env_findings (problems must stay empty: the environment only gives notes)"""
    problems: list = []
    notes: list = []
    S._env_findings(env, problems, notes)
    return ['PROBLEM'] * len(problems) + [n.code for n in notes]


def _abi_in(path: Path) -> str | None:
    """NATIVE_ABI = <n> of a source file"""
    import re
    found = re.search(r'^NATIVE_ABI = (\d+)', path.read_text(encoding='utf-8'), re.M)
    return found.group(1) if found else None


def test_encoders(tmp: Path, c: Checks) -> None:
    """numpy / ffmpeg missing give notes with the vendor way; the encoder probe (standard library) finds the same
    library, ABI and native / numpy answer as the encoder modules themselves"""
    codes = _codes(_env(False, 'none', None, 'windows'))
    c.ok(codes == ['modules', 'no_ffmpeg', 'ffmpeg_way_windows'], 'no numpy, no ffmpeg (numpy only as a module the '
         'launcher sets up): %s' % codes)
    codes = _codes(_env(True, 'numpy', 'ff', 'steamos'))
    c.ok(codes == ['no_xma', 'ffmpeg_way_steamos', 'encoder_numpy_audio', 'encoder_numpy_texture'],
         'ffmpeg without XMA, no library: %s' % codes)
    codes = _codes(dict(_env(True, 'native', None, 'macos'), ffmpeg=dict(path='ff', version='', xma=True)))
    c.ok(codes == [], 'all there: %s' % codes)
    text = S.Texts('en').get('Setup.Problem.ffmpeg_way_windows')
    c.ok('winget install Gyan.FFmpeg' in text and 'gyan.dev' in text, 'Windows way names winget and gyan.dev')
    repo = HERE.parent
    abis = {str(p.relative_to(repo)): _abi_in(p) for p in (repo / 'tools' / 'mul_audio_nch.py',
                                                          repo / 'tools' / 'tex_convert.py', repo / 'scripts' / 'tex_convert.py')}
    c.ok(set(abis.values()) == {str(S.tru_find.NATIVE_ABI)}, 'NATIVE_ABI the same everywhere: %s' % abis)
    for kind, (base, fn, _var, _off) in S.tru_find.ENCODERS.items():
        source = (repo / 'tools' / 'native' / (base + '.c')).read_text(encoding='utf-8')
        c.ok(fn in source, '%s: %s in %s.c' % (kind, fn, base))
    if not S.tru_find.numpy_present():
        print('  (numpy missing: probe vs. encoder modules not compared)')
        return
    _compare_modules(c)


def _compare_modules(c: Checks) -> None:
    """the probe of tru_find against native_info() of the modules install_dlc.py imports (scripts/tex_convert.py,
    tools/mul_audio_nch.py)"""
    import tex_convert
    sys.path.insert(0, str(HERE.parent / 'tools'))
    try:
        import mul_audio_nch
    finally:
        sys.path.pop(0)
    for kind, module in (('audio', mul_audio_nch), ('texture', tex_convert)):
        probe = S.tru_find.encoder_state(kind)
        info = module.native_info()
        c.ok(os.path.normcase(probe['path']) == os.path.normcase(info['path']) and probe['native'] == info['native']
             and probe['md5'] == info['md5'], '%s: probe %s, module %s' % (kind, probe, info))


# test_encoder_rule: case -> (library files of the tree, environment, simulated ABI of this port or None). A file is
# 'audio' / 'texture' (a copy of that real library), 'junk' (not a library) or 'other' (the other encoder's library
# under this name: it loads, but has no version function of this kind); 'elsewhere' is outside scripts/ and tools/.
ENCODER_CASES = {
    'tools': ({'tools': 'real'}, {}, None),
    'scripts': ({'scripts': 'real'}, {}, None),
    'both': ({'scripts': 'real', 'tools': 'real'}, {}, None),
    'none': ({}, {}, None),
    'junk': ({'tools': 'junk'}, {}, None),
    'other': ({'tools': 'other'}, {}, None),
    'abi': ({'tools': 'real'}, {}, 2),
    'off': ({'tools': 'real'}, {'MUL_NATIVE': '0', 'TEX_NATIVE': '0'}, None),
    'path_var': ({'elsewhere': 'real'}, {'MUL_NATIVE_LIB': 'elsewhere', 'TEX_NATIVE_LIB': 'elsewhere'}, None),
    'path_var_missing': ({'tools': 'real'}, {'MUL_NATIVE_LIB': 'missing', 'TEX_NATIVE_LIB': 'missing'}, None),
}
ENCODER_MODULES = {'audio': ('tools/mul_audio_nch.py',), 'texture': ('scripts/tex_convert.py', 'tools/tex_convert.py')}
ENCODER_SWITCHES = ('MUL_NATIVE', 'TEX_NATIVE', 'MUL_NATIVE_LIB', 'TEX_NATIVE_LIB')


def _library_name(kind: str) -> str:
    return S.tru_find.ENCODERS[kind][0] + S.tru_find.NATIVE_EXT


def _case_environment(tree: Path, kind: str, env: dict) -> dict:
    """the switches of a case with the path variables as file paths of this tree"""
    out = {}
    for key, value in env.items():
        if key.endswith('_LIB'):
            value = str(tree / value / _library_name(kind)) if (key.startswith('MUL') == (kind == 'audio')) else None
        if value is not None:
            out[key] = value
    return out


def build_encoder_trees(root: Path) -> None:
    """one tree per case (scripts/, tools/, elsewhere/) with the encoder modules of this checkout and the libraries"""
    repo = HERE.parent
    for case, (files, _env, _abi) in ENCODER_CASES.items():
        tree = root / case
        for rel in {r for rels in ENCODER_MODULES.values() for r in rels}:
            (tree / rel).parent.mkdir(parents=True, exist_ok=True)
            (tree / rel).write_bytes((repo / rel).read_bytes())
        (tree / 'elsewhere').mkdir(exist_ok=True)
        for kind in ENCODER_MODULES:
            other = 'texture' if kind == 'audio' else 'audio'
            for folder, what in files.items():
                source = {'real': repo / 'tools' / _library_name(kind), 'other': repo / 'tools' / _library_name(other)}
                data = b'not a library' if what == 'junk' else source[what].read_bytes()
                (tree / folder / _library_name(kind)).write_bytes(data)


def encoder_probe(root: Path) -> int:
    """child process of test_encoder_rule (the libraries stay loaded until it ends): per case and kind the check's
    answer (tru_find.encoder_state) and native_info() of every encoder module copy of the tree, as JSON lines"""
    import importlib.util
    sys.path.insert(0, str(HERE.parent / 'tools'))          # what mul_audio_nch.py imports (mul_audio, ...)
    for case, (_files, env, abi) in ENCODER_CASES.items():
        tree = root / case
        for kind, rels in ENCODER_MODULES.items():
            for key in ENCODER_SWITCHES:
                os.environ.pop(key, None)
            os.environ.update(_case_environment(tree, kind, env))
            S.tru_find.NATIVE_ABI = abi or 1
            check = S.tru_find.encoder_state(kind, os.environ, True, str(tree / 'scripts'))
            modules = {}
            for rel in rels:
                spec = importlib.util.spec_from_file_location('probe_%s_%s' % (case, rel.replace('/', '_')[:-3]), tree / rel)
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                module.NATIVE_ABI = abi or module.NATIVE_ABI
                modules[rel] = dict(module.native_info(), line=module.native_line())
            print(json.dumps(dict(case=case, kind=kind, check=check, modules=modules)), flush=True)
    return 0


def test_encoder_rule(tmp: Path, c: Checks) -> None:
    """one search rule for the native libraries: in every case the check (tru_find.encoder_state) and
    native_info() of every encoder module copy a build may import give the same backend, the same library file and md5,
    and for a missing library the same reason naming every place"""
    repo = HERE.parent
    if not S.tru_find.numpy_present() or not all((repo / 'tools' / _library_name(k)).is_file() for k in ENCODER_MODULES):
        print('  (numpy or tools/%s missing: the encoder rule is not compared)' % ' / '.join(map(_library_name, ENCODER_MODULES)))
        return
    build_encoder_trees(tmp)
    env = {k: v for k, v in os.environ.items() if k not in ENCODER_SWITCHES}
    probe = subprocess.run([sys.executable, '-I', str(Path(__file__).resolve()), '--encoder-probe', str(tmp)],
                           capture_output=True, text=True, timeout=300, env=env)
    rows = [json.loads(line) for line in probe.stdout.splitlines() if line.startswith('{')]
    c.ok(probe.returncode == 0 and len(rows) == len(ENCODER_CASES) * len(ENCODER_MODULES),
         'encoder probe ran: exit %d, %d rows, %s' % (probe.returncode, len(rows), probe.stderr[-400:]))
    want = dict(tools=True, scripts=None, both=True, none=False, junk=False, other=False, abi=False, off=False,
                path_var=True, path_var_missing=False)
    for row in rows:
        _check_encoder_row(row, want[row['case']], c)


def _check_encoder_row(row: dict, native: bool | None, c: Checks) -> None:
    """one case of test_encoder_rule (native None: audio numpy, texture native - scripts/ is a place for textures only)"""
    case, kind, check = row['case'], row['kind'], row['check']
    if native is None:
        native = kind == 'texture'
    infos = list(row['modules'].values())
    same = all(i['native'] == check['native'] and os.path.normcase(i['path']) == os.path.normcase(check['path']) and
               i['md5'] == check['md5'] for i in infos)
    c.ok(same and check['native'] == native, '%s / %s: check %s, modules %s' % (case, kind, check, row['modules']))
    if check['reason'] and check['reason'].startswith('no library at'):
        c.ok(all(i['reason'] == check['reason'] for i in infos) and
             check['reason'].count(' or ') == (1 if kind == 'texture' and case == 'none' else 0),
             '%s / %s: the same reason in check and build: %s / %s' % (case, kind, check['reason'],
                                                                        [i['reason'] for i in infos]))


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
                     'no_tk', 'modloader', 'tu_missing', 'tu_optional', 'dlc_packed', 'proton_launch',
                     'flatpak_cards', 'encoder_none', 'encoder_numpy_audio', 'encoder_numpy_texture',
                     'ffmpeg_way_windows', 'ffmpeg_way_steamos', 'ffmpeg_way_linux', 'ffmpeg_way_macos')
    findings = [dict(code=code, args=['a', 'b'], text='') for code in finding_codes]
    import install_dlc
    findings += [dict(code='exe_no_way', args=['m'], text='', parts=[dict(key='Setup.ExeMsg.' + code, args=list(
        'abcdefg'), text='m')]) for code in install_dlc.EXE_MESSAGES]          # every translated no-way message
    findings.append(dict(code='exe_migrate_no', args=['a', 'b', 'c', 'd'], text='', parts=['a', 'b', 'c', dict(
        key='Setup.MigReason.clang', args=['50'], text='d')]))
    files = {n: dict(path='p' if s != 'missing' else None, size=1, md5=None, state=s) for n, s in zip(
        S.DLC_REFERENCE, ('ok', 'size', 'md5', 'found', 'missing', 'missing', 'ok', 'missing'))}
    return dict(platform=dict(system='Linux', machine='x86_64', steam_deck=True),
                environment=dict(python='3.13', executable='py', venv=True, tkinter='yes', modules={
                    'numpy': [None, '2']}, ffmpeg=dict(path='ff', version='v', xma=False), encoders=dict(
                        audio=dict(native=True, path='a', md5='0123456789', reason=None, numpy=True, runs='native'),
                        texture=dict(native=False, path='t', md5=None, reason='r', numpy=False, runs='none'))),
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


def run() -> int:
    """all tests; exit code 1 on a failure"""
    c = Checks()
    tests: list[Callable[[Path, Checks], None]] = [test_discovery, test_dlc, test_tu_near, test_inputs, test_stages,
                                                   test_extras,
                                                   test_proc, test_dummy, test_build_copy, test_exe_way, test_verdict,
                                                   test_texts, test_encoders, test_encoder_rule, test_exe_messages,
                                                   test_reason_texts, test_steam_restored]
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
    if sys.argv[1:2] == ['--encoder-probe']:
        sys.exit(encoder_probe(Path(sys.argv[2])))
    sys.exit(run())
