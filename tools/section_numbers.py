"""section_numbers.py - the numbers of the PC for sections, Symbols, texts and shader libraries of the Xbox DLC (docs/data/section_numbers.json).

The PC game numbers its sections and Symbols in another order than the Xbox game, and the port gave new sections free numbers. The
rules class Rules knows what follows without a table; Numbers adds the table (made by tools/release/section_numbers_build.py):
  numbers     per section type runs [first Xbox number, shift]: from there on PC number = Xbox number + shift
  symbols     the same for the Symbols up to 16348 (above them the shift is 480 for all: docs/data/dlc_symbol_shift.json)
  texts, units, objects  the same for the numbers of texts (strings of local/locals.bin), units (unitlist.txt) and objects
              (objectlist.txt)
  references  [section type, Xbox section, offset, PC number]: a field that names another section than the runs say
  places      [Xbox script, offset, PC offset]: a function or prototype the PC game has at another place in its version of the script,
              where the names do not tell (tools/pc_layout.py new_places)
  libraries   [library, PC library, version]: a shader library the port made, the PC library whose place it takes, its version
  versions    [section type, PC number, version by the rule, version]: where tools/pc_layout.py would write another version
Only numbers of sections, no content of one. usage: python -I tools/section_numbers.py [type number]
"""
import bisect
import hashlib
import json
import os
import sys

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'docs', 'data', 'section_numbers.json')
SYMBOL_MAX, SYMBOL_SHIFT = 16348, 480
KEYS = ('numbers', 'symbols', 'texts', 'units', 'objects', 'references', 'places', 'libraries', 'versions')


class Rules:
    """the numbers without the table: a section keeps its Xbox number, unless it is a PC section the file names (found = {(type,
    Xbox number): PC number})"""
    md5 = None

    def __init__(self, found=None): self.found = found or {}

    def number(self, typ, old): return self.found.get((typ, old), old)

    def reference(self, typ, sid, offset, target, old): return self.number(target, old)

    def symbol(self, old): return old + SYMBOL_SHIFT if SYMBOL_MAX < old < 0xffff - SYMBOL_SHIFT else old

    def text(self, old): return old

    unit = object = text

    def places(self, script):
        """{offset in this Xbox script: offset in the PC's version of it}"""
        return {}

    def behind(self, library):
        """(PC library, 0, 0), or for one the port made (the PC library it stands behind, 1, its version)"""
        return library, 0, 0

    def version(self, typ, sid, version): return version


def shifted(runs, old):
    """old number through the runs ([first numbers], [shifts])"""
    k = bisect.bisect_right(runs[0], old) - 1
    return old + runs[1][k] if k >= 0 else old


def md5_of(table):
    return hashlib.md5(json.dumps([table[k] for k in KEYS], sort_keys=True, separators=(',', ':')).encode('ascii')).hexdigest()


class Numbers(Rules):
    """the rules with the table of one file"""
    def __init__(self, path=PATH):
        with open(path, encoding='ascii') as f: t = json.load(f)
        self.md5 = md5_of(t); self.table = t
        if self.md5 != t['md5']: raise ValueError('%s is damaged' % os.path.basename(path))
        self.runs = {int(k): tuple(zip(*v)) for k, v in t['numbers'].items()}; self.symbols = tuple(zip(*t['symbols']))
        self.texts, self.units, self.objects = (tuple(zip(*t[k])) or ((), ()) for k in ('texts', 'units', 'objects'))
        self.fields = {tuple(r[:3]): r[3] for r in t['references']}; self.libraries = {a: (b, 1, v) for a, b, v in t['libraries']}
        self.versions = {tuple(r[:3]): r[3] for r in t['versions']}

    def number(self, typ, old): return shifted(self.runs[typ], old) if typ in self.runs else old

    def reference(self, typ, sid, offset, target, old):
        new = self.fields.get((typ, sid, offset))
        return self.number(target, old) if new is None else new

    def symbol(self, old): return super().symbol(old) if old > SYMBOL_MAX else shifted(self.symbols, old)

    def text(self, old): return shifted(self.texts, old)

    def unit(self, old): return shifted(self.units, old)

    def object(self, old): return shifted(self.objects, old)

    def places(self, script): return {a: b for s, a, b in self.table['places'] if s == script}

    def behind(self, library): return self.libraries.get(library, (library, 0, 0))

    def version(self, typ, sid, version): return self.versions.get((typ, sid, version), version)


def dump(table, path=PATH):
    """write the table, one line per 160 characters of rows"""
    def lines(rows):
        out, line = [], ''
        for r in (json.dumps(r, separators=(',', ':')) for r in rows):
            if len(line) + len(r) > 160: out.append(line); line = ''
            line += r + ','
        return '[\n%s]' % '\n'.join(out + [line]).rstrip(',')
    text = {k: lines(table[k]) for k in KEYS[1:]}
    text['numbers'] = '{\n%s}' % ',\n'.join('"%s":%s' % (t, lines(v)) for t, v in table['numbers'].items())
    what = 'numbers of sections, Symbols, texts and shader libraries on the PC; what a row means: tools/section_numbers.py; no game data'
    with open(path, 'w', encoding='ascii', newline='\n') as f:
        f.write('{"what":%s,\n"md5":"%s",\n%s}\n' % (json.dumps(what), md5_of(table), ',\n'.join('"%s":%s' % (k, text[k]) for k in KEYS)))


def main():
    numbers = Numbers()
    if len(sys.argv) == 3:
        typ, old = map(int, sys.argv[1:]); print('type %d: Xbox %d = PC %d' % (typ, old, numbers.number(typ, old))); return
    t = numbers.table; print('md5', numbers.md5, '-', os.path.getsize(PATH), 'bytes')
    for typ, runs in t['numbers'].items(): print('type %2s: %4d runs' % (typ, len(runs)))
    for k in KEYS[1:]: print('%-10s %4d rows' % (k, len(t[k])))


if __name__ == '__main__':
    main()
