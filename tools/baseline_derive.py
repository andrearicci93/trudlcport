#!/usr/bin/env python3
"""Derives a new immutable baseline from an existing one by replacing files.
  python3 tools/baseline_derive.py --parent B1 --name B2 --note "text" relpath=path/to/file [relpath=...]
The manifest records origin 'derived:<name>' and the exception/note; the id is the md5 of the new manifest.
  --add       allow NEW files (absent from the parent), e.g. g_pda.drm of the GPDA step (tools/build_chain.py NEW_FILES)
  --remove F  a file of the parent that the new baseline does not have (command REMOVE of tools/build_chain.py); repeatable
  --root DIR  folder of the baselines (default work/baseline; e.g. for a trial in a temporary folder)
The parent's files are hard-linked into the new tree (copied where a link is not possible), so the files that are not
replaced take no space; runs the same on macOS, Linux and Windows (no cp -c). The manifest is read and written byte for
byte (latin-1, line ends unchanged), so the id stays the md5 of its bytes on every system.
"""
import argparse, hashlib, os, shutil, stat, sys
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); B = os.path.join(W, 'work', 'baseline')
def md5(p):
    h = hashlib.md5(); f = open(p, 'rb')
    for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
    return h.hexdigest()
def link_tree(s, d):
    """tree of hard links (APFS/ext4/NTFS); a copy where the link is not possible"""
    for dp, dn, fn in os.walk(s):
        o = os.path.join(d, os.path.relpath(dp, s)); os.makedirs(o, exist_ok=True)
        for f in fn:
            try: os.link(os.path.join(dp, f), os.path.join(o, f))
            except OSError: shutil.copy2(os.path.join(dp, f), os.path.join(o, f))
def set_writable(root, w):
    for dp, dn, fn in os.walk(root):
        for f in fn:
            p = os.path.join(dp, f); m = os.stat(p).st_mode
            os.chmod(p, (m | stat.S_IWRITE) if w else (m & ~(stat.S_IWRITE | stat.S_IWGRP | stat.S_IWOTH)))
ap = argparse.ArgumentParser(); ap.add_argument('--parent', required=True); ap.add_argument('--name', required=True)
ap.add_argument('--note', default=''); ap.add_argument('--add', action='store_true', help='allow new files (absent from the parent)')
ap.add_argument('--root', default=None, help='folder of the baselines (default work/baseline)')
ap.add_argument('--remove', action='append', default=[], help='leave this file of the parent out (repeatable)')
ap.add_argument('repl', nargs='*'); a = ap.parse_args()
if not a.repl and not a.remove: ap.error('nothing to change: give relpath=file or --remove')
if a.root: B = os.path.abspath(a.root)
src = os.path.join(B, a.parent); dst = os.path.join(B, a.name)
if os.path.exists(dst): sys.exit('already exists: ' + dst)
rows = [l.rstrip('\n').split('\t') for l in open(os.path.join(src, 'manifest.tsv'), encoding='latin-1', newline='')]
hdr, rows = rows[0], rows[1:]; idx = {r[0].lower(): r for r in rows}
for r in a.repl:   # every name checked before the folder is made
    rel, path = r.split('=', 1)
    if rel.lower() not in idx and not a.add: sys.exit('not in baseline: ' + rel + ' (use --add for a new file)')
    if not os.path.isfile(path): sys.exit('no such file: ' + path)
for rel in a.remove:
    if rel.lower() not in idx: sys.exit('not in baseline: ' + rel)
os.makedirs(dst)
link_tree(os.path.join(src, 'mods'), os.path.join(dst, 'mods'))
for d in ('saves', 'configs'): shutil.copytree(os.path.join(src, d), os.path.join(dst, d))
for n in ('env.txt', 'gamedir.tsv'): shutil.copy2(os.path.join(src, n), os.path.join(dst, n))
for d in ('saves', 'configs'): set_writable(os.path.join(dst, d), True)
for n in ('env.txt', 'gamedir.tsv'): os.chmod(os.path.join(dst, n), os.stat(os.path.join(dst, n)).st_mode | stat.S_IWRITE)
for r in a.repl:
    rel, path = r.split('=', 1); k = rel.lower()
    if k not in idx: idx[k] = [rel.replace('\\', '/'), '', '', '', '0', '']
    t = os.path.join(dst, 'mods', idx[k][0].replace('/', os.sep))
    if os.path.exists(t):   # removes only the link: the parent's file stays (Windows: a read-only file cannot be removed,
        m = os.stat(t).st_mode   # and the attribute is shared by the links, so it is set back on the parent's file)
        os.chmod(t, m | stat.S_IWRITE); os.remove(t)
        p = os.path.join(src, 'mods', idx[k][0].replace('/', os.sep))
        if os.path.exists(p): os.chmod(p, m)
    os.makedirs(os.path.dirname(t), exist_ok=True)
    shutil.copyfile(path, t)
    idx[k][1] = str(os.path.getsize(t)); idx[k][2] = md5(t); idx[k][3] = 'derived:' + a.name
    idx[k][5] = (idx[k][5] + ' | ' if idx[k][5] else '') + a.name + ': ' + a.note
for rel in a.remove:   # only the new tree's link goes; the parent keeps its file and its read-only flag
    r = idx.pop(rel.lower())[0].replace('/', os.sep); t = os.path.join(dst, 'mods', r); p = os.path.join(src, 'mods', r)
    m = os.stat(t).st_mode; os.chmod(t, m | stat.S_IWRITE); os.remove(t); os.chmod(p, m)
man = os.path.join(dst, 'manifest.tsv')
with open(man, 'w', encoding='latin-1', newline='') as f:
    f.write('\t'.join(hdr) + '\n')
    for r in sorted(idx.values(), key=lambda r: r[0].lower()): f.write('\t'.join(r) + '\n')
bid = hashlib.md5(open(man, 'rb').read()).hexdigest()[:12]
open(os.path.join(dst, 'id.txt'), 'w', newline='').write(a.name + '-' + bid + '\n')
with open(os.path.join(dst, 'BASELINE.md'), 'w', encoding='utf-8', newline='') as f:
    f.write('# Baseline %s-%s\n\nDerivata da %s (%s)\n\nNota: %s\n\nFile cambiati:\n' % (a.name, bid, a.parent, open(os.path.join(src, 'id.txt')).read().strip(), a.note))
    for r in a.repl + a.remove: f.write('- ' + r.split('=')[0] + '\n')
    f.write('\nIl resto (eccezioni, difetti noti, salvataggi, config) e\' quello del genitore: vedi %s/BASELINE.md\n' % a.parent)
set_writable(dst, False)   # read-only (Windows: the R attribute; also the parent's files shared through hard links)
print(a.name + '-' + bid)
