"""Put a call back into a converted script: two adjacent line markers (op00) become `op66 -> function of another script`.

Use case (B322_pointer): the PC loading screen (generalbank script 6) shows the mouse pointer when its outfit / weapon
menu opens (uigamedata function 110, native 0x7a50d0 -> 0x4b2380) and hides it when the loading screen fades out
(function 109, 0x7a50c0 -> 0x4b2370). The title-update version of the script, ported in B320_loadscreen, comes from the
Xbox and has neither call, so the pointer of the start menu stays on the screen after the opening cutscene until another
menu closes. At both places the TU script has two line markers where the PC script has the call; markers have no effect
at run time, and a call takes the same 8 bytes (op66 + a pointer with an external relocation). The size stays the same.

  python -I tools/script_mark_call.py fix OUT_DIR IN_DRM SCRIPT OFFSET=TARGET+FUNCTION [OFFSET=TARGET+FUNCTION ...]
        e.g. fix out generalbank.drm 6 0x76bc=93+0xcac 0x7ab4=93+0xc90
        OFFSET: the first of the two line markers in the script's section; TARGET: script id; FUNCTION: offset of the
        function record in the target's section. Writes OUT_DIR/<name of IN_DRM>; nothing is written on a failed check
  python -I tools/script_mark_call.py check IN_DRM SCRIPT OFFSET=TARGET+FUNCTION [...]
        exit 0 = every call is there, 1 = at least one is missing
  python -I tools/script_mark_call.py selftest

Checks before writing: both words are line markers (high byte 0) that carry no relocation; the file has the target
script; another op66 of the file already calls a function of the target (so the target index and the call form are known); no jump
of the script lands on the second marker (it would skip the op66 and run the pointer as an instruction).
"""
import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drm_write as DW, drm_reloc as R

CALL, POINTER = 0x66000000, 0xbeebbeeb


def word(b, o):
    return struct.unpack_from('<I', b, o)[0]


def parse_spec(s):
    at, to = s.split('=', 1); sid, fn = to.split('+', 1)
    return int(at, 0), int(sid, 0), int(fn, 0)


def index_of(D, sid):
    hit = [k for k, x in enumerate(D.sections) if x.type == 8 and x.id == sid]
    if len(hit) != 1: raise ValueError('script %d: %d sections in the file' % (sid, len(hit)))
    return hit[0]


def relocated(r):
    """every offset of the section that some relocation writes"""
    return {x[1] for x in r.external} | {x[0] for x in r.internal} | {x[1] for x in r.idref} | {x[1] for x in r.idref_a}


def jumps_to(data, r, to):
    """offsets of the jumps (op63 / op64: target = next word + 4 x s24) that land on `to`. Every word that no relocation
    writes is read as a possible jump: a constant can look like one, so the answer can only be too careful"""
    skip = relocated(r); out = []
    for o in range(0, len(data) - 3, 4):
        w = word(data, o)
        if w >> 24 in (0x63, 0x64) and o not in skip:
            n = w & 0xffffff; n -= (n & 0x800000) << 1
            if o + 4 + 4 * n == to: out.append(o)
    return out


def is_call(data, r, at, target, fn):
    return word(data, at) == CALL and any(tuple(x[:3]) == (target, at + 4, fn) for x in r.external)


def place(data, r, at, target, fn):
    """(data, r) with the call at `at`; ValueError if the place is not two free line markers"""
    if at % 4 or at + 8 > len(data): raise ValueError('%#x: not a word of the section' % at)
    a, b = word(data, at), word(data, at + 4)
    if a >> 24 or b >> 24 or not a or b != a + 1:
        raise ValueError('%#x: %08x %08x are not two consecutive line markers' % (at, a, b))
    if {at, at + 4} & relocated(r): raise ValueError('%#x: a relocation writes there' % at)
    j = jumps_to(data, r, at + 4)
    if j: raise ValueError('%#x: the jump at %#x lands on the second marker, it would skip the call and run its pointer' % (at, j[0]))
    if not any(x[0] == target and x[1] >= 4 and word(data, x[1] - 4) == CALL for x in r.external):
        raise ValueError('the script has no op66 call into the target yet: call form not proven')
    data = bytearray(data); struct.pack_into('<2I', data, at, CALL, POINTER)
    r.external = sorted(list(r.external) + [(target, at + 4, fn)], key=lambda x: x[1])
    return bytes(data), r


def load(path, sid):
    with open(path, 'rb') as f: D = DW.read(f.read(), 'le')
    s = D.sections[index_of(D, sid)]
    return D, s, R.parse(s.reloc, 'le')


def fix(out_dir, path, sid, specs):
    D, s, r = load(path, sid); n = len(r.external)
    data = s.data
    for at, tsid, fn in specs:
        t = index_of(D, tsid)
        if fn + 28 > len(D.sections[t].data): raise ValueError('script %d has no record at %#x' % (tsid, fn))
        data, r = place(data, r, at, t, fn)
        print('script %d +%#x: call of script %d +%#x (function %d)' % (sid, at, tsid, fn, (fn - 0xa4) // 28))
    if len(data) != len(s.data) or len(r.external) != n + len(specs): raise ValueError('size or relocation count')
    s.data = data; s.reloc = R.write(r, 'le')
    blob = DW.cdrm_encode(D.write('le'), 'le')
    os.makedirs(out_dir, exist_ok=True); out = os.path.join(out_dir, os.path.basename(path))
    with open(out, 'wb') as f: f.write(blob)
    if check(out, sid, specs): raise ValueError('read-back failed: ' + out)
    print('written: ' + out)
    return 0


def check(path, sid, specs):
    D, s, r = load(path, sid); bad = 0
    for at, tsid, fn in specs:
        ok = is_call(s.data, r, at, index_of(D, tsid), fn); bad += not ok
        print('script %d +%#x: call of script %d +%#x %s' % (sid, at, tsid, fn, 'ok' if ok else 'MISSING'))
    return 1 if bad else 0


class _Reloc:
    def __init__(self, ext): self.external, self.internal, self.idref, self.idref_a = ext, [], [], []


def selftest():
    def run(at, target=3, reloc=None, first=5, last=12):
        base = struct.pack('<8I', first, CALL, POINTER, 6, 7, 0x7b000000, 9, last)
        try: d, r = place(base, _Reloc([(3, 8, 0x40)] + (reloc or [])), at, target, 0x5c)
        except ValueError as e: return str(e)
        return d[:at] + d[at + 8:] == base[:at] + base[at + 8:] and is_call(d, r, at, target, 0x5c) and not is_call(base, _Reloc([]), at, target, 0x5c)
    cases = [('two markers become the call, the rest stays', run(12) is True), ('a call is not overwritten', 'not two' in str(run(4))),
             ('one marker is not enough', 'not two' in str(run(16))), ('markers must be consecutive', 'not two' in str(run(24))),
             ('a relocated word is refused', 'relocation' in str(run(12, reloc=[(3, 16, 1)]))),
             ('a target never called is refused', 'not proven' in str(run(12, target=4))),
             ('a jump onto the first marker is fine', run(12, first=0x63000002) is True),
             ('a jump onto the second marker is refused', 'lands on' in str(run(12, first=0x64000003))),
             ('a jump back onto the second marker is refused', 'lands on' in str(run(12, last=0x63fffffc))),
             ('end of the section', 'not a word' in str(run(28)))]
    for name, ok in cases: print('%s  %s' % ('ok ' if ok else 'BAD', name))
    bad = sum(not ok for _, ok in cases); print('selftest: %d cases, %d bad' % (len(cases), bad))
    return 1 if bad else 0


def main(a):
    try:
        if a[:1] == ['selftest']: return selftest()
        if a[:1] == ['fix'] and len(a) > 4: return fix(a[1], a[2], int(a[3]), [parse_spec(x) for x in a[4:]])
        if a[:1] == ['check'] and len(a) > 3: return check(a[1], int(a[2]), [parse_spec(x) for x in a[3:]])
    except ValueError as e:
        print('STOP: %s' % e); return 2
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
