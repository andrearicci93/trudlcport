"""Fresh conversion of DLC DRMs from a chosen Xbox pack (same calls as tools/convert_dlc.py, which always takes the first pack).
Run from a checkout whose tool paths are set: python -I -B work/ws/pack_priority/conv.py PACK(10|11) OUTDIR name.drm ..."""
import sys, os, time
sys.path.insert(0, os.path.join(os.getcwd(), 'tools'))
# wt_main has only work/generic; redirect reads of other wt_main/work/* data files to the main checkout's work/ (read-only use)
import builtins
_WT = os.path.normcase(os.path.normpath(os.path.join(os.getcwd(), 'work'))); _MAIN = os.path.normpath(os.path.join(os.getcwd(), '..', '..', '..'))
_open = builtins.open; REDIR = set()
def _fix(f):
    if isinstance(f, str):
        n = os.path.normpath(f)
        if os.path.normcase(n).startswith(_WT + os.sep) and not os.path.exists(n):
            m = os.path.join(_MAIN, n[len(_WT) + 1:])
            if os.path.exists(m): REDIR.add(m); return m
    return f
def _ropen(f, mode='r', *a, **k):
    if 'r' in mode and '+' not in mode: f = _fix(f)
    return _open(f, mode, *a, **k)
builtins.open = _ropen
import convert_dlc as C, assemble_dlc as A, dlc_generic as DG, generic_store
from archive import Archive
from names import crc
pk = {'10': C.PACKS[0], '11': C.PACKS[1]}[sys.argv[1]]
assert pk.endswith('pack%s.000' % sys.argv[1])
out = sys.argv[2]; os.makedirs(out, exist_ok=True)
store = generic_store.load(); ids = DG.DlcIds(store, None)
# work/render/pc_shader_sections.pkl is not on this PC: PC ShaderLib sections (type 9) are taken by id from the B286 tree
# (first the DRM of the same name, then any B286 DRM). Shader sections therefore match B286 by construction.
import drm_write as DW, glob
B286 = os.path.join(os.getcwd(), '..', '..', '..', 'baseline', 'B286_unitid', 'mods')
_SH = {}; _CUR = [None]
def _load_sh(path):
    d = DW.read(DW.cdrm_decode(open(path, 'rb').read(), 'le') if hasattr(DW, 'cdrm_decode') else open(path, 'rb').read(), 'le')
    return {s.id: dict(data=s.data, reloc=s.reloc, flags=s.flags, ver=s.ver, spec=s.spec) for s in d.sections if s.type == 9}
_ALL = [None]; SHFROM = {}
def shader_src(sid):
    own = _load_sh(os.path.join(B286, _CUR[0]))
    if sid in own: SHFROM[sid] = 'own'; return own[sid]
    if _ALL[0] is None:
        _ALL[0] = {}
        for f in sorted(glob.glob(os.path.join(B286, '*.drm'))):
            for k, v in _load_sh(f).items(): _ALL[0].setdefault(k, v)
    r = _ALL[0].get(sid); SHFROM[sid] = 'other' if r else 'missing'; return r
a = Archive(C.R + pk, 'be')
for name in sys.argv[3:]:
    r = [x for x in a.find(crc('xenon-w' + chr(92) + name)) if x['spec'] == 0xffffffff]
    if not r: print(name, 'NOT IN', pk); continue
    raw = a.read(r[0]); open(os.path.join(out, name + '.xbox'), 'wb').write(raw)
    t0 = time.time(); _CUR[0] = name
    data, rep = A.assemble(raw, ids, store, shader_src, wave='silence', pc_copy=True, template=True, material='dlc')
    open(os.path.join(out, name), 'wb').write(data)
    print(name, pk.split('/')[1], 'bytes', len(data), 'sec %.1f' % (time.time() - t0), 'routes', dict(rep['routes']), 'bad', rep['bad'],
          'missing_sh', rep['missing_shaders'], 'names', rep['names'], flush=True)
print('redirected reads:', sorted(REDIR)); print('shader sources:', sorted(SHFROM.items()))
