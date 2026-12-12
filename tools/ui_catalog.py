#!/usr/bin/env python3
"""ui_catalog.py - UI script catalog of generalbank.drm: per screen script, the widget members (bitmap / text / ...)
with picture id, size and position; base PC copy against our patched copy (optionally the Xbox copy).

What is a widget member: a script member (root +0x2c SArray<DataMember>, tools/script_conv.py) of BaseType 10 whose
DataType union is a kind-B id reference of type 8 (a Script id). That Script is the member's type; its nativeName
(root +0x10) names it. Widget types are the native scripts below; a screen is every type-8 section with at least one
member of these types. The member's init pointer (+16) points at a word that points at the init block.

Init block layouts (offsets from the init block; levels: proven = relocation / data checked here on every instance,
inferred = consistent with all checks below but not read from code, unknown = raw only). See docs/CATALOGS.md.
  Common widget header (uibitmap, uitext, uidebugtext, uimeter, uidynamicbitmap: same field pattern in all five)
    +0x18 f32 x, +0x1c f32 y, +0x20 f32 z (depth)        inferred (UI units, centre 0, +y down)
    +0x24..+0x2c f32 vec3 (0.5,0.5,0.5 or = x,y,z)        unknown
    +0x34 f32 width, +0x38 f32 height                      inferred (UI units; 0 = not set)
    +0x40..+0x48 f32 rotation x,y,z (0 / 90 / 180)        inferred (degrees)
    +0x4c u32 colour ARGB                                   inferred
    +0x5c uibitmap: texture section id                     proven (kind-A id reference of type 5)
          uitext: locals.bin string index                  proven offline (every value is a valid index)
          uidebugtext: pointer to the literal text         proven (internal pointer to a C string)
    every other word of the header (+0x00..+0x14, +0x30, +0x3c, +0x50..+0x58) and of the type tail: raw
  uirenderimage (own layout)
    +0x08 f32 x, +0x0c f32 y (screen fraction 0..1)     inferred;  +0x10 f32 depth inferred
    +0x14 f32 width, +0x18 f32 height (screen fraction)   inferred;  +0x20 u32 colour inferred
    +0x24 / +0x28 / +0x2c pointers to C strings          proven; +0x28 = image name (e.g. dlc_outfit_costume_a) inferred

Sources (all read only; nothing is written outside --out):
  base  generalbank.drm of the PC install copy in --pc (patch.000 wins over bigfile.000), locals.bin English
  ours  --tree/generalbank.drm (our patched copy), locals from --tree/local/locals.bin_001 when present
  xbox  optional --xbox DIR: TitleUpdate.000 (wins) / layer1.000 / layer2.000, xenon-w\\generalbank.drm (evidence for
        the field layout only: the same checks run on it)

Usage (from the repository root):
  python -I tools/ui_catalog.py [--pc PC_DIR] [--tree MODS_DIR] [--xbox XBOX_DIR] [--out out/catalog/ui] [--no-png]
  python -I tools/ui_catalog.py --selftest      layout checks (and the same checks with deliberately wrong offsets,
                                                which must fail) on the base copy; exit 1 on any failure
Output: OUT/ui_catalog_<src>.tsv (one row per widget member), OUT/ui_screens_<src>.tsv (one row per screen),
        OUT/ui_fields.tsv (decoded fields with their level),
        OUT/ui_diff.tsv (base vs ours, per field; cause drm = generalbank words, locals = same text id, other string),
        OUT/ui_checks.txt (layout checks), OUT/index.html (one page, one section per screen, no external resources).
"""
import argparse, base64, collections, hashlib, html, io, math, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from archive import Archive
from names import crc
from drm import cdrm_decode, sections_with_data
import drm_reloc as R

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
DEF_PC = os.path.join(ROOT, 'pc')
DEF_TREE = os.path.join(ROOT, 'work', 'baseline', 'B290_texcount', 'mods')
DEF_OUT = os.path.join(ROOT, 'out', 'catalog', 'ui')
GB = 'generalbank.drm'
LOC_EN = 0xfffff7e1                     # locals.bin specMask of the English table (language 0)

HDR_TYPES = ('uibitmap', 'uitext', 'uidebugtext', 'uimeter', 'uidynamicbitmap')
RENDER = 'uirenderimage'
WIDGETS = HDR_TYPES + (RENDER,)
# earlier work on these screens (docs/ENGINE.md 7.2, tools/menu_dlc_patch.py, tools/dlc_text_cov.py); a hint only
NOTES = {6: 'loading screen (DLC costume images)', 7: 'UIPause ring menu (main menu and pause)',
         9: 'uidebugtext layout pair: PC 9 member 1 = Xbox retail 10 member 1 (docs/ENGINE.md 7.2)',
         104: 'DLC mission list (PLAY MISSION)', 105: 'DLC mission list: "packs unavailable" message'}

# field tables: (name, offset, kind, level); kind f = f32, u = u32, c = colour, x = content (type dependent)
HDR_FIELDS = [('x', 0x18, 'f', 'inferred'), ('y', 0x1c, 'f', 'inferred'), ('z', 0x20, 'f', 'inferred'),
              ('v2x', 0x24, 'f', 'unknown'), ('v2y', 0x28, 'f', 'unknown'), ('v2z', 0x2c, 'f', 'unknown'),
              ('w', 0x34, 'f', 'inferred'), ('h', 0x38, 'f', 'inferred'),
              ('rx', 0x40, 'f', 'inferred'), ('ry', 0x44, 'f', 'inferred'), ('rz', 0x48, 'f', 'inferred'),
              ('colour', 0x4c, 'c', 'inferred'), ('content', 0x5c, 'x', 'proven')]
REN_FIELDS = [('x', 0x08, 'f', 'inferred'), ('y', 0x0c, 'f', 'inferred'), ('z', 0x10, 'f', 'inferred'),
              ('w', 0x14, 'f', 'inferred'), ('h', 0x18, 'f', 'inferred'), ('colour', 0x20, 'c', 'inferred'),
              ('s0', 0x24, 's', 'proven'), ('image', 0x28, 's', 'proven'), ('s2', 0x2c, 's', 'proven')]
RAW_END = {'uitext': 0x80, 'uidebugtext': 0x80}     # init words dumped raw up to here (others: 0x64 / 0x40)


# ------------------------------------------------------------------------------------------------ inputs
def read_archive(paths, name, endian, spec=None):
    for p in paths:
        if not os.path.exists(p): continue
        a = Archive(p, endian)
        r = [x for x in a.find(crc(name)) if spec is None or x['spec'] == spec]
        if r: return a.read(r[0]), p
    return None, None

def load_sources(args):
    """-> {src: dict(raw=DRM bytes, e=endian, where=label, loc=[bytes] or None)}"""
    out = {}
    pcs = [os.path.join(args.pc, 'patch.000'), os.path.join(args.pc, 'bigfile.000')]
    b, p = read_archive(pcs, 'pc-w\\' + GB, 'le')
    if b is None: sys.exit('no pc-w\\%s in %s' % (GB, ' / '.join(pcs)))
    lb, _ = read_archive(pcs, 'pc-w\\local\\locals.bin', 'le', LOC_EN)
    out['base'] = dict(raw=cdrm_decode(b, 'le'), e='le', where='%s pc-w\\%s' % (os.path.basename(p), GB),
                       loc=parse_locals(lb, 'le'))
    if args.tree:
        tp = os.path.join(args.tree, GB)
        if os.path.exists(tp):
            lp = os.path.join(args.tree, 'local', 'locals.bin_001')
            out['ours'] = dict(raw=cdrm_decode(open(tp, 'rb').read(), 'le'), e='le', where=tp,
                               loc=parse_locals(open(lp, 'rb').read(), 'le') if os.path.exists(lp) else out['base']['loc'])
        else:
            print('note: no %s, catalog of the base copy only' % tp)
    if args.xbox:
        xs = [os.path.join(args.xbox, n) for n in ('TitleUpdate.000', 'layer1.000', 'layer2.000')]
        b, p = read_archive(xs, 'xenon-w\\' + GB, 'be')
        if b is None: sys.exit('no xenon-w\\%s in %s' % (GB, args.xbox))
        out['xbox'] = dict(raw=cdrm_decode(b, 'be'), e='be', where='%s xenon-w\\%s' % (os.path.basename(p), GB), loc=None)
    return out

def parse_locals(b, e):
    if b is None: return None
    import locals as L
    return L.parse(b, e)[1]


# ------------------------------------------------------------------------------------------------ DRM model
class Gb:
    """one generalbank: sections, textures, scripts (relocations parsed per script)."""
    def __init__(self, raw, e, loc=None):
        self.e, self.E, self.loc = e, ('>' if e == 'be' else '<'), loc
        self.hdr, self.secs = sections_with_data(raw, e)
        self.tex = {s['id']: s for s in self.secs if s['type'] == 5 and s['data']}
        self.scr = {s['id']: s for s in self.secs if s['type'] == 8 and s['data']}
        self._rel = {}
        self.native = {}
        for sid in self.scr:
            n = self.cstr_ptr(sid, 0x10)
            if n: self.native[sid] = n

    def rel(self, sid):
        if sid not in self._rel:
            s = self.scr[sid]; r = R.parse(s['reloc'], self.e)
            self._rel[sid] = (s['data'], dict(r.internal), {o: t for t, o in r.idref_a}, {o: t for t, o in r.idref})
        return self._rel[sid]

    def u32(self, d, o):
        return struct.unpack_from(self.E + 'I', d, o)[0] if 0 <= o and o + 4 <= len(d) else None
    def f32(self, d, o):
        return struct.unpack_from(self.E + 'f', d, o)[0] if 0 <= o and o + 4 <= len(d) else None

    def cstr_ptr(self, sid, o):
        d, it, _, _ = self.rel(sid)
        t = it.get(o)
        if t is None: return None
        z = d.find(b'\0', t)
        return d[t:z].decode('latin1') if z >= 0 else None

    def super_chain(self, sid):
        """[(id, native or None)] from the script's super (root +0x18, kind-B id type 8) up, inside this DRM"""
        out, seen = [], {sid}
        while sid in self.scr:
            d, it, ia, ib = self.rel(sid)
            if ib.get(0x18) != 8: break
            sid = self.u32(d, 0x18)
            if sid in seen: break
            seen.add(sid); out.append((sid, self.native.get(sid)))
        return out

    def tex_info(self, tid):
        s = self.tex.get(tid)
        if s is None: return None
        d = s['data']
        w, h = struct.unpack_from(self.E + 'HH', d, 0x10)
        return dict(w=w, h=h, fmt=d[4:8], md5=hashlib.md5(d).hexdigest()[:8], magic=d[:4])

    def members(self, sid):
        """[(index, entry offset, tag, userType, type script id or None, instance offset, name sym, init block)]"""
        d, it, ia, ib = self.rel(sid)
        if 0x2c not in it: return []
        t = it[0x2c]; n = self.u32(d, t - 4)
        out = []
        for k in range(n or 0):
            a = t + 20 * k
            tag, ut = struct.unpack_from(self.E + 'IH', d, a)
            off, sym = struct.unpack_from(self.E + 'HH', d, a + 12)
            ty = self.u32(d, a + 8) if ib.get(a + 8) == 8 else None
            ip = it.get(a + 16)
            blk = it.get(ip) if ip is not None else None
            out.append((k, a, tag, ut, ty, off, sym, blk))
        return out


# ------------------------------------------------------------------------------------------------ catalog rows
def widget_kind(g, ty):
    n = g.native.get(ty)
    return n if n in WIDGETS else None

def fval(g, d, b, o, kind, ia, it):
    if kind == 'f':
        v = g.f32(d, b + o)
        return None if v is None else round(v, 5)
    if kind == 's':
        t = it.get(b + o)
        if t is None: return None
        z = d.find(b'\0', t)
        return d[t:z].decode('latin1')
    return g.u32(d, b + o)

def rows_of(g, src):
    """catalog rows (one per widget member) of one generalbank"""
    rows = []
    for sid in sorted(g.scr):
        mem = g.members(sid)
        if not any(widget_kind(g, m[4]) for m in mem if m[4] is not None): continue
        d, it, ia, ib = g.rel(sid)
        for k, a, tag, ut, ty, off, sym, blk in mem:
            kind = widget_kind(g, ty) if ty is not None else None
            if kind is None: continue
            r = dict(src=src, script=sid, member=k, entry=a, name_sym=sym, inst_off=off, user_type=ut, wtype=kind,
                     type_script=ty, block=blk, levels={})
            if blk is None:
                r['note'] = 'no init block'; rows.append(r); continue
            fields = REN_FIELDS if kind == RENDER else HDR_FIELDS
            used = set()
            for name, o, fk, lev in fields:
                o2 = o
                used.add(o2)
                if fk == 'x':
                    w = g.u32(d, blk + o2)
                    if kind == 'uibitmap':
                        r['tex_id'] = w; r['tex_reloc'] = ia.get(blk + o2) == 5
                        ti = g.tex_info(w) if (w and r['tex_reloc']) else None
                        r['tex'] = ti
                    elif kind == 'uitext':
                        r['text_id'] = w
                        L = g.loc
                        r['text'] = (L[w].decode('utf8', 'replace') if L is not None and w is not None and 0 < w < len(L) else None)
                    elif kind == 'uidebugtext':
                        t = it.get(blk + o2)
                        r['text'] = None if t is None else d[t:d.find(b'\0', t)].decode('latin1')
                        r['text_ptr'] = t is not None
                    else:
                        r['content'] = w
                    r['levels']['content'] = lev
                    continue
                r[name] = fval(g, d, blk, o2, fk, ia, it)
                r['levels'][name] = lev
            end = RAW_END.get(kind, 0x40 if kind == RENDER else 0x64)
            raw = []
            for o in range(0, end, 4):
                if o in used or blk + o + 4 > len(d): continue
                if blk + o in it: raw.append('%02x:ptr' % o); continue
                raw.append('%02x:%08x' % (o, g.u32(d, blk + o)))
            r['raw'] = ' '.join(raw)
            r['words'] = d[blk:blk + end]
            rows.append(r)
    return rows

def screens_of(g, rows):
    """{script id: dict(chain, n_widgets, per type counts, other member type counts)}"""
    out = {}
    by = collections.defaultdict(list)
    for r in rows: by[r['script']].append(r)
    for sid, rs in by.items():
        other = collections.Counter()
        for k, a, tag, ut, ty, off, sym, blk in g.members(sid):
            if ty is not None and widget_kind(g, ty) is None:
                other[g.native.get(ty, 'script %d' % ty)] += 1
            elif ty is None and tag & 0xf in (6, 7):
                other['array/dynarray'] += 1
        d, it, ia, ib = g.rel(sid)
        out[sid] = dict(chain=g.super_chain(sid), counts=collections.Counter(r['wtype'] for r in rs),
                        other=other, name_sym=struct.unpack_from(g.E + 'H', d, 8)[0], size=len(d),
                        nmem=len(g.members(sid)))
    return out


# ------------------------------------------------------------------------------------------------ layout checks
def frac(ok, n):
    return ok / n if n else 0.0

def instances(g):
    """[(script, member, widget type, init block, data, internal, kind-A ids)] of every widget member with an init block"""
    out = []
    for sid in sorted(g.scr):
        d, it, ia, ib = g.rel(sid)
        for k, a, tag, ut, ty, off, sym, blk in g.members(sid):
            kind = widget_kind(g, ty) if ty is not None else None
            if kind and blk is not None: out.append((sid, k, kind, blk, d, it, ia))
    return out

def checks(g, sh=0):
    """the layout evidence. Each check reads its own field offsets + sh (sh != 0 = deliberately wrong offsets, the
    negative control) -> [(name, ok count, total, fraction, threshold)], (median texels per UI unit, count)"""
    I = instances(g)
    F = lambda d, o: g.f32(d, o)
    res = []
    bm = [x for x in I if x[2] == 'uibitmap']
    # 1 picture id: every non-zero word is a kind-A id reference of type 5 naming a texture section of this DRM
    nz = [(x, g.u32(x[4], x[3] + 0x5c + sh)) for x in bm]
    nz = [(x, v) for x, v in nz if v]
    res.append(('uibitmap +0x5c: non-zero value carries a type-5 id relocation and names a texture of this DRM',
                sum(1 for x, v in nz if x[6].get(x[3] + 0x5c + sh) == 5 and v in g.tex), len(nz), 0.99))
    # 2 size: w/h equals the texture's aspect ratio (15 %) where both are set; textures >= 32 texels both ways
    #   (strips such as 512x8 / 1024x4 gradients are stretched on purpose and say nothing about the field)
    sz, tpu = [], []
    for x in bm:
        tid = g.u32(x[4], x[3] + 0x5c)
        t = g.tex_info(tid) if x[6].get(x[3] + 0x5c) == 5 else None
        if not t or min(t['w'], t['h']) < 32: continue
        w, h = F(x[4], x[3] + 0x34 + sh), F(x[4], x[3] + 0x38 + sh)
        if not (w and h and 1e-4 < w < 1e4 and 1e-4 < h < 1e4): continue
        sz.append(abs(math.log((w / h) / (t['w'] / t['h']))) < math.log(1.15)); tpu.append(t['w'] / w)
    res.append(('uibitmap w/h (+0x34/+0x38) matches the texture aspect ratio within 15 % (textures >= 32x32)',
                sum(sz), len(sz), 0.8))
    # 3 position: x, y inside the screen range (|x| <= 20, |y| <= 12 UI units) and not one constant value
    hw = [x for x in I if x[2] in HDR_TYPES]
    xy = [(F(x[4], x[3] + 0x18 + sh), F(x[4], x[3] + 0x1c + sh)) for x in hw]
    ok = sum(1 for a, b in xy if a is not None and b is not None and abs(a) <= 20 and abs(b) <= 12)
    var = len({a for a, b in xy}) >= 10 and len({b for a, b in xy}) >= 10
    res.append(('header widgets: x, y (+0x18/+0x1c) within |x| <= 20, |y| <= 12, both vary (>= 10 values)',
                ok if var else 0, len(hw), 0.95))
    # 4 rotation: only multiples of 90 degrees, and not all zero
    rr = [[F(x[4], x[3] + o + sh) for o in (0x40, 0x44, 0x48)] for x in hw]
    ok = sum(1 for v in rr if all(c is not None and abs(c) <= 360 and c % 90 == 0 for c in v))
    nzr = sum(1 for v in rr if any(v))
    res.append(('header widgets: rx, ry, rz (+0x40..+0x48) multiples of 90 degrees, some non-zero',
                ok if nzr else 0, len(hw), 0.99))
    # 5 text id: every uitext word is 0 or a valid non-empty locals index, and the values vary
    tx = [g.u32(x[4], x[3] + 0x5c + sh) for x in I if x[2] == 'uitext']
    if g.loc is not None:
        ok = sum(1 for v in tx if v == 0 or (v is not None and 0 < v < len(g.loc) and g.loc[v]))
        res.append(('uitext +0x5c: 0 or a non-empty locals.bin string, >= 10 distinct values',
                    ok if len(set(tx)) >= 10 else 0, len(tx), 0.99))
    dt = [x for x in I if x[2] == 'uidebugtext']
    res.append(('uidebugtext +0x5c: internal pointer to a C string', sum(1 for x in dt if x[3] + 0x5c + sh in x[5]), len(dt), 0.99))
    # 6 render image: centre and size are screen fractions; the image name a non-empty string
    ri = [x for x in I if x[2] == RENDER]
    ok = sum(1 for x in ri if all(F(x[4], x[3] + o + sh) is not None and -0.01 <= F(x[4], x[3] + o + sh) <= 1.01
                                   for o in (0x08, 0x0c, 0x14, 0x18)))
    res.append(('uirenderimage x, y, w, h (+0x08/+0x0c/+0x14/+0x18) within 0..1', ok, len(ri), 0.9))
    def cs(x, o):
        t = x[5].get(x[3] + o)
        return x[4][t:x[4].find(b'\0', t)] if t is not None else b''
    res.append(('uirenderimage +0x28: pointer to a non-empty C string', sum(1 for x in ri if cs(x, 0x28 + sh)), len(ri), 0.9))
    tpu.sort()
    return [(n, ok, tot, frac(ok, tot), th) for n, ok, tot, th in res], (tpu[len(tpu) // 2] if tpu else None, len(tpu))

def check_text(g, label):
    lines = []
    good, tpu = checks(g)
    allok = True
    lines.append('== %s: layout checks (correct offsets; each must pass)' % label)
    for n, ok, tot, f, th in good:
        p = tot > 0 and f >= th
        allok &= p
        lines.append('  %-4s %5d / %-5d %6.1f %%  %s' % ('PASS' if p else 'FAIL', ok, tot, 100 * f, n))
    if tpu[0]: lines.append('  info  median texture texels per UI unit (uibitmap, %d pictures): %.1f' % (tpu[1], tpu[0]))
    for sh in (4, -4):
        bad, _ = checks(g, sh)
        lines.append('== %s: same checks with every field offset moved by %+d (sanity: they must fail)' % (label, sh))
        for (n, ok, tot, f, th) in bad:
            p = tot > 0 and f >= th
            lines.append('  %-4s %5d / %-5d %6.1f %%  %s' % ('pass' if p else 'fail', ok, tot, 100 * f, n))
        nfail = sum(1 for (n, ok, tot, f, th) in bad if not (tot > 0 and f >= th))
        allok &= nfail == len(bad)
        lines.append('  -> %d of %d checks fail with the moved offsets' % (nfail, len(bad)))
    return lines, allok


# ------------------------------------------------------------------------------------------------ diff
DIFF_KEYS = ('wtype', 'x', 'y', 'z', 'v2x', 'v2y', 'v2z', 'w', 'h', 'rx', 'ry', 'rz', 'colour', 'tex_id', 'text_id',
             'text', 'image', 's0', 's2', 'content', 'raw')

def diff_rows(base, ours):
    """[(script, member, field, base value, our value, cause)]; a member only on one side gives field '(member)'.
    cause: 'drm' = the generalbank words differ; 'locals' = same text id, the string table differs."""
    A = {(r['script'], r['member']): r for r in base}
    B = {(r['script'], r['member']): r for r in ours}
    out = []
    for k in sorted(set(A) | set(B)):
        a, b = A.get(k), B.get(k)
        if a is None or b is None:
            out.append(k + ('(member)', a and a['wtype'], b and b['wtype'], 'drm')); continue
        for f in DIFF_KEYS:
            if a.get(f) != b.get(f):
                loc = f == 'text' and a['wtype'] == 'uitext' and a.get('text_id') == b.get('text_id')
                out.append(k + (f, a.get(f), b.get(f), 'locals' if loc else 'drm'))
        ta, tb = a.get('tex'), b.get('tex')
        if ta and tb and ta['md5'] != tb['md5']: out.append(k + ('texture data', ta['md5'], tb['md5'], 'drm'))
    return out


# ------------------------------------------------------------------------------------------------ output
def fmt(v):
    if v is None: return ''
    if isinstance(v, float): return '%g' % v
    if isinstance(v, bool): return '1' if v else '0'
    if isinstance(v, int) and v > 0xffff: return '0x%08x' % v
    return str(v).replace('\t', ' ').replace('\n', '\\n')

COLS = ['src', 'script', 'member', 'name_sym', 'inst_off', 'wtype', 'type_script', 'user_type', 'block', 'x', 'y', 'z',
        'w', 'h', 'rx', 'ry', 'rz', 'v2x', 'v2y', 'v2z', 'colour', 'tex_id', 'tex_where', 'tex_size', 'text_id', 'text',
        'image', 's0', 's2', 'content', 'raw', 'note']

def tsv_line(r):
    r = dict(r)
    t = r.get('tex')
    if r.get('wtype') == 'uibitmap' and r.get('block') is not None:
        r['tex_where'] = 'none' if not r.get('tex_id') else ('generalbank' if t else ('not in generalbank' if r.get('tex_reloc') else 'no relocation'))
    r['tex_size'] = '%dx%d' % (t['w'], t['h']) if t else ''
    r['block'] = '0x%x' % r['block'] if r.get('block') is not None else ''
    r['inst_off'] = '0x%x' % r['inst_off']
    return '\t'.join(fmt(r.get(c)) for c in COLS)

KIND = {'f': 'f32', 'c': 'u32 ARGB', 's': 'pointer to C string', 'x': 'u32 / pointer (content)'}
CONTENT = {'uibitmap': 'texture section id (kind-A id relocation type 5)', 'uitext': 'locals.bin string index',
           'uidebugtext': 'pointer to the literal text', 'uimeter': 'raw', 'uidynamicbitmap': 'raw'}

def field_table():
    """[(types, field, offset, kind, level)] of the decoded fields (the docstring's table, from HDR_FIELDS / REN_FIELDS)"""
    out = []
    for name, o, k, lev in HDR_FIELDS:
        if k == 'x':
            for t in HDR_TYPES:
                out.append((t, 'content: ' + CONTENT[t], o, KIND[k], lev if CONTENT[t] != 'raw' else 'unknown'))
        else:
            out.append((', '.join(HDR_TYPES), name, o, KIND[k], lev))
    for name, o, k, lev in REN_FIELDS:
        out.append((RENDER, name + (' (image name: inferred)' if name == 'image' else ''), o, KIND[k], lev))
    return out

def write_tsv(path, rows):
    with open(path, 'w', encoding='utf8', newline='\n') as f:
        f.write('\t'.join(COLS) + '\n')
        for r in rows: f.write(tsv_line(r) + '\n')

def thumb(g, tid, cache, size=48):
    if tid in cache: return cache[tid]
    uri = None
    try:
        import tex_convert as T
        from PIL import Image
        s = g.tex[tid]
        im = Image.fromarray(T.pc_image(s['data']), 'RGBA')
        im.thumbnail((size, size))
        b = io.BytesIO(); im.save(b, 'PNG')
        uri = 'data:image/png;base64,' + base64.b64encode(b.getvalue()).decode()
    except Exception:                # preview only; a texture we cannot decode just has no picture
        uri = None
    cache[tid] = uri
    return uri

CSS = """
:root{--bg:#fbfbfa;--fg:#1d1d1f;--mut:#6b6b70;--line:#dcdcdf;--card:#fff;--acc:#2f62b0;--chg:#fff1c2;--chgfg:#5a4300;--chk:#e8f0e8}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--bg:#17181a;--fg:#e8e8ea;--mut:#9a9aa2;--line:#33343a;--card:#1f2023;--acc:#8fb3f0;--chg:#4a3c10;--chgfg:#ffe7a0;--chk:#1f2b20}}
:root[data-theme="dark"]{--bg:#17181a;--fg:#e8e8ea;--mut:#9a9aa2;--line:#33343a;--card:#1f2023;--acc:#8fb3f0;--chg:#4a3c10;--chgfg:#ffe7a0;--chk:#1f2b20}
body{background:var(--bg);color:var(--fg);font:14px/1.45 system-ui,-apple-system,Segoe UI,sans-serif;margin:0;padding:16px}
main{max-width:1500px;margin:0 auto} h1{font-size:22px;margin:4px 0 8px} h2{font-size:17px;margin:28px 0 6px}
.mut{color:var(--mut)} code,td.m{font-family:ui-monospace,Consolas,monospace;font-size:12px}
.card{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:10px 12px;margin:8px 0}
.wrap{overflow-x:auto} table{border-collapse:collapse;width:100%} th,td{border-bottom:1px solid var(--line);padding:3px 6px;text-align:left;vertical-align:top;white-space:nowrap}
th{position:sticky;top:0;background:var(--card);font-weight:600;font-size:12px} td.t{white-space:normal;min-width:160px;max-width:360px}
tr.chg td{background:var(--chg);color:var(--chgfg)} td.chg{background:var(--chg);color:var(--chgfg);font-weight:600}
nav a{margin-right:10px;color:var(--acc)} a{color:var(--acc)} img{image-rendering:pixelated;background:repeating-conic-gradient(#999 0 25%,#ccc 0 50%) 0 0/8px 8px}
pre{white-space:pre-wrap;background:var(--chk);padding:8px;border-radius:6px;font-size:12px}
svg{background:var(--card);border:1px solid var(--line);border-radius:6px;max-width:100%;height:auto}
"""

def svg_layout(rows):
    """sketch of header widgets with x, y, w, h set (UI units, +y down; drawing the rectangle centred on x, y is an assumption)"""
    W, H, S = 40.0, 24.0, 16
    els = ['<rect x="0" y="0" width="%d" height="%d" fill="none" stroke="currentColor" stroke-opacity=".2"/>' % (W * S, H * S)]
    for r in rows:
        if r['wtype'] not in HDR_TYPES or r.get('x') is None: continue
        x, y = r['x'], r['y']
        w, h = (r.get('w') or 0), (r.get('h') or 0)
        if not (abs(x) <= 20 and abs(y) <= 12): continue
        if w <= 0 or h <= 0 or w > 40 or h > 24: w, h = 0.4, 0.4
        cx, cy = (x + W / 2) * S, (H / 2 + y) * S
        col = {'uibitmap': '#2f62b0', 'uitext': '#2e8540', 'uidebugtext': '#a05a00', 'uimeter': '#8e3ea0'}.get(r['wtype'], '#777')
        els.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" fill-opacity=".10" stroke="%s" stroke-width="1"><title>m%d %s (%g, %g) %gx%g</title></rect>'
                   % (cx - w * S / 2, cy - h * S / 2, w * S, h * S, col, col, r['member'], r['wtype'], x, y, w, h))
    return ('<svg viewBox="0 0 %d %d" width="%d" role="img" aria-label="widget layout sketch">%s</svg>'
            % (W * S, H * S, W * S, ''.join(els)))

def write_html(path, G, ROWS, SCR, DIFF, CHK, png):
    esc = html.escape
    chg = collections.defaultdict(set)
    for sid, k, f, a, b, why in DIFF: chg[sid, k].add(f)
    tc = {}
    out = ['<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
           '<title>UI Script Catalog</title><style>%s</style></head><body><main>' % CSS,
           '<h1>UI script catalog: generalbank.drm</h1>',
           '<p class="mut">Widget members of every screen script. Field levels: <b>proven</b> (relocation / data check on every instance), '
           '<b>inferred</b> (consistent with the checks, not read from code), <b>unknown</b> (raw words). Coordinates of header widgets are UI units '
           '(centre 0, +y down, inferred); uirenderimage uses screen fractions (inferred). Highlighted cells differ between base and ours.</p>',
           '<div class="card"><b>Sources</b><ul>']
    for s, g in G.items():
        out.append('<li><b>%s</b>: <code>%s</code> - %d sections, %d scripts, %d textures, %d widget members in %d screens</li>'
                   % (s, esc(g.where), len(g.secs), len(g.scr), len(g.tex), len(ROWS[s]), len(SCR[s])))
    out.append('</ul></div><h2>Field layout</h2><div class="card wrap"><table><tr><th>types</th><th>offset</th><th>field</th><th>kind</th><th>level</th></tr>')
    for typ, name, o, k, lev in field_table():
        out.append('<tr><td>%s</td><td class="m">+0x%02x</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (esc(typ), o, esc(name), k, lev))
    out.append('</table></div><h2>Layout checks</h2><pre>%s</pre>' % esc('\n'.join(CHK)))
    if 'ours' in G:
        out.append('<h2>Base vs ours</h2><div class="card wrap"><table><tr><th>script</th><th>member</th><th>field</th><th>base</th><th>ours</th><th>cause</th></tr>')
        for sid, k, f, a, b, why in DIFF:
            out.append('<tr><td><a href="#s%d">%d</a></td><td>%d</td><td>%s</td><td class="m t">%s</td><td class="m t">%s</td><td>%s</td></tr>'
                       % (sid, sid, k, esc(f), esc(fmt(a)), esc(fmt(b)), why))
        if not DIFF: out.append('<tr><td colspan="6">no difference in widget members</td></tr>')
        out.append('</table></div>')
    main = 'ours' if 'ours' in G else 'base'
    g = G[main]
    ids = sorted(set(SCR['base']) | set(SCR.get('ours', {})))
    out.append('<h2>Screens (%d)</h2><nav>%s</nav>' % (len(ids), ' '.join('<a href="#s%d">%d</a>' % (i, i) for i in ids)))
    for sid in ids:
        sc = SCR[main].get(sid) or SCR['base'][sid]
        chain = ' &rarr; '.join('%d%s' % (i, ' (%s)' % esc(n) if n else '') for i, n in sc['chain']) or '-'
        cnt = ', '.join('%s %d' % (k, v) for k, v in sorted(sc['counts'].items()))
        oth = ', '.join('%s %d' % (k, v) for k, v in sc['other'].most_common(8))
        out.append('<h2 id="s%d">Script %d%s</h2>' % (sid, sid, (' - ' + esc(NOTES[sid])) if sid in NOTES else ''))
        out.append('<div class="card">super chain: %s &middot; name Symbol %d &middot; %d members &middot; widgets: %s'
                   '<br><span class="mut">other member types: %s</span></div>' % (chain, sc['name_sym'], sc['nmem'], cnt, esc(oth) or '-'))
        rs = [r for r in ROWS[main] if r['script'] == sid]
        out.append(svg_layout(rs))
        out.append('<div class="wrap"><table><tr><th>#</th><th>name sym</th><th>type</th><th>picture</th><th>tex id</th><th>tex size</th>'
                   '<th>x</th><th>y</th><th>z</th><th>w</th><th>h</th><th>rot</th><th>colour</th><th>text / image</th><th>raw (other words)</th></tr>')
        for r in rs:
            c = chg.get((sid, r['member']), set())
            def td(key, val=None, cls='m'):
                v = fmt(r.get(key)) if val is None else val
                return '<td class="%s%s">%s</td>' % (cls, ' chg' if key in c else '', esc(v))
            pic = ''
            t = r.get('tex')
            if png and t and main != 'xbox' and t['magic'] == b'PCD9':
                u = thumb(g, r['tex_id'], tc)
                if u: pic = '<img src="%s" alt="texture %d" width="%d" height="%d">' % (u, r['tex_id'], min(48, t['w'] * 48 // max(t['w'], t['h'])), min(48, t['h'] * 48 // max(t['w'], t['h'])))
            txt = r.get('text') or r.get('image') or ''
            if r.get('text_id'): txt = '[%d] %s' % (r['text_id'], txt)
            rot = '' if r.get('rx') is None else '%g/%g/%g' % (r['rx'], r['ry'], r['rz'])
            out.append('<tr%s><td>%d</td><td>%d</td><td>%s</td><td>%s</td>%s<td class="m">%s</td>%s%s%s%s%s<td class="m">%s</td>%s<td class="t%s">%s</td><td class="m t">%s</td></tr>'
                       % (' class="chg"' if '(member)' in c else '', r['member'], r['name_sym'], esc(r['wtype']), pic, td('tex_id'),
                          '%dx%d' % (t['w'], t['h']) if t else '', td('x'), td('y'), td('z'), td('w'), td('h'), rot, td('colour'),
                          ' chg' if c & {'text', 'text_id', 'image'} else '', esc(txt), esc(r.get('raw') or r.get('note') or '')))
        out.append('</table></div>')
    out.append('<p class="mut">Generated by tools/ui_catalog.py. Output stays local (derived from game data).</p></main></body></html>')
    with open(path, 'w', encoding='utf8', newline='\n') as f:
        f.write('\n'.join(out))


# ------------------------------------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--pc', default=DEF_PC, help='PC install copy with patch.000 / bigfile.000 (default: <repo>/pc)')
    ap.add_argument('--tree', default=DEF_TREE, help='our mods tree with generalbank.drm (default: <repo>/work/baseline/B290_texcount/mods); "" = none')
    ap.add_argument('--xbox', default=None, help='Xbox base layers dir (TitleUpdate.000 / layer1.000 / layer2.000), optional')
    ap.add_argument('--out', default=DEF_OUT, help='output dir (default: <repo>/out/catalog/ui)')
    ap.add_argument('--no-png', action='store_true', help='no texture previews in the HTML')
    ap.add_argument('--selftest', action='store_true', help='layout checks on the base copy only; exit 1 on failure')
    args = ap.parse_args()
    if args.selftest: args.tree = ''; args.xbox = None
    srcs = load_sources(args)
    G = {}
    for s, v in srcs.items():
        G[s] = Gb(v['raw'], v['e'], v['loc']); G[s].where = v['where']
    CHK, allok = [], True
    for s, g in G.items():
        lines, ok = check_text(g, s)
        CHK += lines; allok &= ok
    if args.selftest:
        print('\n'.join(CHK))
        # costume screen: script 6 must hold the dlc_outfit render images
        names = [r.get('image') for r in rows_of(G['base'], 'base') if r['script'] == 6 and r['wtype'] == RENDER]
        n = sum(1 for x in names if x and x.startswith('dlc_outfit_costume_'))
        print('%s  script 6 holds %d dlc_outfit_costume_* render images (expected 16: a..p)' % ('PASS' if n == 16 else 'FAIL', n))
        allok &= n == 16
        print('selftest', 'OK' if allok else 'FAILED')
        return 0 if allok else 1
    os.makedirs(args.out, exist_ok=True)
    ROWS = {s: rows_of(g, s) for s, g in G.items()}
    SCR = {s: screens_of(g, ROWS[s]) for s, g in G.items()}
    for s in G:
        write_tsv(os.path.join(args.out, 'ui_catalog_%s.tsv' % s), ROWS[s])
        with open(os.path.join(args.out, 'ui_screens_%s.tsv' % s), 'w', encoding='utf8', newline='\n') as f:
            f.write('script\tname_sym\tsuper_chain\tmembers\twidgets\tother_member_types\tnote\n')
            for sid, sc in sorted(SCR[s].items()):
                f.write('%d\t%d\t%s\t%d\t%s\t%s\t%s\n' % (
                    sid, sc['name_sym'], ' > '.join('%d%s' % (i, '(%s)' % n if n else '') for i, n in sc['chain']),
                    sc['nmem'], ', '.join('%s %d' % kv for kv in sorted(sc['counts'].items())),
                    ', '.join('%s %d' % kv for kv in sc['other'].most_common()), NOTES.get(sid, '')))
    DIFF = diff_rows(ROWS['base'], ROWS['ours']) if 'ours' in G else []
    with open(os.path.join(args.out, 'ui_diff.tsv'), 'w', encoding='utf8', newline='\n') as f:
        f.write('script\tmember\tfield\tbase\tours\tcause\n')
        for row in DIFF: f.write('\t'.join(fmt(x) for x in row) + '\n')
    with open(os.path.join(args.out, 'ui_fields.tsv'), 'w', encoding='utf8', newline='\n') as f:
        f.write('types\toffset\tfield\tkind\tlevel\n')
        for typ, name, o, k, lev in field_table(): f.write('%s\t+0x%02x\t%s\t%s\t%s\n' % (typ, o, name, k, lev))
    with open(os.path.join(args.out, 'ui_checks.txt'), 'w', encoding='utf8', newline='\n') as f:
        f.write('\n'.join(CHK) + '\n')
    write_html(os.path.join(args.out, 'index.html'), G, ROWS, SCR, DIFF, CHK, not args.no_png)
    for s in G:
        print('%-5s %-48s screens %3d  widget members %4d  %s' % (s, G[s].where[-48:], len(SCR[s]), len(ROWS[s]),
              dict(collections.Counter(r['wtype'] for r in ROWS[s]))))
    print('base vs ours: %d field differences in widget members' % len(DIFF))
    print('\n'.join(l for l in CHK if 'FAIL' in l or l.startswith('==')))
    print('wrote', os.path.join(args.out, 'index.html'))
    return 0 if allok else 1

if __name__ == '__main__':
    sys.exit(main())
