# Self-test of the number table (tools/section_numbers.py, tools/release/section_numbers_build.py) on made-up numbers, no game data:
#  1. the builder: runs of the same shift, a field that does not follow them, a library of the port, another version;
#  2. the table written and read again gives those numbers, a damaged file is an error;
#  3. the installer: ids and Symbols of a section get the PC numbers, a kit made with another table is refused with a message;
#  4. the table of the repository can be read and says how big it is.
# usage: python -I tools/release/test_section_numbers.py   (exit 0 = all checks passed)
import collections
import json
import os
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..'), os.path.join(HERE, '..', '..', 'scripts')]
import drm_reloc as R
import install_dlc as I
import pc_layout as L
import section_numbers as SN
import section_numbers_build as SB

FAILS = []


def check(ok, what):
    print('%s %s' % ('ok  ' if ok else 'FAIL', what))
    if not ok: FAILS.append(what)


def refused(call):
    try: call()
    except ValueError as e: return str(e)
    return None


def made_up():
    """votes as SB.one() counts them"""
    c = collections.Counter; section = {(7, x, x + 40): 3 for x in range(100, 110)}; section.update({(7, 200, 200): 1, (7, 201, 9): 1, (7, 201, 500): 2, (5, 8, 8): 1})
    return dict(section=c(section), named=c({(5, 9, 10): 1, (7, 100, 1): 9}), symbol=c({(10, 12): 2, (11, 13): 1, (20, 20): 1, (20000, 20480): 5}),
                field=c({(10, 60, 40, (5, 9, 10)): 1, (10, 60, 44, (7, 100, 777)): 2}), library=c({(900, (30, 99)): 2}), text=c({(30, 52): 2, (31, 53): 1}),
                unit=c({(88, 89): 1, (12, 12): 1}), object=c({(40, 85): 2, (41, 86): 1, (50, 50): 1}), place=c({(63, 156, 184): 3, (63, 156, 156): 1}), version=c({(7, 140, 5, 6): 2, (7, 141, 5, 5): 1}))


def table(folder):
    t = SB.make(made_up()); path = os.path.join(folder, 'numbers.json'); SN.dump(t, path); n = SN.Numbers(path)
    check(t['numbers'] == {'5': [[9, 1]], '7': [[100, 40], [200, 0], [201, 299]]}, 'runs: one row per shift, the majority wins, a type without a change has none')
    check([n.number(7, x) for x in (99, 100, 109, 200, 201)] == [99, 140, 149, 200, 500] and n.number(12, 5) == 5, 'numbers read again')
    check([n.symbol(x) for x in (9, 10, 11, 20, 16349)] == [9, 12, 13, 20, 16829], 'Symbols: runs up to 16348, 480 above')
    check([n.text(31), n.unit(88), n.unit(12), n.object(41), n.object(50)] == [53, 89, 12, 86, 50], 'numbers of texts, units and objects')
    check(n.places(63) == {156: 184} and n.places(64) == {}, 'places in a script the PC has in another version')
    check(n.reference(10, 60, 44, 7, 100) == 777 and n.reference(10, 60, 40, 5, 9) == 10 and len(t['references']) == 1, 'a field that names another section')
    check(n.behind(900) == (30, 1, 99) and n.behind(31) == (31, 0, 0), 'a library of the port stands behind the PC one')
    check(n.version(7, 140, 5) == 6 and n.version(7, 141, 5) == 5 and len(t['versions']) == 1, 'versions: only where the rule is wrong')
    with open(path, encoding='ascii') as f: d = json.load(f)
    d['symbols'][0][1] += 1; bad = os.path.join(folder, 'bad.json')
    with open(bad, 'w', encoding='ascii') as f: json.dump(d, f)
    check(refused(lambda: SN.Numbers(bad)), 'a changed table is refused (%s)' % refused(lambda: SN.Numbers(bad)))
    return path, n


def installer(path, numbers):
    data = L.numbered(10, 60, struct.pack('<3I', 9, 0, 0xffffffff), R.Reloc(idref=[(5, 0), (5, 4), (5, 8)]), (), numbers)
    check(data == struct.pack('<3I', 10, 0, 0xffffffff), 'id fields: the PC number, 0 and -1 stay')
    check(L.numbered(8, 1, struct.pack('<4H', 10, 11, 10, 11), R.Reloc(), [(0, 'ab'), (4, 'b')], numbers) == struct.pack('<4H', 12, 13, 10, 13), 'Symbols: only the named halves')
    fields = [(0, 't'), (4, 'n'), (8, 'u'), (12, 'U'), (16, 'o'), (20, 'w')]
    data = L.numbered(8, 1, struct.pack('<6I', 30, 0, 88, 88, 7 << 16 | 40, 0), R.Reloc(), fields, numbers)
    check(data == struct.pack('<6I', 52, 1 << 16, 89, 89, 7 << 16 | 85, 0), 'fields with the number of a text, a unit, an object, a Wave')
    real = SN.PATH; SN.PATH = path; I._CONV.pop('numbers', None)
    try:
        n, why = I.section_numbers(dict(layout=dict(numbers=numbers.md5))); check(n is not None and n.number(7, 100) == 140, 'the table the kit names (%s)' % why)
        n, why = I.section_numbers(dict(layout=dict(numbers='1' * 32))); check(n is None and 'section_numbers.json' in why, 'a kit made with another table is refused: %s' % why)
        n, why = I.section_numbers(dict(layout={})); check(n.md5 is None, 'a kit made without the table does not use it')
    finally: SN.PATH = real; I._CONV.pop('numbers', None)


def shipped():
    if not os.path.isfile(SN.PATH): print('--   no docs/data/section_numbers.json here: kits are made without it'); return
    n = SN.Numbers(); size = os.path.getsize(SN.PATH); rows = {k: len(n.table[k]) for k in SN.KEYS[1:]}
    ordered = all(list(r[0]) == sorted(set(r[0])) for r in (*n.runs.values(), n.symbols))
    check(ordered and size < 60000, 'the table of the repository: %d bytes, %d runs of numbers, %s' % (size, sum(len(r[0]) for r in n.runs.values()), rows))


def main():
    with tempfile.TemporaryDirectory() as folder: installer(*table(folder))
    shipped()
    print('%d checks failed' % len(FAILS) if FAILS else 'all checks passed')
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
