"""install_plan.py - the build plan of the installer (docs/data/install_plan/): how every DLC file is made from the player's own files.

With it the installer needs no kit. It holds places, numbers, checksums and the port's own corrections, no file of the game and no part
of one. Made from a kit by one script, tools/release/install_plan_build.py. The parts:
  plan.json         name of the build, tru.exe (md5, size, profile), the archives (md5 of their tables of contents) and tables of docs/data/
                    it was made with, md5 of the other parts
  files.json        one line per finished file: the Xbox or PC file it is made from, how, and the md5 of source and result
  corrections.json  what is left to set right after rules and tables, one line per section (apply())
  places.json.xz    which sections of the PC game a file takes over: archive, entry, section, size, md5
  sounds.json.xz    which sound of the Xbox file belongs to which of the finished one, md5 of the sound heads, quality to reach
  shaders.json.xz   the port's shader libraries as a selection of translated Xbox and PC shaders with other registers, no instruction
load() gives them as one manifest, as install_dlc.py knows it from a kit, with 'fix' (corrections) in the place of 'patch'.
usage: python -I tools/install_plan.py [name of a file]      what the plan holds, or the corrections of one file
"""
import hashlib
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(HERE, '..', 'docs', 'data', 'install_plan')
HEAD, FILES, FIXES = 'plan.json', 'files.json', 'corrections.json'
PACKED = {'pcsec': 'places.json.xz', 'audio': 'sounds.json.xz', 'shdr': 'shaders.json.xz'}
FORMAT = 5
TABLES = (('fieldtyp', 'orders'), ('layout', 'numbers'), ('layout', 'fixes'), ('conv', 'formats'), ('xdrm', 'numbers'))
TABLE_FILES = dict(orders='section_orders.json', numbers='section_numbers.json', fixes='section_fixes.json', formats='vertex_formats.json')
MISSING = 'the build plan docs/data/install_plan is not complete (%s): get the whole port again'


def text(value):
    """JSON without spaces"""
    return json.dumps(value, separators=(',', ':'), ensure_ascii=True)


def md5_of(value):
    """md5 of a part by its content, whatever the line ends of the checkout are"""
    return hashlib.md5(text(value).encode('ascii')).hexdigest()


def read_part(folder, name):
    """one part of the plan as it was written; ValueError when it is missing or cannot be read"""
    try:
        with open(os.path.join(folder, name), 'rb') as f: data = f.read()
        if name.endswith('.xz'):
            import lzma
            try: data = lzma.decompress(data)
            except lzma.LZMAError as e: raise ValueError(e)
        return json.loads(data)
    except ImportError: raise ValueError('this Python has no module lzma')
    except (OSError, ValueError) as e: raise ValueError(MISSING % ('%s: %s' % (name, e)))


def load(folder=PATH):
    """the plan as a manifest: {format, build, exe, lang_variants, pc_original, files: [...]}; ValueError when a part is missing, damaged or
    of another plan"""
    head = read_part(folder, HEAD); parts = {}
    if head.get('format') != FORMAT: raise ValueError('the build plan has format %s, this installer reads %d' % (head.get('format'), FORMAT))
    for name in (FILES, FIXES, *PACKED.values()):
        parts[name] = read_part(folder, name)
        if md5_of(parts[name]) != head['parts'][name]['md5']: raise ValueError(MISSING % ('%s belongs to another plan' % name))
    files = [dict(e) for e in parts[FILES]]
    for e in files:
        rel = e['rel']; e['fix'] = parts[FIXES][rel]
        for key, name in PACKED.items():
            if rel in parts[name]: e[key] = parts[name][rel]
        for key, table in TABLES:
            if key in e and [key, table] in e.get('tables', ()): e[key] = dict(e[key], **{table: head['tables'][table]})
    return dict({k: v for k, v in head.items() if k not in ('what', 'parts', 'tables')}, files=files)


def missing_tables(plan, folder=os.path.dirname(PATH)):
    """the tables of docs/data/ that files of the plan are made with and that are not there: they belong to the plan and are committed with it"""
    used = {table for e in plan['files'] for _, table in e.get('tables', ())}
    return sorted(TABLE_FILES[t] for t in used if not os.path.isfile(os.path.join(folder, TABLE_FILES[t])))


# ------------------------------------------------------------------ corrections
def ordered(data, order):
    """words in another byte order (tools/typed_swap.py word_forms), order 0: as they are"""
    if not order: return data
    import typed_swap
    return typed_swap.word_forms(data)[order].tobytes()


def apply(old, fix, sources):
    """the finished file from old, the file as rules and tables give it. fix = {
      size      bytes of the finished file (a DRM: decompressed)
      copy      [[place in old, bytes], ...]: the pieces of old in their order, place -1 = zeros; without it: the first size bytes
      places    PC sections only the corrections need, as 'pcsec' (install_dlc.pc_sections)
      update    {archive, name, spec, md5}: the file of the title update they need
      sections  [[what it is, where it begins, own, taken], ...]: own = [[offset, word, word ...], ...] words the port worked out itself
                (a number, a size, a place, a value), taken = [[offset, source, place, words, byte order], ...] words copied from a file of
                the player}
    sources: {name of a source: bytes}: 'old', 'file' (the file it is made from), 'pc' (places), 'update', each decompressed. The caller
    checks the md5 of the result"""
    out = bytearray(); size = fix['size']
    for at, n in fix.get('copy') or [[0, size]]: out += old[at:at + n] if at >= 0 else bytes(n)
    if len(out) != size: raise ValueError('the pieces give %d of %d bytes' % (len(out), size))
    for _, start, own, taken in fix.get('sections', ()):
        for o, *words in own: struct.pack_into('<%dI' % len(words), out, start + o, *words)
        for o, source, at, n, order in taken:
            data = ordered(sources[source][at:at + 4 * n], order)
            if len(data) != 4 * n: raise ValueError('%s ends before place %d' % (source, at))
            out[start + o:start + o + 4 * n] = data
    return bytes(out)


def count(fix):
    """(own words, words taken from the player's files) of the corrections of a file"""
    sections = fix.get('sections', ())
    return sum(len(r) - 1 for s in sections for r in s[2]), sum(r[3] for s in sections for r in s[3])


# ------------------------------------------------------------------ writing (tools/release/install_plan_build.py)
def dump(folder, head, parts):
    """write the plan: parts = {file name: content}, the lines of a readable part one per file or section. Same content, same bytes"""
    import lzma
    os.makedirs(folder, exist_ok=True); head = dict(head, parts={})
    for name, value in parts.items():
        if name.endswith('.xz'): data = lzma.compress(text(value).encode('ascii'), preset=9 | lzma.PRESET_EXTREME)
        elif isinstance(value, list): data = ('[\n%s\n]\n' % ',\n'.join(map(text, value))).encode('ascii')
        else: data = ('{\n%s\n}\n' % ',\n'.join('%s:%s' % (text(k), lines(v)) for k, v in value.items())).encode('ascii')
        with open(os.path.join(folder, name), 'wb') as f: f.write(data)
        head['parts'][name] = dict(md5=md5_of(value), entries=len(value))
    with open(os.path.join(folder, HEAD), 'w', encoding='ascii', newline='\n') as f: json.dump(head, f, indent=1); f.write('\n')


def lines(fix):
    """the corrections of one file, one section per line"""
    rest = {k: v for k, v in fix.items() if k != 'sections'}; rows = fix.get('sections')
    if not rows: return text(rest)
    return '%s"sections":[\n  %s]}' % (text(rest)[:-1] + (',' if rest else ''), ',\n  '.join(map(text, rows)))


def main():
    try: plan = load()
    except ValueError as e: sys.exit(str(e))
    if len(sys.argv) > 1:
        e = next((e for e in plan['files'] if e['rel'] == sys.argv[1]), None)
        if e is None: sys.exit('%s is not in the plan' % sys.argv[1])
        print('%s, %d bytes, made from %s, corrections: %d own words, %d taken from your files' % (e['rel'], e['size'], e['source']['name'], *count(e['fix'])))
        for name, start, own, taken in e['fix'].get('sections', ()): print('  %s at %d\n    own %s\n    taken %s' % (name, start, text(own), text(taken)))
        return
    counts = [count(e['fix']) for e in plan['files']]
    print('%s: %d files, %d of them without a corrected word, %d own words, %d words taken from your files' % (
        plan['build'], len(counts), sum(not any(c) for c in counts), sum(c[0] for c in counts), sum(c[1] for c in counts)))
    for name in sorted(os.listdir(PATH)): print('  %-18s %9d bytes' % (name, os.path.getsize(os.path.join(PATH, name))))


if __name__ == '__main__':
    sys.path.insert(0, HERE)
    main()
