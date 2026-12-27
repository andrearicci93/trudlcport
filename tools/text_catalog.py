"""Text catalog of the DLC texts (DLC 1 + DLC 2, every language): id, category, the string in each language and every
place a DRM of the mods tree uses the id. Read-only on all inputs; the output holds game text and stays local
(out/ is git-ignored). Rules, columns and levels: docs/CATALOGS.md "Text catalog".

Ids in the catalog: every id of the tree's tables that the PC base table (patch.000) lacks (appended by
tools/locals.py build: Xbox base texts 5136..5168, DLC texts 5169.. = Xbox + 3885), every base id whose text the
tree changed, and every base id a DLC file is proven to use.

Where used (column `level`):
  structure    a Script member / argument / local typed as the native `uitext` (u32 at +0x5c of the depth-1 init
               node) or `uilocalstrproperty` (u32 at +0 of the depth-1 init node); the member type is resolved
               through its DataType id reference to the native Script. With --xbox the same field of the Xbox source
               is read and mapped (xbox_check ok / DIFFERS)
  xbox-mapped  (--xbox) the id the Xbox source field maps to, where the PC word holds another id
  converter    (--xbox) a word the DLC converter wrote through the text map: the Xbox source word at the same
               offset of the paired section is a DLC text id x (>= 1284) and the PC word is x + 3885
  candidate    a bare value match inside a Script (an init word, or a bytecode push immediate); never proof

Usage (from the repository root):
  python -I tools/text_catalog.py [--tree MODS] [--manifest KIT_MANIFEST.json] [--pc PC_DIR] [--xbox XBOX_DLC_DIR]
        [--locmap LOCMAP.json] [--out DIR]
    --tree      converted PC mods tree (local/locals.bin_NNN + DRMs); default: setting tree_dir
    --manifest  kit manifest (file -> dlc, Xbox source); default docs/data/B289_uidebug.kit_manifest.json
    --pc        folder with the PC patch.000 / bigfile.000 (base text table); default pc/ in the repository
    --xbox      optional, default setting xbox_dlc_dir: the Xbox DLC packages (Content/534307EC/00000002); adds the
                xbox-mapped / converter levels and the pack1 / pack2 / pack10 / pack11 English text of each DLC id
    --locmap    optional: locmap_xbox_to_pc.json of tools/locals.py build, to check base ids too
    --out       output folder; default <out_dir>/catalog/texts
  -> texts_<NNN>_<language>.tsv, uses.tsv, unused.tsv, languages.tsv, summary.txt, texts.html
  python -I tools/text_catalog.py --selftest      synthetic table and init node: parser, language guess, field rule,
                                                  Xbox -> PC rule, category rules
"""
import sys, os, re, json, struct, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from drm import cdrm_decode, sections_with_data
import drm_reloc as R
import script_conv as SC

REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
# ModLoader file suffix = spec & 0x1f (0xffffffe0 -> 032, tools/locals.py)
SFX = {'001': 0xfffff7e1, '002': 0xfffff7e2, '004': 0xfffff7e4, '008': 0xfffff7e8, '016': 0xfffff7f0, '032': 0xffffffe0}
XBOX_DLC_FIRST, PC_DLC_SHIFT = 1284, 3885       # DLC text ids: PC = Xbox + 3885 (tools/locals.py build_map)
TEXT_FIELDS = {'uitext': 0x5c, 'uilocalstrproperty': 0}   # native Script type -> offset of the id in the depth-1 node
SKIP_TYPES = (2, 5, 6, 9, 12)                    # converter level: every section type but animation, texture, wave, shader, mesh
ENUM_PUSHES = 64        # a function with more distinct push immediates than this is a constant table (no candidates)

# ------------------------------------------------------------------------------------------------ text tables
def parse_table(b):
    """PC locals.bin (little endian): u32 language, u32 n, u32 offset[n], NUL-terminated UTF-8 strings.
    -> (language field, [str or None]); offset 0 = the id has no text (None)"""
    lang, n = struct.unpack_from('<II', b, 0)
    offs = struct.unpack_from('<%dI' % n, b, 8)
    out = []
    for o in offs:
        if o == 0: out.append(None); continue
        out.append(b[o:b.index(b'\0', o)].decode('utf-8', 'replace'))
    return lang, out

def tree_tables(tree):
    out = {}
    for sfx in SFX:
        p = os.path.join(tree, 'local', 'locals.bin_' + sfx)
        if sfx == '032' and not os.path.exists(p): p = p[:-3] + '2048'      # from B363 on (tools/locals_dutch_slot.py)
        if os.path.exists(p): out[sfx] = parse_table(open(p, 'rb').read())
    return out

def base_tables(pc):
    """PC base tables per suffix from patch.000 (else bigfile.000): {sfx: (lang, strings)}"""
    from archive import Archive
    from names import crc
    for nm in ('patch.000', 'bigfile.000'):
        p = os.path.join(pc, nm)
        if not os.path.exists(p): continue
        a = Archive(p, 'le'); recs = a.find(crc('pc-w\\local\\locals.bin'))
        if recs:
            by = {r['spec']: r for r in recs}
            return {s: parse_table(a.read(by[sp])) for s, sp in SFX.items() if sp in by}, nm
    return {}, None

# Language guess from the content: share of words that are frequent function words of each language.
STOP = {
    'English': 'the to and of you a in is it your this that for on with be are have press hold use',
    'French': 'le la les de des du et un une est vous pour dans que qui sur pas au avec ce',
    'German': 'der die das und ist nicht sie zu den ein eine mit auf dem ich du sich es von',
    'Italian': 'il di che e la per un una non sono le del della con si mi gli lo questo',
    'Spanish': 'el la de que y los las en un una por para con del se no es al su',
    'Dutch': 'de het een en van is niet je dat op te met voor zijn ik in om er',
    'Portuguese': 'o a os as de que e do da em um uma para com não se no na',
    'Polish': 'i w na nie z do to jest się że po co jak',
}
STOP = {k: set(v.split()) for k, v in STOP.items()}

def guess_language(strings):
    """-> (best language, {language: share of words}) over all texts of one table"""
    words = collections.Counter()
    for s in strings:
        if s: words.update(re.findall(r"[^\W\d_]+", s.lower()))
    tot = sum(words.values()) or 1
    sc = {k: sum(words[w] for w in v) / tot for k, v in STOP.items()}
    return max(sc, key=sc.get), sc

# ------------------------------------------------------------------------------------------------ DRM scan
def load_secs(raw, e):
    h, secs = sections_with_data(cdrm_decode(raw, e), e)
    return secs

def native_names(secs, out):
    """Script section id -> native type name (root +0x10) for the native Scripts of one DRM"""
    for s in secs:
        if s['type'] == 8 and s['data']:
            it = dict(R.parse(s['reloc'], 'le').internal)
            if 0x10 in it:
                d = s['data']; out[s['id']] = d[it[0x10]:d.index(b'\0', it[0x10])].decode('latin1')

def member_type(d, a, it, ids, E='<', depth=0):
    """Script id of the native type of the DataType at a (arrays / maps: their element type), else None"""
    if depth > 4 or a + 12 > len(d): return None
    tag = struct.unpack_from(E + 'I', d, a)[0]
    if ids.get(a + 8) == 8 and not tag & 0x80: return struct.unpack_from(E + 'I', d, a + 8)[0]
    if not tag & 0x80 and (tag & 15) in (6, 7, 8) and a + 8 in it: return member_type(d, it[a + 8], it, ids, E, depth + 1)
    return None

def node_run(W, t):
    """word offsets of the init node at t (the walker's ('init', bt, depth, k, ut) run; a pointer target ends it)"""
    lab = W.lab.get(t)
    if not lab or lab[0] != 'init': return []
    out = [t]; o = t + 4
    while o in W.lab and W.lab[o][0] == 'init' and W.lab[o][2] == lab[2] and o not in W.targets:
        out.append(o); o += 4
    return out

def script_strings(W, d):
    out = []
    for t, kind in W.seen:
        if kind == 'text':
            z = d.find(b'\0', t)
            if z > t: out.append(d[t:z].decode('latin1', 'replace'))
    return out

def script_fields(d, rel, e='le'):
    """-> (walker, [(entry offset, array name, index, native script id, [depth-1 node offsets])]) for every member /
    argument / local whose type resolves to a native Script; one depth-1 node per pointer of its depth-0 init node"""
    E = '<' if e == 'le' else '>'
    it = dict(rel.internal); ids = rel.id_offsets()
    W = SC.walk(d, rel, e)
    fields = []
    for an, t, n, sz in W.arrays:
        if an not in ('members', 'args', 'locals') or sz != 20: continue
        for k in range(n):
            a = t + 20 * k
            nid = member_type(d, a, it, ids, E)
            ip = it.get(a + 16)
            if nid is None or ip is None: continue
            fields.append((a, an, k, nid, [it[o] for o in node_run(W, ip) if o in it]))
    return W, fields

def member_sig(d, W, e='le'):
    """(array, count, DataType tags) of every member / argument / local array: the Xbox and PC copy of a Script
    pair member by member only when these agree (tags are not remapped by the converter)"""
    E = '<' if e == 'le' else '>'
    return [(an, n, tuple(struct.unpack_from(E + 'I', d, t + 20 * k)[0] for k in range(n)))
            for an, t, n, sz in W.arrays if an in ('members', 'args', 'locals') and sz == 20]

def scan_script(s):
    """PC Script section -> (walker, data, fields, code push immediates [(off, value, func)], init words {off: value},
    strings). Push immediates of a function with more than ENUM_PUSHES distinct values are left out (constant table)."""
    d = s['data']; rel = R.parse(s['reloc'], 'le'); it = dict(rel.internal)
    W, fields = script_fields(d, rel)
    pushes = []
    for an, t, n, sz in W.arrays:
        if an != 'funcs': continue
        for f in range(n):
            ct = it.get(t + 28 * f + 0x18)
            if ct is None: continue
            cn = struct.unpack_from('<I', d, ct - 4)[0]; j = 0; fp = []
            while j < cn and ct + 4 * j + 4 <= len(d):
                o = ct + 4 * j; w = struct.unpack_from('<I', d, o)[0]; op = w >> 24
                if op == 0: fp.append((o, w & 0xffffff, f))
                j += 1 + SC.Walk.EXTRA.get(op, 1 if op == 0x02 else 0)
            if len(set(v for _, v, _ in fp)) <= ENUM_PUSHES: pushes += fp
    skip = set(rel.pointer_offsets()) | set(rel.id_offsets())
    inits = {o: struct.unpack_from('<I', d, o)[0] for o, l in W.lab.items() if l[0] == 'init' and o not in skip}
    return W, d, fields, pushes, inits, script_strings(W, d)

def read_field(d, W, b, off, E='<', half=False):
    """text id at node b + off (half: the u16 in the first half of the word, the Xbox layout); None when the node
    does not reach that offset"""
    if b + off not in node_run(W, b): return None
    return struct.unpack_from(E + ('H' if half else 'I'), d, b + off)[0]

def converter_hits(xsecs, psecs, want):
    """[(type, id, offset, xbox id, pc id, width)]: the k-th section of a type on the Xbox paired with the k-th of that
    type on the PC (the converter keeps the order; ids of some types are remapped; shader / texture counts differ),
    same size; Xbox word x (BE u32 or u16) is a DLC text id and the PC word at the same offset (LE) is x + 3885.
    Pointer / id relocation words are skipped."""
    out = []
    bx = collections.defaultdict(list); bp = collections.defaultdict(list)
    for q in xsecs: bx[q['type']].append(q)
    for q in psecs: bp[q['type']].append(q)
    pairs = [xp for t in bp if t not in SKIP_TYPES and len(bx[t]) == len(bp[t]) for xp in zip(bx[t], bp[t])]
    for x, p in pairs:
        if not p['data'] or not x['data'] or len(x['data']) != len(p['data']): continue
        n4 = len(p['data']) // 4 * 4
        rel = R.parse(p['reloc'], 'le'); skip = set(rel.pointer_offsets()) | set(rel.id_offsets())
        w32 = set()
        for wdt, fx, fp in ((4, '>u4', '<u4'), (2, '>u2', '<u2')):
            xa = np.frombuffer(x['data'][:n4], fx).astype(np.int64); pa = np.frombuffer(p['data'][:n4], fp).astype(np.int64)
            for h in np.nonzero((xa >= XBOX_DLC_FIRST) & (pa == xa + PC_DLC_SHIFT))[0]:
                o = int(h) * wdt
                if (o & ~3) in skip or int(pa[h]) not in want or (wdt == 2 and (o & ~3) in w32): continue
                if wdt == 4: w32.add(o)
                out.append((p['type'], p['id'], o, int(xa[h]), int(pa[h]), wdt))
    return out

def find_packs(xbox):
    out = {}
    for root, dirs, files in os.walk(xbox):
        for f in files:
            m = re.match(r'pack(\d+)\.000$', f, re.I)
            if m: out['pack' + m.group(1)] = os.path.join(root, f)
    return out

def xbox_pack_texts(packs):
    """English (spec 0xfffff7e1) table of each Xbox pack: {pack: [str]}"""
    from archive import Archive
    from names import crc
    import locals as L
    out = {}
    for k, p in sorted(packs.items()):
        a = Archive(p, 'be')
        r = [x for x in a.find(crc('xenon-w\\local\\locals.bin')) if x['spec'] == 0xfffff7e1]
        if r: out[k] = [s.decode('utf-8', 'replace') for s in L.parse(a.read(r[0]), 'be')[1]]
    return out

def xbox_raw(packs, src):
    """Xbox source DRM of a manifest entry (source kind 'xbox': archive pack + name), else None"""
    if not src or src.get('kind') != 'xbox': return None
    from archive import Archive
    from names import crc
    p = packs.get(os.path.splitext(src['archive'])[0].lower())
    if not p: return None
    a = Archive(p, 'be'); r = [x for x in a.find(crc(src['name'])) if x['spec'] == src.get('spec', 0xffffffff)]
    return cdrm_decode(a.read(r[0]), 'be') if r else None

def scan(tree, manifest, cand_ids, packs=None, log=sys.stderr):
    """-> (uses [dict], natives {id: name}, {script id: files that hold it}). cand_ids: ids for the candidate level"""
    files = [f for f in json.load(open(manifest))['files'] if f['rel'].endswith('.drm')]
    natives = {}; pend = []; uses = []; secfiles = collections.defaultdict(set); nosig = [0]; digest = {}
    for i, f in enumerate(files):
        p = os.path.join(tree, f['rel'])
        if not os.path.exists(p): print('missing in tree:', f['rel'], file=log); continue
        secs = load_secs(open(p, 'rb').read(), 'le')
        native_names(secs, natives)
        xs = None
        if packs:
            raw = xbox_raw(packs, f.get('source'))
            if raw is not None: xs = sections_with_data(raw, 'be')[1]
        xby = {}
        if xs is not None:
            x8 = [q for q in xs if q['type'] == 8]; p8 = [q for q in secs if q['type'] == 8]
            if len(x8) == len(p8): xby = {p['i']: x for x, p in zip(x8, p8)}
        base = dict(file=f['rel'], dlc=f['dlc'])
        for s in secs:
            if s['type'] == 8: secfiles[s['id']].add(f['rel'])
            if s['type'] != 8 or not s['data']: continue
            W, d, fields, pushes, inits, strs = scan_script(s)
            digest[(f['rel'], s['id'])] = hash(d)
            x = xby.get(s['i']); xd = x['data'] if x is not None and x['data'] and len(x['data']) == len(d) else None
            xf = {}
            if x is not None and x['data'] and fields:      # the same member of the Xbox source (its size may differ)
                try:
                    XW, xfl = script_fields(x['data'], R.parse(x['reloc'], 'be'), 'be')
                    if member_sig(x['data'], XW, 'be') == member_sig(d, W): xf = {(an, k): (XW, nodes) for a, an, k, nid, nodes in xfl}
                    else: nosig[0] += 1
                except Exception as ex: print('Xbox walk failed:', f['rel'], s['id'], ex, file=log)
            for a, an, k, nid, nodes in fields:
                xw = xf.get((an, k))
                for e, b in enumerate(nodes):
                    xn = (x['data'], xw[0], xw[1][e]) if xw and len(xw[1]) == len(nodes) else None
                    pend.append((dict(base, stype=8, sid=s['id'], where='%s[%d]%s' % (an, k, '[%d]' % e if len(nodes) > 1 else ''),
                                      strings=strs), nid, d, W, b, xn))
            for o, v, fn in pushes:
                if xd is not None and XBOX_DLC_FIRST <= v and v + PC_DLC_SHIFT in cand_ids and xd[o:o + 4] == d[o:o + 4][::-1]:
                    uses.append(dict(base, stype=8, sid=s['id'], off=o, value=v + PC_DLC_SHIFT, xbox=v, level='candidate', strings=strs,
                                     how='bytecode push immediate (func %d) = Xbox DLC text id %d, kept unmapped on PC' % (fn, v)))
                if v not in cand_ids: continue
                uses.append(dict(base, stype=8, sid=s['id'], off=o, value=v, how='bytecode push immediate (func %d)' % fn,
                                 level='candidate', strings=strs))
            for o, v in inits.items():
                if v not in cand_ids: continue
                uses.append(dict(base, stype=8, sid=s['id'], off=o, value=v, how='init word %s' % (W.lab[o],),
                                 level='candidate', strings=strs))
        if xs is not None:
            want = {v for v in cand_ids if v >= XBOX_DLC_FIRST + PC_DLC_SHIFT}
            for t, sid, o, xv, pv, wdt in converter_hits(xs, secs, want):
                uses.append(dict(base, stype=t, sid=sid, off=o, value=pv, xbox=xv, how='converter: Xbox u%d %d -> PC %d' % (8 * wdt, xv, pv),
                                 level='converter', strings=()))
        if (i + 1) % 25 == 0: print('  %d/%d DRMs' % (i + 1, len(files)), file=log, flush=True)
    for u, nid, d, W, b, xn in pend:          # native types are known now (generalbank holds most of them)
        nn = natives.get(nid)
        if nn not in TEXT_FIELDS: continue
        v = read_field(d, W, b, TEXT_FIELDS[nn])
        if v is None: continue
        u.update(off=b + TEXT_FIELDS[nn], value=v, how='%s field +0x%x (%s)' % (nn, TEXT_FIELDS[nn], u.pop('where')),
                 level='structure', native=nn)
        if u['file'] != 'generalbank.drm' and digest.get((u['file'], u['sid'])) == digest.get(('generalbank.drm', u['sid'])):
            u['pc_copy'] = True             # byte-identical to the PC generalbank Script of the same id: not converted
        elif xn is not None:
            xv = read_field(xn[0], xn[1], xn[2], TEXT_FIELDS[nn], '>', half=True)
            if xv is not None: u['xbox'] = xv
        uses.append(u)
    if nosig[0]: print('Xbox check skipped for %d Scripts whose member lists differ from the Xbox source' % nosig[0], file=log)
    st = {(u['file'], u['sid'], u['off']) for u in uses if u['level'] == 'structure'}
    uses = [u for u in uses if u['level'] != 'candidate' or (u['file'], u['sid'], u['off']) not in st]
    return uses, natives, secfiles

# ------------------------------------------------------------------------------------------------ categories
GLYPH = re.compile('[\u1800-\u181f]')       # button glyphs of the game font
# (rule, category, level, test on the debug strings of the scripts that hold proven uses)
CTX_RULES = (
    ('ctx_hint', 'hint', 'evidence', lambda c: any(re.search(r'hint_\d+|TRAINING TEXT', s) for s in c)),
    ('ctx_message', 'message', 'evidence',
     lambda c: any(re.search(r'error screen|revealed animation|unlock screen|Countdown timer', s) for s in c)),
    ('ctx_chapter', 'other', 'evidence', lambda c: any('chapter title' in s.lower() for s in c)),
)
# (rule, category, level, test on the English text)
TEXT_RULES = (
    ('pat_journal', 'diary', 'heuristic', lambda t: re.search(r'journal', t, re.I)),
    ('pat_pda_title', 'pda', 'heuristic',
     lambda t: re.fullmatch(r"[\w' ]+ Hint( [\d.]+)?", t) or re.search(r'OBJECTIVES|GAME CONTROLS|^CONTROLS$|TO REVEAL|Information screen', t)),
    ('pat_pda_controls', 'pda', 'heuristic', lambda t: re.match(r'1\. ', t) and GLYPH.search(t)),
    ('pat_message', 'message', 'heuristic', lambda t: re.match(r'Warning:|Returning user|.*REVEALED - Press|Press \S+ to continue$', t)),
    ('pat_thought', 'hint', 'heuristic', lambda t: re.match(r'"I (need|should|must|have to)\b', t)),
    ('pat_tutorial', 'hint', 'heuristic', lambda t: GLYPH.search(t) and re.match(
        r'(Press|Hold|Use|Pull|During|While|When|Kick|String|The shadow|Make sure)\b', t)),
    ('pat_imperative', 'hint', 'heuristic',
     lambda t: re.match(r'(Use|Turn|Enter|Continue|Climb|Destroy|Scale) ', t) and t.rstrip().endswith('.')),
    ('pat_monologue', 'diary', 'heuristic',
     lambda t: len(t) >= 100 and not GLYPH.search(t) and not t.startswith('"') and re.search(r'\b(I|my|me)\b', t)),
)

def fold(t):
    return ' '.join(t.split())

def categorize(rows, en):
    """rows: {id: row}; en: English strings. Order: evidence of proven uses whose word agrees with the Xbox source
    (a text field of a generalbank Script -> menu, then CTX_RULES), then the category of an earlier id with the same
    English text (white space folded), then TEXT_RULES; else unknown."""
    for i, r in rows.items():
        pu = [u for u in r['uses'] if u['level'] != 'candidate' and not u.get('check', '').startswith('DIFFERS')]
        ctx = [s for u in pu for s in u.get('strings', ())]
        cat = None
        if any(u['dlc'] == 'shared' and u.get('native') for u in pu): cat = ('menu', 'evidence', 'ctx_generalbank_ui')
        for name, c, lvl, test in CTX_RULES:
            if cat is None and test(ctx): cat = (c, lvl, name)
        r['cat'] = cat
    by_text = {}
    for i, r in sorted(rows.items()):
        if r['cat'] and en[i]: by_text.setdefault(fold(en[i]), (i, r['cat']))
    for i, r in sorted(rows.items()):
        if r['cat']: continue
        t = en[i] or ''
        o = by_text.get(fold(t))
        if o and o[0] != i: r['cat'] = (o[1][0], 'heuristic', 'same_text_as_%d' % o[0]); continue
        for name, c, lvl, test in TEXT_RULES:
            if t and test(t): r['cat'] = (c, lvl, name); break
        else: r['cat'] = ('unknown', '-', '-')

# ------------------------------------------------------------------------------------------------ catalog
def expected_pc(x, locmap):
    """Xbox text id -> PC id: the locals map (tools/locals.py build) when given, else the DLC rule (Xbox >= 1284)"""
    if locmap is not None: return locmap.get(x)
    return x + PC_DLC_SHIFT if x >= XBOX_DLC_FIRST else None

def build(tables, base, uses, locmap, secfiles):
    """-> ({id: row(origin, uses, dlc set)}, extra uses at the id the Xbox source word maps to, where the PC word differs)"""
    n = max(len(st) for _, st in tables.values())
    bn = min(len(st) for _, st in base.values())
    rows = {}
    def row(i, origin):
        return rows.setdefault(i, dict(id=i, origin=origin, uses=[], dlc=set()))
    for i in range(1, n):
        if i >= bn: row(i, 'xbox-dlc' if i >= XBOX_DLC_FIRST + PC_DLC_SHIFT else 'xbox-base')
        elif any(st[i] != base[s][1][i] for s, (_, st) in tables.items() if s in base and i < len(st)): row(i, 'pc-changed')
    extra = []
    for u in uses:
        u['copy'] = ('identical to generalbank' if u.get('pc_copy') else 'id also in generalbank')             if u['file'] != 'generalbank.drm' and 'generalbank.drm' in secfiles.get(u['sid'], ()) else ''
        x = u.get('xbox'); u['check'] = ''
        if u['level'] == 'structure' and x is not None:
            e = expected_pc(x, locmap)
            if e is None: u['check'] = 'unchecked (xbox %d: base id, no --locmap)' % x
            elif e == u['value']: u['check'] = 'ok (xbox %d)' % x
            else:
                u['check'] = 'DIFFERS: xbox %d maps to PC %d' % (x, e)
                extra.append(dict(u, value=e, level='xbox-mapped', check='Xbox source word %d maps here; the PC word is %d' % (x, u['value'])))
    for u in uses + extra:
        v = u['value']
        if v in rows: r = rows[v]
        elif u['level'] != 'candidate' and u['dlc'] != 'shared' and 0 < v < n: r = row(v, 'base')
        else: continue
        r['uses'].append(u)
        if u['level'] != 'candidate': r['dlc'].add(u['dlc'])
    return rows, extra

def proven(r):
    return any(u['level'] != 'candidate' for u in r['uses'])

def use_level(r):
    ls = {u['level'] for u in r['uses']}
    return ('structure' if ls & {'structure', 'xbox-mapped'} else 'converter' if 'converter' in ls
            else 'candidate' if 'candidate' in ls else 'none')

def dlcs(r):
    return ','.join(sorted(r['dlc'])) or '-'

def esc(s):
    return (s or '').replace('\\', '\\\\').replace('\t', '\\t').replace('\r', '\\r').replace('\n', '\\n')

def use_text(u):
    s = '%s %s %s %d:%d @0x%x %s' % (u['level'], u['dlc'], u['file'], u['stype'], u['sid'], u['off'], u['how'])
    if u.get('check'): s += ' | ' + u['check']
    if u.get('copy'): s += ' | script ' + u['copy']
    return s

def write_outputs(out, tables, base, rows, langs, packtexts, info):
    os.makedirs(out, exist_ok=True)
    ids = sorted(rows); en = tables['001'][1]
    for sfx, (lang, st) in sorted(tables.items()):
        with open(os.path.join(out, 'texts_%s_%s.tsv' % (sfx, langs[sfx][0].lower())), 'w', encoding='utf-8', newline='') as f:
            f.write('id\txbox_id\torigin\tdlc\tcategory\tcategory_level\tcategory_rule\tuse_level\tn_proven\tn_candidate\tbase_text\ttext\n')
            for i in ids:
                r = rows[i]; c = r['cat']
                bt = base[sfx][1][i] if sfx in base and r['origin'] == 'pc-changed' else None
                f.write('%d\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%d\t%d\t%s\t%s\n' % (
                    i, i - PC_DLC_SHIFT if r['origin'] == 'xbox-dlc' else '', r['origin'], dlcs(r), c[0], c[1], c[2], use_level(r),
                    sum(1 for u in r['uses'] if u['level'] != 'candidate'), sum(1 for u in r['uses'] if u['level'] == 'candidate'),
                    esc(bt), esc(st[i] if i < len(st) else None)))
    with open(os.path.join(out, 'uses.tsv'), 'w', encoding='utf-8', newline='') as f:
        f.write('id\tlevel\tdlc\tfile\tsection_type\tsection_id\toffset\thow\txbox_check\tcopy_of\tscript_strings\n')
        for i in ids:
            for u in sorted(rows[i]['uses'], key=lambda u: (u['level'], u['file'], u['sid'], u['off'])):
                note = '; '.join(sorted({s for s in u.get('strings', ()) if 8 <= len(s) <= 80}))[:300]
                f.write('%d\t%s\t%s\t%s\t%d\t%d\t0x%x\t%s\t%s\t%s\t%s\n' % (i, u['level'], u['dlc'], u['file'], u['stype'], u['sid'],
                        u['off'], u['how'], u.get('check', ''), u.get('copy', ''), esc(note)))
    with open(os.path.join(out, 'unused.tsv'), 'w', encoding='utf-8', newline='') as f:
        f.write('id\torigin\tcategory\tcandidate_uses\ttext_en\n')
        for i in ids:
            if not proven(rows[i]):
                f.write('%d\t%s\t%s\t%d\t%s\n' % (i, rows[i]['origin'], rows[i]['cat'][0], len(rows[i]['uses']), esc(en[i])))
    with open(os.path.join(out, 'languages.tsv'), 'w', encoding='utf-8', newline='') as f:
        f.write('file\tspec\tlanguage_field\tlanguage_inferred_from_content\tshare\tsecond\tsecond_share\n')
        for sfx, (lang, st) in sorted(tables.items()):
            name, sc = langs[sfx]; o = sorted(sc.items(), key=lambda kv: -kv[1])
            f.write('locals.bin_%s\t0x%08x\t%d\t%s\t%.3f\t%s\t%.3f\n' % (sfx, SFX[sfx], lang, name, o[0][1], o[1][0], o[1][1]))
    with open(os.path.join(out, 'summary.txt'), 'w', encoding='utf-8') as f: f.write(info)
    write_html(os.path.join(out, 'texts.html'), tables, rows, langs, packtexts)

HTML = r'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>DLC Text Catalog</title><style>
:root{--bg:#fff;--fg:#1d1d1f;--mut:#6b6b70;--line:#e2e2e6;--head:#f4f4f6;--warn:#b3261e;--tag:#eef0f6}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#151517;--fg:#e8e8ea;--mut:#9a9aa2;--line:#2c2c31;--head:#1d1d21;--warn:#ff8a80;--tag:#23252e}}
:root[data-theme="dark"]{--bg:#151517;--fg:#e8e8ea;--mut:#9a9aa2;--line:#2c2c31;--head:#1d1d21;--warn:#ff8a80;--tag:#23252e}
body{margin:0;padding:16px;background:var(--bg);color:var(--fg);font:14px/1.4 system-ui,sans-serif}
h1{font-size:20px;margin:0 0 4px}p.m{color:var(--mut);margin:0 0 12px;white-space:pre-wrap}
.bar{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:10px;position:sticky;top:0;background:var(--bg);padding:6px 0;z-index:2}
select,input{font:inherit;padding:4px 6px;background:var(--bg);color:var(--fg);border:1px solid var(--line);border-radius:6px}
input[type=search]{flex:1;min-width:160px}.wrap{overflow-x:auto}
table{border-collapse:collapse;width:100%}th,td{border-bottom:1px solid var(--line);padding:4px 6px;vertical-align:top;text-align:left}
th{background:var(--head)}td.t{min-width:200px;white-space:pre-wrap}
.tag{background:var(--tag);border-radius:4px;padding:0 4px;font-size:12px;white-space:nowrap}.w{color:var(--warn)}
details{font-size:12px;color:var(--mut)}code{font-size:12px;word-break:break-all}
</style></head><body><h1>DLC Text Catalog</h1><p class="m" id="info"></p>
<div class="bar"><select id="cat"></select><select id="dlc"></select><select id="lvl"></select><select id="orig"></select>
<input type="search" id="q" placeholder="search text, id, file"><label><input type="checkbox" id="all" checked> all languages</label>
<span class="m" id="n"></span></div>
<div class="wrap"><table><thead id="th"></thead><tbody id="tb"></tbody></table></div>
<script>
const D=__DATA__;
const $=i=>document.getElementById(i);
function opts(el,name,vals){el.innerHTML='<option value="">'+name+': all</option>'+vals.map(v=>'<option>'+v+'</option>').join('')}
const uniq=k=>[...new Set(D.rows.flatMap(r=>String(r[k]).split(',')))].sort();
opts($('cat'),'category',uniq('cat'));opts($('dlc'),'DLC',uniq('dlc'));opts($('lvl'),'use',uniq('lvl'));opts($('orig'),'origin',uniq('origin'));
$('info').textContent=D.info;
const e=s=>String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
function draw(){const c=$('cat').value,d=$('dlc').value,l=$('lvl').value,o=$('orig').value,q=$('q').value.toLowerCase(),all=$('all').checked;
const L=all?D.langs:D.langs.slice(0,1);
$('th').innerHTML='<tr><th>id</th><th>category</th><th>DLC</th><th>where used</th>'+L.map(x=>'<th>'+e(x[1])+' <span class="tag">'+x[0]+'</span></th>').join('')+'</tr>';
const out=[];for(const r of D.rows){if(c&&r.cat!==c)continue;if(d&&!r.dlc.split(',').includes(d))continue;if(l&&r.lvl!==l)continue;if(o&&r.origin!==o)continue;
if(q&&!(String(r.id)===q||r.tx.some(t=>(t||'').toLowerCase().includes(q))||r.uses.some(u=>u.toLowerCase().includes(q))))continue;
const us=r.uses.length?'<details><summary>'+e(r.lvl)+' ('+r.uses.length+')'+(r.uses.some(u=>u.includes('DIFFERS')||u.startsWith('xbox-mapped'))?' <span class="w">differs</span>':'')+'</summary>'+r.uses.map(u=>'<div'+(u.includes('DIFFERS')||u.startsWith('xbox-mapped')?' class="w"':'')+'><code>'+e(u)+'</code></div>').join('')+'</details>':'<span class="tag">none</span>';
out.push('<tr><td>'+r.id+(r.xid!==''?'<br><span class="tag">xbox '+r.xid+'</span>':'')+'<br><span class="tag">'+e(r.origin)+'</span></td><td>'+e(r.cat)+'<br><span class="tag">'+e(r.clvl)+'</span> <span class="tag">'+e(r.rule)+'</span></td><td>'+e(r.dlc)+'</td><td>'+us+(r.px?'<details><summary>Xbox packs (English)</summary>'+e(r.px)+'</details>':'')+'</td>'+L.map((x,k)=>'<td class="t">'+e(r.tx[k])+'</td>').join('')+'</tr>')}
$('n').textContent=out.length+' of '+D.rows.length;$('tb').innerHTML=out.join('')}
for(const i of ['cat','dlc','lvl','orig','q','all'])$(i).addEventListener('input',draw);draw();
</script></body></html>'''

def write_html(path, tables, rows, langs, packtexts):
    sfxs = sorted(tables)
    data = dict(info='', langs=[(s, langs[s][0]) for s in sfxs], rows=[])
    for i in sorted(rows):
        r = rows[i]; x = i - PC_DLC_SHIFT
        px = ' | '.join('%s: %s' % (k, t[x]) for k, t in sorted(packtexts.items()) if r['origin'] == 'xbox-dlc' and x < len(t))
        data['rows'].append(dict(id=i, xid=x if r['origin'] == 'xbox-dlc' else '', origin=r['origin'], dlc=dlcs(r), cat=r['cat'][0],
                                 clvl=r['cat'][1], rule=r['cat'][2], lvl=use_level(r), px=px, uses=[use_text(u) for u in r['uses']],
                                 tx=[tables[s][1][i] if i < len(tables[s][1]) else None for s in sfxs]))
    data['info'] = ('Generated by tools/text_catalog.py (docs/CATALOGS.md). Game text: keep it local. Languages inferred from the content. '
                    'Use levels: structure / structure-xbox / converter = proven, candidate = value match only. '
                    'Category levels: evidence (proven use + the script strings) or heuristic (text pattern).')
    open(path, 'w', encoding='utf-8').write(HTML.replace('__DATA__', json.dumps(data, ensure_ascii=False).replace('</', '<\\/')))

# ------------------------------------------------------------------------------------------------ selftest / main
def selftest():
    """synthetic table (offset 0 = no text), language guess, the field rule on a synthetic init node, the Xbox -> PC
    rule and three category rules"""
    strs = ['', 'Press the button to open the door and the gate', 'Appuyez sur le bouton pour ouvrir la porte et le pont']
    offs = []; body = b''; hdr = 8 + 4 * len(strs)
    for k, s in enumerate(strs):
        if k == 0: offs.append(0); continue
        offs.append(hdr + len(body)); body += s.encode() + b'\0'
    lang, st = parse_table(struct.pack('<II', 1, len(strs)) + struct.pack('<%dI' % len(strs), *offs) + body)
    ok = lang == 1 and st[0] is None and st[2] == strs[2]
    ok &= guess_language(st[1:2])[0] == 'English' and guess_language(st[2:3])[0] == 'French'
    class W: pass
    W.lab = {o: ('init', 10, 1, min(o - 0x100, 64), 1) for o in range(0x100, 0x160, 4)}; W.targets = {0x100}
    d = bytearray(0x200); struct.pack_into('>H', d, 0x15c, 1297); struct.pack_into('<I', d, 0x15c, 5182)
    ok &= read_field(bytes(d), W, 0x100, 0x5c) == 5182
    struct.pack_into('>H', d, 0x15c, 1297); ok &= read_field(bytes(d), W, 0x100, 0x5c, '>', half=True) == 1297
    W.lab.pop(0x15c); ok &= read_field(bytes(d), W, 0x100, 0x5c) is None           # node too short -> no field
    ok &= expected_pc(1297, None) == 5182 and expected_pc(30, None) is None and expected_pc(30, {30: 52}) == 52
    rows = {i: dict(uses=[], cat=None) for i in (5201, 5222, 5300)}
    categorize(rows, {5201: 'HINT REVEALED - Press \u1811 to view', 5222: 'Transformer Hint', 5300: 'zz'})
    ok &= [rows[i]['cat'][0] for i in (5201, 5222, 5300)] == ['message', 'pda', 'unknown']
    print('selftest', 'ok' if ok else 'FAIL'); return ok

def main(argv):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--tree'); ap.add_argument('--manifest', default=os.path.join(REPO, 'docs', 'data', 'B289_uidebug.kit_manifest.json'))
    ap.add_argument('--pc', default=os.path.join(REPO, 'pc')); ap.add_argument('--xbox'); ap.add_argument('--out')
    ap.add_argument('--locmap', help='locmap_xbox_to_pc.json of tools/locals.py build: Xbox -> PC check of base ids too '
                    '(default: only the DLC rule, Xbox >= 1284 -> + 3885)')
    ap.add_argument('--selftest', action='store_true')
    a = ap.parse_args(argv)
    if a.selftest: return 0 if selftest() else 1
    import settings
    tree = settings.setting('tree_dir', a.tree, '--tree')
    out = a.out or os.path.join(settings.setting('out_dir', None, '--out'), 'catalog', 'texts')
    xbox = a.xbox or settings.setting('xbox_dlc_dir', None, '--xbox', required=False)
    tables = tree_tables(tree)
    if '001' not in tables: print('no local/locals.bin_001 under', tree); return 2
    base, bsrc = base_tables(a.pc)
    if not base: print('no PC base table (patch.000 / bigfile.000) under', a.pc); return 2
    langs = {s: guess_language(st) for s, (l, st) in tables.items()}
    locmap = {int(k): v for k, v in json.load(open(a.locmap))['map'].items()} if a.locmap else None
    packs = find_packs(xbox) if xbox else {}
    n = len(tables['001'][1]); bn = min(len(st) for _, st in base.values())
    print('tables', {s: len(st) for s, (l, st) in tables.items()}, 'base', bsrc, bn, 'xbox packs', sorted(packs) or '-')
    uses, natives, secfiles = scan(tree, a.manifest, set(range(bn, n)), packs)
    rows, extra = build(tables, base, uses, locmap, secfiles)
    en = tables['001'][1]
    categorize(rows, en)
    packtexts = xbox_pack_texts(packs) if packs else {}
    C = collections.Counter
    lines = ['tree %s' % tree, 'base table %s (%d ids), tree tables %d ids, Xbox packs %s, locmap %s' % (
                 bsrc, bn, n, ','.join(sorted(packs)) or '-', 'yes' if locmap else 'no (DLC rule only)'),
             'languages (inferred from content): ' + ', '.join('%s=%s (field %d)' % (s, langs[s][0], tables[s][0]) for s in sorted(tables)),
             'ids: %d %s' % (len(rows), dict(C(r['origin'] for r in rows.values()))),
             'ids per DLC of their proven uses: %s' % dict(C(d for r in rows.values() for d in (r['dlc'] or {'none'}))),
             'ids per category: %s' % dict(C(r['cat'][0] for r in rows.values())),
             'ids per category level: %s' % dict(C(r['cat'][1] for r in rows.values())),
             'ids per use level: proven %d, candidate only %d, none %d' % (
                 sum(1 for r in rows.values() if proven(r)), sum(1 for r in rows.values() if not proven(r) and r['uses']),
                 sum(1 for r in rows.values() if not r['uses'])),
             'use rows: %s' % dict(C(u['level'] for r in rows.values() for u in r['uses'])),
             'structure uses, Xbox check: %s' % dict(C(u['check'].split(':')[0].split(' (')[0] for u in uses
                                                       if u['level'] == 'structure' and u.get('check'))),
             'structure uses whose PC word differs from the mapped Xbox source word: %d in %d DRMs' % (len(extra), len({u['file'] for u in extra}))]
    oor = [u for u in uses if u['level'] == 'structure' and not 0 <= u['value'] < n]
    lines.append('structure uses outside the table (no row): %d, values %s, files %d' % (
        len(oor), sorted({u['value'] for u in oor}), len({u['file'] for u in oor})))
    if packtexts:     # self-check of the DLC rule: PC id = Xbox + 3885 holds the title-update (pack11) English text
        p11 = packtexts.get('pack11', []); dl = [i for i in rows if rows[i]['origin'] == 'xbox-dlc']
        lines.append('DLC rule check: %d of %d DLC ids have the pack11 English text' % (
            sum(1 for i in dl if i - PC_DLC_SHIFT < len(p11) and p11[i - PC_DLC_SHIFT] == (en[i] or '')), len(dl)))
    info = '\n'.join(lines) + '\n'
    write_outputs(out, tables, base, rows, langs, packtexts, info)
    print(info + 'wrote ' + os.path.abspath(out))
    return 0

if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
