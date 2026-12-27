"""typed_swap.py - Xbox DRM sections in PC byte order by their field types instead of by a guess per word ('swaptyp').

scripts/install_dlc.py swapmix_aux() decides for every 32-bit word by its value (float, small integer, else two 16-bit
halves). Collision meshes hold words that keep their Xbox bytes on the PC and int16 vertices, so most of the correction
bytes of the kit's patches came from there. This module gives the classes the port proved on the base game
(tools/map_mesh_fix.py, tools/generic_type0.py), written over that guess:
  1. every pointer and section-id field of the relocation table is one 32-bit word;
  2. collision Mesh, section types 0 (units) and 13 (rooms): header with pointers +0x30 vertices, +0x34 faces, +0x38 KD
     nodes, counts +0x40 nodes, +0x44 faces, +0x48 vertices, +0x54 vertex type (u16; 1 = float4, 0 = int16 x 3). Face:
     3 x 32-bit, then 4 bytes (type 13: kept; type 0: two bytes kept, the u16 behind them swapped), a 20-byte face has 4
     kept bytes more. KD node: 3 x 32-bit, 4 bytes kept;
  3. the name stream of a unit's cells ('unitname'): offsets are little endian on both, the u32 behind each name is swapped.
A section none of this applies to keeps the guess, or with 'fieldtyp' follows tools/field_types.py (scripts, materials, data
tables, navigation meshes). Not exact conversions: a patch source, the patch carries the rest, and the installed file is
checked by md5. The same on every PC, no tables, no game data.
Self-test on made-up sections: python -I tools/release/test_typed_swap.py
"""
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drm_reloc as R

GUESS, S32, S16, RAW, RAW_S16, S16_RAW, TWICE = range(7)     # word classes: the guess stays, u32 swapped, u16 halves swapped, kept,
                                              # 2 bytes kept + u16 swapped, u16 swapped + 2 bytes kept, first u16 swapped, in both halves
MESH_TYPES = (0, 13)
HEADER = 0x58                                 # bytes of a collision Mesh header read here
MAX_COUNT = 1 << 22


def word_forms(data):
    """{class: [n, 4] bytes} of the whole 32-bit words of an Xbox section"""
    b = np.frombuffer(data[:len(data) // 4 * 4], np.uint8).reshape(-1, 4)
    return {S32: b[:, ::-1], S16: b[:, [1, 0, 3, 2]], RAW: b, RAW_S16: b[:, [0, 1, 3, 2]], S16_RAW: b[:, [1, 0, 2, 3]],
            TWICE: b[:, [1, 0, 1, 0]]}


def pointers(relocs):
    """{(section, offset): (section, offset) it points to} over every relocation table of the DRM"""
    out = {}
    for k, r in relocs.items():
        for o, target in r.internal: out[k, o] = (k, target)
        for section, source, target in r.external: out[k, source] = (section, target)
    return out


def meshes(parts, ptr):
    """[(section, offset, vertices, faces, nodes, counts (nodes, faces, vertices), vertex type)] of the collision Meshes"""
    out = []
    for k, o in ptr:
        m = o - 0x30; targets = [ptr.get((k, m + p)) for p in (0x30, 0x34, 0x38)]
        if m < 0 or None in targets or parts[k][0] not in MESH_TYPES or m + HEADER > len(parts[k][3]): continue
        if any(s >= len(parts) or parts[s][0] not in MESH_TYPES for s, _ in targets): continue
        counts = struct.unpack_from('>3I', parts[k][3], m + 0x40); vtype, = struct.unpack_from('>H', parts[k][3], m + 0x54)
        if all(0 < n < MAX_COUNT for n in counts) and vtype in (0, 1): out.append((k, m, *targets, counts, vtype))
    return out


def face_size(size, start, count, stops):
    """20 or 16 bytes per face: what fits before the next array of the section (or its end); None = neither"""
    end = min([o for o in stops if o > start], default=size) + 4
    return next((n for n in (20, 16) if start + n * count <= end), None)


def mark(classes, start, count, stride, pattern):
    """the classes of pattern for the words at start, start + stride, ... (count records)"""
    if start % 4: return
    first = start // 4 + np.arange(count, dtype=np.int64) * (stride // 4)
    for j, c in enumerate(pattern):
        w = first + j; classes[w[w < len(classes)]] = c


def mesh_classes(parts, relocs):
    """{section: class of every word} for the sections with parts of a collision Mesh"""
    out = {}

    def of(k): return out.setdefault(k, np.zeros(len(parts[k][3]) // 4, np.uint8))

    for k, m, (vs, vo), (fs, fo), (ns, no), (nodes, faces, verts), vtype in meshes(parts, pointers(relocs)):
        size = face_size(len(parts[fs][3]), fo, faces, [o for s, o in ((vs, vo), (ns, no), (k, m)) if s == fs])
        if size is None or no + 16 * nodes > len(parts[ns][3]) + 4: continue
        mark(of(k), m, 1, HEADER, [S32] * 12)                  # bounds, then the counts, then the vertex type
        mark(of(k), m + 0x3c, 1, HEADER, [S32] * 6)
        mark(of(k), m + 0x54, 1, 4, [S16])
        mark(of(fs), fo, faces, size, [S32, S32, S32, RAW if parts[fs][0] == 13 else RAW_S16, RAW][:size // 4])
        mark(of(ns), no, nodes, 16, [S32, S32, S32, RAW])
        if vtype == 1: mark(of(vs), vo, 4 * verts, 4, [S32])
        else: mark(of(vs), vo, (6 * verts + 3) // 4, 4, [S16])
    return out


def name_streams(data):
    """[(offset, PC bytes)] of the cell name streams of a type 0 section"""
    out = []; q = data.find(b'unitname\0')
    while q >= 0:
        t = q - 4; offs = []
        while t >= 4:
            offs.insert(0, struct.unpack_from('<I', data, t)[0])
            if offs[0] == 9: break
            t -= 4
        if offs and offs[0] == 9 and all(a < b for a, b in zip(offs, offs[1:])) and q + offs[-1] < len(data):
            ends = [data.find(b'\0', q + o) for o in offs]
            if all(0 <= e and e + 5 <= len(data) for e in ends):
                b = bytearray(data[t:ends[-1] + 6])
                for e in ends: b[e + 1 - t:e + 5 - t] = data[e + 1:e + 5][::-1]
                out.append((t, bytes(b)))
        q = data.find(b'unitname\0', q + 1)
    return out


def convert(parts, skip, guess, fields=None, orders=None, found=None):
    """{section index: PC bytes, same size} for every section of the Xbox DRM (parts = [(type, id, relocations, data)]) whose
    type is not in skip; guess(data) = the bytes swapmix gives. A relocation table that does not parse: only the guess.
    fields ('fieldtyp'): field_types.classes, the word classes of scripts, materials, data tables ...; without it the bytes
    are those of 'swaptyp'. orders: a section_orders.Orders, the words these rules do not know. found (a dict, only with fields):
    gets relocs = {index: relocation table} and symbols = {index: Symbol fields of a script} for tools/pc_layout.py"""
    relocs = {}; out = {}
    for k, (typ, sid, rel, data) in enumerate(parts):
        if typ in skip or not data: continue
        try: relocs[k] = R.parse(rel, 'be')
        except (ValueError, struct.error): relocs[k] = R.Reloc()
    symbols = {}; classes = mesh_classes(parts, relocs); known = fields(parts, relocs, symbols) if fields else {}
    if found is not None: found.update(relocs=relocs, symbols=symbols)
    for k, r in relocs.items():
        data = parts[k][3]; b = bytearray(guess(data)); n = len(data) // 4
        cls = classes.get(k, np.zeros(n, np.uint8)); forms = word_forms(data)
        for more in (known.get(k), orders and orders.classes(parts[k][0], parts[k][1], n)):
            if more is not None: cls = np.where(more, more, cls)
        linked = [o // 4 for o in (*r.pointer_offsets(), *r.id_offsets()) if o % 4 == 0 and o // 4 < n]
        cls[linked] = S32
        words = np.frombuffer(bytes(b[:4 * n]), np.uint8).reshape(-1, 4).copy()
        for c, form in forms.items(): words[cls == c] = form[cls == c]
        b[:4 * n] = words.tobytes()
        for t, pc in name_streams(data) if parts[k][0] == 0 else (): b[t:t + len(pc)] = pc
        out[k] = bytes(b)
    return out
