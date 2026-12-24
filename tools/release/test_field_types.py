# Self-test of 'fieldtyp' (tools/field_types.py, scripts/install_dlc.py swapmix_aux) on made-up sections, no game data:
#  1. a script: header, member with a bool, function with code and an operand word, strings: exact, where the guess is wrong;
#  2. a material: root bytes, vertex inputs, texture record: exact;
#  3. data tables: strings, the two u16 streams of a model, a state chart (states, transitions, conditions, events);
#  4. a level's navigation mesh is kept but for one word, the header of a room's map; the fields with the number of a unit, an object,
#     a Wave, a text;
#  5. sections that are not built like that keep the guess and never stop the build;
#  6. the installer: the source part 'fieldtyp' has the size of 'swapmix', 'swaptyp' gives the bytes it gave before.
# usage: python -I tools/release/test_field_types.py   (exit 0 = all checks passed)
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..'), os.path.join(HERE, '..', '..', 'scripts')]
import drm_reloc as R
import field_types as F
import install_dlc as I
import typed_swap as TS

FAILS = []


def check(ok, what):
    print('%s %s' % ('ok  ' if ok else 'FAIL', what))
    if not ok: FAILS.append(what)


class Build:
    """a section written field by field, once in each byte order: put('I', 5), put('H', 1, 2), put('s', b'text')"""
    def __init__(self): self.x = bytearray(); self.p = bytearray(); self.links = []; self.ids = []

    def put(self, code, *values):
        at = len(self.x)
        for v in values:
            for out, e in ((self.x, '>'), (self.p, '<')): out += v if code == 's' else struct.pack(e + code, v)
        return at

    def pad(self): self.put('s', bytes(-len(self.x) % 4))

    def link(self, at, target):
        self.links.append((at, target))
        for out, e in ((self.x, '>'), (self.p, '<')): struct.pack_into(e + 'I', out, at, target)

    def text(self, t): at = self.put('s', t + b'\0'); self.pad(); return at

    def rel(self): return R.write(R.Reloc(internal=self.links, idref=self.ids), 'be')


def script():
    b = Build(); b.put('I', 9); b.put('H', 3, 4, 700, 701); b.put('I', *[0] * 4); b.put('H', 40, 4); b.put('I', *[0] * 7)
    b.put('H', 2); b.put('s', b'\1\0'); b.put('I', *[0] * 5); assert len(b.x) == 0x54
    b.link(0x0c, b.text(b'package_name'))
    b.put('I', 1); m = b.put('I', 1); b.put('H', 300, 0); b.put('I', 0); b.put('H', 8, 702); b.put('s', b'\1\0\0\0')        # bool member
    b.link(0x2c, m)
    b.put('I', 1); f = b.put('I', 0); b.put('s', b'\5\1'); b.put('H', 0x1234, 16, 4); b.put('I', *[0] * 4); b.link(0x38, f)
    b.put('I', 3); c = b.put('I', 0x05000000, 0x0012ffff, 0x31000203); b.link(f + 0x18, c)
    return (8, 1, b.rel(), bytes(b.x)), bytes(b.p)


def material():
    b = Build(); b.put('H', 3, 0xa0); b.put('I', *[0] * 13); b.put('f', 1.5, 2.5, 3.5, 4.5); b.put('I', 0); assert len(b.x) == 0x4c
    b.put('s', bytes(range(1, 9))); b.put('I', 0, 0, 0, 0, 0, 0, 0); b.put('s', b'\1\2\3\4')
    t = b.put('I', 0, 0, 1, 0, 0x12345678, 0xffffffff); b.put('H', 5, 0x0102); b.put('f', 1, 2, 3, 4); b.link(0x08, t)
    t = b.put('I', 4711); b.put('f', 0.5); b.put('I', 2); b.put('s', b'\3\7'); b.put('H', 0x0304); b.ids.append((5, t)); b.link(0x54, t)
    return (10, 2, b.rel(), bytes(b.x)), bytes(b.p)


def model():
    b = Build(); b.put('I', 0x01020304, 1, 0, 0, *[0] * 12)
    b.link(0x0c, 0x40); b.put('I', *range(1, 9))
    b.link(0x24, b.put('H', 1, 300, 5, 0, 0x4100, 0)); b.link(0x2c, b.put('I', 77)); b.link(0x34, b.put('H', 0x4120, 0, 9, 700))
    b.link(0x38, b.text(b'left_hand_bone'))
    return (7, 3, b.rel(), bytes(b.x)), bytes(b.p)


def chart():
    b = Build(); n = F.CHART_MIN; b.put('I', *[0] * 4 * n)
    for k in range(n):
        s = b.put('H', k, 0x4100, 1, 0, 0, 0, 0, 2, 0, 0); b.put('I', *[0] * 5); b.link(4 * k, s)
        t = b.put('H', 0x4120 + k, 0); b.link(s + 0x18, t)                                     # list of u16
        t = b.put('H', 5, 0x4130); b.link(s + 0x1c, t); b.link(s + 0x20, t)
        t = b.put('H', 0x4140, k, 1, 0); b.put('I', 0, 0, 0); b.link(4 * (n + k), t)           # transition
        c = b.put('H', 0x4150, k, 0x4160); b.put('s', b'\1\2'); b.link(t + 0xc, c)
        e = b.put('s', b'\2\1\0\1', b'\0\0\0\7'); b.put('I', 0, 0); b.link(4 * (2 * n + k), e); b.link(e + 0xc, c)
    b.link(4 * (3 * n + 1), len(b.x)); b.put('I', 1)
    return (7, 4, b.rel(), bytes(b.x)), bytes(b.p)


def sounds():
    """a sound tree of one leaf: {u32 node type 2, pointer} -> {u32 number of a Wave, u8, u8, u16}"""
    b = Build(); b.put('I', 2, 0); b.link(4, b.put('I', 0x1234)); b.put('s', b'\7\0'); b.put('H', 0x4120)
    return (7, 11, b.rel(), bytes(b.x)), bytes(b.p)


def unit():
    """(Level, unit data table): one portal, two intro records and one marker"""
    a = Build(); a.put('I', *[0] * 32); struct.pack_into('>I', a.x, F.LEVEL_UNIT, 88); terrain = a.put('H', 3, 1); a.put('I', 0); a.link(0, terrain)
    a.link(terrain + 4, a.put('I', *[0] * 33)); a.put('I', 90); a.put('I', *[0] * 30)
    b = Build(); b.put('I', *[0] * 16); struct.pack_into('>I', b.x, 0xc, 2); struct.pack_into('>I', b.x, 0x1c, 1)
    for field, count in ((0x10, 2), (0x20, 1)):
        b.link(field, len(b.x))
        for k in range(count): b.put('I', *[0] * 20); b.put('H', 40 + k, 7); b.put('I', *[0] * 15)
    rel = R.write(R.Reloc(internal=a.links, external=[(1, 0x74, 0)]), 'be')
    return (0, 0, rel, bytes(a.x)), (7, 12, b.rel(), bytes(b.x))


def numbered_fields():
    """the fields the PC numbers in another way, as classes() names them"""
    parts = [*unit(), sounds()[0]]; relocs = {k: R.parse(p[2], 'be') for k, p in enumerate(parts)}; found = {}; F.classes(parts, relocs, found)
    portal = struct.unpack_from('>I', parts[0][3], found[0][1][0])[0]
    check([k for o, k in found[0]] == ['U', 'U'] and found[0][0][0] == F.LEVEL_UNIT and portal == 90, "a Level: its own number and the unit behind its portal")
    check([struct.unpack_from('>H', parts[1][3], o)[0] for o, k in found[1]] == [40, 41, 40], 'a unit data table: the objects of its intros and markers')
    check(found[2] == [(8, 'w')], 'a sound tree: the number of the Wave of its leaf')

    class Walk:
        """a walked script with the start value of a uitext and of two other native types"""
        prior = {}; lab = {100 + k: ('init', 10, 1, min(k, 64), F.TEXT_TYPE) for k in range(0, 0x68, 4)}
        lab.update({300: ('init', 10, 1, 0, 68), 304: ('init', 10, 3, 0, 301), 308: ('init', 10, 2, 0, 301)})
    check(F.symbol_fields(Walk) == [(100 + 0x5c, 't'), (100 + 0x64, 'n'), (300, 'u'), (304, 'ab')], 'start values: number of a text, of a unit, two Symbols')


def level():
    """(Level section, navigation mesh, its PC bytes)"""
    head = bytearray(0x70); rel = R.write(R.Reloc(external=[(1, 0x60, 0), (1, 0x68, 8)]), 'be')
    mesh = struct.pack('<2f', 1.0, 2.5) + struct.pack('>I', 1) + struct.pack('<2f', 3.5, 4.5)
    return (0, 5, rel, bytes(head)), (0, 6, b'', mesh), mesh[:8] + struct.pack('<I', 1) + mesh[12:]


def drm(parts):
    raw = struct.pack('>6i', 22, 0, 0, 0, 0, len(parts))
    for t, i, r, d in parts: raw += struct.pack('>iBBHIII', len(d), t, 0, 0, len(r) << 8, i, 0xffffffff)
    return raw + b''.join(r + d for t, i, r, d in parts)


def main():
    def one(part): return TS.convert([part], I.SWAP_SKIP, I.swap_guess, F.classes)[0]

    made = dict(script=script(), material=material(), model=model(), chart=chart(), sounds=sounds())
    for name, (part, want) in made.items():
        got = one(part); guess = I.swap_guess(part[3])
        wrong = [k for k in range(0, len(want), 4) if got[k:k + 4] != want[k:k + 4]]
        check(got == want and guess != want, '%s: every word in PC order (the guess: %d bytes wrong)%s' % (
            name, sum(a != b for a, b in zip(guess, want)), ' wrong at %s' % wrong[:9] if wrong else ''))
    numbered_fields(); head, mesh, mesh_pc = level(); out = TS.convert([head, mesh], I.SWAP_SKIP, I.swap_guess, F.classes)
    check(out[1] == mesh_pc, 'navigation mesh: kept, one word swapped')
    room = F.MAP_MARK + bytes(4) + struct.pack('>2H', 1, 2) + F.MAP_MARK + bytes([1, 0, 0, 2]) + struct.pack('>I', 0x00123456)
    got = one((13, 7, b'', room))
    check(got[8:12] == struct.pack('<2H', 1, 2) and got[16:20] == room[16:20] and got[20:] == I.swap_guess(room)[20:], 'header of a room map')
    odd = struct.pack('>8I', 5, 0x00020003, 0x3f800000, 7, 0xffffffff, 0x01000000, 1, 2) + b'ab'
    for typ in (7, 11, 13): check(one((typ, 8, b'', odd)) == I.swap_guess(odd), 'type %d without a known structure keeps the guess' % typ)
    for typ in (7, 8, 10):
        for cut in (3, 4, 0x30, 0x58):
            part = next(p for p, w in made.values() if p[0] == typ); got = one((typ, 9, part[2], part[3][:cut]))
            if len(got) != cut: check(False, 'type %d cut to %d bytes' % (typ, cut))
    check(True, 'sections cut short: converted without an error')
    raw = drm([p for p, w in made.values()] + [(6, 9, b'', bytes(32))]); mix, typed, new = (I.swapmix_aux(raw, **k) for k in ({}, dict(typed=True), dict(fields=True)))
    check(len(mix) == len(typed) == len(new) and all(w in new for p, w in made.values()), "the patch source has the size of 'swapmix' and holds the PC sections")
    check(not any(w in typed for p, w in made.values()), "'swaptyp' of older kits does not use the new rules")
    entry = dict(aux=['fieldtyp'], rel='x.drm'); b, why = I.conversions(entry, {}, raw)
    check(b == new, "conversions builds the source part 'fieldtyp' (%s)" % why)
    check('fieldtyp' in I.KNOWN_AUX, "this installer knows 'fieldtyp' (an older one stops at the unknown patch source)")
    print('%d checks failed' % len(FAILS) if FAILS else 'all checks passed')
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
