#!/usr/bin/env python3
"""Read one Xbox 360 package (STFS container, LIVE / PIRS / CON): what it is, which files are in it, the bytes of a file.
Read only, standard library only. A package comes from outside, so nothing in it is trusted: every number is checked against
the size of the file, a chain of blocks cannot run in a circle, and names from the package are never used as a path.

The format as the Free60 wiki describes it (https://free60.org/System-Software/Formats/STFS/), big endian unless noted:
  0x000 magic; 0x32C SHA-1 of the header from 0x344 on (the content id, the first 40 characters of the usual file name);
  0x340 header size; 0x344 content type; 0x354 media id; 0x358 version; 0x35C base version; 0x360 title id;
  0x379 volume descriptor: u8 size, u8, u8 block separation, u16 LE blocks of the file table, u24 LE its first block,
        SHA-1 of the top hash table, u32 blocks in use; 0x3A9 descriptor type (0 = STFS); 0x411 display name (UTF-16)
  Blocks of 0x1000 bytes from the end of the header on. In front of every 170 data blocks is a hash table (170 rows of 0x18
  bytes: SHA-1 of the block, u8 state, u24 next block), in front of every 170 of those a table of tables, one more level above.
  The top table is the one whose SHA-1 is in the header, so every byte of a file can be proven. A package a console writes
  itself keeps two copies of each table; the row above says which one counts.
  File table: rows of 0x40 bytes: name (0x28), u8 length of the name + 0x40 "blocks in a row" + 0x80 folder, u24 LE blocks,
  u24 LE the same again, u24 LE first block, s16 folder, u32 size, two times.
"""
from __future__ import annotations

import hashlib
import os
import struct
from dataclasses import dataclass
from typing import IO, Iterator

MAGICS = (b'LIVE', b'PIRS', b'CON ')
MARKETPLACE, TITLE_UPDATE = 0x00000002, 0x000B0000     # content types: a DLC, a title update
BLOCK = 0x1000
ROWS = 170                                             # rows of a hash table
ROW = 0x18
MAX_BLOCKS = ROWS ** 3
HEADER = 0x971A                                        # the smallest header; a real one with its blocks is bigger
MAX_HEADER = 1 << 20
MAX_TABLE_BLOCKS = 64                                  # of the file table: 4096 files
IN_A_ROW, FOLDER = 0x40, 0x80


class Damaged(Exception):
    """the package contradicts itself: a wrong checksum or an impossible number"""


class CutOff(Damaged):
    """the file ends before the package does"""

    def __init__(self, have: int, need: int) -> None:
        super().__init__('%d / %d bytes' % (have, need))
        self.have, self.need = have, need


@dataclass(frozen=True)
class Entry:
    """one file in a package"""
    name: str
    size: int
    first: int
    in_a_row: bool


def is_package(path: str) -> bool:
    """the file starts like an Xbox package"""
    try:
        if not os.path.isfile(path):                   # a pipe would wait for ever
            return False
        with open(path, 'rb') as handle:
            return handle.read(4) in MAGICS
    except OSError:
        return False


class Package:
    """an open package; use it in a with statement. What it is (title_id, content_type, title, ...) is known at once"""

    def __init__(self, path: str, start: IO[bytes] | None = None, size: int = 0) -> None:
        """reads the header; Damaged when it is none. start: the first bytes of a package of size bytes that is still in an archive"""
        self.path = path
        self.size = size if start else os.path.getsize(path)
        self.handle = start or open(path, 'rb')
        try:
            self._header()
        except BaseException:
            self.handle.close()
            raise

    def __enter__(self) -> 'Package':
        return self

    def __exit__(self, *_exc: object) -> None:
        self.handle.close()

    def _header(self) -> None:
        """what the header says about the package"""
        self.head = head = self.handle.read(HEADER)
        if head[:4] not in MAGICS:
            raise Damaged('not an Xbox package')
        if len(head) < HEADER:
            raise CutOff(len(head), HEADER)
        self.magic = head[:4].decode('ascii').strip()
        self.content_id = head[0x32C:0x340].hex()
        self.content_type = struct.unpack_from('>I', head, 0x344)[0]
        self.media_id, self.version, self.base_version, self.title_id = struct.unpack_from('>IIII', head, 0x354)
        title = head[0x411:0x511].decode('utf-16-be', 'replace').split('\0', 1)[0]
        self.title = ''.join(c for c in title if c.isprintable()).strip()
        self.blocks = 0                                # layout() has not run yet

    def layout(self) -> None:
        """how the blocks and the hash tables lie; Damaged when the numbers cannot be right"""
        if self.blocks:
            return
        head = self.head
        header_size = struct.unpack_from('>I', head, 0x340)[0]
        if not HEADER <= header_size <= MAX_HEADER:
            raise Damaged('header of %d bytes' % header_size)
        if struct.unpack_from('>I', head, 0x3A9)[0]:
            raise Damaged('not an STFS package')
        self.start = -(-header_size // BLOCK) * BLOCK  # of the blocks
        separation = head[0x37B]
        self.copies = 1 if separation & 1 else 2       # of every hash table
        self.second = bool(separation & 2)             # the second copy of the top table counts
        self.table_blocks, self.table_first = struct.unpack_from('<H', head, 0x37C)[0], int.from_bytes(head[0x37E:0x381], 'little')
        self.top_hash = head[0x381:0x395]
        blocks = struct.unpack_from('>I', head, 0x395)[0]
        if not 0 < blocks <= MAX_BLOCKS:
            raise Damaged('%d blocks' % blocks)
        self.blocks = blocks
        self.top = 0 if self.blocks <= ROWS else 1 if self.blocks <= ROWS ** 2 else 2
        self.tables: dict[tuple[int, int], bytes] = {}
        self.need = self._place(self.blocks - 1) + BLOCK  # bytes a whole package has at least

    # ---------------------------------------------------------- where a block is
    def _place(self, block: int) -> int:
        """offset of a data block: the blocks and the hash tables in front of it"""
        tables = block // ROWS + 1
        if block >= ROWS:
            tables += block // ROWS ** 2 + 1
        if block >= ROWS ** 2:
            tables += 1
        return self.start + (block + tables * self.copies) * BLOCK

    def _table_place(self, level: int, index: int) -> int:
        """offset of (the first copy of) a hash table: they stand right in front of the first block they are about, the
        lowest level last; the first table of a higher level comes after the first group below it"""
        if index:
            return self._place(index * ROWS ** (level + 1)) - (level + 1) * self.copies * BLOCK
        return self._place(ROWS ** level) - (level + 1) * self.copies * BLOCK if level else self.start

    def _read(self, place: int, size: int) -> bytes:
        """size bytes from place; CutOff when the file ends before"""
        self.handle.seek(place)
        data = self.handle.read(size)
        if len(data) != size:
            raise CutOff(self.size, max(self.need, place + size))
        return data

    # ---------------------------------------------------------- hash tables
    def _table(self, level: int, index: int) -> bytes:
        """a hash table, checked against the table above it (the top one against the header)"""
        found = self.tables.get((level, index))
        if found is not None:
            return found
        if level == self.top:
            want, second = self.top_hash, self.second
        else:
            want, state, _next = self._row(level + 1, index)
            second = bool(state & 0x40)
        place = self._table_place(level, index) + (BLOCK if self.copies == 2 and second else 0)
        data = self._read(place, BLOCK)
        if hashlib.sha1(data).digest() != want:
            raise Damaged('hash table %d of level %d is wrong' % (index, level))
        self.tables[level, index] = data
        return data

    def _row(self, level: int, index: int) -> tuple[bytes, int, int]:
        """(SHA-1, state, next block) of the table or data block index, from the table of this level"""
        data, at = self._table(level, index // ROWS), index % ROWS * ROW
        return data[at:at + 20], data[at + 20], int.from_bytes(data[at + 21:at + 24], 'big')

    def header_ok(self) -> bool:
        """the checksum of the header is right"""
        self.layout()
        self.handle.seek(0x344)
        return hashlib.sha1(self.handle.read(self.start - 0x344)).hexdigest() == self.content_id

    # ---------------------------------------------------------- files
    def _chain(self, first: int, count: int) -> Iterator[int]:
        """count blocks from first on, each named by the row of the one before; Damaged when they leave the package or come
        back to a block that was there"""
        seen, block = bytearray(self.blocks), first
        for number in range(count):
            if block >= self.blocks or seen[block]:
                raise Damaged('the chain of blocks breaks at %d' % block)
            seen[block] = 1
            yield block
            if number + 1 < count:
                block = self._row(0, block)[2]

    def _runs(self, entry: Entry) -> Iterator[tuple[int, int]]:
        """(first block, number of blocks) of the parts of a file that lie side by side and under one hash table"""
        count = -(-entry.size // BLOCK)
        if entry.first + count > self.blocks and (entry.in_a_row or count > self.blocks):
            raise Damaged('%d bytes do not fit into the package' % entry.size)
        if entry.in_a_row:
            block, end = entry.first, entry.first + count
            while block < end:
                size = min(end - block, ROWS - block % ROWS)
                yield block, size
                block += size
            return
        start = size = 0
        for block in self._chain(entry.first, count):
            if size and block == start + size and block % ROWS:
                size += 1
                continue
            if size:
                yield start, size
            start, size = block, 1
        if size:
            yield start, size

    def read(self, entry: Entry) -> Iterator[bytes]:
        """the bytes of a file in parts, every block checked against its SHA-1"""
        self.layout()
        left = entry.size
        for first, count in self._runs(entry):
            data = memoryview(self._read(self._place(first), count * BLOCK))
            for number in range(count):
                if hashlib.sha1(data[number * BLOCK:(number + 1) * BLOCK]).digest() != self._row(0, first + number)[0]:
                    raise Damaged('block %d is wrong' % (first + number))
            yield data[:left]
            left -= min(left, len(data))

    def entries(self) -> list[Entry]:
        """the files of the package (without folders)"""
        self.layout()
        if self.table_blocks > min(MAX_TABLE_BLOCKS, self.blocks):
            raise Damaged('a file table of %d blocks' % self.table_blocks)
        table = Entry('', self.table_blocks * BLOCK, self.table_first, False)
        raw, out = b''.join(self.read(table)), []
        for at in range(0, len(raw), 0x40):
            flags = raw[at + 0x28]
            if not flags & 0x3F or flags & FOLDER:
                continue
            out.append(Entry(raw[at:at + (flags & 0x3F)].decode('latin-1'), struct.unpack_from('>I', raw, at + 0x34)[0],
                             int.from_bytes(raw[at + 0x2F:at + 0x32], 'little'), bool(flags & IN_A_ROW)))
        return out
