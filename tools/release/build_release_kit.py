"""Build a release kit (format 3) for one baseline, end to end, on any OS (replaces the Mac-only BUILD_RELEASE.sh).

Steps (each one stops the build when it fails):
  1. shader gate   tools/native_test/native_extract.py on the baseline: 0 ABS_CONST, 0 SINCOS_SAME (H-B2), and
                   0 pixel shaders with 2+ different constant registers in one instruction (H-B3,
                   tools/win_diag/native_test/constsplit.py): the forms the native D3D9 runtime rejects
  2. sources       map_sources_kit.py: the source of every file in the player's own files (Xbox pack entry, PC file); only
                   MD5.txt may have none (it is copied as it is), any other file without a source stops the build
  3. patches       build_patches_kit.py: one bsdiff4 patch per file, each verified exact; tru.exe is only named (md5, size, profile):
                   the installer makes it from the player's exe with the exe catalogue and recipe (a patch only for an exe
                   that is no profile there);
                   DRM parts the player's PC archives already hold are referenced ('pcsec', pc_copies.py), not carried;
                   literal runs the patch source already holds are turned into copies (bsdiff_refine.py);
                   menu images get the player's Xbox image converted at install time as source ('img');
                   kit gate (kit_gate): no file of map_sources_kit.PC_ORIGINAL in the patches, all of them listed as
                   'pc_original' (the player's own copy), every menu image converted byte-equal to the baseline
                   (issue #106 steps 4 and 5); Xbox DRMs get their meshes, terrain and animations converted at install
                   time as source ('conv', step 3); the audio (.mul audio blocks, Wave sections) is muted in the patch
                   targets and built by the installer from the player's Xbox files ('audio', step 2, tools/audio_fill.py):
                   the kit gate stops the build when a .mul with audio is not muted; the other sections of the Xbox DRMs
                   in PC byte order ('swap'), their pixel shaders translated ('shd', step 6) and the textures taken from
                   other Xbox DRMs or re-encoded ('xtex', byte-equal by construction) are made at install time too
  4. audit + gate  patch_audit.py --pc: literal share and PC-copy share of the patches, and the PC-literal gate: no literal run
                   may share 128+ bytes with the content of the player's PC archives (stretches of 64+ are reported;
                   converter step 1 of issue #106). When it fails, the PC byte ranges found in the failing files ('pcsec'
                   part 's', plus the whole part they start in when it is small) are added to them
                   (logs/pc_extra_parts_<n>.json), only those files are patched again (3b_patches) and the kit is audited
                   again (4b_audit), at most FEEDBACK_PASSES times; the build stops when a pass does not halve the failing
                   bytes or the gate still fails after the last pass
     literal gate  (issue #106 step 7) patch_audit.py --baseline --allowlist: every literal byte of the kit (DRM parts by
                   section type, other files, tru.exe) must be covered by a row of --allowlist (default
                   docs/data/kit_literal_allowlist.tsv: the exe code written for the port and each kind of residue with its
                   reason and a byte ceiling); the build stops when more than --literal-limit (default 0) bytes are outside
                   it (logs/4z_literal.txt, every part with literal bytes in logs/4z_sections.tsv)
  5. install test  scripts/install_dlc.py into a scratch game folder (PC archives hard-linked, Steam tru.exe + Steamless copy),
                   then --verify, then every installed file and tru.exe compared by md5 with the baseline and --exe-md5;
                   a PC_ORIGINAL file must be absent from mods/ (the game reads the player's own copy); a file with
                   'audio' whose md5 differs must have every byte outside the audio equal to the baseline (its muted md5),
                   and the SNR of its audio against the baseline audio is reported (logs/5_audio.tsv; the installer
                   already checked it against the Xbox streams); when the kit lists the language files (#142), the
                   installer builds all five languages and tools/lang_variants_build.py check gates the installed
                   mods/ per language (logs/5_languages.json): every row ok or ok-quality
  6. zip           OUT/trudlcport-kit-<B>.zip (folder kit/) + its md5
  7. manifest      with --copy-manifest: OUT/kit/manifest.json -> docs/data/<build>.kit_manifest.json

Nothing is published. Output: OUT (default <repo>/out/release/<build>), a log per step in OUT/logs.

Usage (from the repository root):
  python -I tools/release/build_release_kit.py --baseline B288_pack11 --exe-md5 MD5 --exe-source STEAMLESS_EXE
        [--exe PATH] [--steam-exe STEAM_EXE] [--pc DIR] [--dlc DIR] [--out DIR] [--jobs N|auto]
        [--keep-game] [--no-zip] [--copy-manifest] [--allowlist TSV] [--literal-limit 0]
  --pc          folder with the PC game archives (patch.000, bigfile.000..003); default <repo>/pc
  --dlc         folder with the Xbox DLC files (pack10.000, pack11.000 searched recursively); default convert_dlc.R
  --steam-exe   the Steam tru.exe v1.1 (md5 b36da327...) for the install test; default <pc>/tru.exe
  --exe-md5     the tru.exe the kit installs: a profile of docs/data/exe_patches.json + exe_range_recipe.json
  --exe         that exe as a file: only needed when its md5 is no profile (the kit then carries an exe patch)
  --exe-source  the Steamless output of the Steam exe (md5 56d1ce2d...), for the install test and for an exe patch
  --jobs        worker processes of the patch builder, the gate and the installer; auto (default): the gate and the
                installer use min(CPUs, free RAM / the worker peak measured in the last run, OUT/release_jobs.json); the
                patch builder starts each file while its estimated peak fits the free RAM (adaptive, up to the CPU count),
                see tools/release/parallel.py
"""
import sys, os, re, json, glob, time, shutil, hashlib, zipfile, argparse, subprocess, collections
HERE = os.path.dirname(os.path.abspath(__file__))
T = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(T, 'tools')); sys.path.insert(0, os.path.join(T, 'tools', 'win_diag', 'native_test'))
PY = [sys.executable, '-I']
AUTHORED = ['MD5.txt']           # the only file the kit carries as it is (written by the port, no game data)
SMALL_PART = 1 << 16             # gate feedback: a PC part up to this size is added whole, a larger one as the matched range
FEEDBACK_PASSES = 4              # gate feedback passes before the build stops (the RC1 test kit needed 4)


def md5_file(p):
    h = hashlib.md5()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
    return h.hexdigest()


def run(name, cmd, logs, ok=(0,)):
    """run one step, its output into logs/<name>.txt; stop on an exit code not in ok (returns the text, or (code, text))"""
    log = os.path.join(logs, name + '.txt')
    print('[%s] %s' % (name, ' '.join(cmd[2:])), flush=True)
    t0 = time.time()
    with open(log, 'w', encoding='utf-8') as f:
        rc = subprocess.call(cmd, stdout=f, stderr=subprocess.STDOUT, cwd=T)
    print('  (%s: exit %d, %.0f s)' % (name, rc, time.time() - t0), flush=True)
    if rc not in ok: sys.exit('STOP: step %s exit %d (log %s)' % (name, rc, log))
    txt = open(log, encoding='utf-8', errors='replace').read()
    return txt if ok == (0,) else (rc, txt)


def audit(kit, a, aj, name, logs):
    """patch_audit.py with the PC-literal gate; returns its exit code (0 PASS, 1 FAIL)"""
    rc, txt = run(name, PY + [os.path.join(HERE, 'patch_audit.py'), kit, '--pc', a.pc, '--json', aj, '--jobs', str(a.jobs)], logs, ok=(0, 1))
    for ln in txt.splitlines():
        if ln.startswith(('  literal share', '  PC-copy source', 'PC-literal gate', 'peak RSS', 'jobs auto')): print('  ' + ln.strip())
    return rc


def shader_gate(B, out, logs):
    txt = run('1_native_extract', PY + [os.path.join(T, 'tools', 'native_test', 'native_extract.py'), '--mods', B + '/mods',
                                         '--out', out], logs)
    bad = [f for f in ('ABS_CONST', 'SINCOS_SAME') if not re.search(r'^\s+%s\s+0 blobs' % f, txt, re.M)]
    if bad: sys.exit('STOP: shader forms the native D3D9 rejects are still in the baseline: %s' % ', '.join(bad))
    import constsplit
    ps = glob.glob(out + '/shaders/**/*ps*.bin', recursive=True)
    if not ps: sys.exit('STOP: native_extract wrote no pixel shaders to %s' % out)
    hb3 = [os.path.basename(p) for p in ps if constsplit.count_bad(open(p, 'rb').read())]
    msg = 'H-B3 (2+ constant registers in one PS instruction): %d of %d PS blobs' % (len(hb3), len(ps))
    open(os.path.join(logs, '1_hb3.txt'), 'w').write(msg + '\n' + '\n'.join(hb3) + '\n')
    print('  ' + msg)
    if hb3: sys.exit('STOP: ' + msg)


def extra_ranges(matches, whole=SMALL_PART):
    """gate matches -> {rel: [[archive, hash, spec, part, index(, size)], ...]}: the PC byte range of every match (part 's',
    overlapping ranges merged; a match may run over several parts) and, when the part it starts in (header, relocation
    table, section data) has at most `whole` bytes, that whole part too (bsdiff may pick other stretches of it next time)"""
    iv = collections.defaultdict(list); extra = collections.defaultdict(list)
    for m in matches:
        if m['pc_part'] in 'hrd' and m['pc_part_size'] <= whole:
            k = [m['pc_archive'], int(m['pc_hash'], 16), m['pc_spec'], m['pc_part'], m['pc_index']]
            if k not in extra[m['rel']]: extra[m['rel']].append(k)
        iv[(m['rel'], m['pc_archive'], int(m['pc_hash'], 16), m['pc_spec'])].append((m['pc_offset'], m['pc_offset'] + m['length']))
    for (rel, an, h, spec), v in sorted(iv.items()):
        v.sort(); a0, b0 = v[0]
        for a1, b1 in v[1:] + [(None, None)]:
            if a1 is not None and a1 <= b0: b0 = max(b0, b1); continue
            extra[rel].append([an, h, spec, 's', a0, b0 - a0]); a0, b0 = a1, b1
    return dict(extra)


def kit_gate(kit, logs):
    """issue #106 steps 4 and 5 on the kit manifest: no file of PC_ORIGINAL comes back as a patch, all of them are listed
    as 'pc_original', and every menu image is rebuilt from a byte-equal conversion of the player's Xbox image"""
    import map_sources_kit as M
    man = json.load(open(os.path.join(kit, 'manifest.json'))); bad = []
    bad += ['%s: in the patches, must be the PC original of the player' % f['rel'] for f in man['files'] if f['rel'].lower() in M.PC_ORIGINAL]
    listed = {f['rel'].lower() for f in man.get('pc_original') or []}
    bad += ['%s: not listed as pc_original' % r for r in sorted(set(M.PC_ORIGINAL) - listed)]
    img = [f for f in man['files'] if f['rel'].lower().endswith('.raw') and f['source'] and f['source']['kind'] == 'xbox']
    bad += ['%s: menu image without a byte-equal conversion (%s)' % (f['rel'], 'no img source' if 'img' not in f['aux'] else
            'conversion differs') for f in img if not ('img' in f['aux'] and f['img'].get('exact'))]
    mul = [f for f in man['files'] if f['rel'].lower().endswith('.mul') and f['source'] and f['source']['kind'] == 'xbox']
    bad += ['%s: .mul with audio carried in the patch (not muted)' % f['rel'] for f in mul if 'audio' not in f['aux']
            and mul_has_audio(f['rel'])]
    wv = [f['audio'].get('stats', {}) for f in man['files'] if f.get('audio', {}).get('kind') == 'wave']
    msg = ('kit gate: %d PC originals, %d menu images converted at install time (%d byte-equal), %d DRMs with sections '
           'converted at install time, audio built at install time: %d .mul, %d Wave sections in %d DRMs (%d Wave sections '
           'not paired, %d silent), %d problems') % (
        len(listed), sum('img' in f['aux'] for f in img), sum(bool(f.get('img', {}).get('exact')) for f in img),
        sum('conv' in f['aux'] for f in man['files']), sum('audio' in f['aux'] for f in mul), sum(w.get('taken', 0) for w in wv),
        len(wv), sum(w.get('other', 0) for w in wv), sum(w.get('silent', 0) for w in wv), len(bad))
    msg += '; %d DRMs with sections in PC byte order (swap), %d with translated pixel shaders (shd), %d textures from Xbox DRMs (xtex)' % (
        sum('swap' in f['aux'] for f in man['files']), sum('shd' in f['aux'] for f in man['files']),
        sum(len(f.get('xtex') or []) for f in man['files']))
    msg += ', %d DRMs with the mixed 16/32-bit swap, fields by type (fieldtyp), %d only meshes and pointers (swaptyp), %d by a guess (swapmix)' % tuple(
        sum(k in f['aux'] for f in man['files']) for k in ('fieldtyp', 'swaptyp', 'swapmix'))
    msg += ', %d DRMs laid out whole (layout), %d .mus made by their layout (musconv)' % tuple(
        sum(k in f['aux'] for f in man['files']) for k in ('layout', 'musconv'))
    sh = [f.get('shdr_stats') or {} for f in man['files'] if 'shdr' in f['aux']]
    msg += ', %d DRMs with shader-library recipes (shdr: %d libraries, %d shaders, %d not rebuilt, %d glue bytes)' % (
        len(sh), sum(s.get('libs', 0) for s in sh), sum(s.get('shaders', 0) for s in sh), sum(s.get('libs_failed', 0) for s in sh),
        sum(s.get('glue', 0) for s in sh))
    msg += ', %d of them with Xbox vertex shaders translated at install time (xvs: %d shaders)' % (
        sum('xvs' in f['aux'] for f in man['files']), sum(s.get('xvs', 0) for s in sh))
    msg += ', %d DRMs with PC pixel shaders (pcshd, %d shaders)' % (sum('pcshd' in f['aux'] for f in man['files']),
                                                                   sum(len(f.get('pcshd') or []) for f in man['files']))
    msg += ', %d text tables from the PC and Xbox tables (loc, %d byte-equal), %d files with Xbox lists (xraw)' % (
        sum('loc' in f['aux'] for f in man['files']), sum(bool(f.get('loc_exact')) for f in man['files']),
        sum('xraw' in f['aux'] for f in man['files']))
    open(os.path.join(logs, '3_kit_gate.txt'), 'w').write(msg + '\n' + '\n'.join(bad) + '\n')
    print('  ' + msg)
    if bad: sys.exit('STOP: ' + msg + ' (log 3_kit_gate.txt)')


def literal_gate(kit, a, B, logs):
    """issue #106 step 7: the literal bytes of the kit against the allowlist (patch_audit.py --allowlist)"""
    rc, txt = run('4z_literal', PY + [os.path.join(HERE, 'patch_audit.py'), kit, '--baseline', B, '--sections',
                                      os.path.join(logs, '4z_sections.tsv'), '--allowlist', a.allowlist,
                                      '--literal-limit', str(a.literal_limit)], logs, ok=(0, 2))
    for ln in txt.splitlines():
        if ln.startswith(('  literal share', 'literal gate:')): print('  ' + ln.strip())
    if rc: sys.exit('STOP: literal gate: literal bytes outside the allowlist %s (log 4z_literal.txt)' % a.allowlist)


def mul_has_audio(rel):
    """set by install_test / main: does the baseline .mul have audio blocks with data"""
    import audio_fill as AF
    return any(n for o, n in AF.mul_spans(open(os.path.join(BASE[0], 'mods', rel), 'rb').read()))


BASE = []


def link_or_copy(src, dst):
    try: os.link(src, dst)
    except OSError: shutil.copy2(src, dst)


def install_test(a, B, kit, logs):
    G = os.path.join(a.out, 'game_test')
    if os.path.exists(G): shutil.rmtree(G)
    os.makedirs(G)
    arcs = sorted(glob.glob(os.path.join(a.pc, 'bigfile.0[0-9][0-9]'))) + [os.path.join(a.pc, 'patch.000')]
    for p in arcs: link_or_copy(p, os.path.join(G, os.path.basename(p)))
    shutil.copy2(a.steam_exe, os.path.join(G, 'tru.exe')); shutil.copy2(a.exe_source, os.path.join(G, 'tru.exe.unpacked.exe'))
    inst = os.path.join(T, 'scripts', 'install_dlc.py')
    run('5_install', PY + [inst, '--game', G, '--dlc', a.dlc, '--kit', kit, '--reference-zlib',      # md5-equal DRMs
                        '--jobs', '0' if a.jobs == 'auto' else str(a.jobs)] + (['--xbox-tu', a.xbox_tu] if a.xbox_tu else []), logs)
    run('5_verify', PY + [inst, '--game', G, '--verify'], logs)
    import map_sources_kit as M
    man = {f['rel']: f for f in json.load(open(os.path.join(kit, 'manifest.json')))['files']}
    bad, n, npc = [], 0, 0; aud = []
    for p in glob.glob(B + '/mods/**/*', recursive=True):
        if not os.path.isfile(p) or p.lower().endswith(('.md', '.log')): continue
        rel = os.path.relpath(p, B + '/mods'); q = os.path.join(G, 'mods', rel)
        if rel.replace(os.sep, '/').lower() in M.PC_ORIGINAL:   # the installer checked the player's copy; nothing in mods/
            npc += 1
            if os.path.exists(q): bad.append('written although PC original ' + rel)
            continue
        n += 1
        e = man.get(rel.replace(os.sep, '/'))
        if not os.path.isfile(q): bad.append('missing ' + rel)
        elif e and 'audio' in e['aux']:                   # audio built by the installer: structure exact, SNR reported
            import audio_fill as AF
            if md5_file(q) == md5_file(p): aud.append((rel, 'exact', [])); continue
            same, snr = AF.compare(e, open(p, 'rb').read(), open(q, 'rb').read())
            if not same: bad.append('differs outside the audio ' + rel)
            aud.append((rel, 'audio', snr))
        elif md5_file(q) != md5_file(p): bad.append('differs ' + rel)
    exe = md5_file(os.path.join(G, 'tru.exe'))
    if exe != a.exe_md5: bad.append('tru.exe md5 %s != %s' % (exe, a.exe_md5))
    lmsg = ''
    if json.load(open(os.path.join(kit, 'manifest.json'))).get('lang_variants'):   # #142, gated per language
        lj = os.path.join(logs, '5_languages.json')
        rc, txt = run('5_languages', PY + [os.path.join(T, 'tools', 'lang_variants_build.py'), 'check', os.path.join(G, 'mods'),
                                           '--installed', '--xbox-dlc', a.dlc, '--report', lj], logs, ok=(0, 1))
        rows = json.load(open(lj))['rows']; per = collections.OrderedDict()
        for x in rows:
            lang = {'1': 'EN', '2': 'FR', '4': 'DE', '8': 'IT', '16': 'ES'}.get(x['path'].rsplit('_', 1)[-1].lstrip('0'), '?')
            per.setdefault(lang, collections.Counter())[x['verdict']] += 1
        lmsg = '; language files: ' + ', '.join('%s %s' % (k, dict(v)) for k, v in per.items())
        bad += ['language file %s: %s %s' % (x['path'], x['verdict'], x['note']) for x in rows if x['verdict'] not in ('ok', 'ok-quality')]
        if rc: bad.append('lang_variants_build.py check: exit %d (log 5_languages.txt)' % rc)
    with open(os.path.join(logs, '5_audio.tsv'), 'w') as f:
        f.write('rel\tstatus\tSNR against the baseline audio (dB, per channel / Wave)\n')
        for rel, st, snr in aud: f.write('%s\t%s\t%s\n' % (rel, st, ' '.join(str(x) for x in snr)))
    every = sorted(x for r in aud for x in r[2] if x is not None and x != float('inf'))
    msg = ('install test: %d baseline files + tru.exe compared, %d PC originals left to the game, audio built at install '
           'time: %d files md5-equal to the baseline, %d with other audio bytes (SNR against the baseline audio: min %s, '
           'median %s dB over %d channels / Wave sections), %d problems') % (
        n, npc, sum(r[1] == 'exact' for r in aud), sum(r[1] == 'audio' for r in aud), every[0] if every else '-',
        every[len(every) // 2] if every else '-', len(every), len(bad)) + lmsg
    open(os.path.join(logs, '5_compare.txt'), 'w').write(msg + '\n' + '\n'.join(bad) + '\n')
    print('  ' + msg)
    if bad: sys.exit('STOP: ' + msg + ' (log 5_compare.txt)')
    if not a.keep_game: shutil.rmtree(G)


def main():
    import map_sources_kit as M, build_patches_kit as P, convert_dlc as C
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--baseline', required=True); ap.add_argument('--exe'); ap.add_argument('--exe-md5', required=True)
    ap.add_argument('--exe-source', required=True, help='the Steamless output of the Steam tru.exe v1.1'); ap.add_argument('--steam-exe')
    ap.add_argument('--pc', default=os.path.join(T, 'pc')); ap.add_argument('--dlc', default=C.R)
    ap.add_argument('--xbox-tu', help='optional: the Xbox TitleUpdate.000 (or its folder), for the kit builder and the install test')
    ap.add_argument('--out'); ap.add_argument('--jobs', default='auto', help='worker processes of every parallel step, or auto (default)')
    ap.add_argument('--keep-game', action='store_true'); ap.add_argument('--no-zip', action='store_true')
    ap.add_argument('--no-install-test', action='store_true', help='stop after the gates (the install test runs elsewhere)')
    ap.add_argument('--copy-manifest', action='store_true')
    ap.add_argument('--allowlist', default=os.path.join(T, 'docs', 'data', 'kit_literal_allowlist.tsv'),
                    help='literal gate (issue #106 step 7): the literal bytes the kit may carry, each kind with its reason')
    ap.add_argument('--literal-limit', type=int, default=0, help='literal gate: bytes allowed outside the allowlist (default 0)')
    ap.add_argument('--resume', action='store_true', help='go on in an existing --out after an interruption (step 3 reuses the finished patches through patch_cache)')
    a = ap.parse_args()
    B = M.resolve_baseline(a.baseline).replace(os.sep, '/'); build = os.path.basename(B).split('-')[0]; BASE.append(B)
    a.out = os.path.abspath(a.out or os.path.join(T, 'out', 'release', build)); a.steam_exe = a.steam_exe or os.path.join(a.pc, 'tru.exe')
    logs = os.path.join(a.out, 'logs'); kit = os.path.join(a.out, 'kit'); os.makedirs(logs, exist_ok=True)
    for p, want in ([(a.exe, a.exe_md5)] if a.exe else []) + [(a.exe_source, P.EXE_SRC_MD5), (a.steam_exe, None)]:
        if not os.path.isfile(p): sys.exit('missing file: %s' % p)
        if want and md5_file(p) != want: sys.exit('%s: md5 %s != %s' % (p, md5_file(p), want))
    import install_dlc as I
    if md5_file(a.steam_exe) != I.STEAM_EXE_MD5: sys.exit('%s is not the Steam tru.exe v1.1 (%s)' % (a.steam_exe, I.STEAM_EXE_MD5))
    if os.path.exists(kit) and not a.resume: sys.exit('%s exists: remove it, choose another --out or pass --resume' % kit)
    P.exe_plan(a)                                  # an exe the installer cannot make and no --exe: stops here, not after hours
    print('baseline', os.path.basename(B), '| exe', a.exe_md5, '| out', a.out)
    shader_gate(B, os.path.join(a.out, 'native_extract'), logs)
    src = os.path.join(a.out, 'sources_%s.json' % build)
    run('2_sources', PY + [os.path.join(HERE, 'map_sources_kit.py'), '--baseline', B, '--out', src, '--pc', a.pc, '--dlc', a.dlc], logs)
    authored = sorted(r['rel'] for r in json.load(open(src))['rows'] if not r['source'])
    if authored != AUTHORED:     # a file without source would be copied into the kit as it is (game data)
        sys.exit('STOP: files without a source in the player\'s files: %s (expected only %s)' % (authored, AUTHORED))
    pk = PY + [os.path.join(HERE, 'build_patches_kit.py'), '--baseline', B, '--sources', src, '--out', kit,
               '--exe-md5', a.exe_md5, '--exe-source', a.exe_source, '--pc', a.pc, '--dlc', a.dlc, '--jobs', str(a.jobs)]
    if a.exe: pk += ['--exe', a.exe]
    if a.xbox_tu: pk += ['--xbox-tu', a.xbox_tu]
    run('3_patches', pk, logs)
    kit_gate(kit, logs)
    aj = os.path.join(a.out, 'audit_%s.json' % build)
    rc = audit(kit, a, aj, '4_audit', logs); cum = {}; last = None
    for n in range(1, FEEDBACK_PASSES + 1):        # gate failed: feed its PC parts back, patch only those files again
        if not rc: break
        j = json.load(open(aj)); bad = {m['rel'] for m in j['pc_literal_matches'] if m['length'] >= j['pc_min_run']}
        if last is not None and j['pc_literal'] * 2 > last:   # a pass that does not halve the failing bytes will not converge
            sys.exit('STOP: PC-literal gate: %d failing bytes after the last pass (before: %d), no progress' % (j['pc_literal'], last))
        last = j['pc_literal']
        new = {rel: v for rel, v in extra_ranges(j['pc_literal_matches']).items() if rel in bad}   # with their shorter stretches
        if not new or 'tru.exe' in new: sys.exit('STOP: PC-literal gate failed (log 4_audit.txt)')
        for rel, ks in new.items():                 # each pass keeps the parts of the earlier ones
            cum.setdefault(rel, []).extend(k for k in ks if k not in cum.get(rel, []))
        xp = os.path.join(logs, 'pc_extra_parts_%d.json' % n); json.dump(cum, open(xp, 'w'), indent=0)
        print('  PC-literal gate: %d files, %d PC parts added; patching those files again' % (len(new), sum(map(len, new.values()))))
        run('3%s_patches' % 'bcdefgh'[n - 1], pk + ['--only', ','.join(sorted(new)), '--update', '--extra-parts', xp], logs)
        rc = audit(kit, a, aj, '4%s_audit' % 'bcdefgh'[n - 1], logs)
    if rc: sys.exit('STOP: PC-literal gate failed after %d feedback passes (logs 4*_audit.txt)' % FEEDBACK_PASSES)
    kit_gate(kit, logs)                            # again on the manifest the feedback passes rewrote
    literal_gate(kit, a, B, logs)
    if a.no_install_test: print('  install test skipped (--no-install-test): run it on another machine with --resume')
    else: install_test(a, B, kit, logs)
    if not a.no_zip:
        z = os.path.join(a.out, 'trudlcport-kit-%s.zip' % build.split('_')[0])
        with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED) as f:
            for p in sorted(glob.glob(kit + '/**/*', recursive=True)):
                if os.path.isfile(p): f.write(p, os.path.relpath(p, a.out))
        open(z + '.md5', 'w').write('%s  %s\n' % (md5_file(z), os.path.basename(z)))
        print('zip', z, md5_file(z))
    if a.copy_manifest:
        dst = os.path.join(T, 'docs', 'data', '%s.kit_manifest.json' % build)
        shutil.copy2(os.path.join(kit, 'manifest.json'), dst); print('manifest ->', dst)
    print('DONE: kit %s in %s (not published)' % (build, a.out))


if __name__ == '__main__':
    main()
