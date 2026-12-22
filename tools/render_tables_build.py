#!/usr/bin/env python3
"""render_tables_build.py - rebuild work/render/ (the tables tools/convert_dlc.py needs for materials, shaders, meshes and
terrain) from the base game files, in dependency order.

Three of the tables had no generator in the repository (docs: "Finding 28" on the for-lukas branch); this tool writes
them, then runs the existing generators:
  pairnames.json                   = tools/generic_cache.names(): every base DRM present on the PC (bigfile.000) and
                                     on the Xbox (layer1 / layer2)                                   [written here]
  shader_x2p.pkl, material_x2p.pkl = section types 9 / 10 of work/generic/idmap.json (tools/generic_ids.py: Xbox id ->
                                     PC id from the base pairs)                                        [written here]
  pairs_render.pkl                 tools/rend_extract.py pairs
  dlc_render.pkl                   tools/rend_extract.py dlc       (work/idx_dlc.json: pack10, pack11, then pack1, pack2)
  shaderlibs.pkl, dlc_shader_map.json, dlc_material_shaders.json      tools/shader_map.py
  param_rules.pkl                  tools/material_rules.py --write
  dlc_materials_pc.pkl             tools/material_dlc.py
  pc_shader_sections.pkl           tools/pc_shader_sections.py
  pc_vdecl_hash.pkl, dec3n_lut.pkl tools/mesh_tables_build.py build (md5 gates of docs/data/mesh_tables.json)
  terrain_yhash.pkl                tools/terrain_validate.py
Checked (2026-12-14, Mac M5, Steam PC files, TU-patched Xbox layers): shader_map 1048 DLC libs (505 class A),
material_validate 2099 / 2228 base materials data-exact, material_dlc 839 materials (252 base, 587 new, 0
failed), pc_shader_sections 619 / 619 found, mesh tables md5 gates ok; and the end-to-end oracle: dlc_costume_b..o
converted again with tools/convert_dlc.py equal the core files (baseline B320) in every Material, ShaderLib, Mesh and
Texture section (see PR #148, extras/costumes/README.md on extras-base).

Usage (repository root; tools/rend_extract.py starts 8 processes, about 2.4 GB peak in the parent):
  python -I tools/render_tables_build.py [--from STEP]   STEP = names | x2p | pairs | dlc | shader_map | rules | validate
                                                                | materials | shader_sections | mesh | terrain
Needs: work/generic (idmap.json), work/idx_dlc.json, the PC game in pc/ and the Xbox layers (paths as in tools/pairs.py),
the PC game folder for mesh_tables_build (setting game_dir).
"""
import json
import os
import pickle
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
R = os.path.join(REPO, 'work', 'render')


def names():
    sys.path.insert(0, HERE)
    import generic_cache
    n = generic_cache.names()
    json.dump(n, open(os.path.join(R, 'pairnames.json'), 'w'))
    print('pairnames.json: %d base pairs' % len(n))


def x2p():
    g = json.load(open(os.path.join(REPO, 'work', 'generic', 'idmap.json')))
    for t, f in (('9', 'shader_x2p.pkl'), ('10', 'material_x2p.pkl')):
        m = {int(k): int(v) for k, v in g[t].items()}
        pickle.dump(m, open(os.path.join(R, f), 'wb'))
        print('%s: %d ids' % (f, len(m)))


def tool(*args):
    def run():
        r = subprocess.run([sys.executable, '-I', os.path.join(HERE, args[0])] + list(args[1:]), cwd=REPO)
        if r.returncode:
            raise SystemExit('%s failed (exit %d)' % (' '.join(args), r.returncode))
    return run


STEPS = [('names', names), ('x2p', x2p), ('pairs', tool('rend_extract.py', 'pairs')), ('dlc', tool('rend_extract.py', 'dlc')),
         ('shader_map', tool('shader_map.py')), ('rules', tool('material_rules.py', '--write')),
         ('validate', tool('material_validate.py')), ('materials', tool('material_dlc.py')),
         ('shader_sections', tool('pc_shader_sections.py')), ('mesh', tool('mesh_tables_build.py', 'build')),
         ('terrain', tool('terrain_validate.py'))]


def main():
    start = sys.argv[sys.argv.index('--from') + 1] if '--from' in sys.argv else STEPS[0][0]
    keys = [k for k, _ in STEPS]
    if start not in keys:
        raise SystemExit('unknown step %s (one of %s)' % (start, ', '.join(keys)))
    os.makedirs(R, exist_ok=True)
    for k, f in STEPS[keys.index(start):]:
        t0 = time.time()
        print('=== %s' % k, flush=True)
        f()
        print('--- %s %.0fs' % (k, time.time() - t0), flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
