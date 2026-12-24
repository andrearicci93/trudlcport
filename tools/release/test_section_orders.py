# Self-test of the byte order table (tools/section_orders.py, tools/release/section_orders_build.py) on made-up data, no game data:
#  1. numbers and tables of any size written and read again are the same; a damaged file or a wrong section size is an error;
#  2. the builder: runs keep the rule where it is right and take the nearest byte order elsewhere, a changed value alone gives no
#     entry; the words of a section with words put in or with a wider record list find their Xbox words;
#  3. the installer: rule + table give the PC bytes, a kit made with another table is refused with a message;
#  4. the table of the repository can be read, names no unknown byte order and says how big it is.
# usage: python -I tools/release/test_section_orders.py   (exit 0 = all checks passed)
import json
import os
import random
import struct
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..'), os.path.join(HERE, '..', '..', 'scripts')]
import drm_reloc as R
import install_dlc as I
import pc_layout as L
import section_orders as SO
import section_orders_build as SB

FAILS = []


def check(ok, what):
    print('%s %s' % ('ok  ' if ok else 'FAIL', what))
    if not ok: FAILS.append(what)


def refused(call):
    try: call()
    except ValueError as e: return str(e)
    return None


def numbers():
    rnd = random.Random(5); values = [0, 1, 127, 128, 16383, 16384, 1 << 40] + [rnd.randrange(1 << rnd.randrange(1, 40)) for _ in range(500)]
    check(SO.numbers(SO.varints(values)).tolist() == values and len(SO.numbers(b'')) == 0, '%d numbers written and read' % len(values))
    check(refused(lambda: SO.numbers(b'\x05\x80')), 'a number that is cut off is an error')


def table(folder):
    rnd = random.Random(7); entries = {}
    for k in range(60):
        r = [(rnd.randrange(len(SO.SYMBOLS)), rnd.randrange(1, 300)) for _ in range(rnd.randrange(1, 40))]
        entries[rnd.choice((0, 7, 8, 10)), 20000 + 7 * k, sum(n for s, n in r)] = r
    path = os.path.join(folder, 'orders.json'); head = SO.dump(entries, path); got = SO.Orders(path)
    same = {k: list(zip(s.tolist(), n.tolist())) for k, (s, n) in got.rows.items()} == entries
    check(same and got.md5 == head['md5'] and head['sections'] == 60, 'a table of 60 sections written and read')
    key = next(iter(entries)); want = [s for s, n in entries[key] for _ in range(n)]
    check(got.classes(*key).tolist() == want and got.classes(1, 2, 3) is None, 'one symbol per word; a section that is not in it: None')
    with open(path, encoding='ascii') as f: d = json.load(f)
    d['md5'] = '0' * 32
    with open(path, 'w', encoding='ascii') as f: json.dump(d, f)
    check(refused(lambda: SO.Orders(path)), 'a table with another md5 is damaged (%s)' % refused(lambda: SO.Orders(path)))


def builder():
    cost = np.full((12, 6), 4, np.int32); cost[:5, 0] = 0; cost[5:8, 2] = 0; cost[8:, 0] = 0; cost[9] = [3, 2, 4, 4, 4, 4]; cost[10] = 0
    check(SB.runs(cost) == [(0, 5), (2, 3), (0, 4)], 'runs: rule, two u16, rule; a changed value is no entry: %s' % SB.runs(cost))
    x = np.arange(1, 400, dtype='>u4') * 70001; old = x.tobytes(); new = x.astype('<u4').tobytes(); more = new[:400] + bytes(80) + new[400:]
    at = SB.line_up(SB.word_sets(old), SB.word_sets(more))
    check(at[:100].tolist() == list(range(100)) and at[120:].tolist() == list(range(100, 399)), 'words put in: the rest is lined up again')
    none = R.Reloc(); at = SB.words_from(old, none, more)
    check(SB.words_from(old, none, new).tolist() == list(range(399)) and at[99] == 99 and at[120] == 100 and SB.words_from(old, none, bytes(range(256)) * 6) is None,
          'words of a section of the same size, of a longer one, of one with another content')
    head = [0] * 13 + [4 << 16, 0x40, 0]; wide = struct.pack('>16I', *head) + b''.join(struct.pack('>9I', *range(900 * k + 7, 900 * k + 16)) for k in range(4)) + old
    rel = R.Reloc(internal=[(0x38, 0x40), (0x3c, 0xd0)]); at = SB.words_from(wide, rel, L.widened(wide, rel).data(I.swap32(wide)))
    check(at[:16].tolist() == list(range(16)) and at[16:27].tolist() == [*range(16, 25), -1, 25] and at[56:].tolist() == list(range(52, 451)), 'a section with a wider record list')
    x = struct.pack('>4H', 7, 0, 9, 9); cost = SB.costs(x, I.swap32(x), struct.pack('<4H', 7, 7, 9, 9), None)
    check(SB.runs(np.repeat(cost, [2, 0], 0)) == [(6, 2)], 'a u16 in both halves is a byte order of its own')


def installer(folder):
    data = struct.pack('>2I', 5, 0x00020003) + bytes([1, 2, 3, 4]) + struct.pack('>H', 0x3f80) + b'\1\2' + struct.pack('>I', 0x00123456)
    want = struct.pack('<I', 5) + struct.pack('<2H', 2, 3) + bytes([1, 2, 3, 4]) + struct.pack('<H', 0x3f80) + b'\1\2' + struct.pack('<I', 0x00123456)
    raw = struct.pack('>6i', 22, 0, 0, 0, 0, 1) + struct.pack('>iBBHIII', len(data), 7, 0, 0, 0, 4711, 0xffffffff) + data
    path = os.path.join(folder, 'one.json'); head = SO.dump({(7, 4711, 5): [(0, 2), (3, 1), (5, 1), (1, 1)]}, path); real = SO.PATH; SO.PATH = path
    try:
        I._CONV.pop('orders', None); entry = dict(aux=['fieldtyp'], rel='x.drm', fieldtyp=dict(orders=head['md5'])); b, why = I.conversions(entry, {}, raw)
        check(b is not None and b.endswith(want), 'rule and table together give the PC bytes (%s)' % why)
        plain = I.conversions(dict(aux=['fieldtyp'], rel='x.drm'), {}, raw)[0]
        check(len(plain) == len(b) and plain != b, 'a kit made without the table does not use it')
        entry['fieldtyp']['orders'] = '1' * 32; b, why = I.conversions(entry, {}, raw)
        check(b is None and 'section_orders.json' in why, 'a kit made with another table is refused: %s' % why)
    finally: SO.PATH = real; I._CONV.pop('orders', None)


def shipped():
    if not os.path.isfile(SO.PATH): print('--   no docs/data/section_orders.json here: kits are made without it'); return
    t = SO.Orders(); size = os.path.getsize(SO.PATH); bad = [k for k, (s, n) in t.rows.items() if s.max() >= len(SO.SYMBOLS) or n.sum() != k[2]]
    check(not bad and size < 200000, 'the table of the repository: %d sections, %d runs, %d bytes' % (len(t.rows), t.head['runs'], size))


def main():
    numbers(); builder()
    with tempfile.TemporaryDirectory() as folder: table(folder); installer(folder)
    shipped()
    print('%d checks failed' % len(FAILS) if FAILS else 'all checks passed')
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
