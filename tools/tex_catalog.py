"""Texture catalog of the PC game archives and of a converted DLC mods/ tree: id, owner, size, format, alpha,
md5, image statistics (ring score), small PNG preview, plus the texture ids that are referenced but not provided.

Scopes (one catalog each):
  base    PC archives <pc>/bigfile.000 (+ .001-.003) and <pc>/patch.000; patch.000 wins over bigfile for the same
          name. Every .drm (CDRM-wrapped too) and every loose '!WAR' .raw image of the PC name list.
          generalbank.drm is one of them (the HTML page has a 'generalbank' filter).
  shared  the converted tree files whose kit manifest entry says dlc = "shared" (generalbank.drm and 4 more DRMs)
  dlc1 / dlc2  the converted tree files with dlc = "dlc1" / "dlc2" (field "dlc" of the kit manifest)
Row key = (scope, section id, md5 of the section data): the same texture copied into several DRMs is one row whose
'owners' lists the DRMs (generalbank.drm first, then sorted; first 6 + count); the same id with different data in two DRMs gives two rows (id_variants).
DRM texture sections carry no name, only an id: the 'name' of a DRM texture is the DRM(s) that carry it. Loose .raw
images have a file name and no id.

Columns (textures_<scope>.tsv): scope, kind (drm/raw), id, id_hex, name (raw file name or first owner DRM),
  owners (first 6 DRMs, ';'), n_owners, id_variants, w, h, mips, format (DXT1/DXT3/DXT5/ARGB, '+cube' for cubemaps),
  alpha (yes/no), alpha_min, bytes (section data size incl. the 24-byte PCD9 header; .raw: file size), md5,
  in_base (scopes other than base: 'same' = the base has this id (.raw: this name) with the same md5, 'differs' =
  the base has it with other data, 'no' = not in the base),
  lum (mean luminance 0..255 of the preview), acov (mean alpha 0..1 of the preview), hint ('normal?' when every
  preview pixel has G >= 250 and B <= 6, i.e. a converted DXN normal map: alpha there is the Y channel), ring,
  ring_r, ring_w, preview (PNG path relative to the output folder).
Alpha rule: decided on the whole base level (all 6 faces of a cubemap), from the decoded alpha of every texel:
  DXT1 'yes' when a block in 3-colour mode (c0 <= c1) uses index 3 (transparent black); DXT3 / DXT5 / ARGB / raw
  'yes' when any decoded alpha is < 255. alpha_min = the smallest decoded alpha.
Ring score (to find a white soft ring): on the preview resized to 32x32, signal s = alpha/255 * luminance/255. Radial
  profile around the centre (r = 1 at the half side), bins 0.1 wide. peak = brightest bin with 0.2 <= r < 0.95
  (ring_r = its radius); centre = mean s at r < 0.15, edge = mean s at r >= 0.98. contrast = min(peak - centre,
  peak - edge); sym = 1 - (max - min) / peak of 8 angular sectors of the peak band; white = min(R, G, B)/255 of the
  alpha-weighted mean colour of the peak band. ring = contrast * sym * white (0..1); ring_w = profile width (in r)
  above half of (peak - min), large = soft. index.html lists the ring candidates sorted by ring.
Unresolved ids (unresolved_<scope>.tsv): every u32 at a relocation of kind A (idref_a) or resource ref (idref) with
  section type 5 in any section of the scope's DRMs whose value is no texture section id of the scope. Columns:
  scope, drm, sec_index, sec_type, sec_id, offset, ref (A/res), missing_id, missing_hex, resolves_in (dlc scopes:
  shared / base / none; shared: base / none; base: none).
Previews: one PNG per distinct md5 (previews/<md5[:2]>/<md5>.png), the smallest mip whose longer side is >= --size
  (or the base level when smaller), downscaled to fit --size, alpha kept; cubemaps: face 0.

usage: python -I tools/tex_catalog.py [--scopes base,shared,dlc1,dlc2] [--pc DIR] [--tree DIR] [--manifest JSON]
                                      [--names TXT] [--out DIR] [--size 64] [--jobs N] [--limit N]
       python -I tools/tex_catalog.py --selftest
Defaults (repository-relative): --pc <repo>/pc, --tree <repo>/work/baseline/B290_texcount/mods,
  --manifest <repo>/docs/data/B289_uidebug.kit_manifest.json, --names <repo>/ref/yura-release/FileLists/
  'Tomb Raider Underworld (PC).txt', --out <repo>/out/catalog/textures. Inputs are only read. The outputs are
  derived from game data: never commit them.
"""
import sys, os, struct, hashlib, json, time, argparse, collections, html
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import tex_convert as T
import drm_reloc
from drm import cdrm_decode, sections_with_data
from bigfile import read_index

REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SCOPES = ('base', 'shared', 'dlc1', 'dlc2')
TEXCOLS = ('scope kind id id_hex name owners n_owners id_variants w h mips format alpha alpha_min bytes md5 '
           'in_base lum acov hint ring ring_r ring_w preview').split()
UNRCOLS = 'scope drm sec_index sec_type sec_id offset ref missing_id missing_hex resolves_in'.split()
NOWN = 6


# ---------------------------------------------------------------- image analysis
def alpha_min_base(kind, levels):
    """smallest decoded alpha over the base level of every face (see 'Alpha rule')."""
    m = 255
    for face in levels:
        blk = face[0][0]
        if kind == 'DXT1':
            c0 = blk[:, 0].astype(np.uint16) | blk[:, 1].astype(np.uint16) << 8
            c1 = blk[:, 2].astype(np.uint16) | blk[:, 3].astype(np.uint16) << 8
            sel = blk[c0 <= c1]
            if len(sel):
                bits = sel[:, 4:8].astype(np.uint32)
                bits = bits[:, 0] | bits[:, 1] << 8 | bits[:, 2] << 16 | bits[:, 3] << 24
                ix = (bits[:, None] >> (2 * np.arange(16, dtype=np.uint32))) & 3
                if (ix == 3).any(): return 0
        elif kind == 'DXT3':
            if len(blk): m = min(m, int(min((blk[:, :8] & 15).min(), (blk[:, :8] >> 4).min())) * 17)
        elif kind == 'DXT5':
            for i in range(0, len(blk), 65536):
                m = min(m, int(T.decode_bc4(blk[i:i + 65536, :8]).min()))
        elif kind == 'ARGB':
            if len(blk): m = min(m, int(blk[:, 3].min()))
    return m


def thumb(rgba, size):
    from PIL import Image
    im = Image.fromarray(np.ascontiguousarray(rgba), 'RGBA')
    if max(im.size) > size:
        im.thumbnail((size, size), Image.LANCZOS)
    return im


def stats(im):
    """im: PIL RGBA preview -> dict lum, acov, hint, ring, ring_r, ring_w (see 'Ring score')."""
    from PIL import Image
    a = np.asarray(im, np.float32)
    rgb, al = a[..., :3], a[..., 3] / 255
    lum = rgb @ np.array([0.299, 0.587, 0.114], np.float32)
    res = dict(lum=round(float(lum.mean()), 1), acov=round(float(al.mean()), 3),
               hint='normal?' if (a[..., 1] >= 250).all() and (a[..., 2] <= 6).all() else '')
    g = np.asarray(im.resize((32, 32), Image.BILINEAR), np.float32)
    s = g[..., 3] / 255 * (g[..., :3] @ np.array([0.299, 0.587, 0.114], np.float32)) / 255
    y, x = np.mgrid[0:32, 0:32].astype(np.float32)
    dx, dy = (x - 15.5) / 16, (y - 15.5) / 16
    r, ang = np.hypot(dx, dy), np.arctan2(dy, dx)
    prof = np.array([s[(r >= b / 10) & (r < b / 10 + 0.1)].mean() for b in range(10)])
    cand = range(2, 10)
    pb = max(cand, key=lambda b: prof[b])
    peak = prof[pb]
    centre, edge = s[r < 0.15].mean(), s[r >= 0.98].mean()
    contrast = max(0.0, min(peak - centre, peak - edge))
    band = (r >= pb / 10 - 0.05) & (r < pb / 10 + 0.15)
    sect = [s[band & (ang >= -np.pi + k * np.pi / 4) & (ang < -np.pi + (k + 1) * np.pi / 4)] for k in range(8)]
    sm = [v.mean() for v in sect if len(v)]
    sym = max(0.0, 1 - (max(sm) - min(sm)) / peak) if peak > 0 and sm else 0.0
    w = g[..., 3][band] / 255
    col = (g[..., :3][band] * w[:, None]).sum(0) / max(w.sum(), 1e-6)
    white = float(col.min()) / 255
    half = prof.min() + (peak - prof.min()) / 2
    res.update(ring=round(float(contrast * sym * white), 4), ring_r=round(pb / 10 + 0.05, 2),
               ring_w=round(float((prof >= half).sum()) / 10, 2) if peak > prof.min() else 0.0)
    return res


def preview_path(md5):
    return 'previews/%s/%s.png' % (md5[:2], md5)


def save_png(im, out, md5):
    p = os.path.join(out, preview_path(md5))
    if os.path.exists(p): return
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + '.%d.tmp' % os.getpid()
    im.save(tmp, 'PNG')
    try: os.replace(tmp, p)
    except OSError:                       # Windows: another worker wrote the same md5 meanwhile
        os.remove(tmp)
        if not os.path.exists(p): raise


def texture_row(data, size, out):
    """PC texture section data -> dict (format, size, alpha, stats, preview). Never raises."""
    md5 = hashlib.md5(data).hexdigest()
    r = dict(md5=md5, bytes=len(data), w='', h='', mips='', format='?', alpha='', alpha_min='', preview='')
    try:
        if data[:4] != b'PCD9':
            r['format'] = '?' + data[:4].decode('latin1').strip('\0') if len(data) >= 4 else '?short'
            return r
        hd = T.parse_pc(data)
        r.update(w=hd['w'], h=hd['h'], mips=hd['mips'])
        try: kind = T.pc_kind(hd['fmt'])
        except KeyError:
            r['format'] = '?fmt%x' % hd['fmt']; return r
        r['format'] = kind + ('+cube' if hd['flags'] & 0x8000 else '')
        _, _, levels = T.pc_levels(data)
        am = alpha_min_base(kind, levels)
        r.update(alpha='yes' if am < 255 else 'no', alpha_min=am)
        lv = levels[0]
        pick = 0
        for i, (_, w, h) in enumerate(lv):
            if max(w, h) >= size: pick = i
        blk, w, h = lv[pick]
        im = thumb(T.blocks_to_image(blk, kind, w, h), size)
        r.update(stats(im)); r['preview'] = preview_path(md5)
        save_png(im, out, md5)
    except Exception as e:
        r['format'] += ' ERR ' + type(e).__name__
    return r


def raw_row(b, size, out):
    """PC '!WAR' .raw image bytes -> dict like texture_row."""
    from raw_image_convert import decode_pc
    md5 = hashlib.md5(b).hexdigest()
    r = dict(md5=md5, bytes=len(b), w='', h='', mips=0, format='?', alpha='', alpha_min='', preview='')
    try:
        h, px = decode_pc(b)
        rgba = np.ascontiguousarray(px[..., [2, 1, 0, 3]])
        am = int(rgba[..., 3].min())
        r.update(w=h[5], h=h[6], format='RAW-ARGB', alpha='yes' if am < 255 else 'no', alpha_min=am)
        im = thumb(rgba, size)
        r.update(stats(im)); r['preview'] = preview_path(md5)
        save_png(im, out, md5)
    except Exception as e:
        r['format'] = '?raw ERR ' + type(e).__name__
    return r


def drm_scan(raw, size, out):
    """raw (decoded, little-endian) DRM -> (texture rows [dict with id], refs [(sec_index, type, id, off, kind, tex)])."""
    h, secs = sections_with_data(raw, 'le')
    tex, refs = [], []
    for s in secs:
        if s['type'] == 5:
            r = texture_row(s['data'], size, out); r['id'] = s['id']; tex.append(r)
        if not s['reloc']: continue
        try: rl = drm_reloc.parse(s['reloc'], 'le')
        except Exception: continue
        for kind, lst in (('A', rl.idref_a), ('res', rl.idref)):
            for ty, off in lst:
                if ty == 5 and off + 4 <= len(s['data']):
                    refs.append((s['i'], s['type'], s['id'], off, kind, struct.unpack_from('<I', s['data'], off)[0]))
    return tex, refs


# ---------------------------------------------------------------- jobs
_ARC = {}


def read_job(job):
    src = job['src']
    if src[0] == 'file':
        return open(src[1], 'rb').read()
    _, path, rec = src
    pos = rec['offset'] << 11
    part, off = divmod(pos, 0x7FF00000) if path.endswith('.000') else (0, pos)
    p = '%s.%03d' % (path[:-4], part) if path.endswith('.000') else path
    with open(p, 'rb') as f:
        f.seek(off)
        if rec['clen'] > 0:
            import zlib
            return zlib.decompress(f.read(rec['clen']))
        return f.read(rec['size'])


def run_job(job):
    t = dict(job=job, tex=[], refs=[], err='')
    try:
        b = read_job(job)
        if job['kind'] == 'raw':
            r = raw_row(b, job['size'], job['out']); r['id'] = ''
            t['tex'] = [r]
        else:
            t['tex'], t['refs'] = drm_scan(cdrm_decode(b, 'le'), job['size'], job['out'])
    except Exception as e:
        t['err'] = '%s: %s' % (type(e).__name__, e)
    return t


def base_jobs(pc, names_txt):
    from names import load
    nm = load(names_txt)
    win = {}
    for arc in ('bigfile.000', 'patch.000'):          # later archive wins for the same name
        path = os.path.join(pc, arc)
        recs = collections.defaultdict(list)
        for r in read_index(path, 'le'): recs[r['hash']].append(r)
        for h, lst in recs.items(): win[h] = (path, lst, arc)
    jobs = []
    for h, (path, lst, arc) in win.items():
        n = nm.get(h)
        if not n: continue
        ln = n.lower()
        kind = 'drm' if ln.endswith('.drm') else 'raw' if ln.endswith('.raw') else None
        if not kind: continue
        short = n.split('\\', 1)[1] if ln.startswith('pc-w\\') else n
        if kind == 'drm':     # one record per DRM (spec 0xffffffff, else the first)
            lst = sorted(lst, key=lambda r: r['spec'] != 0xffffffff)[:1]
        for r in lst:
            own = short.replace('\\', '/') + ('' if len(lst) == 1 else ' [spec %08x]' % r['spec'])
            jobs.append(dict(scope='base', kind=kind, owner=own, src=('arc', path, r), arc=arc, sz=r['size']))
    return jobs


def tree_jobs(tree, manifest):
    m = {f['rel']: f['dlc'] for f in json.load(open(manifest, encoding='utf8'))['files']}
    jobs, skipped = [], []
    for root, ds, fs in os.walk(tree):
        for f in fs:
            p = os.path.join(root, f)
            rel = os.path.relpath(p, tree).replace(os.sep, '/')
            kind = 'drm' if f.lower().endswith('.drm') else 'raw' if f.lower().endswith('.raw') else None
            if not kind: continue
            if rel not in m: skipped.append(rel); continue
            jobs.append(dict(scope=m[rel], kind=kind, owner=rel, src=('file', p), sz=os.path.getsize(p)))
    return jobs, skipped


# ---------------------------------------------------------------- aggregation / output
def aggregate(results):
    """-> {scope: rows}, {scope: refs}, {scope: set(ids)}, errors"""
    groups, refs, ids, errs = {}, collections.defaultdict(list), collections.defaultdict(set), []
    for t in results:
        j = t['job']; sc = j['scope']
        if t['err']: errs.append((sc, j['owner'], t['err']))
        for r in t['tex']:
            key = (sc, j['kind'], r['id'], r['md5'] if j['kind'] == 'drm' else j['owner'])
            g = groups.get(key)
            if g is None:
                g = groups[key] = dict(r, scope=sc, kind=j['kind'], owners=[])
            g['owners'].append(j['owner'])
            if j['kind'] == 'drm': ids[sc].add(r['id'])
        for x in t['refs']: refs[sc].append((j['owner'],) + x)
    var = collections.Counter((g['scope'], g['id']) for g in groups.values() if g['kind'] == 'drm')
    bmd5 = collections.defaultdict(set)
    for g in groups.values():
        if g['scope'] == 'base': bmd5[g['id'] if g['kind'] == 'drm' else g['owners'][0]].add(g['md5'])
    rows = collections.defaultdict(list)
    for g in groups.values():
        if g['scope'] != 'base':
            k = g['id'] if g['kind'] == 'drm' else g['owners'][0]
            g['in_base'] = 'same' if g['md5'] in bmd5.get(k, ()) else 'differs' if k in bmd5 else 'no'
        o = sorted(set(g['owners']), key=lambda n: (n.lower() != 'generalbank.drm', n))   # generalbank first
        g['n_owners'] = len(o)
        g['name'] = o[0]
        g['owners'] = ';'.join(o[:NOWN]) + (';...' if len(o) > NOWN else '')
        g['id_hex'] = '' if g['id'] == '' else '%08x' % g['id']
        g['id_variants'] = var[g['scope'], g['id']] if g['kind'] == 'drm' else ''
        rows[g['scope']].append(g)
    for sc in rows:
        rows[sc].sort(key=lambda g: (g['kind'], g['id'] if g['id'] != '' else 0, g['name']))
    return rows, refs, ids, errs


def unresolved(refs, ids):
    """-> {scope: rows}, {scope: Counter of resolution}"""
    fall = {'base': [], 'shared': ['base'], 'dlc1': ['shared', 'base'], 'dlc2': ['shared', 'base']}
    out, cnt = {}, {}
    for sc, lst in refs.items():
        rows, c = [], collections.Counter()
        for owner, si, sty, sid, off, kind, tex in lst:
            if tex in ids[sc]: c['own'] += 1; continue
            where = next((f for f in fall.get(sc, []) if tex in ids.get(f, ())), 'none')
            c[where] += 1
            rows.append(dict(scope=sc, drm=owner, sec_index=si, sec_type=sty, sec_id=sid, offset='0x%x' % off,
                             ref=kind, missing_id=tex, missing_hex='%08x' % tex, resolves_in=where))
        out[sc], cnt[sc] = rows, c
    return out, cnt


def write_tsv(path, cols, rows):
    with open(path, 'w', encoding='utf8', newline='\n') as f:
        f.write('\t'.join(cols) + '\n')
        for r in rows: f.write('\t'.join(str(r.get(c, '')) for c in cols) + '\n')


HTML = r'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Texture Catalog</title><style>
:root{--bg:#fff;--fg:#1d1d1f;--mut:#666;--line:#ddd;--hd:#f3f3f3;--acc:#0a5}
@media (prefers-color-scheme:dark){:root{--bg:#16181a;--fg:#e8e8e8;--mut:#9a9a9a;--line:#333;--hd:#222;--acc:#4c8}}
body{background:var(--bg);color:var(--fg);font:13px/1.4 system-ui,sans-serif;margin:0 16px 40px}
h1{font-size:18px;margin:14px 0 4px}p{color:var(--mut);margin:4px 0}
.bar{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:10px 0;position:sticky;top:0;background:var(--bg);padding:6px 0;z-index:2}
button,select,input{font:inherit;color:var(--fg);background:var(--hd);border:1px solid var(--line);border-radius:4px;padding:3px 7px}
button.on{border-color:var(--acc);color:var(--acc);font-weight:600}
.wrap{overflow-x:auto}table{border-collapse:collapse;width:100%}th,td{border-bottom:1px solid var(--line);padding:2px 6px;text-align:left;white-space:nowrap;vertical-align:middle}
th{background:var(--hd);cursor:pointer;position:sticky;top:0}td.own{white-space:normal;max-width:340px;word-break:break-all;color:var(--mut)}
img.t{width:64px;height:64px;object-fit:contain;image-rendering:auto;background:repeating-conic-gradient(#999 0 25%,#ccc 0 50%) 0/12px 12px;display:block}
img.t:hover{transform:scale(3);transform-origin:left center;position:relative;z-index:5}
.sum td,.sum th{white-space:nowrap}
</style></head><body>
<h1>Texture catalog</h1><p>Derived from game data, local only - never commit. DRM texture sections have no names: the name column is the DRM that carries the section. Thumbnails on a checkerboard (alpha kept); hover to enlarge.</p>
<table class="sum" id="sum"></table>
<div class="bar"><span>View</span><select id="view"><option value="tex">textures</option><option value="ring">ring candidates</option><option value="unr">unresolved ids</option></select>
<span>Scope</span><span id="scopes"></span><button id="gb">generalbank.drm only</button>
<select id="kind"><option value="">drm + raw</option><option value="drm">drm sections</option><option value="raw">.raw images</option></select>
<select id="alpha"><option value="">alpha any</option><option>yes</option><option>no</option></select>
<input id="q" placeholder="filter text (id, name, format, md5...)" size="34"><span id="cnt"></span>
<button id="prev">&lt;</button><span id="pg"></span><button id="next">&gt;</button></div>
<div class="wrap"><table id="tb"></table></div>
<script>
const D=__DATA__;const PER=150;let st={view:'tex',scopes:new Set(D.scopes),gb:false,kind:'',alpha:'',q:'',sort:null,dir:1,page:0};
const $=id=>document.getElementById(id);
function sumTable(){let h='<tr><th>scope</th><th>files</th><th>texture rows</th><th>distinct md5</th><th>.raw</th><th>refs to type 5</th><th>resolve in scope</th><th>unresolved: other scope</th><th>unresolved: nowhere</th><th>read errors</th></tr>';
for(const s of D.scopes){const c=D.summary[s];h+=`<tr><td>${s}</td><td>${c.files}</td><td>${c.rows}</td><td>${c.distinct}</td><td>${c.raw}</td><td>${c.refs}</td><td>${c.own}</td><td>${c.other}</td><td>${c.none}</td><td>${c.errors}</td></tr>`}$('sum').innerHTML=h}
function scopeButtons(){$('scopes').innerHTML=D.scopes.map(s=>`<button data-s="${s}" class="on">${s}</button>`).join(' ');
document.querySelectorAll('#scopes button').forEach(b=>b.onclick=()=>{const s=b.dataset.s;st.scopes.has(s)?st.scopes.delete(s):st.scopes.add(s);b.classList.toggle('on');st.page=0;draw()})}
const TC=D.texcols,UC=D.unrcols;
function rows(){let r;const q=st.q.toLowerCase();
if(st.view=='unr'){r=D.unr.filter(x=>st.scopes.has(x[0]));if(q)r=r.filter(x=>x.join(' ').toLowerCase().includes(q));return r}
const I=n=>TC.indexOf(n);r=D.tex.filter(x=>st.scopes.has(x[I('scope')]));
if(st.gb)r=r.filter(x=>String(x[I('owners')]).toLowerCase().includes('generalbank.drm'));
if(st.kind)r=r.filter(x=>x[I('kind')]==st.kind);if(st.alpha)r=r.filter(x=>x[I('alpha')]==st.alpha);
if(q)r=r.filter(x=>x.join(' ').toLowerCase().includes(q));
if(st.view=='ring'&&st.sort==null){r=r.filter(x=>x[I('hint')]=='').slice().sort((a,b)=>b[I('ring')]-a[I('ring')])}
return r}
function draw(){const cols=st.view=='unr'?UC:TC;let r=rows();
if(st.sort!=null){const k=st.sort;r=r.slice().sort((a,b)=>{const x=a[k],y=b[k];return (typeof x=='number'&&typeof y=='number'?x-y:String(x).localeCompare(String(y)))*st.dir})}
const np=Math.max(1,Math.ceil(r.length/PER));st.page=Math.min(st.page,np-1);$('pg').textContent=`page ${st.page+1}/${np}`;$('cnt').textContent=r.length+' rows';
let h='<tr>'+(st.view=='unr'?'':'<th>preview</th>')+cols.map((c,i)=>`<th data-i="${i}">${c}${st.sort==i?(st.dir>0?' &#9650;':' &#9660;'):''}</th>`).join('')+'</tr>';
const pi=TC.indexOf('preview'),oi=TC.indexOf('owners');
for(const x of r.slice(st.page*PER,st.page*PER+PER)){h+='<tr>';if(st.view!='unr')h+=`<td>${x[pi]?`<img class="t" loading="lazy" src="${x[pi]}">`:''}</td>`;
h+=x.map((v,i)=>`<td${st.view!='unr'&&i==oi?' class="own"':''}>${String(v).replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]))}</td>`).join('')+'</tr>'}
$('tb').innerHTML=h;document.querySelectorAll('#tb th[data-i]').forEach(t=>t.onclick=()=>{const i=+t.dataset.i;st.dir=st.sort==i?-st.dir:1;st.sort=i;draw()})}
sumTable();scopeButtons();
$('view').onchange=e=>{st.view=e.target.value;st.sort=null;st.page=0;draw()};
$('gb').onclick=()=>{st.gb=!st.gb;$('gb').classList.toggle('on');st.page=0;draw()};
$('kind').onchange=e=>{st.kind=e.target.value;st.page=0;draw()};$('alpha').onchange=e=>{st.alpha=e.target.value;st.page=0;draw()};
let tq;$('q').oninput=e=>{clearTimeout(tq);tq=setTimeout(()=>{st.q=e.target.value;st.page=0;draw()},200)};
$('prev').onclick=()=>{st.page=Math.max(0,st.page-1);draw()};$('next').onclick=()=>{st.page++;draw()};draw();
</script></body></html>'''


def write_html(path, rows, unr, summary, scopes):
    def cell(v): return v if isinstance(v, (int, float)) else str(v)
    data = dict(scopes=[s for s in scopes if s in summary], texcols=TEXCOLS, unrcols=UNRCOLS, summary=summary,
                tex=[[cell(g.get(c, '')) for c in TEXCOLS] for s in scopes for g in rows.get(s, [])],
                unr=[[cell(u.get(c, '')) for c in UNRCOLS] for s in scopes for u in unr.get(s, [])])
    js = json.dumps(data, separators=(',', ':')).replace('</', '<\\/')
    open(path, 'w', encoding='utf8').write(HTML.replace('__DATA__', js))


def catalog(a):
    t0 = time.time()
    scopes = [s for s in a.scopes.split(',') if s]
    out = os.path.abspath(a.out); os.makedirs(out, exist_ok=True)
    jobs = []
    if 'base' in scopes or any(s != 'base' for s in scopes):   # DLC scopes fall back to base: always scan it
        jobs += base_jobs(a.pc, a.names)
    tj, skipped = tree_jobs(a.tree, a.manifest)
    jobs += [j for j in tj if j['scope'] in scopes or j['scope'] == 'shared']
    if skipped: print('tree files not in the manifest (skipped):', len(skipped), skipped[:5])
    if a.limit: jobs = jobs[:a.limit]
    for j in jobs: j.update(size=a.size, out=out)
    jobs.sort(key=lambda j: -j['sz'])                           # big first: better load balance
    print('jobs', collections.Counter((j['scope'], j['kind']) for j in jobs), flush=True)
    results = []
    if a.jobs > 1:
        import multiprocessing as mp
        with mp.Pool(a.jobs) as pool:
            for n, t in enumerate(pool.imap_unordered(run_job, jobs), 1):
                results.append(t)
                if n % 50 == 0 or n == len(jobs): print('  %d/%d files  %.0f s' % (n, len(jobs), time.time() - t0), flush=True)
    else:
        for n, j in enumerate(jobs, 1):
            results.append(run_job(j))
            if n % 50 == 0 or n == len(jobs): print('  %d/%d files  %.0f s' % (n, len(jobs), time.time() - t0), flush=True)
    rows, refs, ids, errs = aggregate(results)
    unr, cnt = unresolved(refs, ids)
    summary = {}
    for sc in SCOPES:
        if sc not in scopes and sc not in rows: continue
        rs = rows.get(sc, []); c = cnt.get(sc, collections.Counter())
        summary[sc] = dict(files=sum(1 for t in results if t['job']['scope'] == sc), rows=len(rs),
                           distinct=len({g['md5'] for g in rs}), raw=sum(g['kind'] == 'raw' for g in rs),
                           refs=sum(c.values()), own=c['own'], other=sum(v for k, v in c.items() if k not in ('own', 'none')),
                           none=c['none'], errors=sum(e[0] == sc for e in errs),
                           unresolved_ids=len({u['missing_id'] for u in unr.get(sc, [])}))
        write_tsv(os.path.join(out, 'textures_%s.tsv' % sc), TEXCOLS, rs)
        write_tsv(os.path.join(out, 'unresolved_%s.tsv' % sc), UNRCOLS, unr.get(sc, []))
        print(sc, summary[sc], dict(c))
    sc_all = [s for s in SCOPES if s in summary]
    write_html(os.path.join(out, 'index.html'), rows, unr, summary, sc_all)
    if errs:
        write_tsv(os.path.join(out, 'errors.tsv'), ['scope', 'owner', 'error'], [dict(scope=e[0], owner=e[1], error=e[2]) for e in errs])
        print('read errors', len(errs), errs[:5])
    ring = sorted((g for s in sc_all for g in rows.get(s, []) if g.get('ring') not in ('', None) and not g.get('hint')),
                  key=lambda g: -g['ring'])[:15]
    print('top ring candidates:')
    for g in ring:
        print('  %s %s %s %sx%s %s ring=%s r=%s w=%s %s' % (g['scope'], g['id_hex'] or '-', g['name'], g['w'], g['h'], g['format'],
                                                       g['ring'], g['ring_r'], g['ring_w'], g['preview']))
    print('out', out, 'time %.0f s' % (time.time() - t0))
    return 0


# ---------------------------------------------------------------- selftest
def _dxt5_ring(n=16):
    """n x n DXT5, white colour, alpha 255 on 0.4 <= r < 0.8 else 0 (two-value alpha blocks)."""
    out = bytearray()
    for by in range(n // 4):
        for bx in range(n // 4):
            bits = 0
            for k in range(16):
                x, y = bx * 4 + k % 4, by * 4 + k // 4
                r = np.hypot((x + .5 - n / 2) / (n / 2), (y + .5 - n / 2) / (n / 2))
                bits |= (0 if 0.4 <= r < 0.8 else 1) << (3 * k)      # index 0 = a0 = 255, 1 = a1 = 0
            out += bytes([255, 0]) + bits.to_bytes(6, 'little') + struct.pack('<HHI', 0xffff, 0xffff, 0)
    return T.PHDR.pack(b'PCD9', T.FOURCC['DXT5'], len(out), 0, n, n, 0, 0, 0) + bytes(out)


def _dxt1(n=8, hole=True):
    blk = [struct.pack('<HHI', 0xf800, 0xf800, 0)] * ((n // 4) ** 2)        # opaque red, c0 == c1 -> 3-colour mode
    if hole: blk[0] = struct.pack('<HHI', 0xf800, 0xf800, 0xffffffff)       # all index 3 -> transparent
    d = b''.join(blk)
    return T.PHDR.pack(b'PCD9', T.FOURCC['DXT1'], len(d), 0, n, n, 0, 0, 0) + d


def selftest():
    import tempfile
    from drm_write import Drm, Section
    from raw_image_convert import MAGIC
    ok = True
    def chk(c, msg):
        nonlocal ok
        print('PASS' if c else 'FAIL', msg); ok &= bool(c)
    with tempfile.TemporaryDirectory() as out:
        ring = _dxt5_ring()
        flat = T.PHDR.pack(b'PCD9', T.FOURCC['DXT5'], 256, 0, 16, 16, 0, 0, 0) + (bytes([255, 255] + [0] * 6) + struct.pack('<HHI', 0xffff, 0xffff, 0)) * 16
        mat = bytearray(16); struct.pack_into('<II', mat, 0, 101, 999)   # ids 101 (provided) and 999 (missing)
        rl = drm_reloc.write(drm_reloc.Reloc(idref_a=[(5, 0)], idref=[(5, 4)]), 'le')
        d = Drm([Section(5, 101, ring), Section(5, 102, _dxt1()), Section(5, 103, _dxt1(hole=False)), Section(5, 104, flat),
                 Section(10, 500, mat, rl)]).write('le')
        tex, refs = drm_scan(d, 64, out)
        by = {t['id']: t for t in tex}
        chk(by[101]['format'] == 'DXT5' and by[101]['alpha'] == 'yes' and by[104]['alpha'] == 'no', 'DXT5 format + alpha rule')
        chk(by[102]['alpha'] == 'yes' and by[103]['alpha'] == 'no' and by[102]['format'] == 'DXT1', 'DXT1 1-bit alpha used / unused')
        chk(by[101]['ring'] > 0.5 and by[104]['ring'] < 0.05 and by[102]['ring'] < 0.05, 'ring score ring %.3f flat %.3f red %.3f'
            % (by[101]['ring'], by[104]['ring'], by[102]['ring']))
        chk(os.path.exists(os.path.join(out, by[101]['preview'])), 'preview PNG written')
        chk(sorted((k, v) for _, _, _, _, k, v in refs) == [('A', 101), ('res', 999)], 'type-5 refs read: %r' % refs)
        res = [dict(job=dict(scope='dlc1', kind='drm', owner='x.drm'), tex=tex, refs=refs, err='')]
        rows, rf, ids, _ = aggregate(res)
        u, c = unresolved(rf, {'dlc1': ids['dlc1'], 'base': {999}})
        chk(c['dlc1'] == {'own': 1, 'base': 1} and u['dlc1'][0]['missing_id'] == 999, 'unresolved: 1 own, 1 resolves in base')
        u, c = unresolved(rf, {'dlc1': ids['dlc1']})
        chk(c['dlc1'] == {'own': 1, 'none': 1}, 'unresolved: missing everywhere -> none')
        px = np.zeros((4, 8, 4), np.uint8); px[..., 3] = 255; px[0, 0, 3] = 10
        hd = [0] * 32; hd[1:9] = [128, px.size, 3, 0x10, 8, 4, 32, 32]
        raw = MAGIC + struct.pack('<31I', *hd[1:]) + px.tobytes()
        r = raw_row(raw, 64, out)
        chk((r['w'], r['h'], r['format'], r['alpha'], r['alpha_min']) == (8, 4, 'RAW-ARGB', 'yes', 10), 'raw image header + alpha')
        write_html(os.path.join(out, 'index.html'), rows, u, {'dlc1': dict(files=1, rows=4, distinct=4, raw=0, refs=2, own=1, other=0, none=1, errors=0)}, ['dlc1'])
        chk(os.path.getsize(os.path.join(out, 'index.html')) > 3000, 'html written')
    print('selftest', 'OK' if ok else 'FAILED')
    return 0 if ok else 1


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--scopes', default=','.join(SCOPES))
    ap.add_argument('--pc', default=os.path.join(REPO, 'pc'))
    ap.add_argument('--tree', default=os.path.join(REPO, 'work', 'baseline', 'B290_texcount', 'mods'))
    ap.add_argument('--manifest', default=os.path.join(REPO, 'docs', 'data', 'B289_uidebug.kit_manifest.json'))
    ap.add_argument('--names', default=os.path.join(REPO, 'ref', 'yura-release', 'FileLists', 'Tomb Raider Underworld (PC).txt'))
    ap.add_argument('--out', default=os.path.join(REPO, 'out', 'catalog', 'textures'))
    ap.add_argument('--size', type=int, default=64, help='preview side in pixels (default 64)')
    ap.add_argument('--jobs', type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument('--limit', type=int, default=0, help='only the first N files (test runs)')
    ap.add_argument('--selftest', action='store_true')
    a = ap.parse_args()
    sys.exit(selftest() if a.selftest else catalog(a))
