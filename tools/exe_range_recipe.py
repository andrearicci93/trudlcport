#!/usr/bin/env python3
"""exe_range_recipe.py - recipe for the long ranges of the exe patch catalogue: the port's own bytes plus references.

The catalogue (docs/data/exe_patches.json) keeps the written bytes of the long ranges (the new sections .tuload /
.tuext / .tufx / .tufin / .tucmb / .tuclb, the dlc2data cave and the fin1008 code) as md5 only. With a recipe,
tools/exe_from_catalogue.py builds a chain exe from the player's exe + catalogue + recipe: no stage exe, no store of
game-derived bytes, no kit patch. A recipe describes every version of a long range (one per catalogue profile that
writes it) as a list of pieces:
  ["hex", "<hex>"]                        bytes the port wrote (code, tables, constants)
  ["zero", N]                             N zero bytes
  ["copy", "0x<offset>", N, "<md5>"]      N bytes of the input exe (the Steamless output 56d1ce2d; the GOG exe and the
                                          Steamless output without --realign are turned into it first) at that file
                                          offset: bytes the stages took over from the player's exe (moved code, tables)
  ["ref", "<range md5>", OFFSET, N]       N bytes of another range of this recipe (an earlier version of the range, or
                                          the range it overlaps); only ranges listed before it, so there is no cycle
  ["dlc", "<source>", [[OFF, SIZE], ...], "<md5>"]
                                          values of a section of the player's DLC files (the recipe's 'dlc' table names
                                          the archive, the entry hash and spec and the section): every field read
                                          big-endian at OFF, written little-endian; md5 over the result
Every copy and dlc piece carries the md5 of its bytes and every range is keyed by the md5 of its bytes: a build that
does not give exactly those bytes stops. The recipe holds no byte of the game's files: copies are references (offset,
length, md5), and 'make' refuses a recipe in which a hex piece still holds a run of --min-copy bytes that stands in the
input exe. 'make' reads stores (tools/exe_from_catalogue.py harvest; game-derived, never committed) and the input exe;
it writes nothing but the recipe.

Commands (from the repository root):
  python -I tools/exe_range_recipe.py make IN.exe RECIPE.json STORE.json [STORE.json ...]
                                          [--min-copy 16] [--min-zero 8] [--pack11 PACK11.000]
      one recipe for every profile of the stores (pieces of later versions refer to earlier ones). With --pack11 the
      fin values (stage fin: the cfg slot 9 group, its three entries and the remap of DTP 22497 of
      player_tru_dlc2_extension.drm) become dlc pieces, without it they stay hex.
  python -I tools/exe_range_recipe.py stats RECIPE.json [--exe IN.exe] [--pack11 PACK11.000] [--json OUT]
      bytes by piece kind (stored in the file, and per profile as the built ranges are made of them); with --exe every
      range is built and checked (copies, md5) and the hex pieces are searched in the input exe (literal gate).
  python -I tools/exe_range_recipe.py --selftest
Only counts, addresses and md5 values are printed - never game bytes.
"""
import argparse
import collections
import hashlib
import importlib.util
import json
import struct
import sys
from pathlib import Path
from types import ModuleType
from typing import Callable, Dict, List, Optional, Sequence, Tuple

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
FORMAT = 1
STEAMLESS_MD5 = '56d1ce2dffa62f16354063da2df44d5a'
MIN_COPY = 16    # shortest copy: a run of 16+ bytes equal to the input exe is the player's, not ours (literal gate)
MIN_ZERO = 8     # shortest zero piece: ["zero", N] costs about as much text as 6 bytes of hex
CAP = 8          # input positions kept per window (fill patterns stand in the exe thousands of times)
WIDTH = 16       # window of the match index (the copy minimum when that is shorter)
MIN_WINDOW = 4   # shortest copy minimum 'make' accepts (only for measuring: short matches are chance)
KINDS = ('hex', 'zero', 'copy', 'dlc')
Key = Tuple[int, int]
Reader = Callable[[str], bytes]

# stage fin (work/ws/b245_fin/patch_fin.py): the values of DTP 22497 (player_tru_dlc2_extension.drm, pack11.000) that
# the stage writes into .tufin; DATA = .tufin + 0; P = the extra data of the DTP at 0xf0
FIN_DATA_VA = 0x1242000
FIN_P0 = 0xf0
FIN_ENTRY = 'player_tru_dlc2_extension.drm'
FIN_PREFIXES = ('xenon-w\\', 'xenon-w\\dlc2\\', 'dlc2\\xenon-w\\', '')
FIN_SECTION = (7, 22497)
FIN_SOURCE = 'pack11.fin'


class RecipeError(Exception):
    """recipe, store or input do not fit: nothing is written"""


def md5(data: bytes) -> str:
    """hex md5 of data"""
    return hashlib.md5(data).hexdigest()


# ---------------------------------------------------------------- matching

def window_index(blob: bytes, width: int) -> Dict[bytes, List[int]]:
    """width-byte windows of blob (all-zero windows left out: zero pieces give them) -> offsets"""
    index: Dict[bytes, List[int]] = {}
    empty = bytes(width)
    for pos in range(len(blob) - width + 1):
        window = blob[pos:pos + width]
        if window != empty:
            index.setdefault(window, []).append(pos)
    return index


def scan(source: bytes, src: int, index: Dict[bytes, List[int]], cands: Dict[int, List[Tuple[int, int]]],
         width: int) -> None:
    """every window of the source that stands in the index: (src, source offset) added to the candidates of the
    blob offsets with that window, at most CAP per window and source"""
    index = dict(index)
    taken: Dict[bytes, int] = collections.Counter()
    for pos in range(len(source) - width + 1):
        window = source[pos:pos + width]
        hits = index.get(window)
        if hits is None:
            continue
        for offset in hits:
            cands.setdefault(offset, []).append((src, pos))
        taken[window] += 1
        if taken[window] >= CAP:
            del index[window]


def common_length(blob: bytes, pos: int, end: int, source: bytes, spos: int) -> int:
    """equal bytes from blob[pos] / source[spos] forwards, at most up to blob offset end"""
    limit = min(end - pos, len(source) - spos)
    count = 0
    while count < limit:
        step = min(64, limit - count)
        if blob[pos + count:pos + count + step] == source[spos + count:spos + count + step]:
            count += step
            continue
        while blob[pos + count] == source[spos + count]:
            count += 1
        return count
    return count


def zero_length(blob: bytes, pos: int, end: int) -> int:
    """zero bytes from blob[pos] forwards, at most up to end"""
    count = 0
    while pos + count < end and blob[pos + count] == 0:
        count += 1
    return count


def best_copy(blob: bytes, pos: int, end: int, sources: Sequence[bytes],
              cands: Dict[int, List[Tuple[int, int]]]) -> Tuple[int, int, int]:
    """(length, source, source offset) of the longest candidate copy at pos (first source wins a tie)"""
    best = (0, -1, -1)
    for src, spos in cands.get(pos, ()):
        length = common_length(blob, pos, end, sources[src], spos)
        if length > best[0]:
            best = (length, src, spos)
    return best


def split(blob: bytes, start: int, end: int, sources: Sequence[bytes], cands: Dict[int, List[Tuple[int, int]]],
          min_copy: int, min_zero: int) -> List[tuple]:
    """blob[start:end] as pieces ('hex', bytes) / ('zero', n) / ('copy', src, offset, n): greedy from the left, the
    longest copy of min_copy+ bytes, else a zero run of min_zero+ bytes, else one literal byte; a copy also takes the
    literal bytes before it that its source continues backwards"""
    pieces: List[tuple] = []
    literal = bytearray()
    pos = start
    while pos < end:
        length, src, spos = best_copy(blob, pos, end, sources, cands)
        zeros = zero_length(blob, pos, end)
        if length >= min_copy and length > zeros:
            while literal and spos > 0 and literal[-1] == sources[src][spos - 1]:
                literal.pop()
                pos, spos, length = pos - 1, spos - 1, length + 1
            flush(pieces, literal)
            pieces.append(('copy', src, spos, length))
            pos += length
            continue
        if zeros >= min_zero:
            flush(pieces, literal)
            pieces.append(('zero', zeros))
            pos += zeros
            continue
        literal.append(blob[pos])
        pos += 1
    flush(pieces, literal)
    return pieces


def flush(pieces: List[tuple], literal: bytearray) -> None:
    """the pending literal bytes as one hex piece"""
    if literal:
        pieces.append(('hex', bytes(literal)))
        literal.clear()


# ---------------------------------------------------------------- fin values (pack11)

def be_u32(data: bytes, offset: int) -> int:
    """big-endian word"""
    return struct.unpack_from('>I', data, offset)[0]


def fin_fields(section: bytes, pointers: Dict[int, int]) -> List[Tuple[int, List[Tuple[int, int]]]]:
    """(VA in .tufin, [(offset in the DTP section, size), ...]) of the values stage fin copies from DTP 22497
    (patch_fin.py: cfg slot 9 flags / group count, group count / kind, the three entries type / mode / 4 floats, the
    remap count and pairs); pointers = the section's internal relocations (offset -> target), followed as the stage
    does (P+0x90 table, slot 9, group, entries; P+0x78 remap)"""
    def target(offset: int) -> int:
        """the target of the pointer at offset"""
        if offset not in pointers:
            raise RecipeError('DTP %d: no pointer at 0x%x' % (FIN_SECTION[1], offset))
        return pointers[offset]

    p0 = FIN_P0
    table, count = target(p0 + 0x90), be_u32(section, p0 + 0x94)
    slots = {section[table + 8 * index]: target(table + 8 * index + 4) for index in range(count)}
    if 9 not in slots:
        raise RecipeError('DTP %d: no cfg slot 9' % FIN_SECTION[1])
    cfg9 = slots[9]
    group = target(cfg9 + 8)
    default = target(group)
    entries = [target(group + 0xc + 4 * index) for index in range(2)]
    remap, pairs = target(p0 + 0x78), be_u32(section, p0 + 0x7c)

    def entry(offset: int) -> List[Tuple[int, int]]:
        """type, mode (16 bit) and four floats"""
        return [(offset, 2), (offset + 2, 2)] + [(offset + 4 + 4 * index, 4) for index in range(4)]

    return [(FIN_DATA_VA + 0x40, [(cfg9, 4), (cfg9 + 4, 4)]),
            (FIN_DATA_VA + 0x54, [(group + 4, 4), (group + 8, 4)]),
            (FIN_DATA_VA + 0x70, entry(default)),
            (FIN_DATA_VA + 0x90, entry(entries[0])),
            (FIN_DATA_VA + 0xb0, entry(entries[1])),
            (FIN_DATA_VA + 0xe0, [(p0 + 0x7c, 4)] + [(remap + 4 * index, 4) for index in range(2 * pairs)])]


def field_bytes(section: bytes, fields: Sequence[Sequence[int]]) -> bytes:
    """the fields read big-endian, written little-endian"""
    out = bytearray()
    for offset, size in fields:
        if size not in (1, 2, 4, 8) or offset < 0 or offset + size > len(section):
            raise RecipeError('dlc field 0x%x (%d B) outside the section (%d B)' % (offset, size, len(section)))
        out += section[offset:offset + size][::-1]
    return bytes(out)


def installer() -> ModuleType:
    """scripts/install_dlc.py (archive, CDRM and DRM readers shared with the installer), loaded by its path"""
    sys.path.insert(0, str(REPO / 'scripts'))
    spec = importlib.util.spec_from_file_location('install_dlc', REPO / 'scripts' / 'install_dlc.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def find_fin_source(pack11: Path) -> dict:
    """archive entry of player_tru_dlc2_extension.drm in pack11.000 (name hash, spec), as work/ws/b245_qe/xbpack.py"""
    inst = installer()
    arc = inst.Archive(str(pack11), 'be')
    for prefix in FIN_PREFIXES:
        name_hash = inst.crc(prefix + FIN_ENTRY)
        recs = arc.idx.get(name_hash)
        if not recs:
            continue
        spec = next((rec['spec'] for rec in recs if rec['spec'] == 0xffffffff), recs[0]['spec'])
        return {'archive': 'pack11.000', 'entry': prefix + FIN_ENTRY, 'hash': '%08x' % name_hash, 'spec': spec,
                'type': FIN_SECTION[0], 'sid': FIN_SECTION[1]}
    raise RecipeError('%s: %s not found' % (pack11.name, FIN_ENTRY))


def read_section(meta: dict, pack11: Path) -> Tuple[bytes, bytes]:
    """(relocation bytes, data) of the section a dlc source names, from the player's pack11.000 (big endian)"""
    inst = installer()
    raw = inst.Archive(str(pack11), 'be').read_hash(int(meta['hash'], 16), meta['spec'])
    if raw is None:
        raise RecipeError('entry %s (%s) missing in %s' % (meta['hash'], meta.get('entry', '?'), pack11.name))
    for kind, sid, reloc, data in inst.drm_parts(inst.cdrm_decode(raw, 'be'), 'be')[1]:
        if (kind, sid) == (meta['type'], meta['sid']):
            return reloc, data
    raise RecipeError('entry %s: section %d / %d missing' % (meta['hash'], meta['type'], meta['sid']))


def internal_pointers(reloc: bytes) -> Dict[int, int]:
    """offset -> target of the internal pointers of a big-endian relocation table (tools/drm_reloc.py)"""
    sys.path.insert(0, str(HERE))
    import drm_reloc
    return dict(drm_reloc.parse(reloc, 'be').internal)


def section_reader(sources: Dict[str, dict], pack11: Optional[Path]) -> Reader:
    """name of a dlc source -> its section data (big endian), read from the player's pack11.000 once"""
    cache: Dict[str, bytes] = {}

    def read(name: str) -> bytes:
        """section data of one dlc source"""
        if name not in cache:
            if pack11 is None:
                raise RecipeError('the recipe needs %s: give --pack11 (the player\'s pack11.000)' % name)
            cache[name] = read_section(sources[name], pack11)[1]
        return cache[name]

    return read


# ---------------------------------------------------------------- make

def dlc_spans(va: int, blob: bytes, section: bytes, fields_at: Dict[int, list]) -> List[Tuple[int, int, list]]:
    """(start, end, fields) in blob of the dlc values (VA -> fields) that lie inside the range and equal its bytes"""
    spans = []
    for out_va, fields in sorted(fields_at.items()):
        value = field_bytes(section, fields)
        start = out_va - va
        if 0 <= start and start + len(value) <= len(blob) and blob[start:start + len(value)] == value:
            spans.append((start, start + len(value), fields))
    return spans


def range_pieces(blob: bytes, sources: List[bytes], spans: List[Tuple[int, int, list]], min_copy: int,
                 min_zero: int) -> List[tuple]:
    """one range as pieces; sources[0] = input exe, sources[1:] = the earlier ranges of the recipe; spans = the dlc
    values in the range"""
    cands: Dict[int, List[Tuple[int, int]]] = {}
    width = min(WIDTH, min_copy)
    index = window_index(blob, width)
    for src, source in enumerate(sources):
        scan(source, src, index, cands, width)
    pieces: List[tuple] = []
    pos = 0
    for start, end, fields in spans + [(len(blob), len(blob), None)]:
        pieces += split(blob, pos, start, sources, cands, min_copy, min_zero)
        if fields is not None:
            pieces.append(('dlc', fields, blob[start:end]))
        pos = end
    return pieces


def piece_json(piece: tuple, sources: List[bytes], keys: List[str], dlc_name: str) -> list:
    """internal piece -> recipe JSON"""
    kind = piece[0]
    if kind == 'hex':
        return ['hex', piece[1].hex()]
    if kind == 'zero':
        return ['zero', piece[1]]
    if kind == 'dlc':
        return ['dlc', dlc_name, [list(field) for field in piece[1]], md5(piece[2])]
    _, src, offset, length = piece
    if src == 0:
        return ['copy', '0x%x' % offset, length, md5(sources[0][offset:offset + length])]
    return ['ref', keys[src - 1], offset, length]


def make_recipe(stores: Sequence[dict], base: bytes, min_copy: int = MIN_COPY, min_zero: int = MIN_ZERO,
                dlc: Optional[Tuple[dict, bytes, Dict[int, int]]] = None,
                log: Callable[[str], None] = print) -> dict:
    """one recipe for the profiles of the stores (in the given order); base = the input exe as the build sees it.
    dlc = (source description, its section data, its internal pointers): the fin values become dlc pieces in the
    first range version that holds them (later versions refer to it)."""
    if min_copy < MIN_WINDOW:
        raise RecipeError('--min-copy must be at least %d' % MIN_WINDOW)
    section = dlc[1] if dlc else b''
    pending = dict(fin_fields(dlc[1], dlc[2])) if dlc else {}
    recipe = {'format': FORMAT, 'note': 'long ranges of docs/data/exe_patches.json: own bytes + references; '
              'tools/exe_range_recipe.py', 'input_md5': md5(base), 'min_copy': min_copy, 'min_zero': min_zero,
              'dlc': {FIN_SOURCE: dlc[0]} if dlc else {}, 'profiles': {}, 'ranges': {}}
    sources: List[bytes] = [base]
    keys: List[str] = []
    for store in stores:
        rows = []
        for item in sorted(store['ranges'], key=lambda item: int(item['va'], 16)):
            blob = bytes.fromhex(item['hex'])
            key = md5(blob)
            if len(blob) != item['len'] or key != item['md5']:
                raise RecipeError('store %s: range %s does not match its md5' % (store['profile'], item['va']))
            rows.append([item['va'], item['len'], key])
            if key in recipe['ranges']:
                continue
            spans = dlc_spans(int(item['va'], 16), blob, section, pending)
            for start, _, _ in spans:
                del pending[int(item['va'], 16) + start]
            pieces = range_pieces(blob, sources, spans, min_copy, min_zero)
            recipe['ranges'][key] = {'va': item['va'], 'len': len(blob),
                                     'pieces': [piece_json(piece, sources, keys, FIN_SOURCE) for piece in pieces]}
            sources.append(blob)
            keys.append(key)
            log('  %-12s %-10s %6d B: %s' % (store['profile'], item['va'], len(blob), piece_summary(pieces)))
        recipe['profiles'][store['profile']] = {'md5': store.get('source_md5'), 'ranges': rows}
    return recipe


def piece_summary(pieces: Sequence[tuple]) -> str:
    """bytes per internal piece kind (a copy from an earlier range counted as ref)"""
    count: Dict[str, int] = collections.Counter()
    for piece in pieces:
        if piece[0] == 'copy':
            count['copy' if piece[1] == 0 else 'ref'] += piece[3]
        elif piece[0] == 'zero':
            count['zero'] += piece[1]
        else:
            count[piece[0]] += len(piece[1]) if piece[0] == 'hex' else len(piece[2])
    return ' '.join('%s %d' % (kind, count[kind]) for kind in ('hex', 'zero', 'copy', 'ref', 'dlc') if count[kind])


def piece_length(piece: list) -> int:
    """output bytes of one recipe piece"""
    kind = piece[0]
    if kind == 'hex':
        return len(piece[1]) // 2
    if kind == 'zero':
        return piece[1]
    if kind == 'copy':
        return piece[2]
    if kind == 'ref':
        return piece[3]
    return sum(field[1] for field in piece[2])


# ---------------------------------------------------------------- build

def piece_bytes(recipe: dict, piece: list, base: bytes, reader: Optional[Reader], memo: Dict[str, bytes],
                depth: int) -> bytes:
    """bytes of one piece, checked"""
    kind = piece[0]
    if kind == 'hex':
        return bytes.fromhex(piece[1])
    if kind == 'zero':
        return bytes(piece[1])
    if kind == 'copy':
        offset, length = int(piece[1], 16), piece[2]
        data = base[offset:offset + length]
        if len(data) != length or md5(data) != piece[3]:
            raise RecipeError('copy 0x%x (%d B): the input exe holds other bytes' % (offset, length))
        return data
    if kind == 'ref':
        data = expand(recipe, piece[1], base, reader, memo, depth + 1)[piece[2]:piece[2] + piece[3]]
        if len(data) != piece[3]:
            raise RecipeError('ref %s +0x%x (%d B) outside the range' % (piece[1], piece[2], piece[3]))
        return data
    if kind == 'dlc':
        if reader is None:
            raise RecipeError('the recipe needs %s: give --pack11 (the player\'s pack11.000)' % piece[1])
        data = field_bytes(reader(piece[1]), piece[2])
        if md5(data) != piece[3]:
            raise RecipeError('dlc %s: the values differ (md5 %s, expected %s)' % (piece[1], md5(data), piece[3]))
        return data
    raise RecipeError('unknown piece kind %r' % kind)


def expand(recipe: dict, key: str, base: bytes, reader: Optional[Reader], memo: Dict[str, bytes],
           depth: int = 0) -> bytes:
    """the bytes of one range of the recipe (md5 key), built from its pieces and checked"""
    if key in memo:
        return memo[key]
    if key not in recipe['ranges']:
        raise RecipeError('range %s is not in the recipe' % key)
    if depth > len(recipe['ranges']):
        raise RecipeError('ref chain too deep at %s (cycle)' % key)
    item = recipe['ranges'][key]
    data = b''.join(piece_bytes(recipe, piece, base, reader, memo, depth) for piece in item['pieces'])
    if len(data) != item['len'] or md5(data) != key:
        raise RecipeError('range %s (%s, %d B): built bytes md5 %s' % (key, item['va'], item['len'], md5(data)))
    memo[key] = data
    return data


def load_recipe(path: Path) -> dict:
    """read and check the format of a recipe"""
    with path.open('r', encoding='utf-8') as handle:
        recipe = json.load(handle)
    if recipe.get('format') != FORMAT:
        raise RecipeError('recipe %s: format %r, expected %d' % (path, recipe.get('format'), FORMAT))
    return recipe


def store_for_profile(recipe: dict, base: bytes, profile: str, reader: Optional[Reader]) -> Dict[Key, bytes]:
    """(va, len) -> bytes of every long range of the profile, built from the recipe on the input exe"""
    if md5(base) != recipe['input_md5']:
        raise RecipeError('input md5 %s is not the recipe input %s' % (md5(base), recipe['input_md5']))
    if profile not in recipe['profiles']:
        raise RecipeError('profile %s is not in the recipe (%s)' % (profile, ', '.join(recipe['profiles'])))
    memo: Dict[str, bytes] = {}
    return {(int(va, 16), length): expand(recipe, key, base, reader, memo)
            for va, length, key in recipe['profiles'][profile]['ranges']}


# ---------------------------------------------------------------- stats

def kind_map(recipe: dict, key: str, memo: Dict[str, bytes]) -> bytes:
    """per byte of the range: index in KINDS of the piece that finally gives it (refs followed)"""
    if key in memo:
        return memo[key]
    out = bytearray()
    for piece in recipe['ranges'][key]['pieces']:
        if piece[0] == 'ref':
            out += kind_map(recipe, piece[1], memo)[piece[2]:piece[2] + piece[3]]
            continue
        out += bytes([KINDS.index(piece[0])]) * piece_length(piece)
    memo[key] = bytes(out)
    return memo[key]


def reachable(recipe: dict, keys: Sequence[str]) -> List[str]:
    """the ranges and every range they refer to"""
    seen: List[str] = []
    todo = list(keys)
    while todo:
        key = todo.pop()
        if key in seen:
            continue
        seen.append(key)
        todo += [piece[1] for piece in recipe['ranges'][key]['pieces'] if piece[0] == 'ref']
    return seen


def stored(recipe: dict, keys: Sequence[str]) -> Dict[str, int]:
    """what the recipe file holds for these ranges: hex bytes, pieces per kind, copied / zero / dlc / ref bytes"""
    count: Dict[str, int] = collections.Counter()
    for key in keys:
        for piece in recipe['ranges'][key]['pieces']:
            count[piece[0] + '_pieces'] += 1
            count[piece[0] + '_bytes'] += piece_length(piece)
    return dict(count)


def hex_runs_in(recipe: dict, keys: Sequence[str], base: bytes, run: int) -> int:
    """bytes of hex pieces that lie in a run of `run`+ bytes standing in base (periodic fill included)"""
    blobs = [bytes.fromhex(piece[1]) for key in keys for piece in recipe['ranges'][key]['pieces']
             if piece[0] == 'hex' and len(piece[1]) >= 2 * run]
    windows: Dict[bytes, List[Tuple[int, int]]] = {}
    for number, blob in enumerate(blobs):
        for pos in range(len(blob) - run + 1):
            windows.setdefault(blob[pos:pos + run], []).append((number, pos))
    hits = [bytearray(len(blob)) for blob in blobs]
    for pos in range(len(base) - run + 1):
        found = windows.pop(base[pos:pos + run], None)
        for number, offset in found or ():
            hits[number][offset:offset + run] = b'\x01' * run
    return sum(sum(hit) for hit in hits)


def stats(recipe: dict, base: Optional[bytes], reader: Optional[Reader]) -> dict:
    """bytes by kind: in the file, per profile (stored for it, and as its built ranges are made of)"""
    keys = list(recipe['ranges'])
    res = {'file': stored(recipe, keys), 'ranges': len(keys), 'profiles': {}}
    memo: Dict[str, bytes] = {}
    for name, profile in recipe['profiles'].items():
        own = [row[2] for row in profile['ranges']]
        made: Dict[str, int] = collections.Counter()
        for key in own:
            for index, kind in enumerate(KINDS):
                made[kind] += kind_map(recipe, key, memo).count(index)
        res['profiles'][name] = {'ranges': len(own), 'bytes': sum(row[1] for row in profile['ranges']),
                                 'made_of': dict(made), 'stored': stored(recipe, reachable(recipe, own))}
    if base is not None:
        built: Dict[str, bytes] = {}
        for key in keys:
            expand(recipe, key, base, reader, built)
        res['built_ranges'] = len(built)
        res['hex_runs_in_input'] = hex_runs_in(recipe, keys, base, MIN_COPY)
    return res


# ---------------------------------------------------------------- commands

def input_exe(path: Path) -> bytes:
    """the input exe as the build sees it (tools/exe_from_catalogue.py load_input)"""
    sys.path.insert(0, str(HERE))
    import exe_from_catalogue as xfc
    try:
        data, kind = xfc.load_input(path)
    except xfc.BuildError as error:
        raise RecipeError(str(error)) from error
    print('input: %s' % kind)
    return data


def profile_order(stores: List[dict]) -> List[dict]:
    """stores in chain order: by the number of catalogue entries of their profile"""
    sys.path.insert(0, str(HERE))
    import exe_patches
    cat = exe_patches.load_catalog(str(REPO / 'docs' / 'data' / 'exe_patches.json'))
    for store in stores:
        profile = cat['profiles'].get(store['profile'])
        if profile is None or profile.get('md5') != store.get('source_md5'):
            raise RecipeError('store of %s: no catalogue profile with md5 %s' % (store['profile'],
                                                                              store.get('source_md5')))
    return sorted(stores, key=lambda store: (len(cat['profiles'][store['profile']]['ids']), store['profile']))


def write_recipe(path: Path, recipe: dict) -> None:
    """JSON with one piece per line (LF)"""
    lines = ['{']
    for name in ('format', 'note', 'input_md5', 'min_copy', 'min_zero', 'dlc'):
        lines.append(' %s: %s,' % (json.dumps(name), json.dumps(recipe[name])))
    lines.append(' "profiles": {')
    profiles = list(recipe['profiles'].items())
    for number, (name, profile) in enumerate(profiles):
        comma = ',' if number + 1 < len(profiles) else ''
        lines.append('  %s: %s%s' % (json.dumps(name), json.dumps(profile), comma))
    lines.append(' },')
    lines.append(' "ranges": {')
    ranges = list(recipe['ranges'].items())
    for number, (key, item) in enumerate(ranges):
        lines.append('  %s: {"va": %s, "len": %d, "pieces": [' % (json.dumps(key), json.dumps(item['va']),
                                                                   item['len']))
        pieces = item['pieces']
        lines += ['   %s%s' % (json.dumps(piece), ',' if index + 1 < len(pieces) else '')
                  for index, piece in enumerate(pieces)]
        lines.append('  ]}%s' % (',' if number + 1 < len(ranges) else ''))
    lines += [' }', '}', '']
    with path.open('w', encoding='utf-8', newline='\n') as handle:
        handle.write('\n'.join(lines))


def run_make(args: argparse.Namespace) -> int:
    """recipe from the stores and the input exe"""
    base = input_exe(Path(args.exe))
    stores = []
    for name in args.stores:
        with Path(name).open('r', encoding='utf-8') as handle:
            stores.append(json.load(handle))
    dlc = None
    if args.pack11:
        source = find_fin_source(Path(args.pack11))
        reloc, data = read_section(source, Path(args.pack11))
        dlc = (source, data, internal_pointers(reloc))
    recipe = make_recipe(profile_order(stores), base, args.min_copy, args.min_zero, dlc)
    print_stats(stats(recipe, None, None))
    found = hex_runs_in(recipe, list(recipe['ranges']), base, MIN_COPY)
    if found:
        raise RecipeError('refused, nothing written: %d hex bytes lie in runs of %d+ bytes of the input exe'
                          % (found, MIN_COPY))
    target = Path(args.recipe)
    write_recipe(target, recipe)
    check = load_recipe(target)
    reader = section_reader(check['dlc'], Path(args.pack11) if args.pack11 else None)
    for name in check['profiles']:
        store_for_profile(check, base, name, reader)
    print('recipe %s: %d profiles, %d ranges, %d B; every profile rebuilt from it and checked'
          % (target.name, len(check['profiles']), len(check['ranges']), target.stat().st_size))
    return 0


def print_stats(res: dict) -> None:
    """the stats as text"""
    print('file: %s' % ', '.join('%s %d' % item for item in sorted(res['file'].items())))
    for name, row in res['profiles'].items():
        made = row['made_of']
        print('  %-12s %d ranges %6d B = hex %5d zero %6d copy %5d dlc %3d; stored hex %5d (refs followed)'
              % (name, row['ranges'], row['bytes'], made.get('hex', 0), made.get('zero', 0), made.get('copy', 0),
                 made.get('dlc', 0), row['stored'].get('hex_bytes', 0)))


def run_stats(args: argparse.Namespace) -> int:
    """stats of a recipe"""
    recipe = load_recipe(Path(args.recipe))
    base = input_exe(Path(args.exe)) if args.exe else None
    reader = section_reader(recipe['dlc'], Path(args.pack11) if args.pack11 else None) if args.pack11 else None
    res = stats(recipe, base, reader)
    print_stats(res)
    if base is not None:
        print('every range built and checked: %d; hex bytes in runs of %d+ bytes of the input exe: %d'
              % (res['built_ranges'], MIN_COPY, res['hex_runs_in_input']))
    if args.json:
        with Path(args.json).open('w', encoding='utf-8', newline='\n') as handle:
            json.dump(res, handle, indent=1)
            handle.write('\n')
    return 0


# ---------------------------------------------------------------- self-test (synthetic data only)

def noise(seed: str, length: int) -> bytes:
    """deterministic pseudo-random bytes"""
    out = bytearray()
    counter = 0
    while len(out) < length:
        out += hashlib.sha256(('%s/%d' % (seed, counter)).encode('ascii')).digest()
        counter += 1
    return bytes(out[:length])


def synth_section() -> Tuple[bytes, Dict[int, int], List[Tuple[int, int, bytes]]]:
    """a big-endian DTP-like section with the fin layout (pointer words left 0: their targets are in the relocation
    list, as in a DRM), its internal pointers and the expected little-endian values"""
    data = bytearray(0x400)
    p0 = FIN_P0
    pointers = {p0 + 0x78: 0x300, p0 + 0x90: 0x200, 0x204: 0x240, 0x20c: 0x250, 0x258: 0x260, 0x260: 0x280,
                0x26c: 0x2a0, 0x270: 0x2c0}
    struct.pack_into('>I', data, p0 + 0x7c, 2)
    struct.pack_into('>4I', data, 0x300, 0x1a, 0x10, 0x10, 0x16)
    struct.pack_into('>I', data, p0 + 0x94, 2)
    data[0x200] = 8
    data[0x208] = 9
    struct.pack_into('>II', data, 0x250, 0xac000000, 1)
    struct.pack_into('>II', data, 0x264, 2, 1)
    for offset, values in ((0x280, (5, 0, 0.0, 0.0, -1.0, 0.0)), (0x2a0, (1, 1, 640.0, 0.0, -1.0, 0.0)),
                           (0x2c0, (4, 1, 45.0, 0.0, -1.0, 0.0))):
        struct.pack_into('>HH4f', data, offset, *values)
    expect = [(0x40, struct.pack('<II', 0xac000000, 1)), (0x54, struct.pack('<II', 2, 1)),
              (0x70, struct.pack('<HH4f', 5, 0, 0.0, 0.0, -1.0, 0.0)),
              (0x90, struct.pack('<HH4f', 1, 1, 640.0, 0.0, -1.0, 0.0)),
              (0xb0, struct.pack('<HH4f', 4, 1, 45.0, 0.0, -1.0, 0.0)),
              (0xe0, struct.pack('<5I', 2, 0x1a, 0x10, 0x10, 0x16))]
    return bytes(data), pointers, [(offset, offset + len(value), value) for offset, value in expect]


def synth_stores(base: bytes, values: List[Tuple[int, int, bytes]]) -> Tuple[dict, dict, bytes, bytes]:
    """two profiles: v1 = own bytes, a copy of the base, zeros, a 15-byte run of the base, the fin values; v2 = v1 with
    a few own bytes changed (its pieces refer to v1)"""
    blob = bytearray(0x1000)
    blob[0:0x40] = noise('own', 0x40)
    for start, end, value in values:
        blob[start:end] = value
    blob[0x100:0x300] = base[0x2000:0x2200]
    blob[0x300:0x308] = noise('gap', 8)
    blob[0x308:0x317] = base[0x5000:0x500f]
    blob[0x317:0x320] = noise('gap2', 9)
    blob[0x320:0x325] = bytes(5)
    blob[0x325:0x330] = noise('gap3', 11)
    blob[0x800:0x900] = noise('code', 0x100)
    later = bytearray(blob)
    later[0x850:0x854] = b'\x90\x90\x90\x90'

    def store(name: str, data: bytes) -> dict:
        """synthetic store"""
        return {'format': 1, 'profile': name, 'source_md5': md5(name.encode('ascii')),
                'ranges': [{'id': 'x', 'va': '0x%x' % FIN_DATA_VA, 'len': len(data), 'md5': md5(data),
                            'hex': data.hex()}]}

    return store('v1', bytes(blob)), store('v2', bytes(later)), bytes(blob), bytes(later)


def selftest() -> int:
    """synthetic base, stores and DLC section: make, expand, refusals"""
    results: List[Tuple[str, bool]] = []

    def expect(name: str, cond: bool) -> None:
        """record and print one check"""
        results.append((name, bool(cond)))
        print('  %s %s' % ('ok  ' if cond else 'FAIL', name))

    def refused(name: str, call: Callable[[], object]) -> None:
        """the call must raise RecipeError"""
        try:
            call()
        except RecipeError:
            expect(name, True)
            return
        expect(name, False)

    base = noise('base', 0x8000)
    section, pointers, values = synth_section()
    first, second, blob1, blob2 = synth_stores(base, values)
    source = {'archive': 'pack11.000', 'entry': FIN_ENTRY, 'hash': '00000000', 'spec': 0, 'type': 7, 'sid': 22497}
    quiet: Callable[[str], None] = lambda line: None
    recipe = make_recipe([first, second], base, dlc=(source, section, pointers), log=quiet)
    reader: Reader = lambda name: section
    got1 = store_for_profile(recipe, base, 'v1', reader)
    got2 = store_for_profile(recipe, base, 'v2', reader)
    expect('both profiles rebuilt byte for byte', got1[(FIN_DATA_VA, 0x1000)] == blob1
           and got2[(FIN_DATA_VA, 0x1000)] == blob2)
    pieces1 = recipe['ranges'][md5(blob1)]['pieces']
    pieces2 = recipe['ranges'][md5(blob2)]['pieces']
    expect('the base run of 512 B is one copy piece', ['copy', '0x2000', 0x200, md5(base[0x2000:0x2200])] in pieces1)
    expect('a 15-byte base run stays hex (shorter than min_copy)',
           any(piece[0] == 'hex' and base[0x5000:0x500f].hex() in piece[1] for piece in pieces1))
    expect('zero runs: 5 B stay hex, the long run is a zero piece',
           any(piece[0] == 'zero' and piece[1] > 0x400 for piece in pieces1)
           and not any(piece[0] == 'zero' and piece[1] == 5 for piece in pieces1))
    expect('six dlc pieces with 96 B of values', sum(1 for piece in pieces1 if piece[0] == 'dlc') == 6
           and sum(field[1] for piece in pieces1 if piece[0] == 'dlc' for field in piece[2]) == 96)
    expect('the second version refers to the first and stores only the changed bytes as hex',
           any(piece[0] == 'ref' for piece in pieces2) and not any(piece[0] == 'dlc' for piece in pieces2)
           and sum(len(piece[1]) // 2 for piece in pieces2 if piece[0] == 'hex') <= 4 + 32)
    expect('no hex piece holds a run of min_copy bytes of the base',
           hex_runs_in(recipe, list(recipe['ranges']), base, MIN_COPY) == 0)
    plain = make_recipe([first], base, log=quiet)
    expect('without the DLC section the values stay hex and the range still builds',
           not any(piece[0] == 'dlc' for piece in plain['ranges'][md5(blob1)]['pieces'])
           and store_for_profile(plain, base, 'v1', None)[(FIN_DATA_VA, 0x1000)] == blob1)
    other = bytearray(base)
    other[0x2100] ^= 0xff
    refused('another input exe is refused (recipe input md5)', lambda: store_for_profile(recipe, bytes(other), 'v1',
                                                                                          reader))
    plain_copy = json.loads(json.dumps(plain))
    plain_copy['input_md5'] = md5(bytes(other))
    refused('a copy whose bytes differ is refused (piece md5)',
            lambda: store_for_profile(plain_copy, bytes(other), 'v1', None))
    refused('dlc pieces without pack11 are refused', lambda: store_for_profile(recipe, base, 'v1', None))
    changed = bytearray(section)
    changed[0x2a4] ^= 0x01
    refused('other DLC values are refused (dlc md5)', lambda: store_for_profile(recipe, base, 'v1',
                                                                                 lambda name: bytes(changed)))
    broken = json.loads(json.dumps(plain))
    key = md5(blob1)
    hexes = [piece for piece in broken['ranges'][key]['pieces'] if piece[0] == 'hex']
    hexes[0][1] = ('ff' if hexes[0][1][:2] != 'ff' else '00') + hexes[0][1][2:]
    refused('a changed hex byte is refused (range md5)', lambda: store_for_profile(broken, base, 'v1', None))
    res = stats(recipe, base, reader)
    made = res['profiles']['v2']['made_of']
    expect('stats: the kinds of a profile add up to its bytes', sum(made.values()) == 0x1000 and made['dlc'] == 96)
    expect('stats: v2 needs v1 (refs followed)', res['profiles']['v2']['stored'].get('ref_pieces', 0) > 0
           and res['profiles']['v2']['stored'].get('hex_bytes', 0) > res['profiles']['v1']['stored']['hex_bytes'])
    expect('fin_fields follows the relocation pointers of the section',
           [field_bytes(section, fields) for _, fields in fin_fields(section, pointers)]
           == [value for _, _, value in values])
    refused('a missing pointer is refused', lambda: fin_fields(section, {}))
    refused('a copy minimum below 4 is refused', lambda: make_recipe([first], base, min_copy=3, log=quiet))
    short = make_recipe([first], base, min_copy=8, log=quiet)
    expect('with a copy minimum of 8 the 15-byte base run becomes a copy',
           ['copy', '0x5000', 15, md5(base[0x5000:0x500f])] in short['ranges'][md5(blob1)]['pieces'])
    failed = [name for name, ok in results if not ok]
    print('selftest: %d checks, %d failed' % (len(results), len(failed)))
    return 1 if failed else 0


# ---------------------------------------------------------------- main

def parse_args(argv: List[str]) -> argparse.Namespace:
    """command line"""
    parser = argparse.ArgumentParser(description='recipe for the long ranges of the exe patch catalogue')
    parser.add_argument('--selftest', action='store_true')
    sub = parser.add_subparsers(dest='cmd')
    make = sub.add_parser('make')
    make.add_argument('exe')
    make.add_argument('recipe')
    make.add_argument('stores', nargs='+')
    make.add_argument('--min-copy', type=int, default=MIN_COPY)
    make.add_argument('--min-zero', type=int, default=MIN_ZERO)
    make.add_argument('--pack11')
    show = sub.add_parser('stats')
    show.add_argument('recipe')
    show.add_argument('--exe')
    show.add_argument('--pack11')
    show.add_argument('--json')
    return parser.parse_args(argv)


def main(argv: List[str]) -> int:
    """entry point"""
    args = parse_args(argv)
    if args.selftest:
        return selftest()
    if not args.cmd:
        print(__doc__)
        return 2
    try:
        return run_make(args) if args.cmd == 'make' else run_stats(args)
    except RecipeError as error:
        print('error: %s' % error)
        return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
