"""section_orders.py - table of byte orders the rules of tools/field_types.py do not know (docs/data/section_orders.json).

One entry per Xbox section (type, id, words of 32 bits): runs (symbol, words). A symbol says which bytes of a word form one
number, nothing about its value: 0 = as the rule says, 1 = one u32, 2 = two u16, 3 = bytes, 4 = two bytes and a u16, 5 = a u16
and two bytes, 6 = the first u16 in both halves (the port fills up some lists of u16 with their last one, the Xbox with 0). No game data. Made by tools/release/section_orders_build.py.
  python -I tools/section_orders.py            what the table holds
  python -I tools/section_orders.py 7 20122    the runs of one section (type, id)
"""
import base64
import hashlib
import json
import lzma
import os
import sys

import numpy as np

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'docs', 'data', 'section_orders.json')
SYMBOLS = ('rule', 'u32', 'u16 u16', 'bytes', 'u8 u8 u16', 'u16 u8 u8', 'first u16 twice')
FILTERS = [dict(id=lzma.FILTER_LZMA2, preset=9 | lzma.PRESET_EXTREME, lc=0, lp=0, pb=0)]
WHAT = ('byte orders of Xbox DRM sections the format rules do not know: per section (type, id, words) runs of (symbol, words); '
        'symbols ' + ', '.join('%d = %s' % x for x in enumerate(SYMBOLS)) + '; no game data')


def varints(values):
    """numbers as bytes, 7 bits each, low bits first; bit 7 = more follows"""
    out = bytearray()
    for v in values:
        while v > 127: out.append(v & 127 | 128); v >>= 7
        out.append(v)
    return bytes(out)


def numbers(data):
    """the numbers of varints() as an int64 array"""
    if not data: return np.zeros(0, np.int64)
    b = np.frombuffer(data, np.uint8); last = np.flatnonzero(b < 128)
    if b[-1] > 127: raise ValueError('section_orders: cut off in a number')
    first = np.concatenate([[0], last[:-1] + 1]).astype(np.int64)
    place = np.arange(len(b)) - np.repeat(first, last - first + 1)
    return np.add.reduceat((b & 127).astype(np.int64) << (7 * place), first)


def pack(entries):
    """{(type, id, words): [(symbol, words)]} -> the columns, each as one block of bytes"""
    keys = sorted(entries, key=lambda k: (k[0], k[2], k[1])); runs = [entries[k] for k in keys]
    return [bytes(k[0] for k in keys), varints(k[1] for k in keys), varints(k[2] for k in keys), varints(map(len, runs)),
            bytes(s for r in runs for s, n in r), varints(n for r in runs for s, n in r)]


def unpack(columns):
    """{(type, id, words): (symbols, lengths)} from the blocks of pack()"""
    types, symbols = (np.frombuffer(columns[k], np.uint8) for k in (0, 4))
    ids, words, count, lengths = (numbers(columns[k]) for k in (1, 2, 3, 5))
    end = np.cumsum(count)
    if not len(types) == len(ids) == len(words) == len(count) or len(symbols) != len(lengths) or (len(end) and end[-1] != len(symbols)):
        raise ValueError('section_orders: columns of different length')
    return {(int(t), int(i), int(w)): (symbols[e - n:e], lengths[e - n:e]) for t, i, w, n, e in zip(types, ids, words, count, end)}


def dump(entries, path=PATH):
    """write the table; returns its JSON object without the data"""
    blocks = pack(entries); raw = b''.join(blocks)
    head = dict(what=WHAT, sections=len(entries), runs=len(blocks[4]), columns=[len(b) for b in blocks], md5=hashlib.md5(raw).hexdigest())
    text = base64.b64encode(lzma.compress(raw, format=lzma.FORMAT_RAW, filters=FILTERS)).decode()
    lines = [text[k:k + 160] for k in range(0, len(text), 160)]
    with open(path, 'w', encoding='ascii', newline='\n') as f: json.dump(dict(head, data=lines), f, indent=0); f.write('\n')
    return head


class Orders:
    """the table of one file: classes(type, id, words) = symbol of every word, or None"""
    def __init__(self, path=PATH):
        with open(path, encoding='ascii') as f: d = json.load(f)
        raw = lzma.decompress(base64.b64decode(''.join(d['data'])), format=lzma.FORMAT_RAW, filters=FILTERS)
        self.md5 = hashlib.md5(raw).hexdigest(); self.head = {k: v for k, v in d.items() if k != 'data'}
        if self.md5 != d['md5'] or len(raw) != sum(d['columns']): raise ValueError('%s is damaged' % os.path.basename(path))
        cut = np.cumsum([0] + d['columns']); self.rows = unpack([raw[a:b] for a, b in zip(cut, cut[1:])])

    def classes(self, typ, sid, words):
        row = self.rows.get((typ, sid, words))
        if row is None: return None
        out = np.repeat(row[0], row[1])
        if len(out) != words: raise ValueError('section_orders: %d words for a section of %d' % (len(out), words))
        return out


def main():
    table = Orders()
    if len(sys.argv) == 3:
        for (typ, sid, words), (symbols, lengths) in table.rows.items():
            if (typ, sid) == tuple(map(int, sys.argv[1:])):
                print('type %d id %d, %d words:' % (typ, sid, words), ', '.join('%d x %s' % (n, SYMBOLS[s]) for s, n in zip(symbols, lengths)))
        return
    print(table.head['what']); print('md5', table.md5, '-', table.head['sections'], 'sections,', table.head['runs'], 'runs')
    for typ in sorted({k[0] for k in table.rows}):
        rows = [v for k, v in table.rows.items() if k[0] == typ]
        told = np.sum([np.bincount(s, n, len(SYMBOLS)) for s, n in rows], axis=0).astype(int)
        print('type %2d: %5d sections, %7d runs, words %s' % (typ, len(rows), sum(len(s) for s, n in rows), dict(zip(SYMBOLS, told.tolist()))))


if __name__ == '__main__':
    main()
