#!/usr/bin/env python3
"""exe_from_catalogue.py - build a chain exe from the exe patch catalogue (docs/data/exe_patches.json), no kit patch.

The catalogue names every byte range a chain stage writes. Short sites carry the written bytes as hex ('patched'); long
sites (the new sections .tuload / .tuext / .tufx / .tufin / .tucmb / .tuclb and the dlc2data cave in .text) carry only
the md5 of the written bytes ('patched_md5'). A build therefore needs, besides the input exe and the catalogue, the
bytes of the long sites, from one of two sources:
  * a recipe (docs/data/exe_range_recipe.json, tools/exe_range_recipe.py): the port's own bytes plus references into
    the input exe (and, for the values of stage fin, into the player's pack11.000). It holds no game bytes and is what
    an installer uses: player's exe + catalogue + recipe -> chain exe.
  * a "long-site store" (JSON): `harvest` makes one from an exe the chain built (e.g. the output of
    work/ws/exe_chain/tools/rebuild.py catena); every stored range is checked against the catalogue md5. The store holds
    bytes a stage wrote (port code, tables and a few values the stage scripts read from the user's files): it is
    game-derived output and stays out of the repository, like the exes. exe_range_recipe.py make turns stores into
    the recipe.

Commands (from the repository root):
  python -I tools/exe_from_catalogue.py cover [--profile P] [--json OUT]
      per entry of the profile (default: the last one): sites, bytes with hex in the catalogue, bytes kept as md5 only.
  python -I tools/exe_from_catalogue.py harvest REF.exe STORE.json [--profile P]
      the long sites of profile P read from REF.exe (md5 of REF = the profile's md5), checked against the catalogue.
  python -I tools/exe_from_catalogue.py build IN.exe OUT_DIR [--profile P]
                                        [--recipe RECIPE.json [--pack11 PACK11.000] | --store STORE.json] [--partial]
      IN.exe = Steamless output 56d1ce2d; the GOG tru.exe 76b4da2f and the Steamless output made without --realign
      2d3d469f are recognised by md5 and turned into it in memory; writes OUT_DIR/<profile>.exe and
      OUT_DIR/<profile>.json (report). Exit 0 only when the output md5 is the profile md5.
      The long ranges come from the recipe (--pack11 = the player's pack11.000, needed when the recipe has dlc
      pieces) or from a store. Without either (or with missing ranges) the build stops (exit 1), or with --partial
      writes <profile>.partial.exe with the missing ranges left as the input holds them and lists them.
  python -I tools/exe_from_catalogue.py --selftest      synthetic PE + catalogue, no game data; exit 0 = pass
The tool never writes into the input's folder or the repository: OUT_DIR must not lie inside the repository.
Only addresses, lengths, md5 values and states are printed - never game bytes.
"""
import argparse
import hashlib
import json
import struct
import sys
import zlib
from pathlib import Path
from typing import Dict, List, Optional, Tuple

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
import exe_patches as EP  # noqa: E402  (sibling tool; -I drops the script folder from sys.path)

CATALOG = REPO / 'docs' / 'data' / 'exe_patches.json'
RECIPE = REPO / 'docs' / 'data' / 'exe_range_recipe.json'
STEAMLESS_SIZE = 6422528                             # bytes of the Steamless output
STEAMLESS_MD5 = '56d1ce2dffa62f16354063da2df44d5a'
GOG_MD5 = '76b4da2fd9178299065bb83412f324ef'
STEAMLESS_NOREALIGN_MD5 = '2d3d469ffad728a7e03efe0c33f2c274'   # Steamless default options (no --realign)
GOG_RANGES = ((0x40, 0x100), (0x43dff0, 0x43e000))   # zero in the Steamless output (gog_exe_normalize.py)
STORE_FORMAT = 1
Key = Tuple[int, int]


class BuildError(Exception):
    """input or catalogue does not fit: the build stops without writing an exe"""


def md5(data: bytes) -> str:
    """hex md5 of data"""
    return hashlib.md5(data).hexdigest()


# ---------------------------------------------------------------- catalogue view

def last_profile(cat: dict) -> str:
    """the profile of the newest chain stage"""
    return max(cat['profiles'], key=lambda name: EP.chain_key(cat, name))


def profile_entries(cat: dict, profile: str) -> List[dict]:
    """entries of the profile in chain order (field 'order')"""
    if profile not in cat.get('profiles', {}):
        raise BuildError('profile %s is not in the catalogue' % profile)
    entries = EP.entry_map(cat)
    missing = [ident for ident in cat['profiles'][profile]['ids'] if ident not in entries]
    if missing:
        raise BuildError('profile %s names entries the catalogue lacks: %s' % (profile, ', '.join(missing)))
    return sorted((entries[ident] for ident in cat['profiles'][profile]['ids']), key=lambda entry: entry['order'])


def is_long(site: dict) -> bool:
    """site whose written bytes the catalogue keeps as md5 only"""
    return site.get('patched') is None


def long_sites(entries: List[dict]) -> Dict[Key, Tuple[dict, dict]]:
    """(va, len) -> (entry, site) of the LAST entry in chain order that writes that long range (takes_over twins)"""
    out = {}
    for entry in entries:
        for site in entry['sites']:
            if is_long(site):
                out[(site['va_int'], site['len'])] = (entry, site)
    return out


def sites_inside(entries: List[dict], key: Key, owner: dict) -> List[dict]:
    """sites of other entries of the profile with orig bytes (hex) that lie inside the long range key"""
    lo, hi = key[0], key[0] + key[1]
    return [site for entry in entries if entry is not owner for site in entry['sites']
            if site.get('orig') is not None and lo <= site['va_int'] and site['va_int'] + site['len'] <= hi]


def holds_patched(have: bytes, site: dict) -> bool:
    """the bytes are the site's patched bytes (hex or md5)"""
    return EP.matches(have, site.get('patched'), site.get('patched_md5'))


def long_bytes_ok(data: bytes, key: Key, entries: List[dict], owner: dict, site: dict) -> bool:
    """data matches the catalogue md5 of the range as written, or with the other entries' sites inside put back to
    their orig bytes (exe_patches.py check does the same for a section another entry writes into)"""
    if md5(data) == site['patched_md5']:
        return True
    out = bytearray(data)
    for inner in sites_inside(entries, key, owner):
        start = inner['va_int'] - key[0]
        if holds_patched(bytes(out[start:start + inner['len']]), inner):
            out[start:start + inner['len']] = bytes.fromhex(inner['orig'])
    return md5(bytes(out)) == site['patched_md5']


def cover(cat: dict, profile: str) -> dict:
    """per entry: sites, bytes with hex in the catalogue, bytes kept as md5 only (counted once per range)"""
    entries = profile_entries(cat, profile)
    last = long_sites(entries)
    rows = []
    for entry in entries:
        hex_bytes = sum(site['len'] for site in entry['sites'] if not is_long(site))
        own_long = [site for site in entry['sites'] if is_long(site)]
        final_long = sum(site['len'] for site in own_long if last[(site['va_int'], site['len'])][0] is entry)
        rows.append({'id': entry['id'], 'order': entry['order'], 'stage': entry.get('stage', '-'),
                     'sites': len(entry['sites']), 'hex_bytes': hex_bytes,
                     'md5_only_bytes': sum(site['len'] for site in own_long), 'md5_only_final_bytes': final_long,
                     'sections': sum(1 for site in own_long if site.get('kind') == 'section')})
    return {'profile': profile, 'profile_md5': cat['profiles'][profile].get('md5'), 'entries': rows,
            'hex_bytes': sum(row['hex_bytes'] for row in rows),
            'long_ranges': len(last), 'long_bytes': sum(key[1] for key in last)}


# ---------------------------------------------------------------- input

def gog_to_steamless(data: bytes) -> bytes:
    """GOG tru.exe -> Steamless output: the SteamStub block and the .text padding zeroed (gog_exe_normalize.py)"""
    out = bytearray(data)
    for lo, hi in GOG_RANGES:
        out[lo:hi] = bytes(hi - lo)
    return bytes(out)


def realign(data: bytes) -> bytes:
    """Steamless output made without --realign -> with it: VirtualSize and SizeOfRawData of every section rounded up
    to the alignment 0x1000 (the only 13 bytes the two outputs differ in); code and data unchanged"""
    out = bytearray(data)
    pe = struct.unpack_from('<I', out, 0x3c)[0]
    count = struct.unpack_from('<H', out, pe + 6)[0]
    table = pe + 24 + struct.unpack_from('<H', out, pe + 20)[0]
    for index in range(count):
        entry = table + 40 * index
        for field in (8, 16):
            value = struct.unpack_from('<I', out, entry + field)[0]
            struct.pack_into('<I', out, entry + field, (value + 0xfff) & ~0xfff)
    return bytes(out)


INPUTS = {STEAMLESS_MD5: ('steamless', lambda data: data),
          GOG_MD5: ('gog (normalised in memory)', gog_to_steamless),
          STEAMLESS_NOREALIGN_MD5: ('steamless without --realign (realigned in memory)', realign)}


def load_input(path: Path) -> Tuple[bytes, str]:
    """the Steamless output; the GOG exe or the Steamless output without --realign turned into it in memory.
    Any other input is refused. Returns (bytes, kind)."""
    return normalise(path.read_bytes())


def normalise(data: bytes) -> Tuple[bytes, str]:
    """load_input for bytes already read"""
    have = md5(data)
    if have not in INPUTS:
        raise BuildError('input md5 %s is none of Steamless %s, GOG %s, Steamless without --realign %s'
                         % (have, STEAMLESS_MD5, GOG_MD5, STEAMLESS_NOREALIGN_MD5))
    kind, convert = INPUTS[have]
    data = convert(data)
    if md5(data) != STEAMLESS_MD5:
        raise BuildError('input %s: after the conversion md5 %s, not the Steamless output' % (kind, md5(data)))
    return data, kind


def recipe_store(path: Path, data: bytes, profile: str, pack11: Optional[str]) -> Dict[Key, bytes]:
    """the long ranges of the profile built from a recipe on the input (tools/exe_range_recipe.py)"""
    import exe_range_recipe as RR
    try:
        recipe = RR.load_recipe(path)
        reader = RR.section_reader(recipe['dlc'], Path(pack11) if pack11 else None)
        return RR.store_for_profile(recipe, data, profile, reader)
    except RR.RecipeError as error:
        raise BuildError('recipe %s: %s' % (path.name, error)) from error


# ---------------------------------------------------------------- for the installer and the kit builder

class ExeBook:
    """catalogue + recipe of this checkout: which exe md5 can be built from the player's exe, and the build itself in
    memory (scripts/install_dlc.py, tools/release/build_patches_kit.py). Nothing is written."""

    def __init__(self, catalog: Path = CATALOG, recipe: Path = RECIPE) -> None:
        """read both files (OSError / ValueError / BuildError when one is missing or not readable)"""
        import exe_range_recipe as RR
        self.rr = RR
        self.cat = EP.load_catalog(str(catalog))
        try:
            self.recipe = RR.load_recipe(Path(recipe))
        except RR.RecipeError as error:
            raise BuildError(str(error)) from error

    def profile(self, target_md5: Optional[str]) -> Optional[str]:
        """the profile whose exe has this md5 and that the catalogue and the recipe both have, else None"""
        for name, item in self.recipe['profiles'].items():
            if item.get('md5') == target_md5 == self.cat['profiles'].get(name, {}).get('md5'):
                return name
        return None

    def needs_pack11(self, profile: str) -> bool:
        """True when a long range of the profile takes values from the player's pack11.000 (dlc pieces, refs followed)"""
        keys = self.rr.reachable(self.recipe, [row[2] for row in self.recipe['profiles'][profile]['ranges']])
        return any(piece[0] == 'dlc' for key in keys for piece in self.recipe['ranges'][key]['pieces'])

    def build(self, data: bytes, profile: str, pack11: Optional[str]) -> bytes:
        """the exe of the profile from the Steamless output (load_input / normalise) - only with the profile's md5,
        else BuildError"""
        try:
            reader = self.rr.section_reader(self.recipe['dlc'], Path(pack11) if pack11 else None)
            store = self.rr.store_for_profile(self.recipe, data, profile, reader)
        except self.rr.RecipeError as error:
            raise BuildError(str(error)) from error
        except (OSError, ValueError, KeyError, IndexError, TypeError, struct.error, zlib.error) as error:
            raise BuildError('%s cannot be read (%s: %s)' % (Path(pack11).name if pack11 else 'the recipe',
                                                            type(error).__name__, error)) from error
        exe, report = build(self.cat, data, profile, store, False)
        if not report['match']:
            raise BuildError('the result has md5 %s, profile %s has %s' % (report['md5'], profile, report['expected_md5']))
        return exe

    def size(self, profile: str, input_size: int = STEAMLESS_SIZE) -> int:
        """bytes of the profile's exe: the input, longer when a site is written behind its end"""
        return max([input_size] + [int(site['file_off'], 16) + site['len']
                                   for entry in profile_entries(self.cat, profile) for site in entry['sites']])


def load_store(path: Optional[Path]) -> Dict[Key, bytes]:
    """long-site store: (va, len) -> bytes"""
    if path is None:
        return {}
    with path.open('r', encoding='utf-8') as handle:
        raw = json.load(handle)
    if raw.get('format') != STORE_FORMAT:
        raise BuildError('store %s: format %r, expected %d' % (path, raw.get('format'), STORE_FORMAT))
    return {(int(item['va'], 16), item['len']): bytes.fromhex(item['hex']) for item in raw['ranges']}


# ---------------------------------------------------------------- build

def site_fits(have: bytes, site: dict, written: Dict[Key, bytes]) -> bool:
    """the bytes before a hex site is written: its orig, an earlier twin's patched bytes or already the patched ones"""
    if have == bytes.fromhex(site['patched']):
        return True
    if EP.matches(have, site.get('orig'), site.get('orig_md5')):
        return True
    return written.get((site['va_int'], site['len'])) == have


def in_long(site: dict, last: Dict[Key, Tuple[dict, dict]]) -> bool:
    """hex site inside a long range: its bytes come with the range, the orig check does not apply"""
    return any(lo <= site['va_int'] and site['va_int'] + site['len'] <= lo + size for lo, size in last)


def write_at(out: bytearray, offset: int, data: bytes) -> None:
    """write data at a file offset, growing the file with zeros (sections appended at the end)"""
    end = offset + len(data)
    if len(out) < end:
        out.extend(bytes(end - len(out)))
    out[offset:end] = data


def write_hex(out: bytearray, entry: dict, site: dict, last: Dict[Key, Tuple[dict, dict]],
              written: Dict[Key, bytes]) -> None:
    """one hex site, after the orig check (not inside a long range: those bytes come with the range)"""
    offset = int(site['file_off'], 16)
    have = bytes(out[offset:offset + site['len']])
    if not in_long(site, last) and not site_fits(have, site, written):
        raise BuildError('%s 0x%x (%d B): the exe holds neither the orig nor an earlier patched value'
                         % (entry['id'], site['va_int'], site['len']))
    write_at(out, offset, bytes.fromhex(site['patched']))
    written[(site['va_int'], site['len'])] = bytes.fromhex(site['patched'])


def write_long(out: bytearray, entries: List[dict], entry: dict, site: dict, store: Dict[Key, bytes],
               log: Dict[str, list]) -> None:
    """one long range from the store (only the last twin in chain order), md5-checked; missing ones are listed"""
    key = (site['va_int'], site['len'])
    item = {'id': entry['id'], 'va': '0x%x' % key[0], 'len': key[1]}
    blob = store.get(key)
    if blob is None:
        log['missing'].append(item)
        return
    if not long_bytes_ok(blob, key, entries, entry, site):
        raise BuildError('store range 0x%x (%d B) does not match the catalogue md5 of %s'
                         % (key[0], key[1], entry['id']))
    write_at(out, int(site['file_off'], 16), blob)
    log['checked'].append(item)


def build(cat: dict, data: bytes, profile: str, store: Dict[Key, bytes], partial: bool) -> Tuple[bytes, dict]:
    """input + every site of the profile in chain order (hex from the catalogue, long ranges from the store)
    -> (exe bytes, report)"""
    entries = profile_entries(cat, profile)
    last = long_sites(entries)
    out = bytearray(data)
    written: Dict[Key, bytes] = {}
    log: Dict[str, list] = {'missing': [], 'checked': []}
    for entry in entries:
        for site in entry['sites']:
            if not is_long(site):
                write_hex(out, entry, site, last, written)
            elif last[(site['va_int'], site['len'])][0] is entry:
                write_long(out, entries, entry, site, store, log)
    missing, checked = log['missing'], log['checked']
    if missing and not partial:
        raise BuildError('%d long range(s) without bytes (%d B), first %s 0x%s; give --store or --partial'
                         % (len(missing), sum(item['len'] for item in missing), missing[0]['id'], missing[0]['va'][2:]))
    report = {'profile': profile, 'expected_md5': cat['profiles'][profile].get('md5'), 'md5': md5(bytes(out)),
              'size': len(out), 'entries': len(entries),
              'hex_sites': sum(1 for entry in entries for site in entry['sites'] if not is_long(site)),
              'long_ranges_from_store': checked, 'long_ranges_missing': missing,
              'missing_bytes': sum(item['len'] for item in missing)}
    report['match'] = report['md5'] == report['expected_md5']
    return bytes(out), report


def harvest(cat: dict, ref: bytes, profile: str) -> dict:
    """long ranges of the profile read from an exe of that profile, each checked against the catalogue md5"""
    expected = cat['profiles'][profile].get('md5')
    if md5(ref) != expected:
        raise BuildError('reference md5 %s is not the md5 of profile %s (%s)' % (md5(ref), profile, expected))
    entries = profile_entries(cat, profile)
    ranges = []
    for key, (entry, site) in sorted(long_sites(entries).items()):
        offset = int(site['file_off'], 16)
        blob = ref[offset:offset + key[1]]
        if not long_bytes_ok(blob, key, entries, entry, site):
            raise BuildError('reference 0x%x (%d B) does not match the catalogue md5 of %s'
                             % (key[0], key[1], entry['id']))
        ranges.append({'id': entry['id'], 'va': '0x%x' % key[0], 'len': key[1], 'md5': md5(blob), 'hex': blob.hex()})
    return {'format': STORE_FORMAT, 'profile': profile, 'source_md5': expected,
            'note': 'bytes written by the exe chain stages; game-derived output, never commit', 'ranges': ranges}


# ---------------------------------------------------------------- commands

def inside_repo(path: Path) -> bool:
    """path lies inside this repository (or its work tree)"""
    try:
        path.resolve().relative_to(REPO.resolve())
    except ValueError:
        return False
    return True


def write_json(path: Path, obj: dict) -> None:
    """JSON with LF line ends"""
    with path.open('w', encoding='utf-8', newline='\n') as handle:
        json.dump(obj, handle, indent=1)
        handle.write('\n')


def run_cover(args: argparse.Namespace, cat: dict) -> int:
    """print the coverage table of a profile"""
    res = cover(cat, args.profile or last_profile(cat))
    print('profile %s (md5 %s): %d entries' % (res['profile'], res['profile_md5'], len(res['entries'])))
    print('  %-5s %-16s %-14s %5s %9s %9s %4s' % ('order', 'id', 'stage', 'sites', 'hex B', 'md5-only', 'sec'))
    for row in res['entries']:
        print('  %-5s %-16s %-14s %5d %9d %9d %4d' % (row['order'], row['id'][:16], str(row['stage'])[:14],
                                                    row['sites'], row['hex_bytes'], row['md5_only_bytes'],
                                                    row['sections']))
    print('hex bytes in the catalogue %d; long ranges %d = %d bytes as md5 only (counted once per range)'
          % (res['hex_bytes'], res['long_ranges'], res['long_bytes']))
    if args.json:
        write_json(Path(args.json), res)
    return 0


def run_harvest(args: argparse.Namespace, cat: dict) -> int:
    """write a long-site store from a reference exe"""
    target = Path(args.store_out)
    if inside_repo(target):
        raise BuildError('refused: the store is game-derived and must not lie inside the repository (%s)' % target)
    res = harvest(cat, Path(args.ref).read_bytes(), args.profile or last_profile(cat))
    write_json(target, res)
    print('store %s: profile %s, %d ranges, %d bytes' % (target.name, res['profile'], len(res['ranges']),
                                                         sum(item['len'] for item in res['ranges'])))
    return 0


def run_build(args: argparse.Namespace, cat: dict) -> int:
    """build the exe of a profile into OUT_DIR"""
    out_dir = Path(args.out_dir)
    if inside_repo(out_dir):
        raise BuildError('refused: OUT_DIR lies inside the repository (%s)' % out_dir)
    profile = args.profile or last_profile(cat)
    data, kind = load_input(Path(args.exe))
    print('input: %s' % kind)
    store = recipe_store(Path(args.recipe), data, profile, args.pack11) if args.recipe else \
        load_store(Path(args.store) if args.store else None)
    exe, report = build(cat, data, profile, store, args.partial)
    out_dir.mkdir(parents=True, exist_ok=True)
    name = profile + ('.partial' if report['long_ranges_missing'] else '')
    target = out_dir / (name + '.exe')
    if target.exists():
        raise BuildError('refused: %s exists' % target)
    target.write_bytes(exe)
    report['input'] = kind
    write_json(out_dir / (name + '.json'), report)
    verdict = 'MATCH' if report['match'] else 'DIFFERENT'
    print('built %s: md5 %s, %d bytes; profile md5 %s -> %s' % (target.name, report['md5'], report['size'],
                                                                report['expected_md5'], verdict))
    if report['long_ranges_missing']:
        print('missing long ranges: %d (%d bytes)' % (len(report['long_ranges_missing']), report['missing_bytes']))
    return 0 if report['match'] else 1


# ---------------------------------------------------------------- self-test (synthetic data only)

def selftest() -> int:
    """synthetic PE (exe_patches.py synth_pe) with a hex site, a new section and a site written into it"""
    base, table = EP.synth_pe()
    cat, section = EP.synth_catalog(base, table)
    EP.prepare(cat)
    later = bytearray(section)
    later[0x10:0x12] = b'\xab\xcd'
    cat['profiles'] = {'all': {'ids': ['laa', 'hook', 'inplace', 'newsec']},
                       'later': {'ids': ['laa', 'hook', 'inplace', 'newsec', 'later']}}
    payload = bytearray(base) + bytearray(0x200)
    payload[0x1600:0x1800] = section
    ref_all = EP.selftest_patch(cat, base, cat['profiles']['all']['ids'], bytes(payload))
    ref_later = EP.selftest_patch(cat, base, cat['profiles']['later']['ids'], bytes(payload))
    cat['profiles']['all']['md5'], cat['profiles']['later']['md5'] = md5(ref_all), md5(ref_later)
    results = []

    def expect(name: str, cond: bool) -> None:
        """record and print one check"""
        results.append((name, bool(cond)))
        print('  %s %s' % ('ok  ' if cond else 'FAIL', name))

    try:
        build(cat, base, 'all', {}, False)
        expect('build without the long range is refused', False)
    except BuildError:
        expect('build without the long range is refused', True)
    part, rep = build(cat, base, 'all', {}, True)
    expect('partial build lists the missing section (512 B)', rep['missing_bytes'] == 0x200 and not rep['match'])
    store = {(0x403000, 0x200): bytes(section)}
    exe, rep = build(cat, base, 'all', store, False)
    expect('catalogue + store -> profile md5', rep['match'] and exe == ref_all)
    stored = harvest(cat, ref_later, 'later')
    loaded = {(int(item['va'], 16), item['len']): bytes.fromhex(item['hex']) for item in stored['ranges']}
    exe, rep = build(cat, base, 'later', loaded, False)
    expect('store harvested from a later exe (site written inside the section) -> profile md5', rep['match'])
    exe, rep = build(cat, base, 'later', store, False)
    expect('store of the section as its entry wrote it + later hex site -> profile md5', rep['match'])
    import exe_range_recipe as RR
    recipe = RR.make_recipe([dict(harvest(cat, ref_all, 'all'), profile='all')], base, log=lambda line: None)
    exe, rep = build(cat, base, 'all', RR.store_for_profile(recipe, base, 'all', None), False)
    expect('catalogue + recipe (no store) -> profile md5', rep['match'] and exe == ref_all)
    book = ExeBook.__new__(ExeBook)                    # the installer's view, on the synthetic catalogue and recipe
    book.rr, book.cat, book.recipe = RR, cat, recipe
    expect('book: profile by md5, none for another md5',
           book.profile(md5(ref_all)) == 'all' and book.profile(md5(base)) is None and book.profile(None) is None)
    expect('book: a profile only the catalogue has cannot be built', book.profile(md5(ref_later)) is None)
    expect('book: build and size of the profile, no pack11 needed', not book.needs_pack11('all')
           and book.build(base, 'all', None) == ref_all and book.size('all', len(base)) == len(ref_all))
    try:
        book.build(base[:-1] + b'\x55', 'all', None)
        expect('book: another input is refused', False)
    except BuildError:
        expect('book: another input is refused', True)
    bad = {(0x403000, 0x200): bytes(0x200)}
    try:
        build(cat, base, 'all', bad, False)
        expect('store with other bytes is refused (md5)', False)
    except BuildError:
        expect('store with other bytes is refused (md5)', True)
    odd = bytearray(base)
    odd[0x410] ^= 0xff
    try:
        build(cat, bytes(odd), 'all', store, False)
        expect('input with foreign bytes at a site is refused', False)
    except BuildError:
        expect('input with foreign bytes at a site is refused', True)
    try:
        harvest(cat, ref_all, 'later')
        expect('harvest from an exe of another profile is refused', False)
    except BuildError:
        expect('harvest from an exe of another profile is refused', True)
    aligned = bytearray(base)
    struct.pack_into('<I', aligned, table + 48, 0x1000)            # .data VirtualSize as an aligned exe has it
    struct.pack_into('<I', aligned, table + 48 + 8, 0x2000)       # .data SizeOfRawData as an aligned exe has it
    unaligned = bytearray(aligned)
    struct.pack_into('<I', unaligned, table + 8, 0xc5f)            # .text VirtualSize as Steamless leaves it
    struct.pack_into('<I', unaligned, table + 48 + 8, 0x1508)      # .data SizeOfRawData unrounded
    expect('realign rounds the section sizes up to 0x1000', realign(bytes(unaligned)) == bytes(aligned))
    expect('realign leaves an aligned exe as it is', realign(bytes(aligned)) == bytes(aligned))
    expect('gog_to_steamless zeroes the two GOG ranges only',
           sum(1 for a, b in zip(gog_to_steamless(b'\x10' * 0x43e010), b'\x10' * 0x43e010) if a != b) == 0xc0 + 16)
    res = cover(cat, 'later')
    expect('cover: hex bytes and one long range', res['long_ranges'] == 1 and res['long_bytes'] == 0x200)
    expect('cover: the last profile is the one with the newest entry', last_profile(cat) == 'later')
    cat['patches'].append(EP.site_entry('last', 7, []))
    cat['profiles']['fewer'] = {'ids': ['laa', 'last']}
    expect('cover: a stage that takes entries out is still the last', last_profile(cat) == 'fewer')
    expect('repository guard: REPO/out is inside, its parent is not',
           inside_repo(REPO / 'out') and not inside_repo(REPO.parent / 'exk_out_probe'))
    failed = [name for name, ok in results if not ok]
    print('selftest: %d checks, %d failed' % (len(results), len(failed)))
    return 1 if failed else 0


# ---------------------------------------------------------------- main

def parse_args(argv: List[str]) -> argparse.Namespace:
    """command line"""
    ap = argparse.ArgumentParser(description='build a chain exe from the exe patch catalogue')
    ap.add_argument('--selftest', action='store_true')
    ap.add_argument('--catalog', default=str(REPO / 'docs' / 'data' / 'exe_patches.json'))
    sub = ap.add_subparsers(dest='cmd')
    c = sub.add_parser('cover')
    c.add_argument('--profile')
    c.add_argument('--json')
    h = sub.add_parser('harvest')
    h.add_argument('ref')
    h.add_argument('store_out')
    h.add_argument('--profile')
    b = sub.add_parser('build')
    b.add_argument('exe')
    b.add_argument('out_dir')
    b.add_argument('--profile')
    source = b.add_mutually_exclusive_group()
    source.add_argument('--store', help='long-site store (harvest)')
    source.add_argument('--recipe', help='long-range recipe, e.g. docs/data/exe_range_recipe.json')
    b.add_argument('--pack11', help='the player\'s pack11.000 (recipe dlc pieces)')
    b.add_argument('--partial', action='store_true', help='write the exe even when long ranges have no bytes')
    return ap.parse_args(argv)


def main(argv: List[str]) -> int:
    """entry point"""
    args = parse_args(argv)
    if args.selftest:
        return selftest()
    if not args.cmd:
        print(__doc__)
        return 2
    cat = EP.load_catalog(args.catalog)
    try:
        if args.cmd == 'cover':
            return run_cover(args, cat)
        if args.cmd == 'harvest':
            return run_harvest(args, cat)
        return run_build(args, cat)
    except BuildError as error:
        print('error: %s' % error)
        return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
