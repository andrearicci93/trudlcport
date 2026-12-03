"""model_class_fix.py - model class index (magic 04c20453): S = [model+0x60] (internal pointer), word S+0x1c.
The PC numbers this index DIFFERENTLY (permutation 1..28 Xbox -> 1..28 PC, e.g. thrall 12 -> 25, tarantula 11 -> 26, yeti 13 -> 27,
grapple ceiling ar/ma/sa 9 -> 17, lever_grapple_post 28 -> 24): rule per value built from the base pairs, 0 exceptions
(79 base models with S, 28 values, injective function; Round 11 work/ws/giro11/model_cls.py and model_fields.py: the only remapped field of the family).
It is the ID of the model's TARGET POINTs ({u16 seg, u16 TYPE, pos, rot, u32 ID}, tools/model_point_fix.py). In the PC engine the ID is only a
KEY looked up inside the same model (registration 0x716860 -> node -> query 0x14c/0xde/0xdc; natives 0x776ba0 receive only the instance);
no table nor constant indexes it, and in the base data it appears only inside the models. So the value matters only for consistency with the base:
this fix is HYGIENE (aligns knight_thrall 20319 12 -> 25, dlc1_ei_grapple_ceiling 20987 / grapple_wall 22511 28 -> 24 to the PC numbering),
NOT the cause of the immobile thralls (D02). VM evidence: the rings with the unconverted Xbox ID 28 worked; bend_switches 30/31 registered.
DLC-only values 29..32 (dragon_slider 23369, bend_switches 20653/20654, raft_bridge 21106; DLC2 33) left as they were: correct, because
the ID is an internal key (Round 11, 19/10/2026). UNKNOWN only counts them for the ratio.
Usage (python -I): tools/venv/bin/python -I tools/model_class_fix.py selftest | rules | scan [DIR] | fix OUTDIR [DIR]
Hook: fix_section(xd, xreloc, pd) -> (bytes, [(off, old, new)])   (after convert, type 7 sections only)"""
import sys, os, struct, glob, json, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drm_reloc as R, drm_write as DW
W = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'work')
MAGIC = b'\x04\xc2\x04\x53'
CACHE = os.path.join(W, 'model_class_rules.json')
UNKNOWN = collections.Counter()

def slot(xd, rel):
    """offset of the class word (S+0x1c) in the Xbox model, or None"""
    if len(xd) < 0x64 or xd[:4] != MAGIC: return None
    t = dict(rel.internal).get(0x60)
    if t is None or t + 0x20 > len(xd): return None
    w = t + 0x1c
    if w in set(rel.pointer_offsets()) | set(rel.id_offsets()): return None
    return w

def build_rules():
    import dtp_audit as A
    m = collections.defaultdict(set)
    for x, p, xb, pc, xr in A.base_pairs():
        w = slot(xb['data'], xr)
        if w is None: continue
        m[struct.unpack('>I', xb['data'][w:w + 4])[0]].add(struct.unpack('<I', pc['data'][w:w + 4])[0])
    bad = {k: sorted(v) for k, v in m.items() if len(v) != 1}
    assert not bad, ('rule with exceptions', bad)
    r = {k: next(iter(v)) for k, v in m.items()}
    assert len(set(r.values())) == len(r), 'rule not injective'
    return r

_RULES = None
def rules():
    global _RULES
    if _RULES is None:
        if os.path.exists(CACHE): _RULES = {int(k): v for k, v in json.load(open(CACHE)).items()}
        else:
            _RULES = build_rules(); json.dump({str(k): v for k, v in sorted(_RULES.items())}, open(CACHE, 'w'), indent=0)
    return _RULES

def fix_section(xd, xreloc, pd):
    rel = R.parse(xreloc, 'be') if isinstance(xreloc, (bytes, bytearray)) else xreloc
    w = slot(xd, rel)
    if w is None or len(pd) != len(xd): return bytes(pd), []
    xv = struct.unpack('>I', xd[w:w + 4])[0]; pv = rules().get(xv)
    if pv is None:
        UNKNOWN[xv] += 1; return bytes(pd), []
    new = struct.pack('<I', pv)
    if bytes(pd[w:w + 4]) == new: return bytes(pd), []
    out = bytearray(pd); log = [(w, bytes(pd[w:w + 4]).hex(), new.hex())]; out[w:w + 4] = new
    return bytes(out), log

def selftest():
    import dtp_audit as A
    n = k = ch = 0
    for x, p, xb, pc, xr in A.base_pairs():
        n += 1
        if slot(xb['data'], xr) is None: continue
        k += 1; nb, lg = fix_section(xb['data'], xr, pc['data']); ch += len(lg)
    print('base pairs', n, 'models with class', k, 'rules', len(rules()), 'words changed', ch)

def scan(d, outdir=None):
    import dtp_audit as A, hashlib
    md5 = []; total = 0
    for p in sorted(glob.glob(d + '/**/*.drm', recursive=True)):
        rel = os.path.relpath(p, d).replace('\\', '/'); xs = A.xsecs(rel)
        if xs is None: continue
        raw = open(p, 'rb').read(); D = DW.read(raw, 'le'); dirty = False
        for x, i in A.section_pairs(xs, D):
            sec = D.sections[i]
            if x['type'] != 7 or len(sec.data) != len(x['data']): continue
            nb, lg = fix_section(x['data'], x['reloc'], sec.data)
            for w, a, b in lg: print(rel, sec.id, hex(w), a, '->', b); total += 1
            if lg: sec.data = nb; dirty = True
        if dirty and outdir:
            o = os.path.join(outdir, rel); os.makedirs(os.path.dirname(o), exist_ok=True)
            data = DW.cdrm_encode(D.write('le'), 'le') if raw[:4] == b'CDRM' else D.write('le')
            open(o, 'wb').write(data); md5.append('%s  %s' % (hashlib.md5(data).hexdigest(), rel))
    print('words', total, 'without rule', dict(UNKNOWN))
    if outdir: open(os.path.join(outdir, 'md5.txt'), 'w').write('\n'.join(md5) + '\n')

if __name__ == '__main__':
    a = sys.argv[1:]
    if a[0] == 'selftest': selftest()
    elif a[0] == 'rules': print(sorted(rules().items()))
    elif a[0] == 'scan': scan(a[1])
    elif a[0] == 'fix': scan(a[2], a[1])
