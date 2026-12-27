"""The same DRM as the Xbox and as the PC version, read from the user's own archives, and their sections side by side.

  Files(dlc, xbox_base, pc)   folders; a value of None is taken from the settings (tools/settings.py: xbox_dlc_dir, xbox_game_dir, game_dir)
    .dlc_xbox(name)           the DRM of the Xbox DLC packs (pack11 before pack10 before the costume packs), or None
    .base_xbox(name)          the DRM of the Xbox base game (layer2.000 before layer1.000), or None
    .base_pc(name)            the DRM of the PC game (patch.000 before bigfile.000), or None
  paired(XD, PD, name)        [(index in PD, Xbox section, PC section)]
A library, nothing is written. Used by tools/record_words_fix.py and tools/record_words_names.py.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drm_write as DW
import settings

PACKS = ('pack11', 'pack10', 'pack2', 'pack1', 'pack20')
FOLDERS = (('xbox_dlc_dir', '--dlc'), ('xbox_game_dir', '--xbox-base'), ('game_dir', '--pc'))


def folder(key, flag, value):
    path, why = settings.lookup(key, value)
    if path is None: raise SystemExit(settings.missing_message(key, flag, why=why))
    if not os.path.isdir(path): raise SystemExit('%s: no such folder (%s, %s)' % (path, key, why))
    return path


class Files:
    def __init__(self, dlc=None, xbox_base=None, pc=None):
        self.given, self.arcs = dict(zip((k for k, _ in FOLDERS), (dlc, xbox_base, pc))), {}

    def arc(self, key, name, endian):
        """the archive <name>.000 anywhere below the folder of this setting, or None"""
        if (key, name) not in self.arcs:
            from archive import Archive
            top = folder(key, dict(FOLDERS)[key], self.given[key])
            hit = next((os.path.join(d, f) for d, _, fs in os.walk(top) for f in fs if f.lower() == name + '.000'), None)
            self.arcs[key, name] = Archive(hit, endian) if hit else None
        return self.arcs[key, name]

    def read(self, key, names, prefix, endian, drm):
        from names import crc
        for n in names:
            a = self.arc(key, n, endian)
            hit = [q for q in a.find(crc(prefix + '\\' + drm)) if q['spec'] == 0xffffffff] if a else []
            if hit: return DW.read(a.read(hit[0]), endian)
        return None

    def dlc_xbox(self, drm): return self.read('xbox_dlc_dir', PACKS, 'xenon-w', 'be', drm)

    def base_xbox(self, drm): return self.read('xbox_game_dir', ('layer2', 'layer1'), 'xenon-w', 'be', drm)

    def base_pc(self, drm): return self.read('game_dir', ('patch', 'bigfile'), 'pc-w', 'le', drm)


def paired(XD, PD, name=''):
    """[(index in PD, Xbox section, PC section)]: both files hold their sections in the same order, the shader libraries (type 9) apart. A
    build may add a texture (type 5) the Xbox file does not have; then the textures are left out as well. Another order: ValueError"""
    for out in ((9,), (5, 9)):
        xs = [s for s in XD.sections if s.type not in out]
        ps = [(k, s) for k, s in enumerate(PD.sections) if s.type not in out]
        if [s.type for s in xs] == [s.type for _, s in ps]: return [(k, x, p) for x, (k, p) in zip(xs, ps)]
    raise ValueError('%s: another order of sections than on the Xbox' % name)
