#!/usr/bin/env python3
"""Self-test of tru_stfs.py and tru_packages.py with made-up packages (no game data): both kinds of hash tables, all three
levels, files in a row and in chains, damaged, cut off and hostile packages, other versions, where the files go.

make_package() writes a package with a right hash tree, front to back and without the place formulas of the reader."""
from __future__ import annotations

import hashlib
import json
import os
import struct
import sys
import tempfile
import time
from pathlib import Path
from typing import Callable

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import tru_packages as P  # noqa: E402
import tru_stfs as S  # noqa: E402

HEADER_SIZE = 0xAD0E                                   # of a real package: the blocks start at 0xB000
JUNK = b'\xEE' * S.BLOCK


class Checks:
    """counts checks and failures"""

    def __init__(self) -> None:
        self.count = 0
        self.fails: list[str] = []

    def ok(self, condition: bool, what: str) -> None:
        """one check"""
        self.count += 1
        if not condition:
            self.fails.append(what)
            print('FAIL', what)


def raises(kind: type, run: Callable[[], object]) -> Exception | None:
    """the exception of this kind that run stops with, else None"""
    try:
        run()
    except kind as exc:
        return exc
    return None


# ------------------------------------------------------------------ a package
def _parts(data: 'bytes | Path', count: int) -> 'Callable[[int], bytes]':
    """block number -> the bytes of that block, filled up with zeros"""
    if isinstance(data, Path):
        handle = open(data, 'rb')

        def part(number: int) -> bytes:
            """from the file"""
            handle.seek(number * S.BLOCK)
            raw = handle.read(S.BLOCK)
            if number == count - 1:
                handle.close()
            return raw.ljust(S.BLOCK, b'\0')
        return part
    return lambda number: data[number * S.BLOCK:(number + 1) * S.BLOCK].ljust(S.BLOCK, b'\0')


def make_package(path: Path, files: 'list[tuple[str, bytes | Path]]', magic: bytes = b'LIVE', kind: int = S.MARKETPLACE, title: int = P.TITLE_ID,
                 copies: int = 1, chained: bool = False, rows: dict[int, bytes] | None = None, name: str = 'Test', next_block: dict[int, int] | None = None,
                 top_second: bool = False) -> str:
    """a package with these files; returns its content id. copies = hash tables kept twice (2: a package a console wrote),
    top_second = the second copy of the top table counts; chained = the blocks of the files take turns; rows = {offset in the
    file table: other bytes}, next_block = {block: another next one} for hostile packages (their hashes are right too)"""
    sizes = [d.stat().st_size if isinstance(d, Path) else len(d) for _n, d in files]
    counts = [-(-size // S.BLOCK) for size in sizes]
    order: list[tuple[int, int]] = [(-1, 0)]           # block -> (file, block of the file); -1 = the file table
    if chained:
        for turn in range(max(counts)):
            order += [(index, turn) for index, count in enumerate(counts) if turn < count]
    else:
        for index, count in enumerate(counts):
            order += [(index, number) for number in range(count)]
    follow, first, last = {}, {}, {}
    for block, (index, _number) in enumerate(order):
        first.setdefault(index, block)
        if index in last:
            follow[last[index]] = block
        last[index] = block
    follow.update(next_block or {})
    table = bytearray(S.BLOCK)
    for index, (file_name, _data) in enumerate(files):
        raw = file_name.encode('latin-1')
        blocks = counts[index].to_bytes(3, 'little')
        table[index * 0x40:index * 0x40 + 0x40] = raw.ljust(0x28, b'\0') + bytes([len(raw) | (0 if chained else S.IN_A_ROW)]) + \
            blocks * 2 + first.get(index, 0).to_bytes(3, 'little') + struct.pack('>hIII', -1, sizes[index], 0, 0)
    for at, raw in (rows or {}).items():
        table[at:at + len(raw)] = raw
    readers = [_parts(data, count) for (_n, data), count in zip(files, counts)]
    levels = 0 if len(order) <= S.ROWS else 1 if len(order) <= S.ROWS ** 2 else 2
    start = -(-HEADER_SIZE // S.BLOCK) * S.BLOCK
    tables: dict[tuple[int, int], int] = {}            # (level, number) -> its offset in the file
    hashes: list[list[bytes]] = [[], [], []]           # rows per level
    with open(path, 'wb') as out:
        out.write(b'\0' * start)
        for block, (index, number) in enumerate(order):
            if block % S.ROWS == 0:                    # the tables stand in front of the first block they are about, but the
                for level in (2, 1, 0):                # first one of a higher level after the first group
                    span = S.ROWS ** (level + 1)
                    if (block % span == 0 and block) or block == (S.ROWS ** level if level else 0):
                        tables[level, block // span] = out.tell()
                        out.write(JUNK * copies)
            data = bytes(table) if index < 0 else readers[index](number)
            hashes[0].append(hashlib.sha1(data).digest() + b'\x80' + follow.get(block, 0xFFFFFF).to_bytes(3, 'big'))
            out.write(data)
        for level in range(levels + 1):
            for number in range(-(-len(hashes[level]) // S.ROWS)):
                data = b''.join(hashes[level][number * S.ROWS:(number + 1) * S.ROWS]).ljust(S.BLOCK, b'\0')
                second = copies == 2 and (top_second if level == levels else number % 2 == 0)
                out.seek(tables[level, number] + (S.BLOCK if second else 0))
                out.write(data)
                top = hashlib.sha1(data).digest()
                if level < levels:
                    hashes[level + 1].append(top + (b'\xC0' if second else b'\x80') + b'\0\0\0')
        head = bytearray(start)
        head[:4] = magic
        struct.pack_into('>II', head, 0x340, HEADER_SIZE, kind)
        struct.pack_into('>IIII', head, 0x354, 0x45247B70, 2, 1, title)
        head[0x379:0x39D] = bytes([0x24, 0, (copies == 1) | (2 if top_second else 0)]) + (1).to_bytes(2, 'little') + bytes(3) + top + \
            struct.pack('>II', len(order), 0)
        text = name.encode('utf-16-be')
        head[0x411:0x411 + len(text)] = text
        head[0x32C:0x340] = hashlib.sha1(head[0x344:]).digest()
        out.seek(0)
        out.write(head)
    return head[0x32C:0x340].hex()


def pattern(size: int, seed: int) -> bytes:
    """made-up bytes, no two blocks alike"""
    return b''.join(hashlib.sha512(b'%d %d' % (seed, number)).digest() for number in range(size // 64 + 1))[:size]


def contents(path: Path) -> dict[str, bytes]:
    """every file of a package"""
    with S.Package(str(path)) as package:
        return {entry.name: b''.join(package.read(entry)) for entry in package.entries()}


def change(path: Path, place: int, data: bytes) -> None:
    """other bytes at place"""
    with open(path, 'r+b') as handle:
        handle.seek(place)
        handle.write(data)


# ------------------------------------------------------------------ the format
def test_format(tmp: Path, c: Checks) -> None:
    """what went in comes out: both kinds of tables, in a row and in chains, one to three levels of tables"""
    c.ok(S.ROWS == 170, 'the format has 170 rows')
    real = S.ROWS
    data = {'one.bin': pattern(5 * S.BLOCK + 17, 1), 'empty.bin': b'', 'two.bin': pattern(3 * S.BLOCK, 2)}
    try:
        for rows in (170, 3, 2):                       # few rows in a table: more levels with little data (9 blocks and the table)
            S.ROWS = rows
            for copies, chained, second in ((1, False, False), (1, True, False), (2, False, False), (2, True, True)):
                path = tmp / ('r%d_%d%d' % (rows, copies, chained))
                if rows == 2:
                    data = dict(data, **{'two.bin': pattern(S.BLOCK, 2), 'one.bin': pattern(4 * S.BLOCK, 1)})
                content_id = make_package(path, list(data.items()), copies=copies, chained=chained, top_second=second)
                with S.Package(str(path)) as package:
                    right = package.header_ok() and package.content_id == content_id
                    level = package.top
                c.ok(contents(path) == data and right, '%d rows, %d copies, chained %s' % (rows, copies, chained))
                c.ok(level == {170: 0, 3: 2, 2: 2}[rows], '%d rows: level %d' % (rows, level))
    finally:
        S.ROWS = real
    big = {'big.bin': pattern(400 * S.BLOCK + 1, 3), 'more.bin': pattern(200 * S.BLOCK, 4)}
    for copies, chained in ((1, False), (1, True), (2, True)):
        make_package(tmp / 'big', list(big.items()), copies=copies, chained=chained)
        c.ok(contents(tmp / 'big') == big, 'more than one hash table: %d copies, chained %s' % (copies, chained))


def test_broken(tmp: Path, c: Checks) -> None:
    """damaged and hostile packages: always Damaged, never other bytes, never for ever"""
    path, data = tmp / 'p', {'one.bin': pattern(300 * S.BLOCK, 5), 'two.bin': pattern(90, 6)}

    def fresh(**options: object) -> None:
        make_package(path, list(data.items()), **options)
    fresh()
    size = path.stat().st_size
    for place, what in ((0xB000 + S.BLOCK * 100, 'a block'), (0xB000 + 5, 'a hash table'), (0xB000 + S.BLOCK * 171 + 3, 'the top table'),
                        (0x381, 'the top hash')):
        fresh()
        change(path, place, b'\xAA\x55')
        c.ok(raises(S.Damaged, lambda: contents(path)) is not None, 'changed: ' + what)
    fresh()
    change(path, 0x700, b'x')
    with S.Package(str(path)) as package:
        c.ok(not package.header_ok(), 'a changed header is seen')
    for length in (size - 1, size // 2, 0xC000, 0xB000, 0x9000, 100, 4):
        fresh()
        os.truncate(path, length)
        exc = raises(S.Damaged, lambda: contents(path))
        c.ok(isinstance(exc, S.CutOff) and exc.have == length < exc.need, 'cut to %d bytes: %s' % (length, exc))
    path.write_bytes(b'')
    c.ok(raises(S.Damaged, lambda: contents(path)) is not None and not S.is_package(str(path)), 'an empty file')
    fresh(chained=True, next_block={9: 1})
    c.ok('chain' in str(raises(S.Damaged, lambda: contents(path))), 'a chain in a circle stops')
    fresh(chained=True, next_block={9: 9})
    c.ok('chain' in str(raises(S.Damaged, lambda: contents(path))), 'a block that names itself stops')
    fresh(chained=True, next_block={9: 0xFFFFFE})
    c.ok('chain' in str(raises(S.Damaged, lambda: contents(path))), 'a chain out of the package stops')
    for chained in (False, True):
        fresh(chained=chained, rows={0x34: b'\xFF\xFF\xFF\xFF'})
        c.ok('fit' in str(raises(S.Damaged, lambda: contents(path))), 'a file of 4 GB in a small package')
        fresh(chained=chained, rows={0x2F: b'\xFF\xFF\xFF'})
        c.ok(raises(S.Damaged, lambda: contents(path)) is not None, 'a first block out of the package')
    for place, raw, what in ((0x37C, b'\xFF\xFF', 'file table of 65535 blocks'), (0x395, b'\xFF' * 4, 'four billion blocks'), (0x395, bytes(4), 'no blocks'),
                             (0x340, b'\xFF' * 4, 'header of 4 GB'), (0x340, bytes(4), 'header of 0 bytes'), (0x3A9, b'\0\0\0\1', 'another container')):
        fresh()
        change(path, place, raw)
        c.ok(raises(S.Damaged, lambda: contents(path)) is not None, what)
    raw, seed = path.read_bytes(), 12345
    start = time.monotonic()
    for _ in range(300):                               # one changed byte anywhere: right bytes or Damaged, nothing else
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        place = seed % (0xF000 if seed & 0x10000 else len(raw))
        fresh_bytes = bytearray(raw)
        fresh_bytes[place] ^= 1 << (seed >> 20 & 7)
        path.write_bytes(fresh_bytes)
        try:
            got = contents(path)
        except S.Damaged:
            continue
        c.ok(got == data, 'a changed byte at 0x%X: wrong bytes came out' % place)
    c.ok(time.monotonic() - start < 120, 'the changed packages are read in time')


# ------------------------------------------------------------------ the installer's side
FILES = {'pack10.000': pattern(200 * S.BLOCK + 5, 10), 'credits_DLC1.wmv': pattern(9000, 11), 'pack11.000': pattern(180 * S.BLOCK, 12),
         'credits_DLC2.wmv': pattern(5000, 13), P.TITLE_UPDATE: pattern(7000, 14)}


class known:
    """in a with statement: FILES are the known versions"""

    def __enter__(self) -> None:
        self.reference, self.prototypes, self.free = dict(P.REFERENCE), dict(P.PROTOTYPES), P.free_bytes
        for name, data in FILES.items():
            P.REFERENCE[name] = (len(data), hashlib.md5(data).hexdigest())

    def __exit__(self, *_exc: object) -> None:
        P.REFERENCE.clear()
        P.REFERENCE.update(self.reference)
        P.PROTOTYPES.clear()
        P.PROTOTYPES.update(self.prototypes)
        P.free_bytes = self.free


def console(folder: Path) -> dict[str, Path]:
    """the packages of both DLCs and of the title update in folder, as a console has them"""
    dlc, tu = folder / 'E0001' / '534307EC' / '00000002', folder / '0000000000000000' / '534307ec' / '000B0000'
    dlc.mkdir(parents=True)
    tu.mkdir(parents=True)
    out = {'dlc1': dlc / ('A' * 42), 'dlc2': dlc / ('B' * 42), 'tu': tu / 'tu00000002_00000000'}
    make_package(out['dlc1'], [('credits_DLC1.wmv', FILES['credits_DLC1.wmv']), ('pack10.000', FILES['pack10.000']), ('spa.bin', b'x' * 50)])
    make_package(out['dlc2'], [('credits_DLC2.wmv', FILES['credits_DLC2.wmv']), ('PACK11.000', FILES['pack11.000'])], magic=b'PIRS')
    make_package(out['tu'], [('default.xexp', b'y' * 9), (P.TITLE_UPDATE, FILES[P.TITLE_UPDATE])], kind=S.TITLE_UPDATE)
    return out


def md5s(folder: Path) -> dict[str, str]:
    """relative path: md5 of every file below folder"""
    return {path.relative_to(folder).as_posix(): hashlib.md5(path.read_bytes()).hexdigest() for path in folder.rglob('*') if path.is_file()}


def right(folder: str, tu: str | None, names: 'tuple[str, ...]' = tuple(FILES)) -> bool:
    """an install finds every one of these files with the right bytes"""
    found = P.wanted(folder, tu)
    return all(name in found and Path(found[name]).read_bytes() == FILES[name] for name in names)


def test_prepare(tmp: Path, c: Checks) -> None:
    """from packages to files: every folder a player may choose, the second run, unpacked files first"""
    lines: list[str] = []
    with known():
        for number, chosen in enumerate(('', 'E0001', 'E0001/534307EC', 'E0001/534307EC/00000002')):
            root, game = tmp / ('content%d' % number), tmp / ('game%d' % number)
            console(root)
            game.mkdir()
            before, dlc = md5s(root), str(root / chosen) if chosen else str(root)
            names = tuple(FILES) if chosen != 'E0001' else tuple(n for n in FILES if n != P.TITLE_UPDATE)
            lines.clear()
            folder, tu = P.prepare(dlc, None, str(game), P.REFERENCE, names, say=lines.append)
            place = (root / 'E0001' if chosen == 'E0001' else root) / P.FOLDER
            c.ok(right(folder, tu, names) and place.is_dir(), 'content folder/%s: %s, %s' % (chosen, folder, tu))
            c.ok({k: v for k, v in md5s(root).items() if P.FOLDER not in k} == before and not md5s(game), 'the packages stay as they are')
            c.ok(not [p for p in place.iterdir() if p.name not in FILES] and lines[0].startswith(P.UNPACKING), 'only the needed files: %s' % lines)
            lines.clear()
            c.ok(P.prepare(dlc, None, str(game), P.REFERENCE, names, say=lines.append) == (folder, tu) and not lines, 'the second run unpacks nothing: %s' % lines)
        mixed, game = tmp / 'mixed', tmp / 'game_mixed'
        packages = console(mixed)
        game.mkdir()
        packages['tu'].rename(mixed / 'some name.bin')                  # another name, another folder
        packages['dlc2'].rename(mixed / 'dlc two')
        (mixed / 'Pack10.000').write_bytes(b'unpacked by the player')
        lines.clear()
        folder, tu = P.prepare(str(mixed), None, str(game), P.REFERENCE, FILES, say=lines.append)
        found = P.wanted(folder, tu)
        c.ok(folder == str(mixed) and right(folder, tu, ('pack11.000', P.TITLE_UPDATE, 'credits_DLC1.wmv')), 'packages with other names: %s' % lines)
        c.ok(Path(found['pack10.000']).name == 'Pack10.000' and not (mixed / P.FOLDER / 'pack10.000').exists(), 'an unpacked file comes first')
        plain = tmp / 'plain'
        plain.mkdir()
        for name, data in FILES.items():
            (plain / name).write_bytes(data)
        before = md5s(plain)
        c.ok(P.prepare(str(plain), None, str(game), P.REFERENCE, FILES)[0] == str(plain) and md5s(plain) == before, 'all unpacked: as before')
        one = console(tmp / 'one')
        folder, tu = P.prepare(str(plain), str(one['tu']), None, [P.TITLE_UPDATE], say=lines.append)
        c.ok(Path(tu or '').read_bytes() == FILES[P.TITLE_UPDATE], 'a file that is there needs no package: %s' % tu)
        (plain / P.TITLE_UPDATE).unlink()
        folder, tu = P.prepare(str(plain), str(one['tu']), None, FILES, FILES, say=lines.append)
        c.ok(right(folder, tu), 'the title update named as a package: %s %s' % (folder, tu))
        other = tmp / 'other' / '0000000000000000' / '534307EC' / '000B0000' / 'TU_1'
        other.mkdir(parents=True)
        (other / P.TITLE_UPDATE).write_bytes(b'from an emulator')
        chosen, roots = console(tmp / 'chosen'), [tmp / 'other']
        folder, tu = P.prepare(str(tmp / 'chosen'), None, None, FILES, FILES, roots, lines.append)
        c.ok(right(folder, tu), 'a package in the chosen folder comes before a file in another content folder: %s' % tu)
        bare = tmp / 'bare'
        bare.mkdir()
        c.ok(P.wanted(str(bare), str(chosen['tu']), roots, [P.TITLE_UPDATE]) == {}, 'the same for a package that is named')
        c.ok(P.wanted(str(bare), None, roots, [P.TITLE_UPDATE]) == {P.TITLE_UPDATE: str(other / P.TITLE_UPDATE)}, 'the other folder is used when nothing was chosen')


def test_places(tmp: Path, c: Checks) -> None:
    """no room beside the packages: the game folder; no room at all: a clear stop, nothing left"""
    lines: list[str] = []
    with known():
        root, game = tmp / 'content', tmp / 'game'
        packages = console(root)
        game.mkdir()
        real = P.free_bytes
        P.free_bytes = lambda folder: real(folder) if str(folder).startswith(str(game)) else 1000
        packages['dlc1'].rename(root / 'one')
        (root / 'pack10.000').write_bytes(FILES['pack10.000'])          # this one lies there unpacked
        folder, tu = P.prepare(str(root), None, str(game), P.REFERENCE, FILES, say=lines.append)
        c.ok(folder == str(game / P.FOLDER) and right(folder, tu) and not (root / P.FOLDER).exists(), 'into the game folder: %s %s' % (folder, lines))
        lines.clear()
        c.ok(P.prepare(str(root), None, str(game), P.REFERENCE, FILES, say=lines.append) == (folder, tu) and not lines, 'found there again: %s' % lines)
        P.free_bytes = lambda folder: 1000
        exc = raises(P.Problem, lambda: P.prepare(str(root), None, None, P.REFERENCE, FILES, say=lines.append))
        c.ok('not enough free space' in str(exc) and not (root / P.FOLDER).exists(), 'no room: %s' % exc)
        P.free_bytes = real
        c.ok(P.room(P.places(str(root), str(game)), 1) == root / P.FOLDER and P.room([root], 1 << 60) is None, 'room')


def test_bad(tmp: Path, c: Checks) -> None:
    """packages that do not help are named with the reason; another version is not called damaged"""
    lines: list[str] = []

    def stop(folder: Path) -> str:
        """what prepare says, stopped or not"""
        lines.clear()
        exc = raises(P.Problem, lambda: P.prepare(str(folder), None, None, P.REFERENCE, FILES, say=lines.append))
        c.ok(not list(folder.rglob('*.part')), 'no half file is left')
        return str(exc)
    with known():
        packages = console(tmp / 'cut')
        os.truncate(packages['dlc2'], packages['dlc2'].stat().st_size - 5000)
        text = stop(tmp / 'cut')
        c.ok('pack11.000' in text and 'cut off' in text, 'cut off: %s' % text)
        packages = console(tmp / 'damaged')
        change(packages['dlc2'], 0x40000, b'\0\1\2')
        text = stop(tmp / 'damaged')
        c.ok('damaged' in text and 'BBBB' in text and not (tmp / 'damaged' / P.FOLDER / 'pack11.000').exists(), 'damaged: %s' % text)
        packages = console(tmp / 'no_header')
        os.truncate(packages['dlc2'], 500)
        c.ok('cut off' in stop(tmp / 'no_header'), 'a file without a whole header in the folder of the game')
        packages = console(tmp / 'prototype')
        with S.Package(str(packages['dlc2'])) as package:
            P.PROTOTYPES[package.content_id] = 'made up'
        c.ok('prototype (made up)' in stop(tmp / 'prototype'), 'a prototype is not taken')
        other = tmp / 'other'
        packages = console(other)
        make_package(packages['dlc2'], [('pack11.000', FILES['pack11.000'])], title=0x534407FA, name='Another 100 % edition')
        text = stop(other)
        c.ok('another edition' in text and '534407FA' in text and '100 %' in text, 'another edition: %s' % text)
        make_package(other / 'game', [('data.bin', b'1')], title=0x41414141)
        make_package(other / 'save', [('pack11.000', b'1')], kind=1, magic=b'CON ')
        found = P.search([str(other)], P.REFERENCE)
        c.ok(len(found.bad) == 1, 'packages of other games and saved games are not named: %s' % [s.path for s in found.bad])
        packages = console(tmp / 'version')
        make_package(packages['dlc2'], [('pack11.000', b'!' + FILES['pack11.000'][1:])], name='Lara 2')
        make_package(tmp / 'version' / '0 small', [('pack10.000', b'other')])
        text, note = stop(tmp / 'version'), ' '.join(lines)
        c.ok(text == 'None' and 'another version' in note and 'Lara 2' in note and 'media 45247B70' in note and P.ISSUES in note and
             'damaged' not in note, 'another version is taken and named: %s %s' % (text, note))
        place = tmp / 'version' / P.FOLDER
        c.ok((place / 'pack10.000').read_bytes() == FILES['pack10.000'], 'two packages with a file: the known size counts')
        make_package(packages['dlc2'], [('pack11.000', b'more ' + FILES['pack11.000'])])
        (place / 'pack11.000').unlink()
        c.ok(stop(tmp / 'version') == 'None' and stop(tmp / 'version') == 'None' and not lines, 'another version is not taken out twice: %s' % lines)
        make_package(tmp / 'version' / 'right', [('pack11.000', FILES['pack11.000'])])
        c.ok(stop(tmp / 'version') == 'None' and (place / 'pack11.000').read_bytes() == FILES['pack11.000'], 'the right package comes later: its file counts')
        make_package(packages['dlc2'], [('pack11.000', b'!' + FILES['pack11.000'][1:])])
        change(packages['dlc2'], 0x700, b'x')
        (tmp / 'version' / 'right').unlink()
        (place / 'pack11.000').unlink()
        c.ok('header' in stop(tmp / 'version'), 'another version with a changed header is damaged')
        digital = packages['dlc2'].parent.parent / '00007000'
        digital.mkdir()
        make_package(digital / 'game', [('data', b'1')], kind=0x7000)
        change(digital / 'game', 0x3A9, b'\0\0\0\1')
        c.ok(not [s for s in P.search([str(digital)], P.REFERENCE).bad], 'the game itself as a download is no damaged package')
        hostile = tmp / 'hostile' / 'in'
        hostile.mkdir(parents=True)
        for number, name in enumerate(('../pack10.000', '..\\pack10.000', '/pack10.000', 'C:pack10.000')):
            make_package(hostile / str(number), [(name, FILES['pack10.000'])])
        before = md5s(tmp / 'hostile')
        lines.clear()
        P.prepare(str(hostile), None, None, P.REFERENCE, say=lines.append)
        c.ok(md5s(tmp / 'hostile') == before and not lines, 'names with a path are not taken: %s' % lines)


def test_links(tmp: Path, c: Checks) -> None:
    """a link back up does not make the search endless (where links can be made)"""
    (tmp / 'a' / 'b').mkdir(parents=True)
    (tmp / 'a' / 'b' / 'pack10.000').write_bytes(b'1')
    try:
        os.symlink(tmp / 'a', tmp / 'a' / 'b' / 'up', target_is_directory=True)
    except OSError:
        print('  (no link can be made here)')
        return
    c.ok(list(P.find_names(str(tmp), ['pack10.000'])) == ['pack10.000'] and P.package_files(str(tmp)) == [], 'a link back up')


def run() -> int:
    """all tests; exit code 1 on a failure"""
    c = Checks()
    with tempfile.TemporaryDirectory() as tmp_name:
        for test in (test_format, test_broken, test_prepare, test_places, test_bad, test_links):
            folder = Path(os.path.realpath(tmp_name)) / test.__name__
            folder.mkdir()
            before = c.count
            test(folder, c)
            print('  %-18s %d checks' % (test.__name__, c.count - before))
    print('tru_packages selftest: %d checks, %d failed -> %s' % (c.count, len(c.fails), 'FAIL' if c.fails else 'pass'))
    return 1 if c.fails else 0


def make(argv: list[str]) -> int:
    """make OUT NAME=FILE ... [key=value of make_package as JSON]: a package from real files, for a test of the whole way"""
    options = {k[1:]: json.loads(v) for k, _, v in (item.partition('=') for item in argv[1:]) if k.startswith('+')}
    options = {k: v.encode() if k == 'magic' else v for k, v in options.items()}
    files = [(k, Path(v)) for k, _, v in (item.partition('=') for item in argv[1:]) if not k.startswith('+')]
    print(make_package(Path(argv[0]), files, **options))
    return 0


if __name__ == '__main__':
    sys.exit(make(sys.argv[2:]) if sys.argv[1:2] == ['make'] else run())
