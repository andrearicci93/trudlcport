"""install_plan_build.py - make the build plan docs/data/install_plan/ (tools/install_plan.py) from a kit: the one step between a new kit and
an installer that needs none.

Everything the manifest of the kit says is taken over (places, md5, numbers, recipes) but for statistics and names of patches. The
patches are not: every file is made once as the installer makes it, and what a patch still corrects is written down word by word as one of
  taken   the word stands in a file of the player, so only its place goes into the plan: at the same place of the PC game's section with
          that number, at the same place of the Xbox section in another byte order, or (a word that is no small number) anywhere in the
          Xbox or PC sections with that number or, with its neighbours, in the file or in the title update's file of that name, or at the
          same place of a PC section with another number that is nearly the same (a material the port made from one of the PC game)
  own     what is left: numbers, sizes, places and values the port worked out itself. Pointer tables and the section table are always
          own: they say where things are, not what they are
Then the plan is applied and must give the md5 of the finished file. What looks like a decimal number or a text among the own words is
listed (--list shows all): the plan must hold no part of the game. The kit has to be made with the tables of this repository.
usage: python -I install_plan_build.py --kit KIT --pc PC_FOLDER --dlc XBOX_FOLDER --xbox-tu FILE --index FOLDER [--jobs N] [--out FOLDER]
       [--list] [--update [--drop FILE,FILE]]
--update: the kit holds only some files: they replace theirs in the plan that is there, all others stay as they are. Stops when the kit
was made with other tables or other game files than this plan
--index: folder for the PC-copy index (large, made from game files: not in the repository)
"""
import argparse
import bisect
import collections
import json
import os
import struct
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..'), os.path.join(HERE, '..', '..', 'scripts')]
import build_patches_kit as K
import install_dlc as I
import install_plan as P
import parallel
import section_numbers
import typed_swap

TYPES = {0: 'general', 2: 'animation', 5: 'texture', 6: 'Wave', 7: 'data table', 8: 'script', 9: 'shader library', 10: 'material', 11: 'object',
         12: 'mesh', 13: 'collision mesh'}
UNNUMBERED = (0, 13)                          # sections whose number is always 0: another one at the same place says nothing
SMALL = 1 << 16                               # a word below this is not looked for elsewhere
TWINS = (7, 8, 10)                            # data table, script, material: sections that may be made from a PC section with another number
TWIN = 0.75                                   # part of the words such a section has in common with it
RUN = 3                                       # words in a row that must agree when they are looked for in a whole file
UPDATE = 'TitleUpdate.000'
DROPPED = ('patch', 'shdr_stats', 'loc_exact', *P.PACKED)
Part = collections.namedtuple('Part', 'start end name typ sid table')      # table: it says where things are (section table, pointers)


def finished_parts(new, packed):
    """the parts of a finished file in their order"""
    if not packed: return [Part(0, len(new), 'file', None, 0, False)]
    head, spans = I.drm_part_spans(new); rows = I.pc_layout().table(new, 'le'); out = [Part(0, head, 'section table', None, 0, True)]
    for (table, data), row in zip(spans, rows):
        name = '%s %d' % (TYPES.get(row[1], 'type %d' % row[1]), row[6])
        out += [Part(*table, name + ', pointers', row[1], row[6], True), Part(*data, name, row[1], row[6], False)]
    return [p for p in out if p.end > p.start]


def patched(old, path):
    """(finished file, [[place in old or -1, bytes], ...]) of a kit patch; the pieces without its corrections"""
    import bsdiff4.format
    with open(path, 'rb') as f: control, _, _ = bsdiff4.format.read_patch(f)
    sign = lambda v: -(v & (1 << 63) - 1) if v >> 63 else v
    if not isinstance(control, list): control = [tuple(map(sign, q)) for q in struct.iter_unpack('<3Q', control)]
    with open(path, 'rb') as f: new = K.bsdiff4.patch(old, f.read())
    pieces, at = [], 0

    def add(place, n):
        if n <= 0: return
        if pieces and (place == -1 == pieces[-1][0] or place >= 0 and pieces[-1][0] >= 0 and sum(pieces[-1]) == place): pieces[-1][1] += n
        else: pieces.append([place, n])
    for n, more, seek in control:
        before, inside = min(max(-at, 0), n), max(0, min(at + n, len(old)) - max(at, 0))
        add(-1, before); add(max(at, 0), inside); add(-1, n - before - inside); add(-1, more); at += n + seek
    if sum(n for _, n in pieces) != len(new): raise ValueError('the patch %s was not understood' % path)
    return new, pieces


class Sources:
    """where the words of one file may be taken from; bytes: {name of a source as install_plan.apply() knows it: bytes}"""
    def __init__(self, e, arcs, old, raw, index):
        self.arcs, self.index, self.kept, self.extra, self.numbers = arcs, index, {}, [], section_numbers.Numbers(); self.xbox = {}
        self.bytes = dict(old=old, file=raw, pc=b'', update=b''); self.update = None
        if e['mode'] == 'cdrm' and e['source']['kind'] == 'xbox': self.see_xbox(raw)
        if e['source']['kind'] == 'pc' and 'xdrm' not in e['aux']: self.see_update(e)

    def see_xbox(self, raw):
        """{(type, PC number): [(where the section begins, its bytes)]} of the Xbox file"""
        head, parts = I.drm_parts(raw, 'be'); at = len(head)
        for typ, sid, table, data in parts:
            self.xbox.setdefault((typ, self.numbers.number(typ, sid)), []).append((at + len(table), data)); at += len(table) + len(data)

    def see_update(self, e):
        """the file of the title update a file of the PC game was completed from, when it has one of that name"""
        place = dict(archive=UPDATE, name='xenon-w\\' + e['rel'].replace('/', '\\'), spec=0xffffffff)
        b = self.arcs[UPDATE].read(place['name'], place['spec']) if UPDATE in self.arcs else None
        if b is not None: self.update = dict(place, md5=I.md5(b)); self.bytes['update'] = I.cdrm_decode(b, 'be') if b[:4] == b'CDRM' else b

    def pc_sections(self, part):
        """[(bytes, place)] of the PC sections with the type and number of a finished part, each content once"""
        if part.typ is None or part.typ in UNNUMBERED: return []
        out = {}
        for place in self.index.near('r' if part.table else 'd', part.typ, part.sid):
            if place[6] in out: continue
            if place[6] not in self.kept:
                raw = I.LazyCdrm(self.arcs[place[0]].read_hash(*place[1:3], lazy=True))
                self.kept[place[6]] = raw[slice(*I.drm_part_spans(raw)[1][place[4]][0 if part.table else 1])]
            out[place[6]] = self.kept[place[6]], place
        return list(out.values())

    def twins(self, part, data):
        """[(bytes, place)] of the PC sections with the type and size of a finished part and most of its words, the nearest first"""
        if part.table or part.typ not in TWINS or len(data) % 4: return []
        words = np.frombuffer(data, '<u4'); found = {}
        for place in self.index.size('d', part.typ, len(data)):
            if place[6] in found: continue
            raw = I.LazyCdrm(self.arcs[place[0]].read_hash(*place[1:3], lazy=True)); there = raw[slice(*I.drm_part_spans(raw)[1][place[4]][1])]
            found[place[6]] = int((np.frombuffer(there, '<u4') == words).sum()), there, place
        near = sorted((q for q in found.values() if q[0] >= TWIN * len(words)), key=lambda q: (-q[0], q[2]))
        return [(there, place) for _, there, place in near]

    def pc_source(self, data, place):
        """(source, where it begins) of a PC section: in old already, else it is read for the corrections"""
        at = self.bytes['old'].find(data)
        if at >= 0: return 'old', at
        at = 0
        for q, size in self.extra:
            if q == place: return 'pc', at
            at += size
        self.extra.append((place, len(data))); self.bytes['pc'] += data
        return 'pc', at

    def run(self, data, o):
        """(source, place, byte order) of the word at o with its neighbours in a whole file, None"""
        for a in range(max(0, o - 4 * RUN + 4), o + 1, 4):
            words = data[a:a + 4 * RUN]
            if len(words) < 4 * RUN or not any(words): continue
            for source, order in (('old', 0), ('file', typed_swap.S32), ('update', typed_swap.S32)):
                q = aligned(self.bytes[source], I.swap32(words) if order else words, 1)
                if q is not None: return source, q + o - a, order
        return None


def aligned(there, words, step=4):
    """the first place of these bytes in whole words, None"""
    q = there.find(words)
    while q >= 0 and q % step: q = there.find(words, q + 1)
    return q if q >= 0 else None


def u32(data, o): return struct.unpack_from('<I', data, o)[0]


def takes(part, data, wrong, src):
    """{offset: (source, place, byte order)} of the wrong words of a finished part that stand in a file of the player"""
    out = {}; word = lambda b, o: b[o:o + 4]; pc = src.pc_sections(part); xbox = src.xbox.get((part.typ, part.sid), ()) if not part.table else ()

    def left(): return [o for o in wrong if o not in out]
    for there, place in pc:                                # what the PC game has at this place
        hits = [o for o in left() if word(there, o) == word(data, o)]
        if hits: source, at = src.pc_source(there, place); out.update({o: (source, at + o, 0) for o in hits})
    for at, there in xbox:                                 # the word of the Xbox file at this place in another byte order
        for o in left() if len(there) == len(data) else ():
            order = next((k for k, form in sorted(typed_swap.word_forms(word(there, o)).items()) if form.tobytes() == word(data, o)), None)
            if order is not None: out[o] = 'file', at + o, order
    if part.table: return out
    for at, there in xbox:                                 # anywhere in the sections with that number
        turned = I.swap32(there)
        for o in left():
            q = aligned(turned, word(data, o)) if u32(data, o) >= SMALL else None
            if q is not None: out[o] = 'file', at + q, typed_swap.S32
    for there, place in pc:
        for o in left():
            q = aligned(there, word(data, o)) if u32(data, o) >= SMALL else None
            if q is not None: source, at = src.pc_source(there, place); out[o] = source, at + q, 0
    for o in left():                                       # with its neighbours in a whole file
        found = src.run(data, o) if u32(data, o) >= SMALL else None
        if found: out[o] = found
    big = [o for o in left() if u32(data, o) >= SMALL]
    for there, place in src.twins(part, data) if big else ():      # at this place of a PC section that is nearly the same
        hits = [o for o in big if o not in out and word(there, o) == word(data, o)]
        if hits: source, at = src.pc_source(there, place); out.update({o: (source, at + o, 0) for o in hits})
    return out


def runs(rows, step):
    """neighbouring words as one row [first offset, [values]]: step(row, next offset, next value) says whether a value goes on"""
    out = []
    for o, v in rows:
        if out and step(out[-1], o, v): out[-1][1].append(v)
        else: out.append([o, [v]])
    return out


def goes_on(row, o, v): return o == row[0] + 4 * len(row[1])


def taken_on(row, o, v):
    source, at, order = row[1][0]
    return goes_on(row, o, v) and v == (source, at + o - row[0], order)


def corrections(e, src, new, pieces):
    """the corrections of one file as in install_plan.apply(), and [(name of the part, offset, own word)]"""
    fix = dict(size=len(new)); old = src.bytes['old']; all_own = []; sections = []
    if pieces != [[0, len(new)]]: fix['copy'] = pieces
    plain = b''.join(old[at:at + n] if at >= 0 else bytes(n) for at, n in pieces)
    wrong = np.flatnonzero(np.frombuffer(plain, np.uint8) != np.frombuffer(new, np.uint8)).tolist()
    parts = finished_parts(new, e['mode'] == 'cdrm'); starts = [p.start for p in parts]; found = collections.defaultdict(set)
    for i in wrong:
        p = bisect.bisect_right(starts, i) - 1; found[p].add(min((i - starts[p]) & ~3, parts[p].end - parts[p].start - 4))   # the last word may begin anywhere
    for p, offsets in sorted(found.items()):
        part = parts[p]; data = new[part.start:part.end]; offsets = sorted(offsets); taken = takes(part, data, offsets, src)
        own = [(o, u32(data, o)) for o in offsets if o not in taken]; all_own += [(part.name, *q) for q in own]
        sections.append([part.name, part.start, [[o, *v] for o, v in runs(own, goes_on)],
                         [[o, v[0][0], v[0][1], len(v), v[0][2]] for o, v in runs(sorted(taken.items()), taken_on)]])
    if src.extra: fix['places'] = [dict(archive=q[0], hash=q[1], spec=q[2], parts=[list(q[3:])]) for q, _ in src.extra]
    if any(t[1] == 'update' for s in sections for t in s[3]): fix['update'] = src.update
    if sections: fix['sections'] = sections
    return fix, all_own


def one(job):
    """(name, corrections, own words) of a file of the kit"""
    e, kit, dirs, index = job; arcs = K.arcs(dirs); read = lambda q: arcs[q['archive']].read(q['name'], q['spec'])
    source = read(e['source']); pc = read(e['pc_also']) if e.get('pc_also') else None; pieces = I.Pieces(pc) if 'layout' in e['aux'] else None
    listed, why = I.pc_sections(e, arcs, pieces) if 'pcsec' in e['aux'] else (None, None); made = None
    if not why: made, why = I.conversions(e, arcs, source, pieces=pieces)
    if why: raise RuntimeError('%s: %s' % (e['rel'], why))
    old = I.build_old(e, source, pc, listed, made, pieces=pieces); new, copied = patched(old, os.path.join(kit, e['patch']))
    raw = I.cdrm_decode(source, 'be' if e['source']['kind'] == 'xbox' else 'le') if e['mode'] == 'cdrm' else source
    fix, own = corrections(e, Sources(e, arcs, old, raw, K.pc_index(index)), new, copied)
    again, why = I.corrected(dict(e, fix=fix), old, source, arcs); want = e['audio']['muted_md5'] if 'audio' in e['aux'] else e.get('raw_md5') or e['md5']
    if why or I.md5(old) != e['old_md5'] or I.md5(again) != want: raise RuntimeError('%s: the plan does not give the finished file %s' % (e['rel'], why or ''))
    return e['rel'], fix, own


def line(e, tables):
    """the line of files.json for a file of the kit; tables: {table: md5} all files must agree on"""
    out = {k: v for k, v in e.items() if k not in DROPPED and v is not None}; named = []
    for key, table in P.TABLES:
        if table not in out.get(key, {}): continue
        md5 = out[key][table]; out[key] = {k: v for k, v in out[key].items() if k != table}; named.append([key, table])
        if tables.setdefault(table, md5) != md5: raise ValueError('%s: made with another table of %s than the files before' % (e['rel'], table))
    for key, more in (('source', 'size'), ('pc_also', 'size'), ('img', 'exact')):
        if key in out: out[key] = {k: v for k, v in out[key].items() if k != more}
    return dict(out, tables=named) if named else out


def sound(q): return {k: v for k, v in q.items() if k not in ('stats', 'encoder')}


def kind_of(name, word):
    """what an own word looks like"""
    low, high = word & 0xffff, word >> 16; value, = struct.unpack('<f', struct.pack('<I', word))
    if name == 'section table' or name.endswith(', pointers'): return name.split(', ')[-1]
    if word < SMALL or word > 0xffff0000: return 'number'
    if all(65 <= b <= 122 for b in struct.pack('<I', word)) and low != high: return 'letters'
    if 1e-4 <= abs(value) <= 1e6 and high not in range(low - 64, low + 65): return 'decimal number'
    return 'pair of numbers or place'


def show(own, every):
    """what kinds of own words the plan holds, the ones that look like something of the game one by one"""
    own = [(kind_of(name, v), rel, name, o, v) for rel, name, o, v in own]; print('own words:', dict(collections.Counter(q[0] for q in own)))
    for kind, rel, name, o, v in own:
        if every or kind in ('letters', 'decimal number'): print('  %-16s %s, %s +%#x: %#010x (%g)' % (kind, rel, name, o, v, struct.unpack('<f', struct.pack('<I', v))[0]))


def updated(folder, head, tables, parts, drop=()):
    """(head, tables, parts) of the plan in folder with the files of a smaller kit in the place of theirs and without the files of drop"""
    old = P.read_part(folder, P.HEAD); P.load(folder); new = {e['rel'] for e in parts[P.FILES]}; merged = {}; gone = set(drop)      # load(): a whole plan, nothing damaged
    other = sorted(k for k, v in tables.items() if old['tables'].get(k, v) != v)
    if other: raise ValueError('the kit was made with another table than the plan: %s' % ', '.join(other))
    if old.get('archives') != head.get('archives'): raise ValueError('the plan was made with other game files')
    if not head.get('exe'): raise ValueError('the kit does not name tru.exe')
    wrong = sorted((gone & new) | (gone - {e['rel'] for e in P.read_part(folder, P.FILES)}))
    if wrong: raise ValueError('to leave out, but in the kit or not in the plan: %s' % ', '.join(wrong))
    new |= gone
    for name, value in parts.items():
        before = P.read_part(folder, name)
        if isinstance(value, list): merged[name] = sorted([e for e in before if e['rel'] not in new] + value, key=lambda e: e['rel'])
        else: merged[name] = dict(sorted({**{k: v for k, v in before.items() if k not in new}, **value}.items()))
    return head, dict(old['tables'], **tables), merged


AUTHORED = ('MD5.txt',)          # as in build_release_kit.py: a list of md5 the port wrote, copied into a kit as it is


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    for k in ('--kit', '--pc', '--dlc', '--xbox-tu', '--index'): ap.add_argument(k, required=True)
    ap.add_argument('--jobs', type=int, default=4); ap.add_argument('--out', default=P.PATH); ap.add_argument('--list', action='store_true')
    ap.add_argument('--update', action='store_true', help='the kit holds only some files: they replace theirs in the plan that is there')
    ap.add_argument('--drop', default='', help='with --update: files (a,b) the build no longer has, they leave the plan')
    a = ap.parse_args(); t0 = time.time(); os.environ['TRU_KIT_XBOX_TU'] = a.xbox_tu; index = K.PCC.index(a.pc, a.index)
    man = I.read_manifest(a.kit); tables, fixes, own = {}, {}, []
    notes = [e['rel'] for e in man['files'] if e['rel'] in AUTHORED and not e.get('source')]
    if notes: print('left out of the plan, a list the port wrote: %s' % ', '.join(notes))
    files = [e for e in man['files'] if e['rel'] not in notes]; man = dict(man, files=files)
    ready = ['tru.exe (a patch)'] * bool((man.get('exe') or {}).get('patch')) + [e['rel'] for e in files if not (e.get('source') and e.get('patch'))]
    if ready: sys.exit('No plan can be made from this kit, it holds something ready made: %s' % ', '.join(ready[:10]))
    head = dict(what='how the installer makes the DLC files from the files of the player; what the parts are: tools/install_plan.py', format=P.FORMAT)
    head.update({k: man[k] for k in ('build', 'exe', 'pc_original', 'lang_variants') if k in man}); listed = [line(e, tables) for e in files]
    head['archives'] = {n: I.contents_md5(q) for n, q in sorted(K.arcs((a.pc, a.dlc)).items())}
    for rel, fix, words in parallel.run(one, [(e, a.kit, (a.pc, a.dlc), index) for e in sorted(files, key=lambda e: -e['size'])], a.jobs):
        fixes[rel] = fix; own += [(rel, *q) for q in words]
    parts = {P.FILES: listed, P.FIXES: dict(sorted(fixes.items()))}
    for key, name in P.PACKED.items(): parts[name] = {e['rel']: sound(e[key]) if key == 'audio' else e[key] for e in files if e.get(key)}
    if a.update:
        try: head, tables, parts = updated(a.out, head, tables, parts, [n for n in a.drop.split(',') if n])
        except ValueError as e: sys.exit('The plan is not changed: %s' % e)
        print('%d files replaced in the plan' % len(files))
    P.dump(a.out, dict(head, tables=tables), parts); plan = P.load(a.out); counts = [P.count(e['fix']) for e in plan['files']]
    named = dict(plan, files=[e for e in plan['files'] if e['rel'] in fixes]) if a.update else plan
    if I.build_id(named) != I.build_id(man): sys.exit('The plan does not name the result of the kit')
    show(sorted(own), a.list)
    print('%d files, id %s, %.0f s -> %s, %d bytes: %d own words, %d words taken from the files of the player, %d files without either' % (
        len(plan['files']), I.build_id(plan)[:8], time.time() - t0, a.out, sum(os.path.getsize(os.path.join(a.out, n)) for n in (P.HEAD, *parts)),
        sum(c[0] for c in counts), sum(c[1] for c in counts), sum(not any(c) for c in counts)))


if __name__ == '__main__':
    main()
