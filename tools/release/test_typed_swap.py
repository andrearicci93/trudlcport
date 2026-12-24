# Self-test of 'swaptyp' (tools/typed_swap.py, scripts/install_dlc.py swapmix_aux) on made-up sections, no game data:
#  1. a collision Mesh of a unit (type 0: 16-byte faces, int16 vertices) and of a room (type 13: 20-byte faces, float
#     vertices, the arrays in another section): every word in the order the PC file has it, where the guess fails;
#  2. pointers and section ids are 32-bit words whatever their value; the name stream keeps its little endian offsets;
#  3. a section without any of this, a Mesh whose arrays do not fit and a broken relocation table keep the guess;
#  4. the source has the size of 'swapmix'; 'swapmix' itself gives the same bytes as before (an md5 recorded once).
# usage: python -I tools/release/test_typed_swap.py   (exit 0 = all checks passed)
import hashlib, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
for q in ('scripts', 'tools'): sys.path.insert(0, os.path.join(HERE, '..', '..', q))
import drm_reloc as R
import install_dlc as I
import typed_swap as TS

PLAIN = struct.pack('>6I', 0x12345678, 0x3f800000, 7, 0xffffffff, 0x00020003, 0xc0490fdb)


def mesh(vtype, face, faces, verts, nodes):
    """(Xbox bytes, PC bytes) of a Mesh header, then vertices, faces and KD nodes; words written twice, not swapped"""
    def head(e): return (struct.pack(e + '12f', *[0.1 * k + 1e6 for k in range(12)]) + struct.pack(e + '3I', 0x58, 0, 0) +
                         struct.pack(e + 'I', 0x11223344) + struct.pack(e + '3I', nodes, faces, verts) + struct.pack(e + '2I', 0x55667788, 0x99aabbcc) +
                         struct.pack(e + '2H', vtype, 0x0102))
    def body(e):
        v = b''.join(struct.pack(e + '4f', k, 1e9 + k, -k, 1e-9) if vtype else struct.pack(e + '3h', 3 * k, -300 * k, 7) for k in range(verts))
        f = b''.join(struct.pack(e + '3I', 70000 + k, 80000 + k, k) + (bytes([k, 9]) + struct.pack(e + 'H', 0x1234) if face == 16 else bytes([1, 2, 3, k, 5, 6, 7, 8]))
                     for k in range(faces))
        n = b''.join(struct.pack(e + '3I', 90000 + k, 1 << 30, k) + bytes([k, 1, 2, 3]) for k in range(nodes))
        return v + bytes(-len(v) % 4), f, n
    return (head('>'), *body('>')), (head('<'), *body('<'))


def main():
    fails = []

    def check(ok, what):
        print('%s %s' % ('ok  ' if ok else 'FAIL', what))
        if not ok: fails.append(what)

    x, p = mesh(0, 16, 5, 7, 3); at = [0x58, 0x58 + len(x[1]), 0x58 + len(x[1]) + len(x[2])]
    rel = R.write(R.Reloc(internal=[(0x30 + 4 * k, a) for k, a in enumerate(at)]), 'be')
    unit, unit_pc = b''.join(x), b''.join(p)
    x2, p2 = mesh(1, 20, 4, 5, 2); at2 = [0, len(x2[1]), len(x2[1]) + len(x2[2])]
    rel2 = R.write(R.Reloc(external=[(2, 0x30 + 4 * k, a) for k, a in enumerate(at2)]), 'be')
    names = b'unitname\0' + b'wall\0' + struct.pack('>I', 0x01020304) + b'\7' + b'door_a\0' + struct.pack('>I', 9) + b'\0'
    pool = struct.pack('<2I', 9, 19); stream = bytes(4) + pool + names
    names_pc = names.replace(struct.pack('>I', 0x01020304), struct.pack('<I', 0x01020304)).replace(b'door_a\0' + struct.pack('>I', 9), b'door_a\0' + struct.pack('<I', 9))
    ids = struct.pack('>3I', 0x00123456, 0x00654321, 0x00123456); idrel = R.write(R.Reloc(idref=[(7, 0)], internal=[(4, 0)]), 'be')
    small = R.write(R.Reloc(internal=[(0x30, 0x58), (0x34, 0x58), (0x38, 0x58)]), 'be')
    parts = [(0, 1, rel, unit), (13, 2, rel2, x2[0]), (13, 3, b'', b''.join(x2[1:])), (0, 4, b'', stream), (8, 5, idrel, ids),
             (10, 6, b'', PLAIN + b'xyz'), (0, 7, small, x[0] + bytes(8)), (7, 8, b'\1\2\3', PLAIN), (5, 9, b'', PLAIN)]
    out = TS.convert(parts, I.SWAP_SKIP, I.swap_guess)
    check(sorted(out) == [0, 1, 2, 3, 4, 5, 6, 7] and all(len(out[k]) == len(parts[k][3]) for k in out), 'every section but the texture, same sizes')
    check(out[0] == unit_pc and I.swap_guess(unit) != unit_pc, 'unit Mesh, int16 vertices, 16-byte faces: PC bytes (the guess: %d wrong)' % sum(
        a != b for a, b in zip(I.swap_guess(unit), unit_pc)))
    check(out[1] == p2[0], 'room Mesh header')
    check(out[2] == b''.join(p2[1:]) and I.swap_guess(parts[2][3]) != out[2], 'its float vertices, 20-byte faces and nodes in another section')
    check(out[3][4:] == pool + names_pc, 'name stream: offsets kept, the numbers swapped')
    check(out[4] == struct.pack('<2I', 0x00123456, 0x00654321) + I.swap_guess(ids)[8:], 'a pointer and a section id are 32-bit words, the word behind them is guessed')
    check(out[5] == I.swap_guess(PLAIN + b'xyz'), 'a section without known fields keeps the guess')
    guess = bytearray(I.swap_guess(parts[6][3])); guess[0x30:0x3c] = struct.pack('<3I', *struct.unpack_from('>3I', parts[6][3], 0x30))
    check(out[6] == bytes(guess), 'a Mesh whose arrays do not fit into the section: only its pointers')
    check(out[7] == I.swap_guess(PLAIN), 'a relocation table that does not parse: the guess')
    raw = struct.pack('>6i', 22, 0, 0, 0, 0, 2)
    for t, i, r, d in (parts[0], parts[5]): raw += struct.pack('>iBBHIII', len(d), t, 0, 0, len(r) << 8, i, 0xffffffff)
    for t, i, r, d in (parts[0], parts[5]): raw += r + d
    old, new = I.swapmix_aux(raw), I.swapmix_aux(raw, typed=True)
    check(len(old) == len(new) and unit_pc in new and unit_pc not in old, "the patch source has the size of 'swapmix' and holds the PC Mesh")
    check(hashlib.md5(old).hexdigest() == 'fa219744297aa745c33914a8f37a876f', "'swapmix' of older kits unchanged (%s)" % hashlib.md5(old).hexdigest())
    entry = dict(aux=['swaptyp'], rel='x.drm'); b, why = I.conversions(entry, {}, raw)
    check(b == new, "conversions builds the source part 'swaptyp' (%s)" % why)
    check('swaptyp' in I.KNOWN_AUX, "this installer knows 'swaptyp' (an older one stops at the unknown patch source)")
    print('%d checks failed' % len(fails) if fails else 'all checks passed')
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
