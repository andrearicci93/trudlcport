"""Fresh conversion of DLC DRMs from a chosen Xbox pack (same calls as tools/convert_dlc.py, which follows the Xbox priority).
Run from a checkout whose tool paths are set (scripts/set_root.sh):
  python -I -B work/ws/pack_priority/conv.py PACK(10|11) OUTDIR --shaders TREE_MODS [--work-fallback DIR] name.drm ...
--shaders TREE_MODS: PC ShaderLib sections (type 9) are taken by id from this tree (first the DRM of the same name, then any
  DRM), because the shader store work/render/ may be missing; shader sections therefore equal the shipped tree's.
--work-fallback DIR: a read-only `work/` folder used for data files missing from this checkout's `work/` (optional).
The raw Xbox DRM is written next to the output as NAME.xbox: game data, keep it out of the repository."""
import sys, os, time, glob

args = sys.argv[1:]


def opt(name):
    if name in args:
        i = args.index(name); v = args[i + 1]; del args[i:i + 2]; return v
    return None


SHADERS = opt('--shaders'); FALLBACK = opt('--work-fallback')
if len(args) < 3 or args[0] not in ('10', '11') or not SHADERS:
    raise SystemExit(__doc__)
sys.path.insert(0, os.path.join(os.getcwd(), 'tools'))
REDIR = set()
if FALLBACK:
    import builtins
    _WT = os.path.normcase(os.path.normpath(os.path.join(os.getcwd(), 'work'))); _open = builtins.open

    def _ropen(f, mode='r', *a, **k):
        if isinstance(f, str) and 'r' in mode and '+' not in mode:
            n = os.path.normpath(f)
            if os.path.normcase(n).startswith(_WT + os.sep) and not os.path.exists(n):
                m = os.path.join(FALLBACK, n[len(_WT) + 1:])
                if os.path.exists(m): REDIR.add(m); f = m
        return _open(f, mode, *a, **k)
    builtins.open = _ropen
import convert_dlc as C, assemble_dlc as A, dlc_generic as DG, generic_store, drm_write as DW
from archive import Archive
from names import crc

pk = next(p for p in C.PACKS if p.endswith('pack%s.000' % args[0]))      # by name: PACKS is in Xbox priority order
out = args[1]; os.makedirs(out, exist_ok=True)
store = generic_store.load(); ids = DG.DlcIds(store, None)
_ALL = [None]; SHFROM = {}; _CUR = [None]


def _load_sh(path):
    d = DW.read(DW.cdrm_decode(open(path, 'rb').read(), 'le') if hasattr(DW, 'cdrm_decode') else open(path, 'rb').read(), 'le')
    return {s.id: dict(data=s.data, reloc=s.reloc, flags=s.flags, ver=s.ver, spec=s.spec) for s in d.sections if s.type == 9}


def shader_src(sid):
    own_p = os.path.join(SHADERS, _CUR[0])
    own = _load_sh(own_p) if os.path.isfile(own_p) else {}
    if sid in own: SHFROM[sid] = 'own'; return own[sid]
    if _ALL[0] is None:
        _ALL[0] = {}
        for f in sorted(glob.glob(os.path.join(SHADERS, '*.drm'))):
            for k, v in _load_sh(f).items(): _ALL[0].setdefault(k, v)
    r = _ALL[0].get(sid); SHFROM[sid] = 'other' if r else 'missing'; return r


a = Archive(C.R + pk, 'be')
for name in args[2:]:
    r = [x for x in a.find(crc('xenon-w' + chr(92) + name)) if x['spec'] == 0xffffffff]
    if not r: print(name, 'NOT IN', pk); continue
    raw = a.read(r[0]); open(os.path.join(out, name + '.xbox'), 'wb').write(raw)
    t0 = time.time(); _CUR[0] = name
    data, rep = A.assemble(raw, ids, store, shader_src, wave='silence', pc_copy=True, template=True, material='dlc')
    open(os.path.join(out, name), 'wb').write(data)
    print(name, pk.split('/')[1], 'bytes', len(data), 'sec %.1f' % (time.time() - t0), 'routes', dict(rep['routes']), 'bad', rep['bad'],
          'missing_sh', rep['missing_shaders'], 'names', rep['names'], flush=True)
print('redirected reads:', sorted(REDIR)); print('shader sources:', sorted(SHFROM.items()))
