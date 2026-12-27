"""The hint box of the title update for the PC generalbank: TU script 10 as PC script 9, and TU script 21239 (`dlc2data`) with it.

On the Xbox the title update shows the hints of DLC 2 in a box at the top with a picture, the text and "Press A to continue", and the game waits for A.
Everywhere else a hint stays a line at the top right. The PC script 9 is the one from before the title update and only knows the line.

The script asks the native class `dlc2data` whether Lara is the doppelganger (function 0, player tracker +0x1244) and tells it that the box is open
(function 1). The exe has the class since chain stage 7 `dlc2data` (docs/EXE_PATCHES.md, `up.dlc2data`). AN EXE WITHOUT THAT STAGE CRASHES at the first
call: use the result only with an exe of the chain.

How the words are made: the title update's script keeps its layout, every word stays at its place. A word is a u32 except in the fields the walker of
tools/script_conv.py names (FORMS: pairs of u16, single bytes, texts). Three kinds of numbers are translated:
  sections    script numbers of the Xbox -> PC (SECTIONS)
  names       Symbols, from docs/data/symbol_base_gpda.json and symbol_twins.json; what these do not have stands in NAMES
  functions   a call goes to the function with the same place in the PC script; five places moved (CALLS). The inherited functions are taken from the
              PC script 9, slot by slot
The PC class `uiscreen` has one inherited function more, slot 31: the slots from 31 on move up by one, and the new slot is the one of the PC script 9.
Text elements have two more words on the PC (WORDS), as in the PC's own conversion of the script from before the title update.

  python -I tools/hint_box_port.py fix IN_DRM OUT_DRM [--tu FILE]        IN_DRM: generalbank.drm of a build; OUT_DRM gets both scripts
  python -I tools/hint_box_port.py verify BEFORE AFTER [--tu FILE]       AFTER = BEFORE + exactly these two scripts, word by word; exit 1 otherwise
  python -I tools/hint_box_port.py selftest                              the word forms, no game file
--tu: TitleUpdate.000, without it the one in `xbox_game_dir` of trudlc.settings.json. Refused: a script 9, 10 or 21239 with another md5 than KNOWN, and a
generalbank that has a script 21239 already.
"""
import hashlib
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import drm_reloc as R
import drm_write as DW
import script_conv as SC
import settings as S
from archive import Archive
from names import crc

DATA = os.path.join(HERE, '..', 'docs', 'data')
SCRIPT, BOX, BOX_TU, CLASS = 8, 9, 10, 21239                               # section type, script numbers: PC, title update, dlc2data
KNOWN = {BOX: '6e573e9029d553ff13e35990f8dcc2ec', BOX_TU: 'd1435ccc1c3efdb97d16f4879e4da9a3', CLASS: '20b08e4dcb7ac37cb28e7f664d05ce9e'}    # data + relocations
SECTIONS = {10: 9, 81: 80, 120: 108, 130: 136, 228: 230}                   # script numbers that differ on the PC
CALLS = {(93, 0xa0c): 0xa7c, (93, 0xa28): 0xa98, (93, 0xb08): 0xb78, (93, 0xb94): 0xc04, (63, 0x7f0): 0x828}     # script (Xbox), function: PC
SLOT = 31                                                                  # the inherited function the PC class has more
ROOT_VTABLE, ROOT_SLOTS = 0x44, 0x3c
NAMES = {299: 301, 458: 460, 515: 517, 1255: 1283, 1257: 1285, 16924: 17404, 16994: 17474, 16995: 17475, 16998: 17478, 16999: 17479, 17000: 17480,
         17001: 17481, 18160: 18640, 19057: 19537, 19731: 20211, 19634: 20114, 19728: 20208, 1: 1, 18: 18, 19: 19}
NONE = (0, 0xffff)                                                         # no name
# script 10: place -> (word of the Xbox, word on the PC)
WORDS = {0x0d58: (0, 0x00010000), 0x0e88: (0, 0x00010000),                 # text elements 329 and 299, +0x68: a word only the PC sets
         0x0e80: (0x050d0000, 0x0000143a)}                                 # text "Press A to continue": 1293 of the Xbox, 5178 of the PC
BYTES = (0x0944, 0x0d60)                                                   # one byte in front of three empty ones
PAIR, BYTES_PAIR, PAIR_BYTES, TEXT, WORD = 'HH', 'BBH', 'HBB', '4s', 'I'
# field of the walker -> form and which of its parts are names; every other field is a u32
FORMS = {('root', 4): (PAIR, ()), ('root', 8): (PAIR, (0, 1)), ('root', 28): (PAIR, ()), ('root', 60): (PAIR_BYTES, ()), ('root', 76): (PAIR, (1,)),
         ('func', 4): (BYTES_PAIR, ()), ('func', 8): (PAIR, ()), ('proto', 4): (BYTES_PAIR, ()), ('proto', 8): (PAIR, (0, 1)),
         ('dt.user',): (PAIR, (0,)), ('dm.off',): (PAIR, (1,)), ('ctext',): (TEXT, ()), ('itext',): (TEXT, ()), ('str',): (TEXT, ())}


class Refuse(Exception):
    pass


def md5(data): return hashlib.md5(data).hexdigest()


def symbols():
    out = {}
    for name in ('symbol_base_gpda.json', 'symbol_twins.json'):
        with open(os.path.join(DATA, name), encoding='utf-8') as f: out.update((int(a), b) for a, b in json.load(f)['symbols'].items())
    other = [a for a, b in NAMES.items() if out.get(a, b) != b]
    if other: raise Refuse('the symbol files give other numbers for the names %s' % other)
    return {**out, **NAMES}


def pc_name(names, name):
    if name in NONE: return name
    if name not in names: raise Refuse('name %d has no PC number' % name)
    return names[name]


def pc_word(word, field, names):
    """4 bytes of the Xbox -> 4 bytes of the PC"""
    form, named = FORMS.get(field[:2]) or FORMS.get(field[:1]) or (WORD, ())
    parts = list(struct.unpack('>' + form, word))
    for i in named: parts[i] = pc_name(names, parts[i])
    return struct.pack('<' + form, *parts)


def swapped(section, names):
    """(data, relocations with section places of the Xbox file, walker) of a script in PC words, layout as it is"""
    xbox, rel = section.data, R.parse(section.reloc, 'be'); walk = SC.Walk(xbox, rel, 'be').run()
    if walk.bad: raise Refuse('script %d is not readable: %s' % (section.id, walk.bad[:3]))
    end = len(xbox) & ~3
    out = bytearray(b''.join(pc_word(xbox[o:o + 4], walk.lab.get(o, ('',)), names) for o in range(0, end, 4)) + xbox[end:])
    for o in rel.id_offsets():
        number = struct.unpack_from('>I', xbox, o)[0]
        if rel.id_offsets()[o] == SCRIPT: struct.pack_into('<I', out, o, SECTIONS.get(number, number))
    return out, rel, walk


def set_words(out, xbox):
    for o, (old, new) in WORDS.items():
        if struct.unpack_from('>I', xbox, o)[0] != old: raise Refuse('script %d +0x%x is not 0x%08x' % (BOX_TU, o, old))
        struct.pack_into('<I', out, o, new)
    for o in BYTES: out[o:o + 4] = xbox[o:o + 4]


def slots(section, endian):
    """(place of the vtable, [place of every slot's record], relocations)"""
    rel = R.parse(section.reloc, endian); pointers = dict(rel.internal); at = pointers[ROOT_VTABLE]
    count = struct.unpack_from('>H' if endian == 'be' else '<H', section.data, ROOT_SLOTS)[0]
    return at, [pointers[at + 4 * k] for k in range(count)], rel


def inherited(section, endian, key):
    """{slot: (key of the parent script, function)} for the slots a script takes from its parent"""
    _, records, rel = slots(section, endian); outside = {o: (key(i), to) for i, o, to in rel.external}
    return {k: outside[at + 4] for k, at in enumerate(records) if at + 4 in outside}, records


def new_slot(out, internal, external, records, parent):
    """the vtable once more at the end, with the PC's slot SLOT"""
    record = len(out); out += struct.pack('<II', 1, 0xbeebbeeb); external.append((parent[0], record + 4, parent[1]))
    slots_now = records[:SLOT] + [record] + records[SLOT:]
    out += struct.pack('<I', len(slots_now)); at = len(out); out += struct.pack('<I', 0xbeebbeeb) * len(slots_now)
    internal[ROOT_VTABLE] = at; internal.update((at + 4 * k, to) for k, to in enumerate(slots_now))
    struct.pack_into('<H', out, ROOT_SLOTS, len(slots_now))


def move_slots(out, walk):
    """the slot number in the prototypes (u16 at +6): from SLOT on one more"""
    for name, at, count, size in walk.arrays:
        for p in range(at, at + count * size, size) if name == 'protos' else ():
            slot = struct.unpack_from('<H', out, p + 6)[0]
            if SLOT <= slot < 0xffff: struct.pack_into('<H', out, p + 6, slot + 1)


def box(tu, pc, tu_key, pc_key, index, names):
    """PC script 9 from TU script 10: (data, relocations). tu_key, pc_key: place of a section -> its number; index: (type, number) -> place in the new file"""
    out, rel, walk = swapped(tu, names); set_words(out, tu.data); move_slots(out, walk)
    ours, records = inherited(tu, 'be', tu_key); theirs, _ = inherited(pc, 'le', pc_key); of_record = {records[k] + 4: k for k in ours}
    external = []
    for i, o, to in rel.external:
        number = SECTIONS.get(tu_key(i), tu_key(i)); target = CALLS.get((tu_key(i), to), to)
        if o in of_record:
            slot = of_record[o]; parent = theirs.get(slot)
            if not parent or parent[0] != number: raise Refuse('slot %d is not inherited from script %d on the PC' % (slot, number))
            target = parent[1]
        external.append((index[(SCRIPT, number)], o, target))
    if SLOT not in theirs: raise Refuse('the PC script 9 has no inherited slot %d' % SLOT)
    internal = dict(rel.internal)
    new_slot(out, internal, external, records, (index[(SCRIPT, theirs[SLOT][0])], theirs[SLOT][1]))
    return bytes(out), R.write(R.Reloc(list(internal.items()), external, rel.idref_a, rel.unk3, rel.idref), 'le')


def one(drm, number): return next((s for s in drm.sections if (s.type, s.id) == (SCRIPT, number)), None)


def check_known(section, number, where):
    if section is None: raise Refuse('no script %d in %s' % (number, where))
    found = md5(section.data + section.reloc)
    if found != KNOWN[number]: raise Refuse('script %d of %s is not known, md5 %s' % (number, where, found))
    return section


def title_update(path):
    path = path or os.path.join(S.setting('xbox_game_dir', None, '--tu'), 'TitleUpdate.000')
    archive = Archive(path, 'be'); entries = archive.find(crc('xenon-w\\generalbank.drm'))
    if not entries: raise Refuse('no generalbank.drm in %s' % path)
    return DW.read(archive.read(entries[0]), 'be')


def port(raw, tu):
    """generalbank (raw) with both scripts"""
    drm = DW.read(raw, 'le'); names = symbols()
    if one(drm, CLASS): raise Refuse('the file has a script %d already' % CLASS)
    pc, xbox, native = check_known(one(drm, BOX), BOX, 'the PC file'), check_known(one(tu, BOX_TU), BOX_TU, 'the title update'), check_known(one(tu, CLASS), CLASS, 'the title update')
    data, rel, _ = swapped(native, names)
    drm.sections.append(DW.Section(SCRIPT, CLASS, data, R.write(rel, 'le'), native.flags, native.ver, native.spec, native.pad))
    index = {(s.type, s.id): i for i, s in enumerate(drm.sections)}
    pc.data, pc.reloc = box(xbox, pc, lambda i: tu.sections[i].id, lambda i: drm.sections[i].id, index, names)
    pc.ver = xbox.ver
    wrong = R.check(R.parse(pc.reloc, 'le'), len(pc.data))
    if wrong: raise Refuse('relocations outside the script: %s' % wrong[:3])
    return drm.write('le')


def unpacked(path):
    with open(path, 'rb') as f: data = f.read()
    return DW.cdrm_decode(data, 'le') if data[:4] == b'CDRM' else data, data[:4] == b'CDRM'


def fix(source, target, tu):
    raw, packed = unpacked(source); out = port(raw, title_update(tu)); data = DW.cdrm_encode(out, 'le') if packed else out
    os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
    with open(target, 'wb') as f: f.write(data)
    if unpacked(target)[0] != out: raise Refuse('%s does not read back' % target)
    print('scripts %d and %d of the title update in %s, md5 %s' % (BOX, CLASS, target, md5(data)))
    return 0


def differences(want, have):
    """what of a file is not as planned: one line per section"""
    a, b = DW.read(want, 'le').sections, DW.read(have, 'le').sections
    if [(s.type, s.id) for s in a] != [(s.type, s.id) for s in b]: return ['other sections: %d, planned %d' % (len(b), len(a))]
    out = []
    for x, y in zip(a, b):
        if (x.data, x.reloc) == (y.data, y.reloc): continue
        at = next((o for o in range(0, max(len(x.data), len(y.data)), 4) if x.data[o:o + 4] != y.data[o:o + 4]), None)
        out.append('%d:%d %s' % (x.type, x.id, 'the relocations' if at is None else 'from +0x%x on' % at))
    return out


def verify(before, after, tu):
    want, have = port(unpacked(before)[0], title_update(tu)), unpacked(after)[0]; wrong = [] if want == have else differences(want, have) or ['the file head']
    print('verify %s: %s' % ('FAILED' if wrong else 'ok', '; '.join(wrong) or 'the planned scripts %d and %d, everything else as before' % (BOX, CLASS)))
    return 1 if wrong else 0


def selftest():
    failed = []

    def check(what, good): failed.extend([] if good else [what]); print('%-4s %s' % ('ok' if good else 'FAIL', what))

    def refused(call):
        try: call()
        except Refuse: return True

    names = {5: 7}
    check('a field without a form is a u32', pc_word(b'\1\2\3\4', ('code.op', 9), names) == b'\4\3\2\1')
    check('two u16, the second one a name', pc_word(b'\0\x34\0\5', ('dm.off', 'member'), names) == b'\x34\0\7\0')
    check('two bytes and a u16', pc_word(b'\0\1\0\x12', ('proto', 4), names) == b'\0\1\x12\0')
    check('a text stays', pc_word(b'Pop\0', ('itext',), names) == b'Pop\0')
    check('no name stays no name', pc_word(b'\0\0\xff\xff', ('proto', 8), names) == b'\0\0\xff\xff')
    check('an unknown name is refused', refused(lambda: pc_word(b'\0\6\0\0', ('dt.user', 10), names)))
    check('the symbol files do not contradict the table of names', not refused(symbols))
    print('selftest: %s' % ('FAILED: ' + ', '.join(failed) if failed else 'all ok'))
    return 1 if failed else 0


def main(argv):
    if argv == ['selftest']: return selftest()
    tu = None
    if '--tu' in argv[:-1]: at = argv.index('--tu'); tu = argv[at + 1]; argv = argv[:at] + argv[at + 2:]
    if len(argv) != 3 or argv[0] not in ('fix', 'verify'): print(__doc__); return 2
    try: return dict(fix=fix, verify=verify)[argv[0]](argv[1], argv[2], tu)
    except Refuse as e: print('REFUSED: %s' % e); return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
