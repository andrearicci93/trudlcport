"""Candidate PC DRMs from the pack11 Xbox copy at the shipped tree's quality (offline).
Run from a checkout whose tool paths are set (scripts/set_root.sh):
  python -I -B work/ws/pack_priority/build.py FRESH10 FRESH11 TREE_MODS OUTDIR name.drm ...
Rule per section key (type, id, n-th occurrence), skeleton and order = FRESH11 (fresh pack11 conversion):
  * fresh10 == fresh11 (data, header, relocations compared by target key) -> the shipped tree's section (it carries every post-hoc
    fix: materials, meshes, real audio ...), external relocations remapped to the new section indices;
  * section changed by pack11 -> the fresh11 section plus the shipped-over-fresh10 word delta of that section, applied only
    where the fresh11 word equals the fresh10 word (otherwise CONFLICT, exit 1); relocation delta must be empty;
  * section new in pack11 -> fresh11 as is;
  * then every shipped ShaderLib (type 9) section, in the shipped order (this PC has no work/render shader store).
Sanity mode: FRESH11 = FRESH10 must give back the shipped file byte for byte (decoded DRM and CDRM)."""
import sys, os, collections, hashlib, json
sys.path.insert(0, os.path.join(os.getcwd(), 'tools'))
import drm_write as DW, drm_reloc as R

def keyed(d):
    seen = collections.Counter(); keys = []
    for s in d.sections:
        k = (s.type, s.id, seen[(s.type, s.id)]); seen[(s.type, s.id)] += 1; keys.append(k)
    return keys

def sem_reloc(s, keys):
    r = R.parse(s.reloc, 'le')
    return (tuple(r.internal), tuple((keys[si], so, do) for si, so, do in r.external), tuple(r.idref_a), tuple(r.unk3), tuple(r.idref))

def remap(s, keys_from, newidx):
    if not s.reloc: return s.reloc
    r = R.parse(s.reloc, 'le')
    if not r.external: return s.reloc
    ext = [(newidx[keys_from[si]], so, do) for si, so, do in r.external]
    if ext == r.external: return s.reloc
    r.external = ext; return R.write(r, 'le')

def hdr(s): return (s.flags, s.ver, s.spec, s.pad)

def build(f10p, f11p, mp):
    F10 = DW.read(open(f10p, 'rb').read(), 'le'); F11 = DW.read(open(f11p, 'rb').read(), 'le'); M = DW.read(open(mp, 'rb').read(), 'le')
    k10, k11, km = keyed(F10), keyed(F11), keyed(M)
    S10 = dict(zip(k10, F10.sections)); S11 = dict(zip(k11, F11.sections)); SM = dict(zip(km, M.sections))
    assert not any(k[0] == 9 for k in k11), 'fresh11 has shader sections'
    order = list(k11) + [k for k in km if k[0] == 9]
    newidx = {k: i for i, k in enumerate(order)}
    out, log, conflicts = [], collections.Counter(), []
    for k in order:
        if k[0] == 9:
            s = SM[k]; out.append(DW.Section(s.type, s.id, s.data, remap(s, km, newidx), s.flags, s.ver, s.spec, s.pad)); log['shader_tree'] += 1; continue
        x = S11[k]; a = S10.get(k); m = SM.get(k)
        if a is not None and a.data == x.data and hdr(a) == hdr(x) and sem_reloc(a, k10) == sem_reloc(x, k11):
            if m is None: raise SystemExit('%s: unchanged section %s not in the shipped tree' % (f11p, k))
            out.append(DW.Section(m.type, m.id, m.data, remap(m, km, newidx), m.flags, m.ver, m.spec, m.pad)); log['same_tree'] += 1
            continue
        if a is None:
            out.append(DW.Section(x.type, x.id, x.data, remap(x, k11, newidx), x.flags, x.ver, x.spec, x.pad)); log['new_fresh11'] += 1
            continue
        # changed by pack11: fresh11 + delta(shipped - fresh10)
        data = bytearray(x.data); ported = []
        if m is None: raise SystemExit('%s: changed section %s not in the shipped tree' % (f11p, k))
        if m.data != a.data:
            if len(m.data) != len(a.data): conflicts.append((k, 'shipped/fresh10 size %d/%d' % (len(m.data), len(a.data))))
            else:
                for o in range(0, len(a.data) - 3, 4):
                    if m.data[o:o+4] != a.data[o:o+4]:
                        if o + 4 <= len(x.data) and x.data[o:o+4] == a.data[o:o+4]:
                            data[o:o+4] = m.data[o:o+4]; ported.append('+0x%x %s->%s' % (o, a.data[o:o+4].hex(), m.data[o:o+4].hex()))
                        else: conflicts.append((k, 'word +0x%x fresh10 %s shipped %s fresh11 %s' % (o, a.data[o:o+4].hex(), m.data[o:o+4].hex(), x.data[o:o+4].hex())))
        if sem_reloc(m, km) != sem_reloc(a, k10): conflicts.append((k, 'shipped relocations differ from fresh10'))
        if hdr(m) != hdr(a): conflicts.append((k, 'shipped header differs from fresh10'))
        out.append(DW.Section(x.type, x.id, bytes(data), remap(x, k11, newidx), x.flags, x.ver, x.spec, x.pad))
        log['changed_fresh11'] += 1
        if ported: log['ported %s %d: %s' % (k[:2], len(ported), '; '.join(ported))] += 1
    dropped = [k for k in km if k not in newidx]
    D = DW.Drm(out, F11.names, F11.pad, F11.ver, F11.u0, F11.u1)
    raw = D.write('le')
    return raw, DW.cdrm_encode(raw, 'le'), log, conflicts, dropped

if __name__ == '__main__':
    f10, f11, mods, outd = sys.argv[1:5]; os.makedirs(outd, exist_ok=True); bad = 0
    for n in sys.argv[5:]:
        raw, enc, log, conf, dropped = build(os.path.join(f10, n), os.path.join(f11, n), os.path.join(mods, n))
        open(os.path.join(outd, n), 'wb').write(enc)
        mraw = DW.cdrm_decode(open(os.path.join(mods, n), 'rb').read(), 'le')
        print('%s md5 %s raw==shipped %s cdrm==shipped %s dropped(shipped keys) %s' % (n, hashlib.md5(enc).hexdigest(), raw == mraw,
              enc == open(os.path.join(mods, n), 'rb').read(), dropped))
        for k, v in sorted(log.items()): print('   ', k, v)
        for c in conf: print('    CONFLICT', c); bad = 1
    sys.exit(bad)
