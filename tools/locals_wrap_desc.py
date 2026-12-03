"""Line wrapping of the DLC mission descriptions in the 'PLAY MISSION' menu (PC script 104, text widget id 456/457).

Symptom (16/10): the description of 'BENEATH THE ASHES' is on ONE line ~4000 px wide and overflows the screen.
Cause: in the stock PC the ids 456..461 are the placeholder 'Unavailable' (11 characters); the text widget of script 104
(type 0x12d, no automatic line break) does not wrap, and the locals merge (tools/locals.py) put the text
Xbox text of 367..456 characters. The long stock PC strings (e.g. ids 13, 59, 63) wrap either through a widget with a
width or through an explicit '\\n' (23 stock strings contain one).

Fix (data only, no change to DRM/exe): explicit '\\n', greedy word wrap at WIDTH characters, on the
strings of the DESC_IDS ids longer than WIDTH. The other ids stay byte-identical (verified).

Usage: tools/venv/bin/python -I tools/locals_wrap_desc.py SRC_LOCAL_DIR OUT_LOCAL_DIR [WIDTH]
     SRC_LOCAL_DIR = folder with locals.bin_001/002/004/008/016/032 (e.g. work/baseline/B85/mods/local)
     OUT_LOCAL_DIR = NEW folder (refuses to overwrite); also writes md5.txt and REPORT.txt
Installation (the user decides): copy the locals.bin_* to <gamedir>\\mods\\local\\ ; revert = put the old ones back.
"""
import sys, os, struct, hashlib, textwrap
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import locals as L

DESC_IDS = (456, 457, 458, 459, 460, 461)   # mission descriptions 1..6 (PC ids; 458..461 = 'Unavailable')
WIDTH = 52                                   # ~740 px at ~14 px/character: inside the right half (centre x=8, width ~16 units)
FILES = ('001', '002', '004', '008', '016', '032')

REWRAP = '--rewrap' in sys.argv    # 24/10: also re-wraps strings that already contain '\n' (joins the lines and re-wraps at WIDTH)
def wrap(s, width):
    t = s.decode('utf-8')
    if REWRAP: t = t.replace('\n', ' ')
    if len(t) <= width or ('\n' in t and not REWRAP):
        return t.encode('utf-8') if REWRAP else s
    lines = textwrap.wrap(t, width=width, break_long_words=False, break_on_hyphens=False)
    return '\n'.join(lines).encode('utf-8')

def process(raw, width, ids=DESC_IDS):
    lang, st, offs = L.parse(raw, 'le')
    new = list(st)
    changed = []
    for i in ids:
        if i < len(st) and offs[i] != 0:
            w = wrap(st[i], width)
            if w != st[i]:
                new[i] = w; changed.append(i)
    return lang, st, offs, new, changed

def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    src, out = args[0], args[1]
    width = int(args[2]) if len(args) > 2 else WIDTH
    if os.path.exists(out) and os.listdir(out):
        sys.exit('OUT_LOCAL_DIR not empty: refusing to overwrite ' + out)
    os.makedirs(out, exist_ok=True)
    rep, md5s = [], []
    for sfx in FILES:
        raw = open(os.path.join(src, 'locals.bin_' + sfx), 'rb').read()
        lang, st, offs, new, changed = process(raw, width)
        # round-trip check: same writer, no change -> byte-identical to the source file
        ident = L.write_pc(lang, st, offs)
        assert ident == raw, 'write_pc does not reproduce byte-exact %s: cannot guarantee that the other ids stay unchanged' % sfx
        b = L.write_pc(lang, new, offs)
        back = L.parse(b, 'le')[1]
        assert len(back) == len(st)
        diff = [i for i in range(len(st)) if back[i] != st[i]]
        assert diff == changed, (sfx, diff, changed)
        assert all(back[i].replace(b'\n', b' ') == st[i].replace(b'\n', b' ') for i in changed), 'the text changes beyond the line breaks'
        # no line over width
        mx = max((max(len(r) for r in back[i].decode('utf-8').split('\n')) for i in changed), default=0)
        open(os.path.join(out, 'locals.bin_' + sfx), 'wb').write(b)
        md5s.append('%s  locals.bin_%s' % (hashlib.md5(b).hexdigest(), sfx))
        rep.append('locals.bin_%s lang %d: ids changed %s, max line %d chars, bytes %d -> %d'
                   % (sfx, lang, changed, mx, len(raw), len(b)))
        for i in changed:
            rep.append('   id %d (%d lines):\n%s' % (i, back[i].count(b'\n') + 1,
                       '\n'.join('      | ' + r for r in back[i].decode('utf-8').split('\n'))))
    open(os.path.join(out, 'md5.txt'), 'w').write('\n'.join(md5s) + '\n')
    open(os.path.join(out, 'REPORT.txt'), 'w').write(
        'source: %s\nWIDTH=%d DESC_IDS=%s\nround-trip identity write_pc: OK (6/6)\n' % (src, width, DESC_IDS) + '\n'.join(rep) + '\n')
    print(open(os.path.join(out, 'REPORT.txt')).read())

if __name__ == '__main__':
    main()
