"""section_fixes.py - what the port changed in single words of the Xbox DLC sections (docs/data/section_fixes.json).

The rules of tools/pc_layout.py and the tables of byte orders and numbers give nearly all of a finished section. This table is the
rest that is the same in every file with the section, one line per section and kind. A section is (type, number on the Xbox, bytes of
the finished one). Made by tools/release/section_fixes_build.py.
  names   [type, number, bytes, kind, offset, offset ...]: words that hold a number no relocation entry and no rule tells. The table does
          not hold the number, the installer makes it from the Xbox word. Kind = section type of the number (6 = a Wave, 7 = a data
          table ...), 'u' = a unit, 'o' = an object (both: the first u16), 0 = no number, the converted word stays, '=1' .. '=6' = the
          Xbox word in this byte order (tools/section_orders.py)
  moved   [type, number, bytes, byte order, offset, place, offset, place ...]: words the Xbox section holds at another place (the shader of the PC
          reads its parameters in another order); the table has only the place. Byte order as in tools/section_orders.py
  values  [type, number, bytes, meaning, offset, value, offset, value ...]: words with a value the port worked out itself (its own
          correction, a slot of a PC shader, a size on the PC)
No value that stands in a file of the Xbox or PC game at this place. usage: python -I tools/section_fixes.py [type number]
"""
import hashlib
import json
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import typed_swap

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'docs', 'data', 'section_fixes.json')
KEYS = ('names', 'moved', 'values')
WHAT = 'words of Xbox DLC sections the port changed; what a row means: tools/section_fixes.py; no game data'


def md5_of(table):
    return hashlib.md5(json.dumps([table[k] for k in KEYS], separators=(',', ':')).encode('ascii')).hexdigest()


def named(kind, word, numbers):
    """the converted word (u32) with the PC number of what it names"""
    if kind == 'u': return word & 0xffff0000 | numbers.unit(word & 0xffff)
    if kind == 'o': return word & 0xffff0000 | numbers.object(word & 0xffff)
    return numbers.number(kind, word) if kind else word


def ordered(kind, xbox, offset):
    """the Xbox word at offset as '=n' says, u32"""
    form = typed_swap.word_forms(xbox[offset:offset + 4])[int(kind[1:])]
    return int(np.ascontiguousarray(form).view('<u4')[0, 0])


class Fixes:
    """the table of one file"""
    def __init__(self, path=PATH):
        with open(path, encoding='ascii') as f: self.table = json.load(f)
        self.md5 = md5_of(self.table); self.rows = {}
        if self.md5 != self.table['md5']: raise ValueError('%s is damaged' % os.path.basename(path))
        for k in KEYS:
            for typ, number, size, kind, *rest in self.table[k]: self.rows.setdefault((typ, number, size), []).append((k, kind, rest))

    def apply(self, typ, number, data, converted, xbox, numbers):
        """the finished section data (number: on the Xbox) with its words set right; converted: the section in PC byte order before any
        number was changed, xbox: its Xbox bytes"""
        rows = self.rows.get((typ, number, len(data)))
        if not rows: return data
        out = bytearray(data)
        for what, kind, rest in rows:
            for o, value in zip(rest[::2], rest[1::2]) if what != 'names' else ((o, None) for o in rest):
                if what == 'moved': value = ordered('=%d' % kind, xbox, value)
                elif value is None and isinstance(kind, str) and kind[0] == '=': value = ordered(kind, xbox, o)
                elif value is None: value = named(kind, struct.unpack_from('<I', converted, o)[0], numbers)
                struct.pack_into('<I', out, o, value)
        return bytes(out)


def dump(table, path=PATH):
    """write the table, one row per line"""
    with open(path, 'w', encoding='ascii', newline='\n') as f:
        f.write('{"what":%s,\n"md5":"%s"' % (json.dumps(WHAT), md5_of(table)))
        for k in KEYS: f.write(',\n"%s":[\n%s]' % (k, ',\n'.join(json.dumps(r, separators=(',', ':')) for r in table[k])))
        f.write('}\n')


def main():
    fixes = Fixes(); t = fixes.table
    if len(sys.argv) == 3:
        for (typ, number, size), rows in fixes.rows.items():
            if (typ, number) == tuple(map(int, sys.argv[1:])):
                for what, kind, rest in rows: print('type %d number %d, %d bytes: %s %s %s' % (typ, number, size, what, kind, rest))
        return
    print('md5', fixes.md5, '-', os.path.getsize(PATH), 'bytes')
    for k, step in (('names', 1), ('moved', 2), ('values', 2)):
        count = {}
        for typ, number, size, kind, *rest in t[k]: count[str(kind)] = count.get(str(kind), 0) + len(rest) // step
        print('%-7s %4d rows, words' % (k, len(t[k])), count)


if __name__ == '__main__':
    main()
