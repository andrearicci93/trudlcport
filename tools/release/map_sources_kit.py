# Release kit v2 (B269+): per ogni file finale della baseline, la sorgente nei file dell'utente (pack DLC Xbox, gioco PC) da cui
# parte la patch, piu' il DLC di appartenenza. Copia parametrizzata di ../../map_sources.py (l'originale non e' toccato).
# uso: python -I map_sources_kit.py --baseline B269_nativo [--out sources_B269_nativo.json]
#      (--baseline accetta un nome sotto work/baseline/ oppure un percorso)
import sys, os, re, glob, json, hashlib, argparse, collections
T = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')).replace(os.sep, '/'); sys.path.insert(0, T + '/tools')   # repository root
from archive import Archive
from names import crc
import convert_dlc as C

KIT_PACKS = C.PACKS[:2]          # solo pack10 (DLC1) e pack11 (DLC2): sono i file che l'utente deve avere
SKIP_EXT = ('.md', '.log')
# file senza omonimo nei file dell'utente: patch da un file donatore (stesso contenuto di partenza, clone fatto dal port)
DONORS = {'dlc_doppel_costume_a.drm': 'doppelganger_casual.drm'}
# baseline files the kit leaves out (issue #106 step 5): the game reads the player's own copy in the PC archive instead.
# The installer checks that copy's md5 and writes nothing; build_release_kit.py stops when one of them is in the patches.
PC_ORIGINAL = {
    'l3_main_bedroom.drm': 'a converted Xbox unit of the base game; no DLC unit refers to it (docs/FINDINGS.md, '
                           '"Files the release kit still ships"); the PC original in bigfile.000 covers it',
}
# Xbox marketplace costume packs (docs/COSTUMES.md: Wetsuit pack1, Classic pack2, Designer pack20): a file found only there
# takes that pack as its source; the installer leaves the file out when the player does not have the pack
OPTIONAL_PACKS = ('pack1.000', 'pack2.000', 'pack20.000')
# the language files of the DLC cutscenes and voice lines (#142) are built by the installer from the player's Xbox files
# (tools/lang_variants_build.py): a baseline file with the md5 of this list is left out of the kit
LANG_LIST = os.path.join(T, 'docs', 'data', 'lang_variants_md5.tsv')
LANG_COPY = re.compile(r'^(.+)_(\d{3})$')        # a per-language copy of a file (image\loading_bg_dlc1.raw_004)


def find_optional(dlc_dir, name):
    """an optional pack under the Xbox DLC folder, or None"""
    for dp, dn, fn in os.walk(dlc_dir):
        for f in fn:
            if f.lower() == name: return os.path.join(dp, f)
    return None


def lang_list():
    """{rel: md5} of LANG_LIST (empty when the list is not there)"""
    if not os.path.isfile(LANG_LIST): return {}
    out = {}
    for ln in open(LANG_LIST, encoding='utf-8'):
        c = ln.rstrip('\n').split('\t')
        if len(c) > 2 and not ln.startswith(('#', 'md5\t')): out[c[2]] = c[0]
    return out

def find_pack(dlc_dir, name):
    """pack10.000 / pack11.000 under the Xbox DLC folder (searched recursively, like the installer)"""
    for dp, dn, fn in os.walk(dlc_dir):
        for f in fn:
            if f.lower() == name: return os.path.join(dp, f)
    sys.exit('%s not found under %s' % (name, dlc_dir))

def archive_paths(pc_dir, dlc_dir):
    """(name, path, endian) in lookup order: pack11 before pack10 (Xbox archive priority), then patch.000 before bigfile.000"""
    packs = [(n, find_pack(dlc_dir, n), 'be') for n in (p.split('/')[-1] for p in KIT_PACKS)]
    pc = [(n, os.path.join(pc_dir, n), 'le') for n in ('patch.000', 'bigfile.000')]
    for n, q, e in pc:
        if not os.path.isfile(q): sys.exit('%s not found in %s' % (n, pc_dir))
    return packs + pc

def open_archives(pc_dir, dlc_dir):
    """(Xbox packs, PC archives), each a list of (name, Archive)"""
    ps = [(n, Archive(q, e)) for n, q, e in archive_paths(pc_dir, dlc_dir)]
    return ps[:2], ps[2:]

def resolve_baseline(b):
    if os.path.isdir(b): return os.path.abspath(b)
    hits = sorted(glob.glob(T + '/work/baseline/' + b + '*'))
    if not hits: sys.exit('baseline non trovata: %s (non ancora derivata?)' % b)
    return hits[-1]

def load_manifest_origin(B):
    """manifest.tsv della baseline: relpath -> origin/eccezione (serve per decidere DLC1/DLC2/condiviso)."""
    m = {}
    p = os.path.join(B, 'manifest.tsv')
    if os.path.isfile(p):
        for ln in open(p, encoding='utf-8', errors='replace').read().splitlines()[1:]:
            c = ln.split('\t')
            if len(c) >= 4: m[c[0]] = (c[3], c[5] if len(c) > 5 else '')
    return m

DLC2_HINTS = ('dlc2', 'doppel', 'natla', 'goo', 'ceremony', 'pdlc2', 'controls_dlc2')

def which_dlc(rel, src):
    low = rel.lower()
    if src and src['archive'] == 'pack10.000': return 'dlc1'
    if src and src['archive'] == 'pack11.000': return 'dlc2'
    if any(h in low for h in DLC2_HINTS): return 'dlc2'
    return 'shared'              # file del gioco PC rifatti per il port (generalbank, globalsoundinfo, locals, l3_main_bedroom ...)

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--baseline', required=True); ap.add_argument('--out')
    ap.add_argument('--pc', default=T + '/pc', help='PC game files (patch.000, bigfile.000)')
    ap.add_argument('--dlc', default=C.R, help='Xbox DLC folder (pack10.000, pack11.000 searched recursively)')
    a = ap.parse_args()
    B = resolve_baseline(a.baseline); name = os.path.basename(B).split('-')[0]
    out = a.out or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'sources_%s.json' % name)
    packs, pc = open_archives(a.pc, a.dlc)
    opt = [(n, Archive(q, 'be')) for n, q in ((n, find_optional(a.dlc, n)) for n in OPTIONAL_PACKS) if q]
    langs = lang_list(); lv = []
    def find1(an, ar, nm):
        r = list(ar.find(crc(nm)))
        r1 = [x for x in r if x['spec'] == 0xffffffff] or r
        return (an, r1[0], ar) if r1 else None
    def find(arcs, nm):
        hits = [h for h in (find1(an, ar, nm) for an, ar in arcs) if h]
        if not hits: return None
        # a name in pack11 and pack10: the Xbox loads the pack11 copy, so it is the source; but when both copies are byte
        # identical the pack10 one is taken, so the file stays a DLC 1 file (installed with --dlc1-only too, as in B270)
        if arcs is packs and len(hits) == 2 and hits[0][2].read(hits[0][1]) == hits[1][2].read(hits[1][1]): hits = hits[1:]
        return hits[0][:2]
    org = load_manifest_origin(B)
    rows, miss, pco = [], [], []
    for p in sorted(glob.glob(B + '/mods/**/*', recursive=True)):
        if not os.path.isfile(p): continue
        rel = os.path.relpath(p, B + '/mods').replace(os.sep, '/'); low = rel.lower()   # '/' on every OS (archive names, manifest)
        if low.endswith(SKIP_EXT): continue
        tgt = open(p, 'rb').read()
        if rel in langs:                                 # built by the installer (#142); another md5 stays for the patches
            if langs[rel] == hashlib.md5(tgt).hexdigest(): lv.append(rel); continue
        if low in PC_ORIGINAL:
            nm = 'pc-w\\' + rel.replace('/', '\\'); f = find(pc, nm)
            if not f: sys.exit('%s: listed in PC_ORIGINAL but not in the PC archives' % rel)
            pb = dict(pc)[f[0]].read(f[1])
            pco.append(dict(rel=rel, archive=f[0], name=nm, spec=f[1]['spec'], size=len(pb),
                            md5=hashlib.md5(pb).hexdigest(),
                            baseline_md5=hashlib.md5(open(p, 'rb').read()).hexdigest(), why=PC_ORIGINAL[low]))
            continue
        w = rel.replace('/', '\\')
        if low.startswith('tr8/'): cands = [('pc', '\\' + w), ('pc', w)]
        elif low.startswith('local/'): cands = [('pc', 'pc-w\\local\\locals.bin')]
        else: cands = [('xbox', 'xenon-w\\' + w), ('pc', 'pc-w\\' + w)]
        if low in DONORS: cands.append(('xbox', 'xenon-w\\' + DONORS[low]))
        lc = LANG_COPY.match(w)
        if lc and not low.startswith('local/') and '.mul_' not in low:
            cands += [('xbox', 'xenon-w\\' + lc.group(1)), ('pc', 'pc-w\\' + lc.group(1))]
        src = None
        for kind, nm in cands:
            f = find(packs if kind == 'xbox' else pc, nm)
            if f: src = dict(kind=kind, archive=f[0], name=nm, spec=f[1]['spec'], size=f[1]['size']); break
        for kind, nm in ([] if src else [c for c in cands if c[0] == 'xbox']):   # last: the optional costume packs
            f = find(opt, nm)
            if f: src = dict(kind=kind, archive=f[0], name=nm, spec=f[1]['spec'], size=f[1]['size']); break
        # sorgente PC aggiuntiva con lo stesso nome (file del gioco base rifatti dal port): entra nella sorgente della patch
        pcalso = None
        if src and src['kind'] == 'xbox':
            f = find(pc, 'pc-w\\' + w)
            if f: pcalso = dict(kind='pc', archive=f[0], name='pc-w\\' + w, spec=f[1]['spec'], size=f[1]['size'])
        o = org.get(rel, ('', ''))
        rows.append(dict(rel=rel, size=len(tgt), md5=hashlib.md5(tgt).hexdigest(), source=src, pc_also=pcalso,
                         dlc=which_dlc(rel, src), origin=o[0]))
        if not src: miss.append(rel)
    json.dump(dict(baseline=os.path.basename(B), rows=rows, pc_original=pco, lang_variants=lv), open(out, 'w'), indent=1)
    print('baseline', os.path.basename(B), '->', out)
    print('file', len(rows), 'con sorgente', len(rows) - len(miss), 'senza sorgente', len(miss))
    print('language files built by the installer (#142), left out: %d; optional packs found: %s' % (len(lv), [n for n, x in opt]))
    for m in miss: print('  SENZA SORGENTE:', m)
    for r in pco: print('  PC original, left out of the kit:', r['rel'], r['archive'], r['md5'])
    print(collections.Counter((r['source'] or {}).get('archive') for r in rows))
    print(collections.Counter(r['dlc'] for r in rows))

if __name__ == '__main__':
    main()
