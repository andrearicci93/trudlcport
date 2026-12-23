# Self-test of 'layout' (tools/pc_layout.py, tools/xma_length.py) on made-up sections, no game data:
#  1. the length of an XMA1 sound from its frame headers: frames across packets, short subframes, samples cut at both ends;
#  2. a made-up Xbox DRM laid out: shader libraries go to the end, sizes, versions, pointers into other sections and the space
#     of a Wave follow; a PC copy takes the place of a section, by its number or by its place in the list;
#  3. numbers without a relocation entry, libraries of the port, pointers into another version of a script, a record list that is wider
#     on the PC;
#  4. the installer: conversions + build_old give that DRM as the patch source, an older installer refuses the kit.
# usage: python -I tools/release/test_pc_layout.py   (exit 0 = all checks passed)
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..'), os.path.join(HERE, '..', '..', 'scripts')]
import drm_reloc as R
import install_dlc as I
import pc_layout as L
import section_numbers as SN
import xma_length as X

FAILS = []
MASK = 0xffffffff


def check(ok, what):
    print('%s %s' % ('ok  ' if ok else 'FAIL', what))
    if not ok: FAILS.append(what)


def frame(size, more, split='0', cuts=(0, 0)):
    """one frame of an XMA1 stream as text of bits"""
    b = format(size, '015b') + '1' + split + '0' * 8
    if any(cuts): b += '1' + ''.join('1' + format(c, '010b') if c else '0' for c in cuts)
    else: b += '0'
    return b.ljust(size - 1, '0') + '01'[more]


def sound(sizes, start, end):
    """a RIFF file with frames of these sizes (bits), the first and the last with samples cut off"""
    room = 8 * (X.PACKET - X.HEAD); packets = []; line = ''; at = 0; first = []
    for k, size in enumerate(sizes):
        if at // room == len(first): first.append(at % room)
        last = k == len(sizes) - 1; more = not last and (at + size) % room and (at + size) // room == at // room
        cuts = (start if k == 0 else 0, end if last else 0)
        line += frame(size, more, '1110' if last else '0', cuts); at += size      # the last frame: subframes of 128, 256, 128
    line = line.ljust(-(-len(line) // room) * room, '0'); first += [0x7fff] * (len(line) // room - len(first))
    for k in range(len(line) // room):
        packets.append(struct.pack('>I', first[k] << 11) + int(line[k * room:(k + 1) * room], 2).to_bytes(room // 8, 'big'))
    data = b''.join(packets)
    return b'RIFF' + struct.pack('<I', 0) + b'WAVE' + b'seek' + struct.pack('<I', 3) + bytes(4) + b'data' + struct.pack('<I', len(data)) + data


def lengths():
    for sizes, start, end in (([900] * 5, 0, 0), ([900] * 40, 512, 128), ([3000] * 17, 512, 0), ([100] * 3, 0, 384)):
        got = X.samples(sound(sizes, start, end)); want = 512 * len(sizes) + 128 - start - end
        check(got == want, '%d frames of %d bits, %d and %d samples cut: %d samples' % (len(sizes), sizes[0], start, end, got))
    check(X.pc_size(64) == 144 + 64 and X.pc_size(65) == 144 + 96, 'size of a PC Wave: blocks of 36 bytes, filled up to 32')
    try: X.samples(b'RIFF' + bytes(8) + b'fmt ' + bytes(4)); check(False, 'no data chunk')
    except ValueError as e: check(True, 'a file without sound is an error (%s)' % e)


def drm(rows, names=b'pc-w\\x\0'):
    """a made-up Xbox DRM of (type, number, version, flags, relocation table, data)"""
    out = struct.pack('>6i', 19, len(names), 0, 0, 0, len(rows)); body = b''
    for typ, sid, version, flags, rel, data in rows:
        rel = R.write(rel, 'be'); body += rel + data
        out += struct.pack('>iBBHIII', len(data), typ, 0, version, len(rel) << 8 | flags, sid, MASK)
    return out + names + body


class Table(SN.Rules):
    """numbers as a table would give them"""
    md5 = 'x'
    def number(self, typ, old): return {(7, 50): 70, (9, 3): 30, (9, 4): 40}.get((typ, old), old)
    def behind(self, library): return (30, 1, 99) if library == 900 else (library, 0, 0)


def made_up():
    """(sections of the Xbox DRM, PC sections at hand)"""
    material = bytes(0x28) + struct.pack('>4I', 3, 4, 0, 0) + bytes(64); ids = R.Reloc(idref=[(9, 0x28), (9, 0x2c)])
    riff = sound([900] * 4, 0, 0); wave = struct.pack('>4I', 44100, 0, 7, 100) + riff
    rows = [(0, 0, 0, 1, R.Reloc(external=[(3, 4, 8)]), struct.pack('>3I', 1, 0, 2)), (9, 3, 5, 0, R.Reloc(), bytes(20)), (10, 60, 6, 0, ids, material),
            (7, 50, 7, 0, R.Reloc(), struct.pack('>5I', 1, 2, 3, 4, 5)), (6, 9, 8, 0, R.Reloc(), wave), (9, 4, 5, 0, R.Reloc(), bytes(24))]
    pc = [(8, 7, 0, 1234, 0, 0, 30, MASK), (12, 9, 0, 1235, 0, 0, 40, MASK), (16, 9, 0, 1236, 0, 0, 30, MASK), (20, 7, 0, 77, 0, 0, 70, MASK)]
    copies = L.Copies(); copies.see(pc)
    for k, row in enumerate(pc): copies.add(k, b'', bytes([k + 1]) * row[0], pc)
    return rows, copies


def lay(rows, copies, numbers, take, recipes):
    raw = drm(rows); parts = I.drm_parts(raw, 'be')[1]

    def made(k):
        if parts[k][0] == 6: return L.wave(parts[k][3]), R.Reloc(), ()
        return I.swap32(parts[k][3]), R.parse(parts[k][2], 'be'), ()
    return L.lay_out(raw, parts, made, recipes, copies, take, numbers)


def layouts():
    rows, copies = made_up(); out = lay(rows, copies, Table(), {}, {900: b'port'}); table = L.table(out, 'le'); parts = I.drm_parts(out, 'le')[1]
    check([(r[1], r[6]) for r in table] == [(0, 0), (10, 60), (7, 70), (6, 9), (9, 30), (9, 900), (9, 40)],
          'order: Xbox order, then the shader libraries, the one of the port behind the PC one')
    check([r[3] for r in table] == [0, 6, 77, 8, 1236, 99, 1235], 'versions: Xbox, PC section of the same number and size, port')
    check([r[0] for r in table] == [len(p[3]) for p in parts] and table[0][5] == 1, 'sizes and flags')
    check(R.parse(parts[0][2], 'le').external == [(2, 4, 8)], 'a pointer into section 3 goes to section 2: a library before it is gone')
    check(struct.unpack_from('<2I', parts[1][3], 0x28) == (30, 40), 'the material names the PC libraries')
    check(parts[3][3][:16] == struct.pack('<4I', 44100, 0, 7, 100) and len(parts[3][3]) == X.pc_size(512 * 4 + 128), 'a Wave: pre-header and space of the sound')
    usual, first, own = (I.drm_parts(lay(rows, copies, Table(), take, {}), 'le')[1][2] for take in ({}, {3: 0}, {3: L.CONVERTED}))
    check(usual == (7, 70, b'', b'\4' * 20) and first == (7, 70, b'', b'\1' * 8) and own[3] == struct.pack('<5I', 1, 2, 3, 4, 5),
          'the PC copy with the same number and size, or what the file names: another one, or the conversion')
    long = b''.join(struct.pack('>I', x) for x in range(1, 6)) + bytes(32) + bytes.fromhex('cafebabe'); rows[3] = (*rows[3][:5], long)
    tail = I.drm_parts(lay(rows, copies, Table(), {}, {}), 'le')[1][2][3]; rows[3] = (*rows[3][:5], long[:20])
    check(tail == b'\4' * 20 + bytes(32) + bytes.fromhex('bebafeca'), "a data table with a trailer of the DLC: the PC copy, then the converted trailer")
    named = [(*rows[3][:5], struct.pack('>2I', 50, 8)), *rows]
    both = [I.drm_parts(lay(named, L.Copies(), Table(), take, {}), 'le')[1][0][3] for take in ({}, {0: L.PLAIN})]
    check(both == [struct.pack('<2I', 70, 8), struct.pack('<2I', 50, 8)], 'the number of a data table without a relocation entry, and a table where it is none')
    plain = L.table(lay(rows, copies, SN.Rules(), {}, {900: b'port'}), 'le')
    check([r[6] for r in plain] == [0, 60, 50, 9, 30, 40, 900], 'without a table: Xbox numbers, all PC libraries at hand')
    named = L.table(lay(rows, copies, SN.Rules(), {3: 3}, {}), 'le')
    check(named[2][6] == 70, 'without a table: a section that is a PC copy the file names has the number of that copy')
    check(SN.Rules().symbol(16349) == 16829 and SN.Rules().symbol(16348) == 16348 and SN.Rules().symbol(0xffff) == 0xffff, 'a new Symbol is 480 higher')


def numbers_in_data():
    words = struct.pack('<5I', 50, 7, 50, 51, 50) + b'\x32\0'; rel = R.Reloc(internal=[(8, 0)], idref=[(7, 16)])
    check(L.loose_numbers(words, rel, {50: 70}) == struct.pack('<5I', 70, 7, 50, 51, 50) + b'\x32\0', 'a data table named without a relocation entry; pointers and id fields stay')
    material = bytes(0x28) + struct.pack('<4I', 900, 40, 0, 0) + bytes(8)
    check(L.pc_material(material, {}, Table()) == bytes(0x28) + struct.pack('<4I', 30, 40, 0, 0) + bytes(8) and L.pc_material(material, {900: b''}, Table()) == material,
          'a material names a library of the port only in a file that has it')
    check(L.MATERIAL_FLAGS == 0x4d and [L.pc_material((material + bytes(32))[:0x4c] + bytes([127, *q, 11]), {900: b''}, Table())[0x4c:] for q in ((6, 0), (5, 0))]
          == [bytes([127, 3, 3, 11]), bytes([127, 5, 0, 11])], 'render flags 6, 0 of a material are 3, 3 on the PC, others stay')
    moved = L.follow(R.Reloc(external=[(4, 0, 100), (4, 4, 101), (5, 8, 100)]), {4: {100: 120}}).external
    check(moved == [(4, 0, 120), (4, 4, 101), (5, 8, 100)], 'a pointer into another version of a script follows its target')


def record_lists():
    """a data table with a record list in its head, 3 records from 0x40 on, 0x10 bytes behind them, and a section that points there"""
    head = [0] * 13 + [3 << 16, 0x40, 0xb0]; x = struct.pack('>16I', *head) + bytes(range(1, 109)) + bytes(4) + struct.pack('>4I', 1, 2, 3, 4)
    rel = R.Reloc(internal=[(0x38, 0x40), (0x3c, 0xb0)], idref=[(7, 0x40 + 0x24 + 0x14), (7, 0xb8)]); wide = L.widened(x, rel)
    check(wide and [wide.get(o) for o in (0, 0x40, 0x64, 0x78, 0xb0, 0xb4)] == [0, 0x40, 0x68, 0x7c, 0xc0, 0xc4], 'a wider record list: everything behind a record moves')
    y = wide.data(x); z = wide.relocs(rel)
    check(len(y) == len(x) + 16 and y[0x40:0x64] == x[0x40:0x64] and y[0x64:0x68] == bytes(4) and y[0x68:0x8c] == x[0x64:0x88] and y[0xc0:] == x[0xb0:], 'its bytes')
    check(z.internal == [(0x38, 0x40), (0x3c, 0xc0)] and z.idref == [(7, 0x7c), (7, 0xc8)], 'its relocation table')
    check(L.widened(x[:0x34] + bytes(4) + x[0x38:], rel) is None and L.widened(x[:0x30], rel) is None and L.widened(x, R.Reloc(internal=[(0x38, 0x40), (0x3c, 0xc0)])) is None,
          'no list, a short section, a list that has the size of the PC already')
    rows = [(7, 60, 7, 0, rel, x), (0, 0, 0, 0, R.Reloc(external=[(0, 0, 0xb4)]), bytes(8))]
    out, kept = (I.drm_parts(lay(rows, L.Copies(), Table(), take, {}), 'le')[1] for take in ({}, {0: L.NARROW}))
    check(len(out[0][3]) == len(y) and R.parse(out[1][2], 'le').external == [(0, 0, 0xc4)], 'laid out: wider, a pointer of another section follows')
    check(kept[0][3] == I.swap32(x) and R.parse(kept[1][2], 'le').external == [(0, 0, 0xb4)], "'take' -3: as on the Xbox")


def pointers_of_copies():
    """two scripts that are PC copies: the pointer of the first goes where the PC's own table says"""
    rows = [(8, 1, 0, 0, R.Reloc(external=[(1, 0, 4)]), bytes(8)), (8, 2, 0, 0, R.Reloc(internal=[(0, 8)]), bytes(16))]
    pc = [(8, 8, 0, 5, 0, 0, 1, MASK), (16, 8, 0, 6, 0, 0, 2, MASK)]; copies = L.Copies(); copies.see(pc)
    copies.add(0, R.write(R.Reloc(external=[(1, 0, 12)]), 'le'), b'\1' * 8, pc); copies.add(1, R.write(R.Reloc(internal=[(0, 12)]), 'le'), b'\2' * 16, pc)
    both, one = (R.parse(I.drm_parts(lay(rows, copies, SN.Rules(), take, {}), 'le')[1][0][2], 'le').external for take in ({}, {1: L.CONVERTED}))
    check(both == [(1, 0, 12)] and one == [(1, 0, 4)], 'a pointer between two PC copies is the one of the PC, into a converted script the one of the Xbox')


def title_update():
    """a script of another Xbox DRM for a PC DRM: its pointer goes to the section with the PC number, its id field has that number"""
    parts = [(9, 3, b'', bytes(8)), (7, 50, b'', struct.pack('>I', 5)), (8, 60, R.write(R.Reloc(external=[(1, 0, 4)], idref=[(7, 4)]), 'be'), struct.pack('>2I', 1, 50))]
    pc = [(0, 0, b'', bytes(4)), (8, 60, b'', bytes(8)), (7, 70, b'', bytes(8))]; relocs = {k: R.parse(p[2], 'be') for k, p in enumerate(parts) if p[0] != 9}
    out = L.for_pc_file(parts, {k: I.swap32(parts[k][3]) for k in relocs}, dict(relocs=relocs, symbols={}), pc, Table())
    check(out == struct.pack('<I', 5) + R.write(R.Reloc(external=[(2, 0, 4)], idref=[(7, 4)]), 'le') + struct.pack('<2I', 1, 70), 'sections of the title update for a PC file')


def installer():
    words = struct.pack('>4I', 1, 2, 3, 4); rows = [(9, 3, 0, 0, R.Reloc(), bytes(20)), (7, 50, 7, 0, R.Reloc(), words)]; raw = drm(rows)
    entry = dict(aux=['fieldtyp', 'layout'], rel='x.drm', mode='cdrm', source=dict(kind='xbox'), layout={}); pieces = I.Pieces()
    b, why = I.conversions(entry, {}, raw, pieces=pieces); old = I.build_old(entry, raw, None, None, b, pieces=pieces)
    check(b == b'' and [(r[1], r[6]) for r in L.table(old, 'le')] == [(7, 50)] and old.endswith(I.swap32(words)), 'the patch source is the laid out DRM (%s)' % why)
    check('layout' in I.KNOWN_AUX, "this installer knows 'layout' (an older one stops at the unknown patch source)")


def order():
    check(L.same_places([7, 5, 8], [7, 5, 8, 9]) == [0, 1, 2], 'sections in the order of the Xbox DRM, a shader library behind them')
    check(L.same_places([7, 5, 8, 7], [7, 5, 5, 8, 5, 7]) == [0, 1, 3, 5], 'textures the port put in between are stepped over')
    check(L.same_places([7, 8], [8, 7]) is None and L.same_places([7, 8], [7]) is None, 'another order is told')


def main():
    order(); lengths(); layouts(); numbers_in_data(); record_lists(); pointers_of_copies(); title_update(); installer()
    print('%d checks failed' % len(FAILS) if FAILS else 'all checks passed')
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
