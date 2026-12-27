"""The shadow meter of the title update for the PC generalbank: the HUD script (TU script 38 as PC script 37), the script class `larabase` with its 74
functions (TU 211 as PC 213), the class `dlc2data` (21239) and two pictures (textures 7899 and 7036).

On the Xbox the silhouette in the HUD of DLC 2 is red while the shadow power cannot start, white when the shadow strike is ready, orange to yellow in
between, and it pulses during the refill delay. The PC script is the one from before the title update and colours it like the breath bar.

NEEDS THE EXE STAGE `shadowbar` (docs/EXE_PATCHES.md, `ours.shadowbar`). The script asks the exe three questions about the shadow power. An older exe of the
chain always answers no: the meter would be red all the time. So `fix` refuses to work in a checkout without that stage, and `pair` checks a finished exe
with a finished file.

How the words are made: the title update's script keeps its layout, every word stays at its place. A word is a u32 except in the fields of FORMS. Translated
are script numbers (SECTIONS), names (symbol files and SHIFTS), places of functions in other scripts (MOVED) and a few single words (WORDS). All of it is what
the PC game's own version of the older script shows next to the Xbox one. The PC class `uiscreen` has one inherited function more, slot 31: the slots from 31
on move up by one, the new slot is the one of the PC script 37.

  python -I tools/shadow_meter_port.py fix IN_DRM OUT_DRM [--tu FILE]     IN_DRM: generalbank.drm of a build
  python -I tools/shadow_meter_port.py verify BEFORE AFTER [--tu FILE]    AFTER = BEFORE + exactly these sections, byte by byte; exit 1 otherwise
  python -I tools/shadow_meter_port.py pair EXE DRM                       exit 1 when the file has the new HUD script and the exe not the stage
  python -I tools/shadow_meter_port.py selftest                           word forms and the exe check on made-up data, no game file
--tu: TitleUpdate.000, without it the one in `xbox_game_dir` of trudlc.settings.json. Refused: a section with another md5 than KNOWN. A script 21239 that is
already there (step B335_hintbox adds the same one) stays.
"""
import hashlib
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import drm_reloc as R
import drm_write as DW
import exe_patches as EP
import script_conv as SC
import settings as S
import tex_convert as TC
from archive import Archive
from names import crc

DATA = os.path.join(HERE, '..', 'docs', 'data')
STAGE = 'ours.shadowbar'                                                   # entry of docs/data/exe_patches.json
SCRIPT, TEXTURE = 8, 5                                                     # section types
HUD, HUD_TU, LARA, LARA_TU, CLASS = 37, 38, 213, 211, 21239                # script numbers: PC, title update
PICTURES = (7899, 7036)
KNOWN = {'pc': {HUD: '2d3c7c944d958bd815f761134041c370', LARA: '3599b9c2b040fe29b52f35edb79cad48'},                          # data + relocations
         'tu': {HUD_TU: '111cc8682e3f9794563eb76b54ce8de7', LARA_TU: 'd5c7d41b01774f68e1d5d7bf29ce702c', CLASS: '20b08e4dcb7ac37cb28e7f664d05ce9e',
                7899: 'fd4c0fa98ba3752c82b1100da5fa5c51', 7036: 'cfea6c25049d075046b1c4b411fcfb1f'}}
SECTIONS = {38: 37, 51: 50, 52: 51, 54: 53, 131: 137, 133: 139, 200: 202, 201: 203, 202: 204, 203: 206, 204: 207, 206: 208, 207: 209, 208: 210,
            209: 211, 211: 213, 228: 230, 231: 233}                        # script numbers that differ on the PC
MOVED = {93: ((1228, 56), (1732, 112)), 63: ((324, 28), (1416, 56))}       # Xbox script: from this function on the PC one stands this much further back
SHIFTS = ((299, 521, 2), (956, 956, 27), (1306, 1494, 29), (16424, 19728, 480))    # names the symbol files do not have: first, last, PC minus Xbox
NONE = (0, 1, 0xffff)                                                      # no name, or the same on both
SLOT = 31                                                                  # the inherited function the PC class has more
ROOT_VTABLE, ROOT_SLOTS = 0x44, 0x3c
# HUD script: place -> (word of the Xbox, word on the PC)
WORDS = {0xf190: (0x01550000, 0x16b), 0xf2c0: (0x01560000, 0x16c), 0xf3f0: (0x01570000, 0x16d),                              # three texts: 341 .. 343, PC 363 .. 365
         0xf198: (0, 0x10000), 0xf2c8: (0, 0x10000), 0xf3f8: (0, 0x10000), 0xf6a8: (0, 0x10000)}                             # a word only the PC sets
PAIR, BYTES_PAIR, PAIR_BYTES, BYTES, WORD, NUMBER = 'HH', 'BBH', 'HBB', '4s', 'I', 'number'
# field of the walker -> form and which of its parts are names; every other field is a u32
FORMS = {('root', 4): (PAIR, ()), ('root', 8): (PAIR, (0, 1)), ('root', 28): (PAIR, ()), ('root', 60): (PAIR_BYTES, ()), ('root', 76): (PAIR, (1,)),
         ('func', 4): (BYTES_PAIR, ()), ('func', 8): (PAIR, ()), ('proto', 4): (BYTES_PAIR, ()), ('proto', 8): (PAIR, (0, 1)),
         ('dt.user',): (PAIR, (0,)), ('dm.off',): (PAIR, (1,)), ('ctext',): (BYTES, ()), ('itext',): (BYTES, ()), ('str',): (BYTES, ()),
         ('init', 10, 1, 0, 1408): (BYTES, ()), ('init', 10, 1, 4, 301): (BYTES, ()), ('init', 10, 1, 4, 314): (BYTES, ()),
         ('init', 10, 1, 12, 221): (PAIR, ()), ('init', 10, 2, 0, 329): (BYTES, ()), ('init', 10, 2, 0, 221): (NUMBER, ())}
PATHS = {301: (3, 4, 5, 6), 314: (3, 4), 1408: (4,)}                       # type of a value: depths where it holds two names, a path
FORMS.update({('init', 10, depth, 0, kind): (PAIR, (0, 1)) for kind, depths in PATHS.items() for depth in depths})


class Refuse(Exception):
    pass


def md5(data): return hashlib.md5(bytes(data)).hexdigest()


def symbols():
    out = {}
    for name in ('symbol_base_gpda.json', 'symbol_twins.json'):
        with open(os.path.join(DATA, name), encoding='utf-8') as f: out.update((int(a), b) for a, b in json.load(f)['symbols'].items())
    return out


def pc_name(names, name):
    if name in NONE: return name
    if name in names: return names[name]
    shift = next((s for first, last, s in SHIFTS if first <= name <= last), None)
    if shift is None: raise Refuse('name %d has no PC number' % name)
    return name + shift


def form_of(field): return next((FORMS[key] for key in (field, field[:2], field[:1]) if key in FORMS), (WORD, ()))


def pc_word(word, field, names):
    """4 bytes of the Xbox -> 4 bytes of the PC"""
    form, named = form_of(field)
    if form == NUMBER: number = struct.unpack('>I', word)[0]; return struct.pack('<I', SECTIONS.get(number, number))
    parts = list(struct.unpack('>' + form, word))
    for i in named: parts[i] = pc_name(names, parts[i])
    return struct.pack('<' + form, *parts)


def swapped(section, names):
    """(data, relocations with section places of the Xbox file, walker) of a script in PC words, layout as it is"""
    xbox, rel = section.data, R.parse(section.reloc, 'be'); walk = SC.Walk(xbox, rel, 'be').run()
    if walk.bad: raise Refuse('script %d is not readable: %s' % (section.id, walk.bad[:3]))
    end = len(xbox) & ~3
    out = bytearray(b''.join(pc_word(xbox[o:o + 4], walk.lab.get(o, ('',)), names) for o in range(0, end, 4)) + xbox[end:])
    for o, kind in rel.id_offsets().items():
        number = struct.unpack_from('>I', xbox, o)[0]
        struct.pack_into('<I', out, o, SECTIONS.get(number, number) if kind == SCRIPT else number)
    return out, rel, walk


def set_words(out, xbox):
    for o, (old, new) in WORDS.items():
        if struct.unpack_from('>I', xbox, o)[0] != old: raise Refuse('script %d +0x%x is not 0x%08x' % (HUD_TU, o, old))
        struct.pack_into('<I', out, o, new)


def place(number, at): return at + max([more for first, more in MOVED.get(number, ()) if at >= first], default=0)


def inherited(section, endian, key):
    """({slot: (number of the parent script, function)} for the slots a script takes from its parent, [place of every slot's record])"""
    rel = R.parse(section.reloc, endian); pointers = dict(rel.internal); at = pointers[ROOT_VTABLE]
    count = struct.unpack_from('>H' if endian == 'be' else '<H', section.data, ROOT_SLOTS)[0]
    records = [pointers[at + 4 * k] for k in range(count)]; outside = {o: (key(i), to) for i, o, to in rel.external}
    return {k: outside[r + 4] for k, r in enumerate(records) if r + 4 in outside}, records


def new_slot(out, internal, external, records, parent):
    """the vtable once more at the end, with the PC's slot SLOT"""
    record = len(out); out += struct.pack('<II', 1, 0xbeebbeeb); external.append((parent[0], record + 4, parent[1]))
    slots = records[:SLOT] + [record] + records[SLOT:]
    out += struct.pack('<I', len(slots)); at = len(out); out += struct.pack('<I', 0xbeebbeeb) * len(slots)
    internal[ROOT_VTABLE] = at; internal.update((at + 4 * k, to) for k, to in enumerate(slots))
    struct.pack_into('<H', out, ROOT_SLOTS, len(slots))


def move_slots(out, walk):
    """the slot number in the prototypes (u16 at +6): from SLOT on one more"""
    for name, at, count, size in walk.arrays:
        for p in range(at, at + count * size, size) if name == 'protos' else ():
            slot = struct.unpack_from('<H', out, p + 6)[0]
            if SLOT <= slot < 0xffff: struct.pack_into('<H', out, p + 6, slot + 1)


def calls(rel, tu_key, index):
    """the calls into other scripts, with the places of the PC file"""
    return [(index[SCRIPT, SECTIONS.get(tu_key(i), tu_key(i))], o, place(tu_key(i), to)) for i, o, to in rel.external]


def packed(out, rel, internal, external):
    reloc = R.Reloc(list(internal.items()), external, rel.idref_a, rel.unk3, rel.idref)
    wrong = R.check(reloc, len(out))
    if wrong: raise Refuse('relocations outside the script: %s' % wrong[:3])
    return bytes(out), R.write(reloc, 'le')


def lara_class(tu, tu_key, index, names):
    out, rel, _ = swapped(tu, names)
    return packed(out, rel, dict(rel.internal), calls(rel, tu_key, index))


def hud(tu, pc, tu_key, pc_key, index, names):
    """PC script 37 from TU script 38. tu_key, pc_key: place of a section -> its number; index: (type, number) -> place in the new file"""
    out, rel, walk = swapped(tu, names); set_words(out, tu.data); move_slots(out, walk)
    ours, records = inherited(tu, 'be', tu_key); theirs, _ = inherited(pc, 'le', pc_key)
    if SLOT not in theirs: raise Refuse('the PC script %d has no inherited slot %d' % (HUD, SLOT))
    for k, (number, to) in ours.items():
        pc_slot = theirs.get(k + (k >= SLOT))
        if pc_slot != (SECTIONS.get(number, number), place(number, to)): raise Refuse('slot %d is not the inherited one of the PC script' % k)
    internal, external = dict(rel.internal), calls(rel, tu_key, index)
    new_slot(out, internal, external, records, (index[SCRIPT, theirs[SLOT][0]], theirs[SLOT][1]))
    return packed(out, rel, internal, external)


def one(drm, kind, number): return next((s for s in drm.sections if (s.type, s.id) == (kind, number)), None)


def known(drm, side, kind, number):
    section, where = one(drm, kind, number), 'the PC file' if side == 'pc' else 'the title update'
    if section is None: raise Refuse('no section %d:%d in %s' % (kind, number, where))
    found = md5(section.data + section.reloc)
    if found != KNOWN[side][number]: raise Refuse('section %d:%d of %s is not known, md5 %s' % (kind, number, where, found))
    return section


def title_update(path):
    path = path or os.path.join(S.setting('xbox_game_dir', None, '--tu'), 'TitleUpdate.000')
    archive = Archive(path, 'be'); entries = archive.find(crc('xenon-w\\generalbank.drm'))
    if not entries: raise Refuse('no generalbank.drm in %s' % path)
    return DW.read(archive.read(entries[0]), 'be')


def add(drm, source, data, reloc):
    """a section of the title update at the end; one that is already there must be the same"""
    have = one(drm, source.type, source.id)
    if have is None: drm.sections.append(DW.Section(source.type, source.id, data, reloc, source.flags, source.ver, source.spec, source.pad)); return
    if (have.data, have.reloc) != (data, reloc): raise Refuse('the file has another section %d:%d' % (source.type, source.id))


def port(raw, tu):
    """generalbank (raw) with the HUD script, its two classes and the two pictures"""
    drm, names = DW.read(raw, 'le'), symbols()
    pc, lara = known(drm, 'pc', SCRIPT, HUD), known(drm, 'pc', SCRIPT, LARA)
    native = known(tu, 'tu', SCRIPT, CLASS); data, rel, _ = swapped(native, names)
    if rel.external: raise Refuse('script %d calls other scripts' % CLASS)
    add(drm, native, bytes(data), R.write(rel, 'le'))
    for number in PICTURES: picture = known(tu, 'tu', TEXTURE, number); add(drm, picture, TC.convert(bytes(picture.data)), b'')
    index, tu_key, pc_key = {(s.type, s.id): i for i, s in enumerate(drm.sections)}, lambda i: tu.sections[i].id, lambda i: drm.sections[i].id
    pc.data, pc.reloc = hud(known(tu, 'tu', SCRIPT, HUD_TU), pc, tu_key, pc_key, index, names)
    lara.data, lara.reloc = lara_class(known(tu, 'tu', SCRIPT, LARA_TU), tu_key, index, names)
    return drm.write('le')


def unpacked(path):
    with open(path, 'rb') as f: data = f.read()
    return DW.cdrm_decode(data, 'le') if data[:4] == b'CDRM' else data, data[:4] == b'CDRM'


def need_stage(catalogue):
    if STAGE not in EP.entry_map(catalogue):
        raise Refuse('this checkout has no exe stage `shadowbar` (%s in docs/data/exe_patches.json): with an older exe the meter is red all the time' % STAGE)


def stage_state(catalogue, exe):
    """original, patched, ... of the exe stage in an exe"""
    need_stage(catalogue)
    return next(row['state'] for row in EP.check_exe(catalogue, exe)[0] if row['id'] == STAGE)


def fix(source, target, tu):
    need_stage(EP.load_catalog(EP.DEFAULT_CATALOG))
    raw, was_packed = unpacked(source); out = port(raw, title_update(tu)); data = DW.cdrm_encode(out, 'le') if was_packed else out
    os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
    with open(target, 'wb') as f: f.write(data)
    if unpacked(target)[0] != out: raise Refuse('%s does not read back' % target)
    print('HUD script %d, classes %d and %d, pictures %d and %d of the title update in %s, md5 %s' % (HUD, LARA, CLASS, *PICTURES, target, md5(data)))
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
    print('verify %s: %s' % ('FAILED' if wrong else 'ok', '; '.join(wrong) or 'the planned HUD script with its classes and pictures, everything else as before'))
    return 1 if wrong else 0


def pair(exe, drm):
    """an exe and a generalbank.drm that are played together"""
    catalogue = EP.load_catalog(EP.DEFAULT_CATALOG)
    with open(exe, 'rb') as f: state = stage_state(catalogue, f.read())
    script = one(DW.read(unpacked(drm)[0], 'le'), SCRIPT, HUD)
    new = script is not None and md5(script.data + script.reloc) != KNOWN['pc'][HUD]
    good = state == 'patched' or not new
    print('%s: exe stage `shadowbar` %s, HUD script %s' % ('ok' if good else 'FAILED', state, 'of the title update' if new else 'of the PC game'))
    return 0 if good else 1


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
    check('a path of two names', pc_word(b'\0\5\x05\x1d', ('init', 10, 3, 0, 301), names) == b'\7\0\x3a\x05')
    check('the same node one level up is a u32', pc_word(b'\1\2\3\4', ('init', 10, 2, 0, 301), names) == b'\4\3\2\1')
    check('a script number in a value', pc_word(b'\0\0\0\xcf', ('init', 10, 2, 0, 221), names) == b'\xd1\0\0\0')
    check('no name stays no name', pc_word(b'\0\0\xff\xff', ('proto', 8), names) == b'\0\0\xff\xff')
    check('an unknown name is refused', refused(lambda: pc_word(b'\0\6\0\0', ('dt.user', 10), names)))
    check('the symbol files do not contradict the shifts', all(b == a + s for first, last, s in SHIFTS for a, b in symbols().items() if first <= a <= last))
    check('functions of uiscreen before, between and behind the new ones', [place(93, at) for at in (1200, 1228, 1732)] == [1200, 1284, 1844])
    check('a checkout without the exe stage is refused', refused(lambda: need_stage({'patches': [{'id': 'up.dlc2data', 'sites': []}]})))
    check('this checkout has the exe stage', not refused(lambda: need_stage(EP.load_catalog(EP.DEFAULT_CATALOG))))
    print('selftest: %s' % ('FAILED: ' + ', '.join(failed) if failed else 'all ok'))
    return 1 if failed else 0


def main(argv):
    if argv == ['selftest']: return selftest()
    tu = None
    if '--tu' in argv[:-1]: at = argv.index('--tu'); tu = argv[at + 1]; argv = argv[:at] + argv[at + 2:]
    if len(argv) != 3 or argv[0] not in ('fix', 'verify', 'pair'): print(__doc__); return 2
    try: return pair(argv[1], argv[2]) if argv[0] == 'pair' else dict(fix=fix, verify=verify)[argv[0]](argv[1], argv[2], tu)
    except Refuse as e: print('REFUSED: %s' % e); return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
