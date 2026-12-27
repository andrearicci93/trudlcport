"""Convert DLC Xbox DRMs (from pack10/pack11/pack1/pack2/pack20) to PC with the full DLC pipeline.
usage: tools/venv/bin/python -I tools/convert_dlc.py OUTDIR name1.drm name2.drm ..."""
import sys, os, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import assemble_dlc as A, dlc_generic as DG, generic_store, drm_write as DW
from archive import Archive
from names import crc
R = '/path/to/Xenia-SteveRepack/Content/534307EC/00000002/'
# Search order = the Xbox's own archive priority with both DLCs installed: packs are mounted in ascending number and each
# one is inserted at the front of the archive list, so a name present in two packs resolves to the higher pack
# (pack11 > pack10 > pack2 > pack1; docs/FINDINGS.md "Xbox archive priority"). TRUDLC_PACK_FIRST=packN (e.g. pack10 for a
# DLC 1-only install) moves that pack to the front; TRUDLC_EXTRA_XBOX = extra Xbox archives (os.pathsep-separated full
# paths) searched after the packs.
PACKS = ['600A12643FCDAC84003E6E0DBD0A1A8F7DAE9DD153/pack11.000', '9CA70CF0EDA43654D158C2E37470D301DFA850E753/pack10.000',
         '9FDDD06617D1016DE468ACF53AC663E8BA2AD41853/pack2.000', 'E5AFB2B959A72C52120D73678AED11BD8752686753/pack1.000']
# the Designer Costume Pack (dlc_costume_l / _m), searched last. Not in PACKS: other tools open every pack of that list, and not everybody
# has this one; its two DRMs are in no other pack
PACK20 = 'AC0089F81B621CD0E0C156B6176EFCC6C844705D53/pack20.000'


def search_order():
    first = os.environ.get('TRUDLC_PACK_FIRST', '').strip().lower()
    if first.endswith('.000'): first = first[:-4]
    order = sorted((R + p for p in PACKS + [PACK20]), key=lambda q: 0 if first and q.lower().endswith('/' + first + '.000') else 1)
    return order + [x for x in os.environ.get('TRUDLC_EXTRA_XBOX', '').split(os.pathsep) if x.strip()]


def raw_dlc(name):
    for q in search_order():
        if not os.path.isfile(q): continue
        a = Archive(q, 'be'); r = [x for x in a.find(crc('xenon-w\\' + name)) if x['spec'] == 0xffffffff]
        if r: return a.read(r[0]), q[len(R):] if q.startswith(R) else q
    return None, None


if __name__ == '__main__':
    out = sys.argv[1]; os.makedirs(out, exist_ok=True)
    store = generic_store.load(); ids = DG.DlcIds(store, None)
    for name in sys.argv[2:]:
        raw, pk = raw_dlc(name)
        if raw is None: print(name, 'NOT FOUND'); continue
        t0 = time.time()
        data, rep = A.assemble(raw, ids, store, A.dlc_shader_src, wave='silence', pc_copy=True, template=True, material='dlc')
        open(os.path.join(out, name), 'wb').write(data)
        print(name, pk.split('/')[1], 'bytes', len(data), 'sec %.1f' % (time.time() - t0), 'routes', dict(rep['routes']), 'bad', rep['bad'],
              'missing_sh', rep['missing_shaders'], 'names', rep['names'], flush=True)
