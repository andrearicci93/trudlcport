"""rebuild.py - re-runs the exe chain in work/ws/exe_chain/rebuild/ using COPIES of the scripts (rebuild/src/, placeholders resolved).
The originals are not touched; always use  python -I -B  (no __pycache__ in the original folders).
Modes:
  python -I -B rebuild.py solo    every stage on ITS reference input exe (isolated test of each script)
  python -I -B rebuild.py catena  from 56d1ce2d onwards, every stage on the rebuilt output of the previous stage;
                                  stage s8n uses tools/patch_nullfilter.py, REBUILT from the delta (the original script is lost).
Needs clang for the scripts that use asmx.py (folder in CLANG_DIR, default C:/Program Files/LLVM/bin).
Placeholders in the scripts (as in scripts/set_root.sh): /path/to/trudlcport -> checkout root; /path/to/Xenia-SteveRepack ->
TRU_XENIA (folder with Content/534307EC/... of the DLC packs, needed by stage fin); /path/to/TombRaiderUnderworld_Patched ->
TRU_XBOX_BASE (Xbox layer of the base game, needed by stage dlc2data). Input: work/laa/tru_steam.exe.unpacked.exe (Steamless)."""
import sys, os, re, json, glob, shutil, hashlib, subprocess, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from chain import CHAIN, W, ROOT
T = ROOT
BASE = ROOT + 'work/ws/exe_chain/rebuild/'
SRC = BASE + 'src/'
PY = sys.executable
ENV = dict(os.environ); ENV['PATH'] = os.environ.get('CLANG_DIR', r'C:\Program Files\LLVM\bin') + os.pathsep + ENV.get('PATH', '')
PLACEHOLDERS = [('/path/to/trudlcport', ROOT.rstrip('/')),
                ('/path/to/Xenia-SteveRepack', os.environ.get('TRU_XENIA', '/path/to/Xenia-SteveRepack').replace(os.sep, '/').rstrip('/')),
                ('/path/to/TombRaiderUnderworld_Patched', os.environ.get('TRU_XBOX_BASE', '/path/to/TombRaiderUnderworld_Patched').replace(os.sep, '/').rstrip('/'))]
# script folders to copy (*.py only)
DIRS = ['tools', 'work/ws/giro10/out_b117/exe', 'work/ws/dlc2_prot/attach', 'work/ws/dlc2_wallvein', 'work/ws/dlc2_tuport/spec_load',
        'work/ws/dlc2_tuport/exe_build', 'work/ws/dlc2_tuport/animlog', 'work/ws/b236', 'work/ws/b245_fx', 'work/ws/b245_qe', 'work/ws/b245_fin',
        'work/ws/b246_crash', 'work/ws/b247_chunk', 'work/ws/b262_hairdump', 'work/ws/b265_sap', 'work/ws/b269_crash', 'work/ws/b274_tu616',
        'work/ws/b289_hudicon', 'work/ws/stage_combat', 'work/ws/b293_finisher', 'work/ws/stage_k2fix', 'work/ws/stage_climb',
        'work/ws/stage_padshadow', 'work/ws/stage_continue', 'work/ws/stage_threadcap', 'work/ws/stage_veincam',
        'work/ws/stage_heap512', 'work/ws/stage_animcap', 'work/ws/stage_releasewalk', 'work/ws/stage_approach', 'work/ws/stage_grenade',
        'work/ws/stage_slowcam', 'work/ws/stage_shadowbar', 'work/ws/stage_startguard', 'work/ws/stage_nodiag',
        'work/ws/stage_notify', 'work/ws/stage_veinreach', 'work/ws/stage_shadowshot', 'work/ws/stage_shadowcam',
        'work/ws/stage_lightorder']
TOOLS_ONLY = ['fmod_init_guard.py', 'light_tex_guard.py', 'soundplex_guard.py', 'fmod_empty_guard.py', 'camerashakes_guard.py']


def md5f(p): return hashlib.md5(open(p, 'rb').read()).hexdigest()


def prepare():
    for d in DIRS:
        os.makedirs(SRC + d, exist_ok=True)
        files = [T + d + '/' + f for f in TOOLS_ONLY] if d == 'tools' else glob.glob(T + d + '/*.py')
        for f in files:
            s = open(f, encoding='utf-8', errors='surrogateescape').read()
            for ph, real in PLACEHOLDERS: s = s.replace(ph, real)
            # sys.path to the copied folders -> copies in src/ (the others stay on the originals, imported with -B: read only)
            def rp(m):
                p = m.group(2)
                rel = p[len(ROOT):].rstrip('/')
                return m.group(1) + (SRC + rel if rel in DIRS else p) + m.group(3)
            s = re.sub(r"(sys\.path\.insert\(0,\s*')(" + re.escape(ROOT) + r"[^']*)(')", rp, s)
            open(SRC + d + '/' + os.path.basename(f), 'w', encoding='utf-8', errors='surrogateescape', newline='').write(s)


def missing_dirs():
    """script folders of CHAIN that are not in DIRS (their scripts would never be copied to src/)"""
    need = set()
    for c in CHAIN:
        script = c[3]
        if not script or not script.startswith('work/ws/') or script.startswith('work/ws/exe_chain/'): continue
        need.add(os.path.dirname(script.split(' ')[0]))
    return sorted(need - set(DIRS))


def run(args, log):
    r = subprocess.run([PY, '-I', '-B'] + args, capture_output=True, text=True, env=ENV, cwd=BASE)
    log.write('$ %s\nrc=%d\n%s%s\n' % (' '.join(args), r.returncode, r.stdout[-3000:], r.stderr[-3000:]))
    return r.returncode, (r.stdout + r.stderr).strip().splitlines()[-1:] if (r.stdout + r.stderr).strip() else []


def laa(inp, out):
    d = bytearray(open(inp, 'rb').read()); pe = struct.unpack_from('<I', d, 0x3c)[0]
    ch = struct.unpack_from('<H', d, pe + 0x16)[0]; struct.pack_into('<H', d, pe + 0x16, ch | 0x20); open(out, 'wb').write(d)


def apply_delta(inp, out, stage):
    dl = json.load(open(glob.glob(ROOT + 'work/ws/exe_chain/deltas/*_%s.json' % stage)[0]))
    assert md5f(inp) == dl['input_md5'], 'delta input differs'
    d = bytearray(open(inp, 'rb').read()); d += bytes(max(0, dl['output_size'] - len(d))); d = d[:dl['output_size']]
    for off, hx in dl['ranges']: b = bytes.fromhex(hx); d[off:off + len(b)] = b
    open(out, 'wb').write(d)


def stage(nm, inp, out, log):
    """runs stage nm: returns (method, rc, last line)"""
    sc = {c[0]: c for c in CHAIN}[nm]; script, extra = sc[3], sc[4]
    if script.startswith('BUILTIN:laa'): laa(inp, out); return 'builtin', 0, []
    if script.startswith('MISSING'): apply_delta(inp, out, nm); return 'DELTA (script missing)', 0, []
    if script.startswith('work/ws/exe_chain/'): return ('rebuilt script',) + run([T + script, inp, out], log)
    if nm == 'log':
        tmp = out + '.animlog3.exe'
        rc, l = run([SRC + 'work/ws/dlc2_tuport/animlog/patch_animlog3.py', inp, tmp], log)
        if rc: return 'script', rc, l
        return ('script',) + run([SRC + 'work/ws/dlc2_tuport/animlog/patch_condlog.py', tmp, out], log)
    return ('script',) + run([SRC + script] + [inp, out] + extra, log)


def main(mode):
    miss = missing_dirs()
    if miss:
        print('DIRS is missing the script folders of these stages: %s' % ', '.join(miss)); return 2
    os.makedirs(BASE + mode, exist_ok=True); prepare()
    log = open(BASE + mode + '/rebuild_%s.log' % mode, 'w', encoding='utf-8')
    names = [c[0] for c in CHAIN]; res = []
    prev_out = W + CHAIN[0][2]; ref_prev = W + CHAIN[0][2]
    for i, (nm, m, ref, script, extra) in enumerate(CHAIN):
        if i == 0: continue
        if nm.startswith('s') and nm[1:].isdigit() and nm != 's8': continue   # s1..s7: included cumulatively in --stage 8 (tested separately in 'solo')
        inp = prev_out if mode == 'catena' else ref_prev
        if mode == 'solo' and nm == 's8':
            pass
        out = BASE + mode + '/%02d_%s.exe' % (i, nm)
        log.write('\n=== %s  in %s (%s)\n' % (nm, inp, md5f(inp)))
        try:
            how, rc, last = stage(nm, inp, out, log)
        except Exception as e:
            how, rc, last = 'exception', 1, [repr(e)]
        got = md5f(out) if os.path.exists(out) and rc == 0 else '-'
        ok = got.startswith(m)
        res.append((nm, how, md5f(inp)[:8], got[:8], m[:8], 'SI' if ok else 'NO', (last[0] if last else '')[:150]))
        log.write('-> %s rc=%d out=%s expected=%s %s\n' % (how, rc, got, m, 'OK' if ok else 'DIVERSO'))
        if mode == 'catena':
            if not ok:
                break
            prev_out = out
        ref_prev = W + ref if ref else out   # nullret has no reference exe: the rebuilt output is used
    if mode == 'solo':
        # stages s1..s7 separately (same script, --stage N, input tuload)
        tl = W + {c[0]: c for c in CHAIN}['tuload'][2]
        for c in CHAIN:
            if c[0] in ('s1', 's2', 's3', 's4', 's5', 's6', 's7'):
                out = BASE + 'solo/%s.exe' % c[0]
                rc, last = run([SRC + c[3], tl, out] + c[4], log)
                got = md5f(out) if rc == 0 and os.path.exists(out) else '-'
                res.append((c[0], 'script', md5f(tl)[:8], got[:8], c[1][:8], 'SI' if got.startswith(c[1]) else 'NO', (last[0] if last else '')[:150]))
    log.close()
    with open(BASE + mode + '/esito_%s.tsv' % mode, 'w', encoding='utf-8', newline='\n') as f:
        f.write('stage\tmethod\tin\tout\texpected\treproduced\tlast_line\n')
        for r in res: f.write('\t'.join(r) + '\n')
    for r in res: print('\t'.join(r))
    bad = [r[0] for r in res if r[5] != 'SI']
    if bad: print('NOT REPRODUCED: %s' % ', '.join(bad))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else 'solo'))
