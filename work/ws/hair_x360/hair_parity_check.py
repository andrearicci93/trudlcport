"""Offline hair parity check: PC vs Xbox hair materials, shaders and DLC conversion.

Read-only: reads the user's PC and Xbox DRM files through tools/xbox_pc_pairs.py and writes nothing.

Checks:
  * base lara.drm: PC hair materials 2404 / 2406 and Xbox 2603 / 2605: shader tuple, pass-2 library,
    blend mode and MaterialParams (2 vec4 on PC, 3 vec4 on Xbox);
  * base co_natla.drm: PC 7133 / 7134 / 7137 and Xbox 6797 / 6798 / 6801: same tuple/lib, and the
    Xbox [1].z = 0.6 diffuse multiplier packed as PC MaterialParams[0].y;
  * PC pixel-shader library 56: occupied slots use the standard Phong power (pow_pp with c101.x),
    no log/exp/crs instructions and no setup texture s1;
  * Xbox pixel-shader library 69: both occupied slots contain log2/exp2, the setup texture on s1 and
    the MaterialParams swizzles of the anisotropic hair lobe (tint, tangent, exponent, highlight
    strength, setup-texture shift);
  * DLC (when xbox_dlc_dir / --dlc is given): hair materials of the DLC DRMs that use the same Xbox
    library 69, their parameters, and the current material_convert path (shader tuple remap, learned
    3 -> 2 vec4 rule, 16-byte shrink), with the rule learned from the base hair pairs including
    co_natla.drm. The rule keeps natla_thrall [1].z = 0.6 (PC MaterialParams[0].y); the Xbox tint,
    exponent and lib 56 setup-texture shift are not represented in the PC material.
Not checked here: textures, geometry, blend/alpha runtime, engine and shader VM rendering (see REPORT.md).

Usage:
  python -I work/ws/hair_x360/hair_parity_check.py [--pc DIR] [--xbox-base DIR] [--dlc DIR]
  python -I tools/import_audit.py work/ws/hair_x360/hair_parity_check.py

Paths come from tools/settings.py unless given on the command line. Without xbox_dlc_dir / --dlc the
DLC checks are skipped with a note. Exit 0 only when every executed check passes.
"""
import argparse
import importlib
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..', '..'))
for _d in (os.path.join(ROOT, 'tools'), os.path.join(ROOT, 'work', 'ws', 'shader4'),
           os.path.join(ROOT, 'work', 'ws', 'xenos')):
    if _d not in sys.path:
        sys.path.insert(0, _d)

import material_convert as MC
import settings
import shaderlib as SL
import xbox_pc_pairs


def _require(name, needed_by):
    """Import a shader helper of work/ws/shader4 or work/ws/xenos, or stop with a clear message."""
    try:
        return importlib.import_module(name)
    except ModuleNotFoundError as exc:
        if exc.name != name:
            raise
        raise SystemExit('%s needs %s.py of work/ws/shader4 or work/ws/xenos, which is not in this checkout'
                         % (needed_by, name))


XL = _require('xenos_xlat', 'the Xbox shader reader')
sm3dis = _require('sm3dis', 'the PC pixel shader disassembler')

PC_SHADERS = (54, 55, 56, 57)
PC_PASS2 = 56
XB_SHADERS = (67, 68, 69, 70)
XB_PASS2 = 69
PC_EXPECT = {
    'base_neg': ((1.0, 1.0, -1.0, 0.65), (1.0, 0.5, 0.0, 0.0)),
    'base_pos': ((1.0, 1.0, 1.0, 0.65), (1.0, 0.5, 0.0, 0.0)),
    'natla': ((1.0, 0.6, 1.0, 0.65), (1.0, 0.5, 0.0, 0.0)),
}
XB_EXPECT = {
    'base_neg': ((0.1098, 0.04314, 0.04314, 1.0), (0.0, 1.0, 1.0, -1.0), (50.0, 0.65, 0.5, 0.0)),
    'base_pos': ((0.1098, 0.04314, 0.04314, 1.0), (0.0, 1.0, 1.0, 1.0), (50.0, 0.65, 0.5, 0.0)),
    'natla': ((0.36078, 0.35686, 0.32941, 1.0), (0.0, 1.0, 0.6, 1.0), (50.0, 0.65, 0.5, 0.0)),
}
BASE_PAIRS = ((2404, 2603, 'base_neg', 0), (2406, 2605, 'base_pos', 4))
CO_NATLA_PAIRS = ((7133, 6797, 'natla', 4), (7134, 6798, 'natla', 4), (7137, 6801, 'natla', 0))

DLC_SPECS = (
    ('dlc_costume_b.drm', ((2603, 'base_neg', 0), (2605, 'base_pos', 4))),
    ('dlc_costume_c.drm', ((2603, 'base_neg', 0), (2605, 'base_pos', 4))),
    ('dlc_costume_e.drm', ((2603, 'base_neg', 0), (2605, 'base_pos', 4))),
    ('dlc_costume_f.drm', ((2603, 'base_neg', 0), (2605, 'base_pos', 4))),
    ('dlc_costume_j.drm', ((2603, 'base_neg', 0), (2605, 'base_pos', 4))),
    ('dlc_costume_o.drm', ((2603, 'base_neg', 0), (2605, 'base_pos', 4))),
    ('doppelganger.drm', ((6731, 'base_pos', 4), (6732, 'base_pos', 0), (6733, 'base_pos', 4))),
    ('doppelganger_casual.drm', ((26344, 'base_pos', 0), (26345, 'base_pos', 4))),
    ('co_dlc_lara.drm', ((2603, 'base_neg', 0), (2605, 'base_pos', 4))),
    ('co_dlc_lara_f.drm', ((2603, 'base_neg', 0), (2605, 'base_pos', 4))),
    ('lara_doppelganger.drm', ((6731, 'base_pos', 4), (6732, 'base_pos', 0), (6733, 'base_pos', 4))),
    ('natla_thrall.drm', ((26382, 'natla', 0), (26383, 'natla', 4), (26384, 'natla', 4))),
)

REQUIRED_XB_SWIZZLES = frozenset((
    'MaterialParams(0).zxy', 'MaterialParams(1).xxx', 'MaterialParams(1).yyy',
    'MaterialParams(1).www', 'MaterialParams(2).xx', 'MaterialParams(2).y', 'MaterialParams(2).z',
))


class Checker:
    def __init__(self):
        self.ok = 0
        self.bad = []

    def expect(self, cond, msg):
        if cond:
            self.ok += 1
        else:
            self.bad.append(msg)
            print('  FAIL: ' + msg)
        return bool(cond)


def section_map(drm):
    return {(s.type, s.id): s for s in drm.sections}


def shader_tuple(data, endian):
    return struct.unpack_from(('>' if endian == 'be' else '<') + '4I', data, 0x28)


def pass2_id(data, endian):
    return struct.unpack_from(('>' if endian == 'be' else '<') + 'I', data, 0x30)[0]


def blend_of(data, endian):
    return struct.unpack_from(('>' if endian == 'be' else '<') + 'I', data, 0x38)[0]


def params_of(sec, endian):
    return MC.read_params(sec.data, sec.reloc, '>' if endian == 'be' else '<')


def same_params(a, b, tol):
    if len(a) != len(b):
        return False
    return all(len(x) == len(y) and all(abs(u - v) <= tol for u, v in zip(x, y))
               for x, y in zip(a, b))


def fmt_params(params):
    return '[' + ', '.join('(' + ', '.join('%g' % round(v, 4) for v in vec) + ')' for vec in params) + ']'


def pc_slot_features(blob):
    asm = sm3dis.disassemble(blob[:sm3dis.bytecode_len(blob)])
    code = '\n'.join(line for line in asm.splitlines() if not line.strip().startswith('comment '))
    samplers = sorted(set(re.findall(r'\bs\d+\b', code)), key=lambda token: int(token[1:]))
    return dict(
        pow_pp=len(re.findall(r'\bpow_pp\b', code)),
        pow_c101=len(re.findall(r'\bpow_pp\b[^\n]*\bc101\.x\b', code)),
        special=len(re.findall(r'\b(?:log|exp|crs)[A-Za-z0-9_]*\b', code)),
        samplers=samplers,
        c100=len(re.findall(r'\bc100\b', code)),
        c101=len(re.findall(r'\bc101\b', code)),
    )


def xb_slot_features(blob):
    sh = XL.parse(blob)
    tx = XL.text(sh)
    summary = XL.summary(sh)
    text = '\n'.join(tx.lines)
    log2 = len(re.findall(r'\blog2\s*\(', text))
    exp2 = len(re.findall(r'\bexp2\s*\(', text))
    setup_lines = sum(1 for line in tx.lines if 'p_default_Setup' in line)
    setup_s1 = 0
    uses = getattr(tx, 'samp_uses', None)
    if isinstance(uses, dict):
        for key, count in uses.items():
            if isinstance(key, tuple) and len(key) >= 2 and key[0] == 1 and 'Setup' in str(key[1]):
                setup_s1 += count
    swizzles = sorted(set(re.findall(r'MaterialParams\(\d\)\.[xyzw]+', text)))
    return dict(log2=log2, exp2=exp2, s_log=summary.get('s:log') or 0, s_exp=summary.get('s:exp') or 0,
                setup_lines=setup_lines, setup_s1=setup_s1, swizzles=swizzles)


def check_materials(ck, ps, xs, label, pairs):
    print('== Base hair materials (%s) ==' % label)
    for pid, xid, kind, expected_blend in pairs:
        psec, xsec = ps.get((10, pid)), xs.get((10, xid))
        if psec is None or xsec is None:
            ck.expect(False, 'base hair materials missing: PC %d=%s Xbox %d=%s'
                      % (pid, psec is not None, xid, xsec is not None))
            continue
        ptuple, xtuple = shader_tuple(psec.data, 'le'), shader_tuple(xsec.data, 'be')
        pp2, xp2 = pass2_id(psec.data, 'le'), pass2_id(xsec.data, 'be')
        pblend, xblend = blend_of(psec.data, 'le'), blend_of(xsec.data, 'be')
        pp, xp = params_of(psec, 'le'), params_of(xsec, 'be')
        print('  PC %d: shaders %s pass2 %d blend %d params %s' % (pid, ptuple, pp2, pblend, fmt_params(pp)))
        print('  XB %d: shaders %s pass2 %d blend %d params %s' % (xid, xtuple, xp2, xblend, fmt_params(xp)))
        ck.expect(ptuple == PC_SHADERS and pp2 == PC_PASS2, 'PC %d shader tuple/pass2 != %s/%d' % (pid, PC_SHADERS, PC_PASS2))
        ck.expect(xtuple == XB_SHADERS and xp2 == XB_PASS2, 'Xbox %d shader tuple/pass2 != %s/%d' % (xid, XB_SHADERS, XB_PASS2))
        ck.expect(pblend == expected_blend and xblend == expected_blend,
                  'hair %d/%d blend %d/%d != %d' % (pid, xid, pblend, xblend, expected_blend))
        ck.expect(same_params(pp, PC_EXPECT[kind], 1e-4),
                  'PC %d params %s != expected %s' % (pid, fmt_params(pp), fmt_params(PC_EXPECT[kind])))
        ck.expect(same_params(xp, XB_EXPECT[kind], 1e-3),
                  'Xbox %d params %s != expected %s' % (xid, fmt_params(xp), fmt_params(XB_EXPECT[kind])))


def check_libs(ck, ps, xs):
    print('== PC pixel shader lib 56 (hair) ==')
    psec = ps.get((9, PC_PASS2))
    lib56 = None
    if psec is None:
        ck.expect(False, 'PC lara.drm has no shader library 56')
    else:
        lib56 = SL.parse(psec.data, 'le')
        occ = [i for i, off in enumerate(lib56['slots']) if off != 0xffffffff]
        print('  kind %d, occupied slots %s' % (lib56['kind'], occ))
        ck.expect(lib56['kind'] == 1, 'PC lib 56 is not a pixel shader library')
        ck.expect(occ == [0, 2, 4, 6], 'PC lib 56 occupied slots %s != [0, 2, 4, 6]' % occ)
        for slot in occ:
            blob = lib56['entries'][lib56['slots'][slot]]['blob']
            ct = SL.constants(blob, 'p')[1]
            mp = [(SL.norm_name(n), rs, ri, rc) for n, rs, ri, rc in ct if SL.norm_name(n) == 'MaterialParams']
            feat = pc_slot_features(blob)
            print('  slot %d: pow_pp %d (c101.x %d), log/exp/crs %d, samplers %s, MaterialParams %s'
                  % (slot, feat['pow_pp'], feat['pow_c101'], feat['special'],
                     ','.join(feat['samplers']) or '-', mp))
            ck.expect(mp == [('MaterialParams', 2, 100, 2)],
                      'PC lib 56 slot %d MaterialParams %s != [(MaterialParams, 2, 100, 2)]' % (slot, mp))
            ck.expect(feat['pow_pp'] == 7 and feat['pow_c101'] == 7,
                      'PC lib 56 slot %d pow_pp %d / c101.x %d != 7/7' % (slot, feat['pow_pp'], feat['pow_c101']))
            ck.expect(feat['special'] == 0,
                      'PC lib 56 slot %d has log/exp/crs instructions (%d)' % (slot, feat['special']))
            ck.expect('s1' not in feat['samplers'],
                      'PC lib 56 slot %d samples setup texture s1' % slot)
            ck.expect(feat['c100'] > 0 and feat['c101'] > 0,
                      'PC lib 56 slot %d does not reference c100 and c101' % slot)

    print('== Xbox pixel shader lib 69 (hair) ==')
    xsec = xs.get((9, XB_PASS2))
    lib69 = None
    if xsec is None:
        ck.expect(False, 'Xbox lara.drm has no shader library 69')
    else:
        lib69 = SL.parse(xsec.data, 'be')
        occ = [i for i, off in enumerate(lib69['slots']) if off != 0xffffffff]
        print('  kind %d, occupied slots %s' % (lib69['kind'], occ))
        ck.expect(lib69['kind'] == 1, 'Xbox lib 69 is not a pixel shader library')
        ck.expect(occ == [0, 1], 'Xbox lib 69 occupied slots %s != [0, 1]' % occ)
        for slot in occ:
            blob = lib69['entries'][lib69['slots'][slot]]['blob']
            ct = SL.constants(blob, 'x')[1]
            mp = [(SL.norm_name(n), rs, ri, rc) for n, rs, ri, rc in ct if SL.norm_name(n) == 'MaterialParams']
            setup = [(SL.norm_name(n), rs, ri, rc) for n, rs, ri, rc in ct
                     if SL.norm_name(n) == 'p_default_Setup_#_Texture']
            feat = xb_slot_features(blob)
            print('  slot %d: log2 %d exp2 %d (summary %d/%d), setup_s1 %d, swizzles %s'
                  % (slot, feat['log2'], feat['exp2'], feat['s_log'], feat['s_exp'],
                     max(feat['setup_lines'], feat['setup_s1']), ','.join(feat['swizzles'])))
            ck.expect(mp == [('MaterialParams', 2, 100, 3)],
                      'Xbox lib 69 slot %d MaterialParams %s != [(MaterialParams, 2, 100, 3)]' % (slot, mp))
            ck.expect(feat['log2'] > 0 and feat['exp2'] > 0 and feat['s_log'] > 0 and feat['s_exp'] > 0,
                      'Xbox lib 69 slot %d lacks log2/exp2 (%d/%d, %d/%d)'
                      % (slot, feat['log2'], feat['exp2'], feat['s_log'], feat['s_exp']))
            ck.expect(any(x == ('p_default_Setup_#_Texture', 3, 1, 1) for x in setup),
                      'Xbox lib 69 slot %d lacks setup sampler s1 in CTAB (%s)' % (slot, setup))
            ck.expect(max(feat['setup_lines'], feat['setup_s1']) > 0,
                      'Xbox lib 69 slot %d does not sample setup texture s1' % slot)
            missing = sorted(REQUIRED_XB_SWIZZLES - set(feat['swizzles']))
            if not ({'MaterialParams(1).zzz', 'MaterialParams(1).z'} & set(feat['swizzles'])):
                missing.append('MaterialParams(1).zzz or MaterialParams(1).z')
            ck.expect(not missing, 'Xbox lib 69 slot %d lacks MaterialParams swizzles %s' % (slot, missing))
    return lib69


def check_dlc(ck, F, lib69, base_ps, base_xs, rule):
    print('== DLC hair materials and conversion simulation ==')
    if lib69 is None:
        ck.expect(False, 'DLC checks need base Xbox lib 69')
        return
    x69sig = tuple(SL.slot_hashes(lib69))
    smap = {67: 54, 68: 55, 69: 56, 70: 57}
    found_any = False
    for name, expected_mats in DLC_SPECS:
        drm = F.dlc_xbox(name)
        if drm is None:
            ck.expect(False, 'DLC DRM %s not found in xbox_dlc_dir' % name)
            continue
        found_any = True
        by = section_map(drm)
        sigs = {}
        for (typ, sid), sec in by.items():
            if typ != 9:
                continue
            lib = SL.parse(sec.data, 'be')
            if lib['kind'] != 1:
                continue
            sigs[sid] = tuple(SL.slot_hashes(lib))
        exact = sorted(sid for sid, sig in sigs.items() if sig == x69sig)
        ck.expect(XB_PASS2 in exact, 'DLC %s: no pixel shader lib equal to base lib 69 (exact %s)' % (name, exact))
        print('  %s: lib69-exact %s' % (name, exact))
        natla_note = False
        for mid, kind, expected_blend in expected_mats:
            sec = by.get((10, mid))
            if sec is None:
                ck.expect(False, 'DLC %s: material %d missing' % (name, mid))
                continue
            xtuple = shader_tuple(sec.data, 'be')
            xp2 = pass2_id(sec.data, 'be')
            xblend = blend_of(sec.data, 'be')
            xp = params_of(sec, 'be')
            row = '%s mat %d: shaders %s pass2 %d blend %d params %s' % (name, mid, xtuple, xp2, xblend, fmt_params(xp))
            print('    ' + row)
            ck.expect(xtuple == XB_SHADERS and xp2 == XB_PASS2,
                      '%s mat %d: shader tuple/pass2 != %s/%d' % (name, mid, XB_SHADERS, XB_PASS2))
            ck.expect(xp2 in exact, '%s mat %d: pass2 lib %d is not an exact lib 69 copy' % (name, mid, xp2))
            ck.expect(xblend == expected_blend,
                      '%s mat %d: blend %d != %d' % (name, mid, xblend, expected_blend))
            ck.expect(len(xp) == 3 and same_params(xp, XB_EXPECT[kind], 1e-3),
                      '%s mat %d: params %s != expected %s' % (name, mid, fmt_params(xp), fmt_params(XB_EXPECT[kind])))
            if kind == 'natla':
                natla_note = True
            if rule is None:
                continue
            try:
                cd, cr = MC.convert(sec.data, sec.reloc, shader_map=lambda i: smap.get(i, i),
                                    param_rule=lambda v, r=rule: MC.apply_rule(r, v))
                ctuple = struct.unpack_from('<4I', cd, 0x28)
                cp2 = struct.unpack_from('<I', cd, 0x30)[0]
                cp = MC.read_params(cd, cr, '<')
            except Exception as exc:
                ck.expect(False, '%s mat %d: material_convert raised %r' % (name, mid, exc))
                continue
            ck.expect(len(cd) == len(sec.data) - 16,
                      '%s mat %d: converted size %d != original %d - 16' % (name, mid, len(cd), len(sec.data)))
            ck.expect(ctuple == PC_SHADERS and cp2 == PC_PASS2,
                      '%s mat %d: converted shaders %s pass2 %d != %s/%d'
                      % (name, mid, ctuple, cp2, PC_SHADERS, PC_PASS2))
            ck.expect(same_params(cp, PC_EXPECT[kind], 1e-4),
                      '%s mat %d: converted params %s != expected %s'
                      % (name, mid, fmt_params(cp), fmt_params(PC_EXPECT[kind])))
        if natla_note:
            print('    note: natla_thrall keeps [1].z = 0.6 as PC params[0].y; the rule drops the Xbox')
            print('          tint [0].xyz and exponent [2].x, and PC lib 56 has no setup-texture s1 shift')
    if not found_any:
        ck.expect(False, 'no DLC DRM found in xbox_dlc_dir')


def main(argv):
    parser = argparse.ArgumentParser(description='Offline PC vs Xbox hair material/shader parity check (read-only).')
    parser.add_argument('--pc', help='PC game folder (bigfile.000, patch.000)')
    parser.add_argument('--xbox-base', dest='xbox_base', help='Xbox 360 base game folder (layer1.000, layer2.000)')
    parser.add_argument('--dlc', help='Xbox 360 DLC packages folder (pack10.000, pack11.000)')
    args = parser.parse_args(argv)

    pc_dir = xbox_pc_pairs.folder('game_dir', '--pc', args.pc)
    xb_dir = xbox_pc_pairs.folder('xbox_game_dir', '--xbox-base', args.xbox_base)
    dlc_dir, dlc_why = settings.lookup('xbox_dlc_dir', args.dlc)
    if dlc_dir is not None and not os.path.isdir(dlc_dir):
        raise SystemExit('xbox_dlc_dir: no such folder (%s)' % dlc_why)
    F = xbox_pc_pairs.Files(dlc_dir, xb_dir, pc_dir)
    P, X = F.base_pc('lara.drm'), F.base_xbox('lara.drm')
    if P is None or X is None:
        print('FAIL: base lara.drm not found (PC %s, Xbox %s)' % (P is not None, X is not None))
        return 1
    CNP, CNX = F.base_pc('co_natla.drm'), F.base_xbox('co_natla.drm')
    if CNP is None or CNX is None:
        print('FAIL: base co_natla.drm not found (PC %s, Xbox %s)' % (CNP is not None, CNX is not None))
        return 1
    ps, xs = section_map(P), section_map(X)
    cps, cxs = section_map(CNP), section_map(CNX)

    ck = Checker()
    print('Hair parity check (offline, read-only)\n')
    check_materials(ck, ps, xs, 'lara.drm', BASE_PAIRS)
    check_materials(ck, cps, cxs, 'co_natla.drm', CO_NATLA_PAIRS)
    lib69 = check_libs(ck, ps, xs)

    all_base = ((BASE_PAIRS, ps, xs), (CO_NATLA_PAIRS, cps, cxs))
    base_examples = []
    for pairs, psecs, xsecs in all_base:
        for pid, xid, _kind, _blend in pairs:
            if (10, xid) in xsecs and (10, pid) in psecs:
                base_examples.append((params_of(xsecs[(10, xid)], 'be'), params_of(psecs[(10, pid)], 'le')))
    rule = (MC.learn_rule(base_examples)
            if len(base_examples) == len(BASE_PAIRS) + len(CO_NATLA_PAIRS) else None)
    print('== DLC parameter rule learned from base hair pairs (lara + co_natla) ==')
    print('  rule: %r' % (rule,))
    ck.expect(rule is not None and rule[0] == 2,
              'no 3 -> 2 vec4 rule learned from base hair pairs (%r)' % (rule,))
    if rule is not None:
        for pairs, psecs, xsecs in all_base:
            for pid, xid, kind, _blend in pairs:
                if (10, xid) in xsecs and (10, pid) in psecs:
                    got = MC.apply_rule(rule, params_of(xsecs[(10, xid)], 'be'))
                    ck.expect(same_params(got, PC_EXPECT[kind], 1e-4),
                              'rule does not reproduce PC %d from Xbox %d (got %s)'
                              % (pid, xid, fmt_params(got)))

    if dlc_dir is None:
        print('\n== DLC checks skipped: xbox_dlc_dir is not set (%s; use --dlc DIR) ==' % dlc_why)
    else:
        check_dlc(ck, F, lib69, P, X, rule)

    if ck.bad:
        print('\nRESULT: FAIL (%d failed, %d passed)' % (len(ck.bad), ck.ok))
        return 1
    print('\nRESULT: PASS (%d checks)' % ck.ok)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
