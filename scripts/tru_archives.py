#!/usr/bin/env python3
"""Archives a player may have the Xbox files in (.zip, .7z, .rar, .tar, .tar.gz / .bz2 / .xz): which files are in one, and the
bytes of one file. Read only. Found by the first bytes, not by the name. Names in an archive are never used as a path.

  zip    Python (stored, deflate, bzip2, lzma)
  tar    Python, also with gz, bz2 or xz around it
  7z     the reader below, with the lzma module of Python (stored, LZMA, LZMA2)
  rar    a program of the system: Windows has its own tar.exe (System32, a bsdtar) that reads it, SteamOS has bsdtar

What the first way cannot read (deflate64, PPMd, ...) goes to 7-Zip or UnRAR when the player has one of them. The tar.exe that
comes with Git is another program and cannot read any of these, so tar.exe is only taken from the Windows folder.

  kind(path)              'zip' / '7z' / 'rar' / 'tar' or None
  members(path)           the files in it, Problem when it cannot be read
  slow(path)              to list the files all of it has to be unpacked (.tar.gz, .tar.bz2, .tar.xz)
  opened(path, member)    a file object with the bytes of one file, to be read from the front; Problem on the way when they are damaged
"""
from __future__ import annotations

import bz2
import contextlib
import gzip
import lzma
import os
import re
import shutil
import struct
import subprocess
import tarfile
import zipfile
import zlib
from dataclasses import dataclass
from typing import IO, Iterator

DAMAGED, PASSWORD, METHOD, TOOL = 'damaged', 'password', 'method', 'tool'
SEVEN = b'7z\xbc\xaf\x27\x1c'
MAGICS = ((b'PK\x03\x04', 'zip'), (SEVEN, '7z'), (b'Rar!\x1a\x07', 'rar'), (b'\x1f\x8b', 'tar'), (b'BZh', 'tar'), (b'\xfd7zXZ\x00', 'tar'))
PART = 1 << 20
MAX_LIST = 64 << 20                                    # bytes of the list of files of a .7z
NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


class Problem(Exception):
    """the archive cannot be read. state: DAMAGED / PASSWORD / METHOD (packed in a way nobody here reads) / TOOL (no program for it)"""

    def __init__(self, state: str, why: str) -> None:
        super().__init__(why)
        self.state = state


@dataclass(frozen=True)
class Member:
    """one file in an archive; name as the archive has it, only to find the file again"""
    name: str
    size: int

    @property
    def base(self) -> str:
        """the name without its folders"""
        return self.name.replace('\\', '/').rsplit('/', 1)[-1]


def kind(path: str) -> str | None:
    """what the file is, by its first bytes"""
    try:
        if not os.path.isfile(path):                   # a pipe would wait for ever
            return None
        with open(path, 'rb') as handle:
            head = handle.read(265)
    except OSError:
        return None
    return next((name for magic, name in MAGICS if head.startswith(magic)), 'tar' if head[257:262] == b'ustar' else None)


def slow(path: str) -> bool:
    """a packed tar has no list of its files: all of it has to be unpacked to see them"""
    if kind(path) != 'tar':
        return False
    with open(path, 'rb') as handle:
        return handle.read(262)[257:] != b'ustar'


def members(path: str) -> list[Member]:
    """the files in the archive (without folders)"""
    return _first_way(path, lambda way: way.members(path))


@contextlib.contextmanager
def opened(path: str, member: Member) -> Iterator[IO[bytes]]:
    """the bytes of one file, from the front to the end"""
    stream = _first_way(path, lambda way: way.open(path, member))
    try:
        yield _Guard(stream)
    finally:
        stream.close()


def _first_way(path: str, run):
    """what the first way says that can read the archive; the problem of the first one when none can"""
    first: Problem | None = None
    for way in _ways(path):
        try:
            return run(way)
        except Problem as exc:
            if exc.state not in (METHOD, TOOL):
                raise
            first = first or exc
    raise first or Problem(TOOL, 'no program for it')


def _ways(path: str) -> list:
    """who can read this kind of archive, the best first"""
    return {'zip': [_Zip, _SevenProgram], 'tar': [_Tar, _SevenProgram], '7z': [_Seven, _SevenProgram],
            'rar': [_TarProgram, _SevenProgram, _UnrarProgram]}.get(kind(path) or '', [])


@contextlib.contextmanager
def _named() -> Iterator[None]:
    """the errors of the readers of Python as a Problem"""
    try:
        yield
    except NotImplementedError as exc:                 # zipfile: a method it does not know
        raise Problem(METHOD, str(exc)) from exc
    except RuntimeError as exc:                        # zipfile: "File ... is encrypted, password required"
        raise (Problem(PASSWORD, 'it is locked with a password') if 'password' in str(exc) else Problem(DAMAGED, str(exc))) from exc
    except zipfile.BadZipFile as exc:
        raise Problem(DAMAGED, 'its end is missing' if 'not a zip file' in str(exc) else str(exc)) from exc
    except (tarfile.TarError, zlib.error, lzma.LZMAError, EOFError, gzip.BadGzipFile, struct.error, IndexError,
            KeyError, ValueError) as exc:
        raise Problem(DAMAGED, str(exc) or type(exc).__name__) from exc
    except OSError as exc:
        if exc.errno:                                  # the disk, not the archive
            raise
        raise Problem(DAMAGED, str(exc)) from exc      # bz2: "Invalid data stream"


class _Guard:
    """a stream whose errors while reading are a Problem"""

    def __init__(self, stream: IO[bytes]) -> None:
        self.stream = stream

    def read(self, size: int = PART) -> bytes:
        """up to size bytes, b'' at the end"""
        with _named():
            return self.stream.read(size)


# ------------------------------------------------------------------ zip and tar, by Python
class _Zip:
    @staticmethod
    def members(path: str) -> list[Member]:
        with _named(), zipfile.ZipFile(path) as archive:
            return [Member(info.filename, info.file_size) for info in archive.infolist() if not info.is_dir()]

    @staticmethod
    def open(path: str, member: Member) -> IO[bytes]:
        with _named():
            archive = zipfile.ZipFile(path)
            try:
                stream = archive.open(member.name)
            except BaseException:
                archive.close()
                raise
            return _Closing(stream, archive)


class _Tar:
    @staticmethod
    def members(path: str) -> list[Member]:
        with _named(), tarfile.open(path) as archive:
            return [Member(info.name, info.size) for info in archive if info.isreg()]

    @staticmethod
    def open(path: str, member: Member) -> IO[bytes]:
        with _named():
            archive = tarfile.open(path)
            try:
                stream = archive.extractfile(member.name)
            except BaseException:
                archive.close()
                raise
            return _Closing(stream, archive)


class _Closing:
    """a stream that closes its archive, too"""

    def __init__(self, stream, *more) -> None:
        self.stream, self.more = stream, more

    def read(self, size: int = PART) -> bytes:
        return self.stream.read(size)

    def close(self) -> None:
        for one in (self.stream, *self.more):
            one.close()


# ------------------------------------------------------------------ 7z
class _Fields:
    """the numbers of a 7z header"""

    def __init__(self, data: bytes) -> None:
        self.data, self.at = data, 0

    def take(self, size: int) -> bytes:
        if not 0 <= size <= len(self.data) - self.at:
            raise ValueError('the list of files ends too early')
        self.at += size
        return self.data[self.at - size:self.at]

    def byte(self) -> int:
        return self.take(1)[0]

    def number(self) -> int:
        """a number of 1 to 9 bytes: the ones in front of the first byte say how many follow"""
        first, value, mask = self.byte(), 0, 0x80
        for index in range(8):
            if not first & mask:
                return value | (first & (mask - 1)) << (8 * index)
            value |= self.byte() << (8 * index)
            mask >>= 1
        return value

    def count(self) -> int:
        """a number of things that all have at least a bit in the header"""
        value = self.number()
        if value > len(self.data) * 8:
            raise ValueError('an impossible number in the list of files')
        return value

    def bits(self, count: int) -> list[bool]:
        data = self.take((count + 7) // 8)
        return [bool(data[i // 8] & 0x80 >> i % 8) for i in range(count)]

    def known(self, count: int) -> list[bool]:
        """bits() with a byte in front that says "all of them" """
        return [True] * count if self.byte() else self.bits(count)

    def sums(self, count: int) -> list[int | None]:
        return [struct.unpack('<I', self.take(4))[0] if there else None for there in self.known(count)]

    def expect(self, *ids: int) -> int:
        found = self.byte()
        if found not in ids:
            raise ValueError('unexpected part %#x in the list of files' % found)
        return found


@dataclass
class _Folder:
    """files packed together: the steps to unpack them, where the packed bytes are, the files in order"""
    steps: list[tuple[bytes, bytes]]                   # (method, its properties), as the bytes go through them
    simple: bool                                       # one stream in, one out for every step
    size: int = 0
    place: int = 0
    packed: int = 0
    crc: int | None = None
    streams: int = 1


COPY, LZMA1, LZMA2, AES = b'\x00', b'\x03\x01\x01', b'\x21', b'\x06\xf1\x07\x01'


class _Seven:
    @staticmethod
    def members(path: str) -> list[Member]:
        return [member for member, _folder, _skip, _crc in _Seven._list(path)]

    @staticmethod
    def open(path: str, member: Member) -> IO[bytes]:
        found = next((row for row in _Seven._list(path) if row[0] == member), None)
        if found is None:
            raise Problem(DAMAGED, '%s is not in it any more' % member.base)
        _member, folder, skip, crc = found
        return _SevenStream(path, folder, skip, member.size, crc)

    @staticmethod
    def _list(path: str) -> list[tuple[Member, _Folder, int, int | None]]:
        """(file, its folder, bytes in front of it, crc) of every file with bytes"""
        with _named(), open(path, 'rb') as handle:
            head = handle.read(32)
            start_crc, offset, size, crc = struct.unpack('<IQQI', head[8:32])
            if zlib.crc32(head[12:32]) != start_crc:
                raise ValueError('its first bytes are wrong')
            if not size:
                return []
            if 32 + offset + size > os.path.getsize(path):
                raise ValueError('it is cut off: %d of %d bytes' % (os.path.getsize(path), 32 + offset + size))
            if size > MAX_LIST:
                raise ValueError('a list of files of %d bytes' % size)
            handle.seek(32 + offset)
            data = handle.read(size)
            if zlib.crc32(data) != crc:
                raise ValueError('its list of files is damaged')
        with _named():
            while data[:1] == b'\x17':                 # the list itself is packed
                folders, _sizes, _sums = _streams(_Fields(data[1:]))
                folder = folders[0]
                if folder.size > MAX_LIST:
                    raise ValueError('a list of files of %d bytes' % folder.size)
                stream = _SevenStream(path, folder, 0, folder.size, folder.crc)
                try:
                    data = stream.read(folder.size)
                    stream.read(1)
                finally:
                    stream.close()
            return _files(_Fields(data))


def _streams(fields: _Fields) -> tuple[list[_Folder], list[int], list[int | None]]:
    """the folders of a 7z, and size and crc of every file with bytes"""
    folders: list[_Folder] = []
    sizes: list[int] = []
    sums: list[int | None] = []
    place, packed = 0, []
    part = fields.byte()
    if part == 6:                                      # where the packed bytes are
        place, count = 32 + fields.number(), fields.count()
        while (part := fields.expect(0, 9, 10)):
            if part == 9:
                packed = [fields.number() for _ in range(count)]
            else:
                fields.sums(count)
        part = fields.byte()
    if part == 7:                                      # how they are packed
        fields.expect(11)
        count = fields.count()
        if fields.byte():
            raise Problem(METHOD, 'a list of files in several parts')
        outs = []
        for _ in range(count):
            folder, out = _folder(fields)
            folders.append(folder)
            outs.append(out)
        fields.expect(12)
        for folder, out in zip(folders, outs):
            unpacked = [fields.number() for _ in range(out)]
            folder.size = unpacked[0] if folder.simple and unpacked else max(unpacked, default=0)
        part = fields.byte()
        if part == 10:
            for folder, crc in zip(folders, fields.sums(count)):
                folder.crc = crc
            part = fields.byte()
        if part:
            raise ValueError('unexpected part %#x in the list of files' % part)
        part = fields.byte()
    at = 0
    for folder in folders:
        if at >= len(packed):
            raise ValueError('packed bytes are missing')
        folder.place, folder.packed = place + sum(packed[:at]), packed[at]
        at += 1 if folder.simple else 4                # BCJ2 has four; nothing here reads them, another program does
        if not folder.simple:
            break
    if part == 8:                                      # which files are in which folder
        part = fields.byte()
        if part == 13:
            for folder in folders:
                folder.streams = fields.number()
            part = fields.byte()
        for folder in folders:
            left = folder.size
            for _ in range(folder.streams - 1):
                if part != 9:
                    raise ValueError('the sizes of the files are missing')
                sizes.append(fields.number())
                left -= sizes[-1]
            if folder.streams:
                sizes.append(left)
        if part == 9:
            part = fields.byte()
        open_sums = sum(folder.streams for folder in folders if folder.streams != 1 or folder.crc is None)
        found = iter(fields.sums(open_sums) if part == 10 else [None] * open_sums)
        for folder in folders:
            sums += [folder.crc] if folder.streams == 1 and folder.crc is not None else [next(found) for _ in range(folder.streams)]
        if part == 10:
            part = fields.byte()
        if part:
            raise ValueError('unexpected part %#x in the list of files' % part)
        fields.expect(0)
    else:
        sizes, sums = [folder.size for folder in folders], [folder.crc for folder in folders]
    return folders, sizes, sums


def _folder(fields: _Fields) -> tuple[_Folder, int]:
    """one folder and how many sizes belong to it"""
    steps, simple, ins, outs = [], True, 0, 0
    count = fields.number()
    if not 0 < count <= 32:
        raise ValueError('%d packing steps' % count)
    for _ in range(count):
        flags = fields.byte()
        method = fields.take(flags & 15)
        one_in, one_out = (fields.number(), fields.number()) if flags & 16 else (1, 1)
        steps.append((method, fields.take(fields.number()) if flags & 32 else b''))
        simple = simple and (one_in, one_out) == (1, 1)
        ins, outs = ins + one_in, outs + one_out
    if ins > 64 or outs > 64:
        raise ValueError('%d packing steps' % max(ins, outs))
    for _ in range(outs - 1):
        fields.number(), fields.number()
    packed = ins - (outs - 1)
    if packed > 1:
        for _ in range(packed):
            fields.number()
    return _Folder(steps, simple and count == 1), outs


def _files(fields: _Fields) -> list[tuple[Member, _Folder, int, int | None]]:
    """the list of files behind the folders"""
    fields.expect(1)
    folders, sizes, sums = [], [], []
    part = fields.byte()
    if part == 2:
        raise Problem(METHOD, 'a list of files with more properties')
    if part == 4:
        folders, sizes, sums = _streams(fields)
        part = fields.byte()
    if part != 5:
        return []
    count, names, empty = fields.count(), [], []
    while (part := fields.byte()):
        inner = _Fields(fields.take(fields.number()))
        if part == 14:
            empty = inner.bits(count)
        elif part == 17:
            if inner.byte():
                raise Problem(METHOD, 'a list of names in another part')
            names = inner.data[1:].decode('utf-16-le').split('\0')
    names = [name for name, none in zip(names, empty or [False] * count) if not none]
    if len(names) != len(sizes):
        raise ValueError('%d names for %d files' % (len(names), len(sizes)))
    out, row = [], 0
    for folder in folders:
        skip = 0
        for _ in range(folder.streams):
            out.append((Member(names[row], sizes[row]), folder, skip, sums[row]))
            skip += sizes[row]
            row += 1
    return out


class _SevenStream:
    """the bytes of one file of a folder"""

    def __init__(self, path: str, folder: _Folder, skip: int, size: int, crc: int | None) -> None:
        method, props = folder.steps[0] if folder.steps else (COPY, b'')
        if any(step[0] == AES for step in folder.steps):
            raise Problem(PASSWORD, 'it is locked with a password')
        if not folder.simple or method not in (COPY, LZMA1, LZMA2):
            raise Problem(METHOD, 'packing method %s' % ' + '.join(step[0].hex() for step in folder.steps))
        self.unpacker = None if method == COPY else _unpacker(method, props)
        self.left_packed, self.skip, self.left, self.crc, self.sum = folder.packed, skip, size, crc, 0
        self.handle = open(path, 'rb')
        self.handle.seek(folder.place)

    def _packed(self, size: int) -> bytes:
        data = self.handle.read(min(size, self.left_packed))
        self.left_packed -= len(data)
        return data

    def _next(self, size: int) -> bytes:
        """up to size unpacked bytes; an error when the archive has no more"""
        if self.unpacker is None:
            data = self._packed(size)
        else:
            data = b''
            while not data:
                more = self._packed(PART) if self.unpacker.needs_input else b''
                if self.unpacker.eof or (self.unpacker.needs_input and not more):
                    break
                data = self.unpacker.decompress(more, size)
        if not data:
            raise EOFError('it ends in the middle of a file')
        return data

    def read(self, size: int = PART) -> bytes:
        while self.skip:
            self.skip -= len(self._next(min(self.skip, PART)))
        parts, want = [], min(size, self.left)
        while want:
            data = self._next(want)
            parts.append(data)
            want -= len(data)
            self.left -= len(data)
            self.sum = zlib.crc32(data, self.sum)
        if not self.left and self.crc is not None and self.sum != self.crc:
            raise ValueError('a checksum is wrong')
        return b''.join(parts)

    def close(self) -> None:
        self.handle.close()


def _unpacker(method: bytes, props: bytes) -> lzma.LZMADecompressor:
    """the lzma module with the properties of the archive"""
    if method == LZMA1:
        first, size = struct.unpack('<BI', props)
        if first >= 225:
            raise ValueError('impossible LZMA properties')
        rest, lc = divmod(first, 9)
        pb, lp = divmod(rest, 5)
        spec = dict(id=lzma.FILTER_LZMA1, dict_size=max(size, 4096), lc=lc, lp=lp, pb=pb)
    else:
        bits = props[0]
        if bits > 40:
            raise ValueError('impossible LZMA2 properties')
        spec = dict(id=lzma.FILTER_LZMA2, dict_size=0xFFFFFFFF if bits == 40 else (2 | bits & 1) << bits // 2 + 11)
    return lzma.LZMADecompressor(lzma.FORMAT_RAW, filters=[spec])


# ------------------------------------------------------------------ programs of the system
class _Program:
    """an archive program the PC has"""
    LOCKED = re.compile(rb'password|passphrase|encrypt', re.I)
    UNKNOWN = re.compile(rb'unsupported|not supported|codec', re.I)

    @classmethod
    def find(cls) -> str | None:
        raise NotImplementedError

    @classmethod
    def path(cls) -> str:
        found = cls.find()
        if not found:
            raise Problem(TOOL, 'no program for it on this PC')
        return found

    @classmethod
    def problem(cls, said: bytes) -> Problem:
        """what the program said, as a Problem"""
        said = said.replace(b'Encrypted = -', b'')
        state = PASSWORD if cls.LOCKED.search(said) else METHOD if cls.UNKNOWN.search(said) else DAMAGED
        lines = [line.strip() for line in said.decode('utf-8', 'replace').splitlines() if line.strip() and 'delayed from previous' not in line]
        errors = [line for line in lines if re.search('error|cannot|fail|unexpected|corrupt|truncated|wrong', line, re.I)]
        return Problem(state, (errors or lines or ['no reason given'])[0][:200])

    @classmethod
    def listing(cls, arguments: list[str]) -> str:
        run = subprocess.run([cls.path(), *arguments], stdin=subprocess.DEVNULL, capture_output=True, creationflags=NO_WINDOW)
        if run.returncode:
            raise cls.problem(run.stderr.strip() or run.stdout[-4000:])
        return run.stdout.decode('utf-8', 'surrogateescape')

    @classmethod
    def stream(cls, arguments: list[str], member: Member) -> IO[bytes]:
        return _ProgramStream(cls, [cls.path(), *arguments], member.size)


class _ProgramStream:
    """what a program writes; its end is checked"""

    def __init__(self, program: type[_Program], command: list[str], size: int) -> None:
        import tempfile
        self.program, self.left = program, size
        self.said = tempfile.TemporaryFile()           # a pipe nobody reads could stop the program
        self.process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=self.said, creationflags=NO_WINDOW)

    def read(self, size: int = PART) -> bytes:
        data = self.process.stdout.read(size)
        self.left -= len(data)
        if not data and size:
            code = self.process.wait()
            self.said.seek(0)
            if code or self.left:
                raise self.program.problem(self.said.read(20000))
        return data

    def close(self) -> None:
        self.process.stdout.close()                    # a program that still writes ends with this
        try:
            self.process.wait(10)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
        self.said.close()


class _TarProgram(_Program):
    """bsdtar: Windows has it as System32/tar.exe"""
    ROW = re.compile(r'^-\S*\s+\d+\s+\S+\s+\S+\s+(\d+)\s+\S+\s+\S+\s+\S+\s(.+)$')

    @classmethod
    def find(cls) -> str | None:
        if os.name != 'nt':
            return shutil.which('bsdtar')
        path = os.path.join(os.environ.get('SystemRoot', ''), 'System32', 'tar.exe')
        return path if os.path.isfile(path) else None

    @classmethod
    def members(cls, path: str) -> list[Member]:
        rows = (cls.ROW.match(line) for line in cls.listing(['-tvf', path]).splitlines())
        return [Member(row[2], int(row[1])) for row in rows if row]

    @classmethod
    def open(cls, path: str, member: Member) -> IO[bytes]:
        return cls.stream(['-xOf', path, '--', re.sub(r'([\\*?\[\]])', r'\\\1', member.name)], member)


class _SevenProgram(_Program):
    """7-Zip"""

    @classmethod
    def find(cls) -> str | None:
        found = next(filter(None, map(shutil.which, ('7z', '7zz', '7za'))), None)
        folders = [os.environ.get(name) for name in ('ProgramFiles', 'ProgramW6432', 'ProgramFiles(x86)')] if os.name == 'nt' else []
        places = [os.path.join(folder, '7-Zip', '7z.exe') for folder in folders if folder]
        return found or next(filter(os.path.isfile, places), None)

    @classmethod
    def members(cls, path: str) -> list[Member]:
        out = []
        for block in cls.listing(['l', '-slt', '-ba', '-sccUTF-8', '-p', '--', path]).replace('\r', '').split('\n\n'):
            row = dict(line.split(' = ', 1) for line in block.splitlines() if ' = ' in line)
            if row.get('Encrypted') == '+':
                raise Problem(PASSWORD, 'it is locked with a password')
            if 'Path' in row and row.get('Folder') != '+' and not row.get('Attributes', '').startswith('D'):
                out.append(Member(row['Path'], int(row.get('Size') or 0)))
        return out

    @classmethod
    def open(cls, path: str, member: Member) -> IO[bytes]:
        return cls.stream(['e', '-so', '-bd', '-spd', '-sccUTF-8', '-p', '--', path, member.name], member)


class _UnrarProgram(_Program):
    """UnRAR, alone or with WinRAR"""

    @classmethod
    def find(cls) -> str | None:
        found = shutil.which('unrar')
        folders = [os.environ.get(name) for name in ('ProgramFiles', 'ProgramFiles(x86)')] if os.name == 'nt' else []
        return found or next(filter(os.path.isfile, [os.path.join(folder, 'WinRAR', 'UnRAR.exe') for folder in folders if folder]), None)

    @classmethod
    def members(cls, path: str) -> list[Member]:
        out = []
        for block in cls.listing(['lt', '-p-', '-scur', '--', path]).replace('\r', '').split('\n\n'):
            row = dict(line.strip().split(': ', 1) for line in block.splitlines() if ': ' in line)
            if row.get('Type') == 'File' and 'Name' in row:
                out.append(Member(row['Name'], int(row.get('Size') or 0)))
        return out

    @classmethod
    def open(cls, path: str, member: Member) -> IO[bytes]:
        return cls.stream(['p', '-inul', '-p-', '--', path, member.name], member)
