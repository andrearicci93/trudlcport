"""The build order B270 -> B319 as data: which step makes which baseline, with the exact commands, and a replay that proves it.

Every baseline after B270 is its parent plus the files one step changed (tools/baseline_derive.py). STEPS below is that
chain: parent, the commands (run from the repository root, in order), and the number of files the step changed.
B270 is the root: the result of B1..B270 (conversion + overlays), recorded file by file in its manifest.tsv (origin column).

  python -I tools/build_chain.py list
        the chain, one line per step
  python -I tools/build_chain.py check [--baselines DIR]
        for every step whose two baselines exist under DIR (default <repo>/work/baseline): the files that differ between
        the parent's and the child's manifest.tsv must be the step's files (BASELINE.md "File cambiati" list, count of STEPS)
  python -I tools/build_chain.py replay BUILD[..BUILD] [--baselines DIR] [--work DIR] [--pc DIR] [--repo DIR] [--keep]
        copies the parent baseline's mods/ to WORK/<build>/game/mods (a copy: no step can touch the baseline), runs the
        commands of each step in order, puts the files each command wrote into the tree, and compares the final tree file
        by file (md5) with the last child's manifest.tsv. Exit 0 = the replay gives the baseline byte for byte.
        --repo: the checkout whose tools are run (paths set, e.g. by scripts/set_root.sh); default this one.
        --pc: the PC game files (bigfile.000 for the costume clone); default <--repo>/pc.

Command placeholders: {cur} the tree being built (a mods folder), {game} its parent folder (for tools that take a game
folder), {o} an empty output folder of this command (its files then replace the tree's files of the same relative path
or, when the tool writes flat, of the same file name), {parent} the parent baseline's name (the work/ws scripts read
<baselines>/<name>/mods themselves), {tmp} a scratch folder of the step, {wf} a read-only work/ folder for data a fresh conversion needs
(--work-fallback, default <--repo>/work). Special commands: WAVEID (scan the tree with
tools/soundplex_wave_id_fix.py, then fix every DRM with wave id words), CLONE (tools/doppel_costume_clone.py build with
the PC bigfile of --pc), CASTMEMBER (tools/script_cast_member_fix.py fix on every DRM of the tree), RING
(tools/rule_owned.py apply into a folder below <--repo>/work/rebuild, its output guard, then into {o}; the PC base ring
comes from the pcbig source of tools/locals.py), GPDA (the PDA:
pack11 g_pda.drm converted fresh with work/ws/pack_priority/conv.py, its UI init words by tools/ui_init_fix.py fix, then
tools/gpda_port.py build with its gates, all three with TRUDLC_SYM_BASE=docs/data/symbol_base_gpda.json and
TRUDLC_SYM_TWINS=docs/data/symbol_twins.json, the Symbol map the knowledge of tools/gpda_port.py was learned with, pinned
so that the local work/generic/idmap.json does not change the file; the locals map is dlc_generic.locmap_path() for
both readers; g_pda.drm is new in the tree, NEW_FILES).
Inputs the tools need (Xbox DLC packages, Xbox base layers, PC game files) are found the way each tool finds them.
"""
import sys, os, re, json, glob, shutil, hashlib, argparse, subprocess

HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(HERE)
PACK_NAMES = ['dlc_fx_goo_dun_ist.drm', 'dlc_fx_goo_tres_ist.drm', 'dlc_fx_goo_tres_line_ist.drm', 'dlc_fx_cine_thrall_death.drm',
              'co_dlc_knight_thrall.drm', 'co_dlc_earphonecam.drm', 'co_dlc_eitr_stone.drm', 'co_dlc_knight_thrall_pieces.drm',
              'co_lights.drm']
WS = 'work/ws/'
STEPS = [
    dict(build='B271_cmp2c', parent='B270_acqua', files=55,
         what='500 pixel shaders with 2 different constant registers in one instruction (rejected by the native D3D9): '
              'mov to a free temporary (constsplit, bit-exact with sm3vm)',
         run=[['tools/win_diag/fix_ps.py', '--game', '{game}']]),
    dict(build='B272_typelist', parent='B271_cmp2c', files=2, what='u8 type lists of the mode filters, DTP 20212 (doppelganger)',
         run=[[WS + 'dlc2_tuport/data_fix/typelist_fix.py', '--src', '{parent}', '--out', '{o}']]),
    dict(build='B273_typelist2', parent='B272_typelist', files=2, what='profile-level type list of modes 44/46/106/117',
         run=[[WS + 'dlc2_tuport/data_fix/typelist_fix2.py', '--src', '{parent}', '--out', '{o}']]),
    dict(build='B275_tgflag', parent='B273_typelist2', files=1, what='machine_room terrain group 14 flag 0x2000',
         run=[[WS + 'machine_room/tgflag_fix.py', '--src', '{parent}', '--out', '{o}']]),
    dict(build='B276_scriptclash', parent='B275_tgflag', files=16, what='DLC 2 thrall base script renumbered 26893 + 72 refs (issue #5)',
         run=[[WS + 'b276_scriptclash/scriptclash_fix.py', '--src', '{parent}', '--out', '{o}']]),
    dict(build='B277_lukas', parent='B276_scriptclash', files=22, what='42 words from the community fork\'s rules',
         run=[[WS + 'b277_lukas/b277_fix.py', '--src', '{parent}', '--out', '{o}']]),
    dict(build='B278_relayout', parent='B277_lukas', files=6, what='6 DLC 2 FX record tables, stride 0x24 -> 0x28',
         run=[[WS + 'b278_relayout/b278_fix.py', '--src', '{parent}', '--out', '{o}']]),
    dict(build='B279_unitcurve', parent='B278_relayout', files=4, what='283 words of the u16[64] unit curves',
         run=[[WS + 'b279_unitcurve/b279_fix.py', '--src', '{parent}', '--out', '{o}']]),
    dict(build='B280_markup', parent='B279_unitcurve', files=3, what='14 MarkUp record words (+0x2c, +0x48)',
         run=[[WS + 'b280_markup/b280_fix.py', '--src', '{parent}', '--out', '{o}']]),
    dict(build='B281_natnull', parent='B280_markup', files=8, what='11 calls to achievement natives missing on PC neutralised',
         run=[[WS + 'b281_natnull/b281_fix.py', '--src', '{parent}', '--out', '{o}']]),
    dict(build='B282_waterlink', parent='B281_natnull', files=11, what='water volume u16-pair words (PR #14)',
         run=[['tools/watervolume_ids.py', 'fix', '{cur}', '{o}']]),
    dict(build='B283_lukasfix', parent='B282_waterlink', files=47,
         what='PRs #18 (silent waves, costume clone) #20 (SoundPlex wave ids) #19 (sonar map meshes) #22 (melee records)',
         run=[['tools/wave_swap.py', '{cur}', '{o}', 'doppelganger_casual.drm', 'lara_doppelganger.drm',
               'player_tru_dlc2_extension.drm', 'wp_dlc_handgun.drm'],
              ['WAVEID'], ['tools/map_mesh_fix.py', 'fix', '{o}', '{cur}'], ['tools/melee_link_record_fix.py', 'fix', '{cur}', '{o}'],
              ['CLONE']]),
    dict(build='B284_lukasfix2', parent='B283_lukasfix', files=25,
         what='PRs #24 #25 #26 #29 #30 #31 #32 + costume clone',
         run=[['tools/uber_record_order_fix.py', 'fix', '{cur}', '{o}'], ['CASTMEMBER'],
              ['tools/halfswap_value_fix.py', 'fix', '{cur}', '{o}'], ['tools/markup_poly_fix.py', 'fix', '{cur}', '{o}'],
              ['tools/typed_family_fix.py', 'fix', '{cur}', '{o}'], ['tools/dlc2_player_chart_fix.py', 'fix', '{cur}', '{o}'],
              ['tools/generalbank_tu_data_fix.py', 'fix', '{cur}', '{o}'], ['tools/particle_light_bytes_fix.py', 'fix', '{cur}', '{o}'],
              ['CLONE']]),
    dict(build='B285_lukasfix3', parent='B284_lukasfix2', files=6, what='PRs #35 #36 #38 + costume clone',
         run=[['tools/object_event_lists_fix.py', 'fix', '{cur}', '{o}'], ['tools/thrall_extension_fix.py', 'fix', '{cur}', '{o}'],
              ['tools/chunkdoll_owner_fix.py', 'fix', '{cur}', '{o}'], ['CLONE']]),
    dict(build='B286_unitid', parent='B285_lukasfix3', files=12, what='unit / water volume ids through the Symbol map (PR #40)',
         run=None, note='built with the PR #40 version of tools/unit_intro_id_fix.py; the tool on main has the B287 rule, '
                        'so replay B286..B287 (or B287 from B285) instead'),
    dict(build='B287_rays', parent='B286_unitid', files=5, what='rule unitid on every UnderWaterRay record (PR #42)',
         run=[['tools/unit_intro_id_fix.py', 'fix', '{cur}', '{o}']]),
    dict(build='B288_pack11', parent='B287_rays', files=9, what='names in pack10 and pack11 taken from pack11 (PR #43)',
         run=[[WS + 'pack_priority/conv.py', '10', '{tmp}/f10', '--shaders', '{cur}', '--work-fallback', '{wf}'] + PACK_NAMES,
              [WS + 'pack_priority/conv.py', '11', '{tmp}/f11', '--shaders', '{cur}', '--work-fallback', '{wf}'] + PACK_NAMES,
              [WS + 'pack_priority/build.py', '{tmp}/f10', '{tmp}/f11', '{cur}', '{o}'] + PACK_NAMES]),
    dict(build='B289_uidebug', parent='B288_pack11', files=24,
         what='uidebugtext init words: golden shotgun unlock screen, title-update error countdown (PR #48)',
         run=[['tools/uidebugtext_fix.py', 'fix', '{cur}', '{o}']]),
    dict(build='B290_texcount', parent='B289_uidebug', files=1,
         what='object texture list group count left in Xbox byte order (pack11 copy of B288): crash 0x52b4a0',
         run=[['tools/texlist_count_fix.py', 'fix', '{cur}', '{o}']]),
    dict(build='B291_uitextid', parent='B290_texcount', files=26,
         what='uitext text ids written through the Symbol map: 993 ids set to the text map of the Xbox id (both DLCs)',
         run=[['tools/uitext_id_fix.py', 'fix', '{cur}', '{o}']]),
    dict(build='B292_uiinit', parent='B291_uitextid', files=26,   # 26 on the maintainer's baselines, 24 on the fork's tree (#62)
         what='UI element init words of DLC scripts from the Xbox original: 2387 words, caption screen 26728 timeline flags (black screen)',
         run=[['tools/ui_init_fix.py', 'fix', '{cur}', '{o}']]),
    dict(build='B295_rottarget', parent='B292_uiinit', files=16,
         what='camera orientation records (rotationtarget, gamebase f54) of DLC scripts: 49 flag words in Xbox order, 7 yaw targets from the Xbox original',
         run=[['tools/rottarget_fix.py', 'fix', '{cur}', '{o}']]),
    dict(build='B296_tailoring', parent='B295_rottarget', files=1,
         what='generalbank rule tailoring: the player tailoring reset to Medium at a DLC start from the main menu, as the TU script 134',
         run=[['tools/generalbank_tu_data_fix.py', 'fix', '{cur}', '{o}', '--rules', 'tailoring']]),
    dict(build='B300_jumpflags', parent='B296_tailoring', files=2,
         what='jump record flag word +0x2c of the DLC 2 player and its costume clone from the Xbox original: 34 words (issue #68)',
         run=[['tools/jump_flags_fix.py', 'fix', '{cur}', '{o}']]),
    dict(build='B305_symplace', parent='B300_jumpflags', files=12,
         what='Symbol placeholders 42047 / 42048 in the DLC 1 copies of script 72 -> PC Symbols 2108 / 2109: 24 words',
         run=[['tools/symbol_placeholder_fix.py', 'fix', '{cur}', '{o}']]),
    dict(build='B306_leftovers', parent='B305_symplace', files=3,
         what='small leftovers: dlc_fx_bloom record list 0x24 -> 0x28, water wheel index words (4), crushers Sequence words (2)',
         run=[['tools/model_reclist_stride_fix.py', 'fix', '{cur}', '{o}'], ['tools/record_index_word_fix.py', 'fix', '{cur}', '{o}'],
              ['tools/soundplex_sequence_fix.py', 'fix', '{cur}', '{o}']]),
    dict(build='B307_ring', parent='B306_leftovers', files=2,
         what='DLC 1 grapple rings: materials 21164 / 21093 and 20345 / 20344 = the PC base ring material 16637 with its ShaderLibs and textures (#93)',
         run=[['RING']]),
    dict(build='B311_modelpoint', parent='B307_ring', files=9,
         what='model HInfo box and target point words (35 words; the 4 water wheel words of the same rule are written by B306_leftovers)',
         run=[['tools/model_point_words_fix.py', 'fix', '{cur}', '{o}']]),
    dict(build='B312_gpda', parent='B311_modelpoint', files=1,
         what='the PDA: g_pda.drm ported from pack11 (tools/gpda_port.py, 30 gate lines), new in the tree - DLC 2 journal PDA, '
              'inventory A button, journal pages; the u16 Symbol paths of its scripts are never touched by uidebug',
         run=[['GPDA']]),
    dict(build='B316_look', parent='B312_gpda', files=6,
         what='full-screen look materials 24958 / 24356 of the DLC 2 doppelganger and thralls translated from the Xbox '
              '(PS 3610 / 3611, VS 3612 with the vertex colour, Xbox params) instead of the stand-in 405 (black end scene flashback)',
         run=[['tools/look_material_fix.py', 'fix', '{cur}', '{o}']]),
    dict(build='B315_eitr', parent='B316_look', files=1,
         what='co_dlc2_goo: Eitr surface 26298 (Xbox PS 2712) and refraction 26639 / 26640 (Xbox PS 2375) translated from '
              'the Xbox shaders instead of the PC surrogates 1594 / 163 (new libs 3432 / 3431)',
         run=[['tools/eitr_shader_fix.py', 'fix', '{cur}', '{o}']]),
    dict(build='B319_camdtp', parent='B315_eitr', files=1,
         what='generalbank rule camera: the TU camera settings of the doppelganger (DTP 21237 / 21238) and their curve records (DTP 22194) appended; read by exe chain stage 52 veincam',
         run=[['tools/generalbank_tu_data_fix.py', 'fix', '{cur}', '{o}', '--rules', 'camera']]),
]
BY = {s['build']: s for s in STEPS}
NEW_FILES = {'g_pda.drm'}       # files a step may add to the tree (B270 has none: the game used the PC g_pda before)


def md5(p):
    h = hashlib.md5()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
    return h.hexdigest()


def find_baseline(bdir, name):
    """<bdir>/<name> or <bdir>/<name>-<hash> (baseline_derive names the folder with an id suffix)"""
    hits = sorted(p for p in glob.glob(os.path.join(bdir, name + '*')) if os.path.isdir(p)
                  and os.path.basename(p).split('-')[0] == name)
    return hits[-1] if hits else None


def manifest(b):
    rows = open(os.path.join(b, 'manifest.tsv'), encoding='utf-8', errors='replace').read().splitlines()[1:]
    return {c[0].replace('\\', '/'): c[2] for c in (r.split('\t') for r in rows) if len(c) > 2}


def listed_files(b):
    """the 'File cambiati' list of BASELINE.md (base names, as baseline_derive writes them)"""
    t = open(os.path.join(b, 'BASELINE.md'), encoding='utf-8', errors='replace').read()
    m = re.search(r'^File cambiati:\n((?:- .*\n?)+)', t, re.M)
    return sorted(os.path.basename(x[2:].strip()) for x in m.group(1).splitlines()) if m else None


def cmd_list(a):
    for i, s in enumerate(STEPS, 1):
        print('%2d  %-17s <- %-17s %3d files  %s' % (i, s['build'], s['parent'], s['files'], s['what']))
        for c in s['run'] or []: print('        ' + ' '.join(c))
        if s.get('note'): print('        (' + s['note'] + ')')
    return 0


def cmd_check(a):
    bad = done = 0
    for s in STEPS:
        c, p = find_baseline(a.baselines, s['build']), find_baseline(a.baselines, s['parent'])
        if not (c and p): print('%-17s skipped (baseline missing under %s)' % (s['build'], a.baselines)); continue
        mc, mp = manifest(c), manifest(p)
        diff = sorted(r for r in set(mc) | set(mp) if mc.get(r) != mp.get(r))
        lst = listed_files(c); names = sorted(os.path.basename(r) for r in diff)
        ok = len(diff) == s['files'] and (lst is None or lst == names)
        done += 1; bad += not ok
        print('%-17s %s  manifest diff %d files, step says %d, BASELINE.md lists %s'
              % (s['build'], 'ok ' if ok else 'BAD', len(diff), s['files'], 'n/a' if lst is None else len(lst)))
        if not ok:
            for r in diff: print('    differs: ' + r)
            if lst is not None:
                for r in sorted(set(lst) ^ set(names)): print('    list vs manifest: ' + r)
    print('check: %d steps checked, %d bad' % (done, bad))
    return 1 if bad or not done else 0


def put(cur, o):
    """files written to o replace the tree's file of the same relative path, else of the same (unique) file name; a file
    of NEW_FILES that the tree does not have yet is added at the same relative path"""
    by = {}
    for dp, dn, fn in os.walk(cur):
        for f in fn: by.setdefault(f.lower(), []).append(os.path.join(dp, f))
    n = 0
    for dp, dn, fn in os.walk(o):
        for f in fn:
            if f.lower().endswith(('.json', '.txt', '.tsv', '.xbox', '.log')): continue
            src = os.path.join(dp, f); t = os.path.join(cur, os.path.relpath(src, o))
            if not os.path.isfile(t) and not (f.lower() in NEW_FILES and not by.get(f.lower())):
                hit = by.get(f.lower(), [])
                if len(hit) != 1: sys.exit('output %s: no single file of that name in the tree (%d)' % (src, len(hit)))
                t = hit[0]
            shutil.copyfile(src, t); n += 1
    return n


def run_step(a, s, game, k):
    cur = os.path.join(game, 'mods'); tmp = os.path.join(a.work, s['build'], 'tmp'); os.makedirs(tmp, exist_ok=True)
    py = [sys.executable, '-I', '-B']
    for j, c in enumerate(s['run'], 1):
        o = os.path.join(a.work, s['build'], 'out', 's%d' % j); os.makedirs(o, exist_ok=True)
        sub = dict(cur=cur, game=game, o=o, parent=s['parent'], tmp=tmp, wf=a.work_fallback or os.path.join(a.repo, 'work'))
        log = os.path.join(a.work, s['build'], 's%d.txt' % j)
        if c[0] == 'WAVEID':
            rep = os.path.join(o, 'scan.json')
            rc = call(py + ['tools/soundplex_wave_id_fix.py', 'scan', cur, '--report', rep], a.repo, log, ok=(0, 1))
            for f in json.load(open(rep))['files']:
                if f['rows'] or f.get('mismatch'):
                    rel = os.path.relpath(f['file'], cur); dst = os.path.join(o, rel); os.makedirs(os.path.dirname(dst), exist_ok=True)
                    call(py + ['tools/soundplex_wave_id_fix.py', 'fix', os.path.join(cur, rel), dst], a.repo, log)
        elif c[0] == 'CLONE':
            code = ('import sys; sys.path.insert(0, "tools"); import doppel_costume_clone as D; D.PC_BIGFILE = sys.argv[1]; '
                    'sys.exit(D.main(sys.argv[2:]))')
            call(py[:2] + ['-c', code, os.path.join(a.pc, 'bigfile.000'), 'build', '--stack', cur, '--out', o], a.repo, log)
        elif c[0] == 'RING':   # rule_owned apply writes only below work/rebuild (tools/build_util.py): run it there, then into o
            rb = os.path.join(os.path.abspath(a.repo), 'work', 'rebuild', 'build_chain_' + s['build'])
            if os.path.exists(rb): rmtree(rb)
            call(py + ['tools/rule_owned.py', 'apply', rb, cur], a.repo, log)
            shutil.copytree(rb, o, dirs_exist_ok=True); rmtree(rb)
        elif c[0] == 'CASTMEMBER':
            drms = sorted(glob.glob(os.path.join(cur, '*.drm')))
            call(py + ['tools/script_cast_member_fix.py', 'fix', o] + drms, a.repo, log)
        elif c[0] == 'GPDA':
            gpda(py, a.repo, log, cur, tmp, sub['wf'], o)
        else:
            call(py + [x.format(**sub) for x in c], a.repo, log)
        print('    %s s%d %-45s -> %d files into the tree' % (s['build'], j, c[0][-45:], put(cur, o)), flush=True)


def gpda(py, repo, log, cur, tmp, wf, o):
    """step GPDA: pack11 g_pda.drm converted (as B288 converts its pack11 names), UI init words (tools/ui_init_fix.py
    fix: the file it writes, else the converted one when it plans nothing), tools/gpda_port.py build (exit 1 on any gate
    FAIL, nothing written) -> o/g_pda.drm. All three run with the Symbol map the knowledge was learned with
    (tools/dlc_generic.py opt-ins): TRUDLC_SYM_BASE = the pinned base map docs/data/symbol_base_gpda.json instead of the
    learned Symbol part of work/generic/idmap.json (a bigger local map shadowed the twins and the derived calibration:
    8:3347 failed the name check), TRUDLC_SYM_TWINS = docs/data/symbol_twins.json: the rules in docs/data/gpda_port.json
    are keyed by the PC userTypes that map gives (e.g. Xbox 829 -> PC 833 in 31 / 31 base-pair twins; without it 831,
    the PC Symbol of another name, so the init words of those entries find no rule and keep the converted byte order).
    The locals map: dlc_generic.locmap_path() (TRUDLC_LOCMAP, else work/generic/locals/) in ui_init_fix and gpda_port"""
    conv, ui, port = (os.path.join(tmp, 'gpda_' + x) for x in ('conv', 'ui', 'port'))
    dd = os.path.join(os.path.abspath(repo), 'docs', 'data')
    env = dict(os.environ, TRUDLC_SYM_BASE=os.path.join(dd, 'symbol_base_gpda.json'),
               TRUDLC_SYM_TWINS=os.path.join(dd, 'symbol_twins.json'))
    call(py + [WS + 'pack_priority/conv.py', '11', conv, '--shaders', cur, '--work-fallback', wf, 'g_pda.drm'], repo, log, env=env)
    call(py + ['tools/ui_init_fix.py', 'fix', conv, ui, '--pack', 'pack11'], repo, log, env=env)
    src = os.path.join(ui, 'g_pda.drm')
    if not os.path.isfile(src): src = os.path.join(conv, 'g_pda.drm')
    call(py + ['tools/gpda_port.py', 'build', src, port], repo, log, env=env)
    shutil.copyfile(os.path.join(port, 'mods', 'g_pda.drm'), os.path.join(o, 'g_pda.drm'))


def rmtree(p):
    """also files a tool left read-only"""
    def onerr(f, q, e):
        os.chmod(q, 0o666); f(q)
    shutil.rmtree(p, onerror=onerr)


def call(cmd, cwd, log, ok=(0,), env=None):
    with open(log, 'a', encoding='utf-8') as f:
        f.write('$ ' + ' '.join(cmd) + '\n'); f.flush()
        rc = subprocess.call(cmd, cwd=cwd, stdout=f, stderr=subprocess.STDOUT, env=env)
    if rc not in ok: sys.exit('command failed (exit %d), log %s:\n  %s' % (rc, log, ' '.join(cmd)))
    return rc


def cmd_replay(a):
    first, _, last = a.range.partition('..'); last = last or first
    names = [s['build'] for s in STEPS]
    if first not in BY or last not in BY or names.index(first) > names.index(last): sys.exit('unknown range ' + a.range)
    steps = STEPS[names.index(first):names.index(last) + 1]
    for s in steps:
        if not s['run']:
            sys.exit('%s has no replay of its own: %s' % (s['build'], s['note']))
    src = find_baseline(a.baselines, steps[0]['parent']); dst = find_baseline(a.baselines, last)
    if not src or not dst: sys.exit('baseline %s or %s missing under %s' % (steps[0]['parent'], last, a.baselines))
    root = os.path.join(a.work, '%s..%s' % (first, last)); game = os.path.join(root, 'game')
    if os.path.exists(root): rmtree(root)
    a.work = root
    print('copy %s/mods -> %s' % (os.path.basename(src), game), flush=True)
    shutil.copytree(os.path.join(src, 'mods'), os.path.join(game, 'mods'), copy_function=shutil.copyfile)   # no read-only flag
    for k, s in enumerate(steps): run_step(a, s, game, k)
    want = manifest(dst); cur = os.path.join(game, 'mods'); got = {}
    for dp, dn, fn in os.walk(cur):
        for f in fn: got[os.path.relpath(os.path.join(dp, f), cur).replace(os.sep, '/')] = md5(os.path.join(dp, f))
    bad = sorted(r for r in set(want) | set(got) if want.get(r) != got.get(r))
    print('replay %s: %d files compared with %s, %d differ' % (a.range, len(want), os.path.basename(dst), len(bad)))
    for r in bad[:40]: print('    ' + ('missing ' if r not in got else 'extra ' if r not in want else 'differs ') + r)
    if not bad and not a.keep: rmtree(root)
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('mode', choices=('list', 'check', 'replay')); ap.add_argument('range', nargs='?')
    ap.add_argument('--baselines', default=os.path.join(REPO, 'work', 'baseline'))
    ap.add_argument('--work', default=os.path.join(REPO, 'out', 'build_chain'))
    ap.add_argument('--pc'); ap.add_argument('--repo', default=REPO)
    ap.add_argument('--keep', action='store_true'); ap.add_argument('--work-fallback')
    a = ap.parse_args()
    a.work = os.path.abspath(a.work); a.pc = a.pc or os.path.join(a.repo, 'pc')
    if a.mode == 'replay' and not a.range: ap.error('replay needs BUILD or BUILD..BUILD')
    return dict(list=cmd_list, check=cmd_check, replay=cmd_replay)[a.mode](a)


if __name__ == '__main__':
    sys.exit(main())
