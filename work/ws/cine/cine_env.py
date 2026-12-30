"""Unit DRM cutscene wiring: environment-block cutscene/unit records, Cinematic_Object subclasses, callers.

Reads unit DRM files (raw or CDRM) and prints, read-only:
  - the environment block (Level + 0x70): cutscene names (+0x1dc count, +0x288 pointer to the names) and the
    extra unit records (+0x1d4 count, +0x1d8 pointer, 16 bytes each: {u16, u16, u32, u32, char* name});
  - scripts whose class descends from Cinematic_Object (3523), with the +0x04 reference init record (unitref
    {index, unit} in subclasses placed as intros) and the intro that carries each script (+0x7c);
  - scripts referencing Cinematic_Object PlayCinematic (3523+0x2410), with their instanceref members.

Usage: python -I work/ws/cine/cine_env.py UNIT.drm [UNIT2.drm ...]
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', '..', 'tools'))
import drm
import drm_reloc as R
import script_conv as SC
import unit_ids as U

UNITREF_SCRIPT = 58
INSTANCEREF_SCRIPT = 51
CINEMATIC_OBJECT_SCRIPT = 3523
PLAY_CINEMATIC_PROTO = 0x2410


def words(data, off, n):
    if off is None or off < 0 or off + 4 * n > len(data):
        return None
    return list(struct.unpack_from('<%dI' % n, data, off))


def reloc_ptr(it, off):
    return it.get(off)


def script_members(s, sc):
    d = s['data']
    rel = R.parse(s['reloc'], 'le')
    it = dict(rel.internal)
    walk = SC.Walk(d, rel, 'le')
    walk.run()
    out = []
    for name, start, count, size in walk.arrays:
        if name != 'members':
            continue
        for k in range(count):
            a = start + k * 20
            tag = struct.unpack_from('<I', d, a)[0]
            off = struct.unpack_from('<H', d, a + 12)[0]
            target = it.get(a + 16)
            vals = words(d, target, 8) if target is not None else None
            out.append((off, tag, vals))
    return out, rel, it


def dump_unit(path):
    raw = open(path, 'rb').read()
    sc = drm.sections_with_data(drm.cdrm_decode(raw, 'le'), 'le')[1]
    scripts = {s['id']: s for s in sc if s['type'] == 8}
    print('=== %s' % os.path.basename(path))
    level = sc[0]
    if level['type'] != 0:
        print('  not a unit DRM (section 0 is type %d)' % level['type'])
        return
    print('  unit id (Level+0x4c): %d' % struct.unpack_from('<I', level['data'], 0x4c)[0])

    lrel = R.parse(level['reloc'], 'le')
    env_idx = next((si for si, so, _ in lrel.external if so == 0x70), None)
    if env_idx is not None:
        env = sc[env_idx]
        ed = env['data']
        erel = R.parse(env['reloc'], 'le')
        eit = dict(erel.internal)
        n = struct.unpack_from('<I', ed, 0x1dc)[0] if len(ed) >= 0x1e0 else 0
        arr = eit.get(0x288) or eit.get(0x280)
        print('  env block id %d: cutscenes at +0x1dc count %d, names array 0x%x' % (env['id'], n, arr or 0))
        for k in range(min(n, 64)):
            sp = eit.get(arr + 4 * k) if arr is not None else None
            nm = ed[sp:sp + 64].split(b'\0')[0].decode('latin1') if sp is not None else '?'
            print('    [%d] %s' % (k, nm))
        nu = struct.unpack_from('<I', ed, 0x1d4)[0] if len(ed) >= 0x1d8 else 0
        up = eit.get(0x1d8) or eit.get(0x284)
        print('  env block extra unit records at +0x1d4 count %d, array 0x%x' % (nu, up or 0))
        for k in range(min(nu, 16)):
            r = up + 16 * k
            w = words(ed, r, 4)
            sp = eit.get(r + 12)
            nm = ed[sp:sp + 64].split(b'\0')[0].decode('latin1') if sp is not None else '?'
            print('    [%d] words %s name %s' % (k, ' '.join('%08x' % x for x in w or []), nm))

    # scripts descending from Cinematic_Object
    def super_of(sid):
        d = scripts[sid]['data']
        return struct.unpack_from('<I', d, 0x18)[0] if len(d) >= 0x1c else -1

    def descends(sid, root, depth=0):
        if sid == root:
            return True
        if depth > 8 or sid not in scripts:
            return False
        sup = super_of(sid)
        return sup >= 0 and descends(sup, root, depth + 1)

    level = U.level_info(sc, 'le')
    intro_of = {}
    if level:
        for si, o in level['intros']:
            d = sc[si]['data']
            uid = struct.unpack_from('<I', d, o + 0x58)[0]
            oid = struct.unpack_from('<H', d, o + 0x50)[0]
            sid = struct.unpack_from('<I', d, o + 0x7c)[0]
            intro_of.setdefault(sid, []).append((uid, oid))
    print('  Cinematic_Object subclasses:')
    for sid in sorted(scripts):
        if sid == CINEMATIC_OBJECT_SCRIPT or not descends(sid, CINEMATIC_OBJECT_SCRIPT):
            continue
        s = scripts[sid]
        mem, _, _ = script_members(s, sc)
        refs = [(off, vals) for off, tag, vals in mem if vals is not None]
        r04 = [vals for off, tag, vals in mem if off == 0x04]
        print('    script %d intros %s +0x04 init %s other inits %s' % (
            sid, intro_of.get(sid, []), r04, [v for off, v in refs if off != 0x04][:6]))
    print('  scripts calling PlayCinematic (3523+0x2410):')
    for sid in sorted(scripts):
        s = scripts[sid]
        rel = R.parse(s['reloc'], 'le')
        found = False
        for si, so, do in rel.external:
            ts = sc[si]
            if ts['type'] == 8 and ts['id'] == CINEMATIC_OBJECT_SCRIPT and do == PLAY_CINEMATIC_PROTO:
                found = True
                break
        if not found:
            continue
        mem, _, _ = script_members(s, sc)
        refs = []
        for off, tag, vals in mem:
            if vals and len(vals) >= 4:
                if vals[0] == 0xbeebbeeb and len(vals) >= 5 and vals[4] == INSTANCEREF_SCRIPT:
                    refs.append((off, vals[1]))
                elif vals[3] == INSTANCEREF_SCRIPT:
                    refs.append((off, vals[0]))
                elif vals[3] == UNITREF_SCRIPT:
                    refs.append((off, ('unit', vals[0], vals[1])))
        print('    script %d intros %s instancerefs %s' % (sid, intro_of.get(sid, []), refs[:12]))


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print(__doc__)
        raise SystemExit(2)
    for p in sys.argv[1:]:
        dump_unit(p)
