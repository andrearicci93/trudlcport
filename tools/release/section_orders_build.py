"""section_orders_build.py - make docs/data/section_orders.json: the byte orders of Xbox sections the rules do not know.

Every data table, script, material, general section and collision mesh of a DLC DRM in the build is put next to the Xbox section
it was made from, the one with the same place (tools/pc_layout.py). Per 32-bit word: how many bytes differ with the rules
(tools/typed_swap.py with field_types.py) and with each of the six byte orders. Where a byte order is nearer than the rule it
goes into the table, as runs. Values the port changed (ids, corrections) are not in it: they stay for the patch. Sections the
player's PC archives hold are left out (the kit copies those). Reads the build and the Xbox files, writes only the table.
usage: python -I section_orders_build.py --baseline BUILD --sources SOURCES.json --pc PC_FOLDER --dlc XBOX_FOLDER [--jobs N]
       [--out FILE] [--index FOLDER] [--only a.drm,b.drm] [--stats]
--index: folder for the PC-copy index (large, made from game files: not in the repository); --stats: only count, write nothing
"""
import argparse
import collections
import hashlib
import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..'), os.path.join(HERE, '..', '..', 'scripts')]
import build_patches_kit as K
import drm_reloc as R
import field_types as F
import install_dlc as I
import parallel
import pc_layout as L
import script_conv
import section_orders as SO
import typed_swap as TS

TYPES = (0, 7, 8, 10, 13)
WINDOW = 6                                    # words that must agree to line up two sections of different size
GAIN = 2                                      # bytes of all files a changed value must save to get an entry of its own


def word_sets(data):
    """per word a number that is the same for every order of its bytes"""
    return np.sort(np.frombuffer(data[:len(data) // 4 * 4], np.uint8).reshape(-1, 4), axis=1).copy().view('<u4').ravel()


def line_up(a, b):
    """for every word of b (word_sets) the index of its word in a, -1 = none: stretches between windows found once in both"""
    out = np.full(len(b), -1, np.int64)
    if min(len(a), len(b)) < WINDOW: return out

    def windows(v): return [w.tobytes() for w in np.lib.stride_tricks.sliding_window_view(v, WINDOW)]
    count = collections.Counter(windows(a)); place = {w: i for i, w in enumerate(windows(a)) if count[w] == 1}
    wb = windows(b); count = collections.Counter(wb)
    marks = [(j, place[w] - j) for j, w in enumerate(wb) if count[w] == 1 and w in place]
    if not marks: return out
    at = np.array([j for j, s in marks]); shift = np.array([s for j, s in marks])
    j = np.arange(len(b)); i = j + shift[np.clip(np.searchsorted(at, j, side='right') - 1, 0, None)]
    good = (i >= 0) & (i < len(a)); out[good] = i[good]
    return out


def wider(x, wide, words):
    """for every word of a finished section of that many words the index of its word in the Xbox section x whose record list the port
    made wider (pc_layout.Widened), -1 = put in"""
    out = np.full(words, -1, np.int64); at = np.arange(len(x) // 4); at = at[(4 * at < wide.start + 36 * wide.count) | (4 * at >= wide.stop)]
    out[[wide.get(4 * w) // 4 for w in at.tolist()]] = at
    return out


def words_from(x, rel, data):
    """for every word of the finished section data the index of its word in the Xbox section x it was made from; None: another content"""
    a, b = word_sets(x), word_sets(data); wide = L.widened(x, rel); ways = []
    if len(a) == len(b): ways.append(np.arange(len(b)))
    if wide and len(b) == len(a) + (wide.end - wide.stop) // 4: ways.append(wider(x, wide, len(b)))
    if not ways and 0.5 < len(a) / max(len(b), 1) < 2: ways.append(line_up(a, b))
    found = [(int((a[at[at >= 0]] == b[at >= 0]).sum()), -k) for k, at in enumerate(ways)]
    return ways[-max(found)[1]] if found and 2 * max(found)[0] >= len(b) else None


def costs(x, ruled, data, at):
    """[words of x, 7]: bytes that differ from the finished section, by the rules and by each byte order (section_orders); at:
    words_from(), None = word by word"""
    def split(b): return np.frombuffer(b[:len(b) // 4 * 4], np.uint8).reshape(-1, 4)
    forms = [split(ruled)] + [v for k, v in sorted(TS.word_forms(x).items())]; new = split(data)
    out = np.zeros((len(forms[0]), len(forms)), np.int32); j = np.flatnonzero(at >= 0) if at is not None else np.arange(len(new))
    i = at[j] if at is not None else j
    for k, form in enumerate(forms): np.add.at(out[:, k], i, (form[i] != new[j]).sum(1))
    return out


def fixed_words(typ, data, rel):
    """words the table has nothing to say about: pointers, ids, the Symbols of a script (their value is another one on the PC) and
    the name streams of a unit"""
    named = [o for o, _ in F.symbol_fields(script_conv.walk(data, rel))] if typ == L.SCRIPT else []
    out = [o // 4 for o in (*rel.pointer_offsets(), *rel.id_offsets(), *named) if o // 4 < len(data) // 4]
    for t, pc in TS.name_streams(data) if typ == 0 else (): out += range(t // 4, min((t + len(pc) + 3) // 4, len(data) // 4))
    return out


def one(job):
    """{(type, id, words): costs} of one DRM"""
    row, base, dirs, index = job
    with open(os.path.join(base, 'mods', row['rel']), 'rb') as f: new = f.read()
    if new[:4] != b'CDRM': return row['rel'], {}, {}
    old = I.drm_parts(I.cdrm_decode(K.entry_bytes(row['source'], dirs), 'be'), 'be')[1]
    ruled = TS.convert(old, I.SWAP_SKIP, I.swap_guess, F.classes); idx = K.pc_index(index)
    out = {}; count = collections.Counter(); keep = [i for i, p in enumerate(old) if p[0] != L.SHADERS]
    made = I.drm_parts(I.cdrm_decode(new, 'le'), 'le')[1]; places = L.same_places([old[i][0] for i in keep], [p[0] for p in made])
    if places is None: raise RuntimeError('%s: not in the order of the Xbox DRM' % row['rel'])
    for i, (typ, sid, _, data) in zip(keep, [made[k] for k in places]):
        x = old[i][3]
        if typ not in TYPES or min(len(data), len(x)) < 4: continue
        if idx.exact(hashlib.md5(data).digest()): count['copy of the PC game'] += 1; continue
        rel = R.parse(old[i][2], 'be'); at = words_from(x, rel, data)
        if at is None: count['another content'] += 1; continue
        count['same size' if len(x) == len(data) else 'other size'] += 1
        c = costs(x, ruled[i], data, at); c[fixed_words(typ, x, rel)] = 0
        key = (typ, old[i][1], len(x) // 4)
        out[key] = out[key] + c if key in out else c
    return row['rel'], out, dict(count)


def runs(cost):
    """[(symbol, words)] from the costs of one section; a symbol lasts as long as it is as good as any"""
    low = cost.min(1); ok = cost <= low[:, None]
    ok[:, 0] |= cost[:, 0] - low < np.where(low > 0, GAIN, 1)          # a changed value: only when it is worth an entry
    ok |= (cost.max(1) == low)[:, None]
    n = len(ok); ends = []; out = []; p = 0; symbols = range(ok.shape[1])
    for s in symbols: ends.append(np.append(np.flatnonzero(~ok[:, s]), n))
    at = [0] * len(symbols)
    while p < n:
        for s in symbols:
            while ends[s][at[s]] < p: at[s] += 1
        s = max(symbols, key=lambda q: ends[q][at[q]])               # the first of equals: the rule before any order
        out.append((s, int(ends[s][at[s]]) - p)); p = int(ends[s][at[s]])
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    for k in ('--baseline', '--sources', '--pc', '--dlc', '--index'): ap.add_argument(k, required=True)
    ap.add_argument('--jobs', type=int, default=4); ap.add_argument('--out', default=SO.PATH); ap.add_argument('--only')
    ap.add_argument('--stats', action='store_true'); ap.add_argument('--list', type=int, default=0, help='name the N sections with most wrong bytes')
    a = ap.parse_args(); t0 = time.time(); index = K.PCC.index(a.pc, a.index)
    with open(a.sources, encoding='utf-8') as f: rows = json.load(f)['rows']
    rows = [r for r in rows if r['rel'].lower().endswith('.drm') and r['source'] and r['source']['kind'] == 'xbox'
            and (not a.only or r['rel'] in a.only.split(','))]
    jobs = [(r, a.baseline, (a.pc, a.dlc), index) for r in sorted(rows, key=lambda r: -r['size'])]
    total, seen = {}, collections.Counter()
    for rel, found, count in parallel.run(one, jobs, a.jobs):
        seen.update(count)
        for key, c in found.items(): total[key] = total[key] + c if key in total else c
    table, told = {}, collections.defaultdict(collections.Counter)
    for key, c in total.items():
        r = runs(c); t = told[key[0]]; t['sections'] += 1; t['words'] += len(c)
        t['bytes wrong by the rules'] += int(c[:, 0].sum())
        sym = np.repeat([s for s, n in r], [n for s, n in r]); t['with the table'] += int(c[np.arange(len(c)), sym].sum())
        if any(s for s, n in r): table[key] = r; t['in the table'] += 1
    for typ, t in sorted(told.items()): print('type %2d' % typ, dict(t))
    print(len(rows), 'DRMs,', dict(seen), '%.0f s' % (time.time() - t0))
    for key in sorted(total, key=lambda k: -int(total[k][:, 0].sum()))[:a.list]:
        c = total[key]; print('  type %d id %d, %d words: %d bytes wrong by the rules, %d with every word in its best order, %d runs' % (
            *key, c[:, 0].sum(), c.min(1).sum(), len(table.get(key, ()))))
    if a.stats: return
    head = SO.dump(table, a.out)
    print('%d sections, %d runs, %d bytes, md5 %s -> %s' % (head['sections'], head['runs'], os.path.getsize(a.out), head['md5'], a.out))


if __name__ == '__main__':
    main()
