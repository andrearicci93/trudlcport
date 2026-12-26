# Self-test of the 'loc' text-table recipe (issue #106) on made-up tables, no game data:
#  1. a mission description whose Xbox line breaks the port turned into blanks (tools/locals.py unwrap_descriptions,
#     longer than the word-wrap widths 20..120) is found by build_patches_kit.loc_plan as a LOC_UNWRAP row and rebuilt
#     byte for byte by scripts/install_dlc.py loc_build;
#  2. a row from an optional archive (pack1, tools/locals.py unfilled_from_packs) is left out when the player does not
#     have it - in 'ids' as in 'append' (#161) - and the fallback differs from the baseline in that id only;
#  3. a text that is one button picture (tools/pad_glyph_names.py) and stands in no table is named by its number, and is
#     there in the fallback too; a number outside the pictures is refused.
# usage: python -I tools/release/test_loc_recipe.py   (exit 0 = all checks passed)
import os, sys, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_patches_kit as K

I = K.I
LANG = 1


def table(strings, endian, zero=(0,)):
    """a locals.bin like tools/locals.py write_pc: ids in zero point at offset 0, equal strings shared"""
    e = '>' if endian == 'be' else '<'
    hdr = 8 + 4 * len(strings); body = bytearray(); offs = []; seen = {}
    for i, s in enumerate(strings):
        if i in zero: offs.append(0); continue
        if s in seen: offs.append(seen[s]); continue
        offs.append(hdr + len(body)); seen[s] = offs[-1]; body += s + b'\0'
    return struct.pack(e + 'II', LANG, len(strings)) + struct.pack(e + '%dI' % len(strings), *offs) + bytes(body)


class Fake:
    """an archive with one text table: read() returns it for any name / spec"""
    def __init__(self, b): self.b = b
    def read(self, name, spec): return self.b


def main():
    words = b' '.join(b'word%02d' % k for k in range(40))                   # 279 characters, no game text
    broken = words[:50] + b'\n' + words[51:110] + b'\n' + words[111:]        # Xbox style: a hard break every ~50
    picture = '\u1810'.encode()
    pc = [b'', b'one', b'placeholder', b'slot', b'a button', b'five']
    xbox = [b'', b'one', broken, b'', b'four', b'five']
    pack1 = [b'', b'one', b'old', b'filled from the costume pack', b'four', b'five']
    base = [b'', b'one', broken.replace(b'\n', b' '), b'filled from the costume pack', picture, b'five']
    tb = table(base, 'le')
    K.ARC = {'patch.000': Fake(table(pc, 'le')), 'pack11.000': Fake(table(xbox, 'be')), 'pack1.000': Fake(table(pack1, 'be'))}
    fails = []
    def check(ok, what):
        print('%s %s' % ('ok  ' if ok else 'FAIL', what))
        if not ok: fails.append(what)
    check(len(broken.replace(b'\n', b' ')) > 120, 'the unwrapped string is longer than every word-wrap width')
    check(I.loc_wrap(broken, K.LOC_UNWRAP, True) == broken.replace(b'\n', b' '), 'loc_wrap(LOC_UNWRAP, rewrap) joins the breaks')
    check(I.loc_wrap(words, K.LOC_UNWRAP, True) == words, 'loc_wrap(LOC_UNWRAP, rewrap) keeps a string without breaks')
    q = K.loc_plan('local/locals.bin_002', tb, None)
    check(q is not None, 'loc_plan gives an entry')
    if q is None: sys.exit(1)
    rows = {r[0]: r[1:] for r in q['ids']}
    check(rows.get(2) == ['pack11.000', 2, K.LOC_UNWRAP, True], 'id 2: pack11 row with LOC_UNWRAP')
    check(rows.get(3, [None])[0] == 'pack1.000', 'id 3: from the optional pack1')
    check(rows.get(4) == [I.LOC_SIGN, 0x1810, 0, False] and I.LOC_SIGN not in q['packs'], 'id 4: a button picture, named by its number')
    odd = dict(q, ids=[[4, I.LOC_SIGN, 0x41, 0, False]])
    check(I.loc_build(dict(loc=odd), K.ARC)[0] is None, 'a number that is no button picture is refused')
    b, why = I.loc_build(dict(loc=q), K.ARC)
    check(b == tb, 'loc_build gives the baseline byte for byte (%s)' % why)
    fb, why = I.loc_build(dict(loc=q), {k: v for k, v in K.ARC.items() if k != 'pack1.000'}, skip={'pack1.000'})
    check(fb is not None, 'fallback without pack1 builds (#161: optional rows skipped in ids too) (%s)' % why)
    if fb is not None:
        fs, bs = I.loc_parse(fb, 'le')[1], I.loc_parse(tb, 'le')[1]
        check([i for i in range(len(bs)) if fs[i] != bs[i]] == [3], 'fallback differs from the baseline in id 3 only')
        check(fs[3] == pc[3], 'id 3 keeps the PC string in the fallback')
    print('%d checks failed' % len(fails) if fails else 'all checks passed')
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
