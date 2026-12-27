#!/usr/bin/env python3
"""The Xbox 360 packages of the DLCs and of the title update as the installer takes them: found by what is in them (not by
their name or folder), checked, and the files the install needs taken out. The packages are only read. Standard library only,
the same on Windows, Linux and SteamOS. The packages and the files may also be in archives (.zip, .7z, .rar, .tar: tru_archives.py).

  wanted(dlc, tu)            {name: path} of the Xbox files that lie there unpacked
  search(folders, names)     Search: which package holds which of these names, and the packages that cannot be used
  places(dlc, game)          where the files may go: a folder FOLDER of their own next to the packages, else in the game folder
  prepare(dlc, tu, game, names, required)
                             the whole way before an install: (folder with the Xbox files, the title update or None).
                             Everything unpacked: nothing happens. Problem when a required file is only in a package that
                             cannot be used, or there is no room

  python -I scripts/tru_packages.py FOLDER            what is in the packages below FOLDER, every byte checked; writes nothing
  python -I scripts/tru_packages.py FOLDER --out DIR  takes the files out into DIR
  python -I scripts/tru_packages.py --selftest        made-up packages, no game data
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import os
import re
import shutil
import sys
import time
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Callable, Iterable, Iterator

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import tru_archives  # noqa: E402
import tru_stfs  # noqa: E402

TITLE_ID = 0x534307EC                                  # Tomb Raider: Underworld
TITLE_UPDATE = 'TitleUpdate.000'
# size and md5 of the Xbox 360 files, measured on the project's own copies
REFERENCE: dict[str, tuple[int | None, str | None]] = {
    'pack10.000': (973111296, '5568bcf26ff41c37eb676805bb55da93'),
    'pack11.000': (1189642240, '2af94eb5ab87be1b05c9c863dc2c088d'),
    'credits_DLC1.wmv': (44101260, '386ee1c176ce7f296873733fd45b91b9'),
    'credits_DLC2.wmv': (46498561, '7842a2bcbd015f0f47265a337461628d'),
    'pack1.000': (None, None),
    'pack2.000': (None, None),
    'pack20.000': (64448512, '25a719f154cc74e478a58974e96999b8'),
    TITLE_UPDATE: (1914880, '9da8461e4d3aaf92117f071ae2e71cd8'),
}
NEEDED = ('pack10.000', 'pack11.000', TITLE_UPDATE)     # a broken archive is only worth a word when one of these is missing
DLC2_FILES = ('pack11.000', 'credits_DLC2.wmv')
# packages from before the release (content id: name). Their packs have the names of the final ones and other contents
PROTOTYPES = {
    '8be449c5b23cfe5252c825d6c7ea25feaf0ddc93': 'Lara\'s Shadow',
    'f4186650aa1bcef30cb2a65daca5bf9913492b35': 'Beneath the Ashes B',
    '49f6a4ce81917ae576062e858ab4b483e192008e': 'Beneath the Ashes',
    '7047173c290528ba09e0a417fec7c4219b202087': 'Content Pack 1',
    'f0012aa49419fc1983cbb65c6948afa6e3510489': 'Content Pack 2',
    'c79f96471f5bbd2e48efc47545a5ecd74739dedd': 'Content Pack 3',
    '33893249e52fb9dc0c8323fddbb94ad0f6f9a8d4': 'Content Pack 4',
    '3f5bc00f9c533b9254b31995ad4b20bd7ffc2455': 'Content Pack 5',
    'b3a240613995fc07a53bbbf6b4741368caafa7ae': 'Content Pack 6',
    'd1c6b99e6d0fd986bd4d8c08419223e06f9395c5': 'Costume Pack 1',
    '8e5a555cf35be72f79c3b0e68ad333d006c7455b': 'Costume Pack 1 B',
    'd39f6f53f48487bf98a986b8aa3bd103e07bbaa7': 'Classic Costumes',
    '2617f5be710963f4dea9d8f0d3cc8bfd80cc3be7': 'Designer Costumes',
}
# the released packages (content id: their files). In an archive the first bytes of one are enough to know it
RELEASED = {
    '9ca70cf0eda43654d158c2e37470d301dfa850e7': ('pack10.000', 'credits_DLC1.wmv'),
    '600a12643fcdac84003e6e0dbd0a1a8f7dae9dd1': ('pack11.000', 'credits_DLC2.wmv'),
    'ac0089f81b621cd0e0c156b6176efcc6c844705d': ('pack20.000',),
    'dcf6074cd5440b6afe517f752a297c7eefd7af01': (TITLE_UPDATE,),
}
FOLDER = 'trudlcport_xbox_files'                       # the files taken out of the packages
MARGIN = 256 << 20                                     # bytes that stay free
SAY_EVERY_S = 2.0
PEEK = 1 << 20                                         # bytes read at once from a package in an archive
MAX_PEEKS = 12                                         # so often its archive is read from the front to find its list of files
MIN_PACKAGE, MAX_PACKAGE = 1 << 20, 2 << 30            # the title update has 2 MB, Lara's Shadow 1.2 GB
LONG_LOOK = 200 << 20                                  # a line before a bigger archive is looked into
MAX_LOOKS = 12                                         # so many files of one archive are looked at
OTHER_FILE = re.compile(r'\.(?!live$|pirs$|con$|bin$|dat$)[a-z][a-z0-9]{1,4}$', re.I)      # .exe, .iso, .mp4: no package
ISSUES = 'https://github.com/andrearicci93/trudlcport/issues'
UNPACKING = 'Unpacking the Xbox packages'              # the step of the window (tru_run_steps.py)


class Problem(Exception):
    """the packages do not give what the install needs; the game folder is as before"""


@dataclass
class Source:
    """one package below the folder. state: ok / prototype / title (another game or edition) / cut / damaged, or archive_damaged /
    archive_password / archive_method / archive_tool: an archive that cannot be unpacked. In an archive: path is the archive,
    member the file in it; loose: that file is no package but an Xbox file itself; unpacked: where the package lies for the moment"""
    path: str
    state: str = 'ok'
    why: str = ''
    title: str = ''
    title_id: int = 0
    media_id: int = 0
    version: int = 0
    content_id: str = ''
    kind: int = 0
    files: dict[str, tru_stfs.Entry] = field(default_factory=dict)      # by the installer's names
    member: tru_archives.Member | None = None
    loose: bool = False
    unpacked: str = ''

    def text(self) -> str:
        """what the package calls itself, for a report"""
        return '%s (title %08X, media %08X, version %08X, content id %s)' % (
            self.title or '-', self.title_id, self.media_id, self.version, self.content_id or '-')

    def label(self) -> str:
        """where a file comes from, for the lines of the install"""
        name = os.path.basename(self.path)
        return 'the archive %s' % name if self.loose else 'the package %s in %s' % (self.member.base, name) if self.member else 'the package %s' % name


@dataclass
class Search:
    """what the packages give: take {name: package}, bad = the packages of this game that cannot be used"""
    take: dict[str, Source] = field(default_factory=dict)
    bad: list[Source] = field(default_factory=list)

    def bytes(self) -> int:
        """the space it takes: all files to take out, and the biggest package that has to come out of its archive first"""
        whole = [source.member.size for source in self.take.values() if source.member and not source.loose]
        return sum(source.files[name].size for name, source in self.take.items()) + max(whole, default=0)


# ------------------------------------------------------------------ find
def _walk(folder: str) -> Iterable[tuple[str, list[str]]]:
    """(folder, file names) of every folder below, links followed, each folder once"""
    seen: set[str] = set()
    for base, dirs, files in os.walk(folder, followlinks=True):
        real = os.path.realpath(base)
        if real in seen:                               # a link back up: not for ever
            dirs[:] = []
            continue
        seen.add(real)
        dirs.sort()
        yield base, sorted(files)


def find_names(folder: str | None, names: Iterable[str]) -> dict[str, str]:
    """{name: path} of the first file of each name below folder, upper and lower case alike; folder may be the file"""
    want = {name.casefold(): name for name in names}
    if folder and os.path.isfile(folder):
        name = want.get(os.path.basename(folder).casefold())
        return {name: str(folder)} if name else {}
    out: dict[str, str] = {}
    for base, files in _walk(folder) if folder else ():
        for file_name in files:
            name = want.get(file_name.casefold())
            if name:
                out.setdefault(name, os.path.join(base, file_name))
    return out


def package_files(folder: str) -> list[str]:
    """every Xbox package below folder, whatever its name is (folder may be the package itself)"""
    if os.path.isfile(folder):
        return [folder] if tru_stfs.is_package(folder) else []
    return [path for base, files in _walk(folder) for path in (os.path.join(base, name) for name in files)
            if tru_stfs.is_package(path)]


def archive_files(folder: str) -> list[str]:
    """every archive below folder (folder may be the archive itself)"""
    if os.path.isfile(folder):
        return [folder] if tru_archives.kind(folder) else []
    return [path for base, files in _walk(folder) for path in (os.path.join(base, name) for name in files) if tru_archives.kind(path)]


_looked: dict[tuple[str, int, int], list[Source]] = {}      # a window asks more than once for the same archives


def in_archive(path: str) -> list[Source]:
    """what an archive has for the install: Xbox files and packages; or one source that says why it cannot be read"""
    stat = os.stat(path)
    key = (os.path.realpath(path), stat.st_size, stat.st_mtime_ns)
    if key not in _looked:
        try:
            _looked[key] = _look_into(path)
        except tru_archives.Problem as exc:
            _looked[key] = [Source(path, 'archive_' + exc.state, str(exc))]
    return [replace(source, files=dict(source.files)) for source in _looked[key]]


def _look_into(path: str) -> list[Source]:
    """in_archive() without the memory"""
    want, out, others = {name.casefold(): name for name in REFERENCE}, [], []
    for member in tru_archives.members(path):
        name = want.get(member.base.casefold())
        if name:
            out.append(Source(path, files={name: tru_stfs.Entry(name, member.size, 0, True)}, member=member, loose=True))
        elif MIN_PACKAGE <= member.size <= MAX_PACKAGE and not OTHER_FILE.search(member.base):
            others.append(member)
    others.sort(key=lambda one: ('%08X' % TITLE_ID not in one.name.upper(), -one.size))
    return out + [source for source in (_look_inside(path, member) for member in others[:MAX_LOOKS]) if source]


class _Missing(Exception):
    """a place of a package in an archive that was not read yet"""


class _Places:
    """the parts of a package in an archive that were read so far, as a file"""

    def __init__(self) -> None:
        self.parts: dict[int, bytes] = {}
        self.at = 0

    def seek(self, place: int) -> None:
        self.at = place

    def read(self, size: int) -> bytes:
        for start, data in self.parts.items():
            if start <= self.at and self.at + size <= start + len(data):
                self.at += size
                return data[self.at - size - start:self.at - start]
        raise _Missing(self.at)

    def close(self) -> None:
        """nothing is open"""

    def fetch(self, path: str, member: tru_archives.Member, place: int) -> bool:
        """PEEK bytes from place on out of the archive; False when it is no package"""
        with tru_archives.opened(path, member) as stream:
            left, data = place, b''
            while left:
                skipped = len(stream.read(min(left, PEEK)))
                if not skipped:
                    raise tru_archives.Problem(tru_archives.DAMAGED, '%s ends after %d of %d bytes' % (member.base, place - left, member.size))
                left -= skipped
            while len(data) < min(PEEK, member.size - place) and (more := stream.read(PEEK - len(data))):
                data += more
        self.parts[place] = data
        return place > 0 or data[:4] in tru_stfs.MAGICS


def _look_inside(path: str, member: tru_archives.Member) -> Source | None:
    """look() for a package in an archive"""
    places, place = _Places(), 0
    for _ in range(MAX_PEEKS):
        if not places.fetch(path, member, place):
            return None
        places.seek(0)
        try:
            return look(path, member, places)
        except _Missing as exc:
            place = min(exc.args[0], max(0, member.size - tru_stfs.BLOCK)) if exc.args[0] < member.size else -1
            if place < 0:
                break
    return Source(path, 'damaged', 'its list of files cannot be read', title_id=TITLE_ID, member=member)


def _released(package: tru_stfs.Package) -> dict[str, tru_stfs.Entry]:
    """the files of a released package, when its header is whole"""
    names = RELEASED.get(package.content_id, ())
    return {name: tru_stfs.Entry(name, REFERENCE[name][0] or 0, 0, True) for name in names} if names and package.header_ok() else {}


def look(path: str, member: tru_archives.Member | None = None, places: _Places | None = None) -> Source | None:
    """what one package is (header and list of files, less than a second); None when it is no DLC and no title update"""
    source = Source(path, member=member)
    try:
        with tru_stfs.Package(path, places, member.size if member else 0) as package:
            source.title, source.title_id, source.kind = package.title, package.title_id, package.content_type
            source.media_id, source.version, source.content_id = package.media_id, package.version, package.content_id
            if package.content_type not in (tru_stfs.MARKETPLACE, tru_stfs.TITLE_UPDATE):
                return None
            if package.title_id == TITLE_ID and package.content_id in PROTOTYPES:
                source.state, source.why = 'prototype', PROTOTYPES[package.content_id]
                return source
            package.layout()
            if package.size < package.need:
                raise tru_stfs.CutOff(package.size, package.need)
            source.files = _released(package) if member else {}
            if source.files:
                return source
            want = {name.casefold(): name for name in REFERENCE}
            source.files = {want[e.name.casefold()]: e for e in package.entries() if e.name.casefold() in want}
    except tru_stfs.CutOff as exc:
        source.state, source.why = 'cut', str(exc)
    except (tru_stfs.Damaged, OSError) as exc:
        source.state, source.why = 'damaged', str(exc)
    if source.title_id == TITLE_ID:
        return source
    if source.files:                                   # another game, or another edition of this one
        source.state, source.why = 'title', source.text()
        return source
    return source if not source.title_id and content_root(path) else None      # no whole header, but in the folder of this game


def search(folders: Iterable[str], names: Iterable[str], say: Callable[[str], None] = lambda line: None) -> Search:
    """the packages below these folders that hold one of names; what they do not have is looked for in archives. Two packages
    with the same file: the one with the known size counts, then the first. An archive that is slow to look into is only opened
    for a file no install can do without; say gets a line before a long look"""
    folders, names, out, broken = [str(folder) for folder in folders], list(names), Search(), []
    _choose(filter(None, map(look, _once(folders, package_files))), names, out)
    if any(name not in out.take for name in names):
        needed = any(name in names and name not in out.take for name in NEEDED)
        inside = []
        for path in _once(folders, archive_files):
            if tru_archives.slow(path) and not needed:
                continue
            if os.path.getsize(path) > LONG_LOOK or tru_archives.slow(path):
                say('Looking for the Xbox files in %s (%.0f MB) ...' % (path, os.path.getsize(path) / 1e6))
            inside += in_archive(path)
        broken = [source for source in inside if source.state.startswith('archive_')]
        _choose((source for source in inside if source not in broken), [name for name in names if name not in out.take], out)
    if any(name in names and name not in out.take for name in NEEDED):
        out.bad += broken
    return out


def _once(folders: list[str], files: Callable[[str], list[str]]) -> Iterator[str]:
    """files() of every folder, a file that is found twice only once"""
    seen: set[str] = set()
    for path in (path for folder in folders for path in files(folder)):
        real = os.path.realpath(path)
        if real not in seen:
            seen.add(real)
            yield path


def _choose(sources: Iterable[Source], names: list[str], out: Search) -> None:
    """the best source of every name into out"""
    for source in sources:
        if source.state != 'ok':
            out.bad.append(source)
            continue
        for name in (name for name in names if name in source.files):
            other = out.take.get(name)
            if other is None or (other.files[name].size != REFERENCE[name][0] == source.files[name].size):
                out.take[name] = source


def content_root(folder: str) -> Path | None:
    """the content folder of a console or of Xenia when folder lies in its .../<profile>/534307EC/... tree"""
    parts = Path(os.path.abspath(folder)).parts
    title = '%08X' % TITLE_ID
    index = next((i for i, part in enumerate(parts) if part.upper() == title), 0)
    return Path(*parts[:index - 1]) if index >= 2 else None


def update_folders(roots: Iterable[Path]) -> list[Path]:
    """<root>/<profile>/534307EC/000B0000: where a console and Xenia keep the title update, not beside the DLCs"""
    out: list[Path] = []
    for root in roots:
        level = [Path(root)]
        for name in (None, '%08X' % TITLE_ID, '%08X' % tru_stfs.TITLE_UPDATE):
            level = [sub for folder in level for sub in _subdirs(folder) if name is None or sub.name.upper() == name]
        out += level
    return out


def _subdirs(folder: Path) -> list[Path]:
    """the folders in folder, sorted ([] when it cannot be read)"""
    try:
        return sorted(p for p in folder.iterdir() if p.is_dir())
    except OSError:
        return []


def wanted(dlc: str, tu: str | None = None, roots: Iterable[Path] = (), names: Iterable[str] = tuple(REFERENCE)) -> dict[str, str]:
    """{name: path} of the files that lie there unpacked. The title update: tu (file or folder) wins, then dlc, then the
    title update folders of the content tree dlc lies in and of roots (more content folders), but only when tu and dlc have it
    in no package either: what the player chose comes before a file somewhere else"""
    out = find_names(dlc, names)
    if TITLE_UPDATE not in names:
        return out
    out.update(find_names(tu, [TITLE_UPDATE]))
    if TITLE_UPDATE in out or TITLE_UPDATE in search([tu, dlc] if tu else [dlc], [TITLE_UPDATE]).take:
        return out
    for folder in update_folders(_roots(dlc, roots)):
        out.update(find_names(str(folder), [TITLE_UPDATE]))
        if TITLE_UPDATE in out:
            break
    return out


def package_folders(dlc: str, tu: str | None = None, roots: Iterable[Path] = ()) -> list[str]:
    """where packages are looked for, the places of wanted()"""
    return ([tu] if tu else []) + [dlc] + [str(folder) for folder in update_folders(_roots(dlc, roots))]


def holds(dlc: str, name: str, tu: str | None = None, roots: Iterable[Path] = ()) -> bool:
    """the file is there, unpacked or in a package; nothing is unpacked"""
    roots = list(roots)
    return name in wanted(dlc, tu, roots, [name]) or name in search(package_folders(dlc, tu, roots), [name]).take


def _roots(dlc: str, roots: Iterable[Path]) -> list[Path]:
    """the content folder dlc lies in, then roots"""
    root = content_root(dlc)
    return ([root] if root else []) + list(roots)


# ------------------------------------------------------------------ take out
def places(dlc: str, game: str | None = None) -> list[Path]:
    """the folders the files may go into, the best first: beside the packages (above the content tree: Xenia takes every
    folder in it for a package), then the game folder. Packages on an SD card stay on the card this way; never the temporary folder"""
    base = Path(dlc).parent if os.path.isfile(dlc) else Path(dlc)
    return [Path(folder) / FOLDER for folder in (content_root(dlc) or base, game) if folder]


def free_bytes(folder: Path) -> int:
    """free space for folder (it need not be there yet), 0 when nobody knows"""
    while not folder.exists() and folder != folder.parent:
        folder = folder.parent
    try:
        return shutil.disk_usage(folder).free
    except OSError:
        return 0


def _writable(folder: Path) -> bool:
    """the folder is there or can be made, and takes a file"""
    probe = folder / ('.write_test_%d' % os.getpid())
    try:
        folder.mkdir(exist_ok=True)
        probe.write_bytes(b'')
        probe.unlink()
        return True
    except OSError:
        return False


def room(candidates: Iterable[Path], need: int) -> Path | None:
    """the first of the folders with need bytes free; nothing is written"""
    return next((folder for folder in candidates if free_bytes(folder) >= need + MARGIN), None)


def no_room(candidates: Iterable[Path], need: int) -> str:
    """why the files cannot be taken out, with the space of every place"""
    return 'not enough free space to unpack the Xbox packages: %.1f GB needed; %s' % ((need + MARGIN) / 1e9, '; '.join(
        '%s: %.1f GB free' % (folder.parent, free_bytes(folder) / 1e9) for folder in candidates))


class _Progress:
    """a line every SAY_EVERY_S seconds"""

    def __init__(self, total: int, say: Callable[[str], None]) -> None:
        self.total, self.say, self.done, self.last = total, say, 0, time.monotonic()

    def add(self, size: int) -> None:
        """size more bytes are done"""
        self.done += size
        if time.monotonic() - self.last >= SAY_EVERY_S:
            self.last = time.monotonic()
            self.say('  Unpacking: %d of %d MB' % (self.done / 1e6, self.total / 1e6))


def copy_out(source: Source, name: str, out: Path | None, tick: Callable[[int], None] = lambda size: None) -> dict:
    """one file of a package, every block checked, into out (None: only read): dict(size, md5, known). It has its name only
    when it is whole; Damaged or CutOff leaves nothing"""
    entry, digest = source.files[name], hashlib.md5()
    part = out.with_name(out.name + '.part') if out else None
    if source.loose and out:
        md5 = _from_archive(source, out, tick)
        return dict(size=entry.size, md5=md5, known=REFERENCE[name] in ((entry.size, md5), (None, None)))
    try:
        with tru_stfs.Package(source.unpacked or source.path) as package:
            handle = open(part, 'wb') if part else None
            try:
                for data in package.read(entry):
                    digest.update(data)
                    if handle:
                        handle.write(data)
                    tick(len(data))
            finally:
                if handle:
                    handle.close()
            md5 = digest.hexdigest()
            known = REFERENCE[name] in ((entry.size, md5), (None, None))
            if not known and not package.header_ok():
                raise tru_stfs.Damaged('the checksum of its header is wrong')
        if part and out:
            os.replace(part, out)
    finally:
        if part and part.exists():
            part.unlink()
    return dict(size=entry.size, md5=md5, known=known)


def _from_archive(source: Source, out: Path, tick: Callable[[int], None]) -> str:
    """the file of source comes out of its archive into out: its MD5. It has its name only when it is whole"""
    digest, part, size = hashlib.md5(), out.with_name(out.name + '.part'), 0
    try:
        with tru_archives.opened(source.path, source.member) as stream, open(part, 'wb') as handle:
            while data := stream.read():
                handle.write(data)
                digest.update(data)
                size += len(data)
                tick(len(data))
        if size != source.member.size:
            raise tru_archives.Problem(tru_archives.DAMAGED, '%d of %d bytes' % (size, source.member.size))
        os.replace(part, out)
    finally:
        if part.exists():
            part.unlink()
    return digest.hexdigest()


@contextlib.contextmanager
def _whole(source: Source, place: Path, tick: Callable[[int], None]) -> Iterator[None]:
    """a package in an archive lies in place as long as its files are taken out"""
    if not source.member or source.loose:
        yield
        return
    package = place / 'package_from_archive'
    try:
        _from_archive(source, package, tick)
        source.unpacked = str(package)
        with tru_stfs.Package(source.unpacked) as whole:
            there = {entry.name.casefold(): entry for entry in whole.entries()}
        if any(name.casefold() not in there for name in source.files):
            raise tru_stfs.Damaged('its list of files is not the known one')
        source.files = {name: there[name.casefold()] for name in source.files}
        yield
    finally:
        source.unpacked = ''
        if package.exists():
            package.unlink()


def unknown_text(source: Source, name: str, size: int, md5: str) -> str:
    """a whole package of another version than the known one: what to report"""
    return ('%s in %s is whole, but another version than the one this port knows: %s, %d bytes, MD5 %s. Please report '
            'this line: %s' % (name, source.path, source.text(), size, md5, ISSUES))


def bad_text(source: Source) -> str:
    """why a package is not used"""
    return {'prototype': '%s is a prototype (%s) from before the release: the port needs the released DLC',
            'title': '%s belongs to another game or to another edition of this one and is not used: %s. If it is Tomb Raider: '
                     'Underworld, please report this line: ' + ISSUES,
            'cut': '%s is cut off (%s): copy it from the console again',
            'damaged': '%s is damaged (%s): copy it from the console again',
            'archive_damaged': '%s cannot be unpacked (%s): the archive is damaged or not complete. Download or copy it again',
            'archive_password': '%s cannot be unpacked (%s): unpack it yourself with its password',
            'archive_method': '%s cannot be unpacked (%s): unpack it yourself, for example with 7-Zip',
            'archive_tool': '%s cannot be unpacked (%s): unpack it yourself, or install 7-Zip and start again'}[source.state] % (source.path, source.why)


def take_out(found: Search, place: Path, say: Callable[[str], None] = print) -> None:
    """the files of found into place, with progress and a line each; Problem when a package is damaged"""
    names = sorted(found.take)
    say('%s: %d file(s), %.0f MB -> %s (%.0f GB free). The packages stay as they are.' % (
        UNPACKING, len(names), found.bytes() / 1e6, place, free_bytes(place) / 1e9))
    sources = list({id(found.take[name]): found.take[name] for name in names}.values())
    whole = sum(source.member.size for source in sources if source.member and not source.loose)
    progress = _Progress(sum(found.take[name].files[name].size for name in names) + whole, say)
    start = time.monotonic()
    for source in sources:
        _take_source(source, [name for name in names if found.take[name] is source], place, progress, say)
    say('Unpacked in %.0f s. The folder can be deleted after the install; the next one then unpacks again.' % (
        time.monotonic() - start))


def _take_source(source: Source, names: list[str], place: Path, progress: _Progress, say: Callable[[str], None]) -> None:
    """the files names of one package or archive into place"""
    rows, name = {}, names[0]
    try:
        with _whole(source, place, progress.add):
            for name in names:
                rows[name] = copy_out(source, name, place / name, progress.add)
    except tru_archives.Problem as exc:
        source.state, source.why = 'archive_' + exc.state, str(exc)
    except tru_stfs.CutOff as exc:
        source.state, source.why = 'cut', str(exc)
    except tru_stfs.Damaged as exc:
        source.state, source.why = 'damaged', str(exc)
    except OSError as exc:
        raise Problem('%s could not be unpacked into %s: %s' % (name, place, exc)) from exc
    if source.state != 'ok':
        raise Problem(bad_text(source))
    for name, row in rows.items():
        say('  %s from %s: %s' % (name, source.label(), 'size and MD5 right' if row['known'] and REFERENCE[name][1]
                                  else 'whole' if row['known'] else 'another version'))
        if not row['known']:
            say('NOTE: ' + unknown_text(source, name, row['size'], row['md5']))


def ready(dlc: str, tu: str | None, game: str | None, names: Iterable[str], roots: Iterable[Path] = ()) -> dict[str, str]:
    """{name: path} of the files that need no unpacking: wanted() and what an earlier run took out into one of places()"""
    names = list(names)
    have = wanted(dlc, tu, roots, names)
    for spot in places(dlc, game):
        for name, path in find_names(str(spot), names).items():
            have.setdefault(name, path)
    return have


def prepare(dlc: str, tu: str | None, game: str | None, names: Iterable[str], required: Iterable[str] = (),
            roots: Iterable[Path] = (), say: Callable[[str], None] = print) -> tuple[str, str | None]:
    """the Xbox files names ready for the install: what lies there unpacked is used as it is, the rest comes out of the
    packages. Returns the folder for --dlc and the title update for --xbox-tu"""
    have = ready(dlc, tu, game, names, roots)
    missing = [name for name in names if name not in have]
    # another version taken out earlier gives way to a package with the known one
    old = [name for name, path in have.items() if Path(path).parent.name == FOLDER and REFERENCE[name][0] not in (None, os.path.getsize(path))]
    found = search(package_folders(dlc, tu, roots), missing + old, say) if missing or old else Search()
    found.take = {name: source for name, source in found.take.items() if name in missing or source.files[name].size == REFERENCE[name][0]}
    for source in found.bad:
        say('NOTE: ' + bad_text(source))
    lost = [name for name in required if name in missing and name not in found.take]
    if lost and found.bad:
        raise Problem('%s not found: %s' % (', '.join(lost), '; '.join(bad_text(source) for source in found.bad)))
    if found.take:
        spots, need = places(dlc, game), found.bytes()
        place = next((spot for spot in spots if free_bytes(spot) >= need + MARGIN and _writable(spot)), None)
        if place is None:
            raise Problem(no_room(spots, need))
        take_out(found, place, say)
        have.update({name: str(place / name) for name in found.take})
    outside = [path for name, path in have.items() if name != TITLE_UPDATE and not _under(path, dlc)]
    if outside:                                        # an install takes one folder
        dlc = str(Path(outside[-1]).parent)
        _together(have, Path(dlc), say)
    return dlc, have.get(TITLE_UPDATE) or tu


def _under(path: str, folder: str) -> bool:
    """path lies in folder"""
    path, folder = os.path.abspath(path), os.path.abspath(folder)
    try:
        return path != folder and os.path.commonpath([path, folder]) == folder
    except ValueError:                                 # another drive
        return False


def _together(have: dict[str, str], place: Path, say: Callable[[str], None]) -> None:
    """every file of have into place, where the ones out of the packages are: linked, or copied to another drive"""
    for name, path in have.items():
        size = os.path.getsize(path)
        if _under(path, str(place)) or ((place / name).is_file() and (place / name).stat().st_size == size):
            continue
        part = place / (name + '.part')
        try:
            try:
                os.link(path, part)
            except OSError:
                if free_bytes(place) < size + MARGIN:
                    raise Problem(no_room([place], size)) from None
                shutil.copyfile(path, part)
            os.replace(part, place / name)
        except OSError as exc:
            if part.exists():
                part.unlink()
            raise Problem('%s could not be copied into %s: %s' % (path, place, exc)) from exc
        say('  %s -> %s' % (path, place))


# ------------------------------------------------------------------ command line
def main(argv: list[str] | None = None) -> int:
    """what is in the packages below a folder; with --out the files are taken out"""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('folder', nargs='?')
    ap.add_argument('--out', type=Path)
    ap.add_argument('--selftest', action='store_true')
    args = ap.parse_args(argv)
    if args.selftest:
        import tru_packages_selftest
        return tru_packages_selftest.run()
    if not args.folder:
        ap.error('a folder is needed')
    found = search([args.folder], REFERENCE, print)
    for source in found.bad:
        print(bad_text(source))
    if args.out and found.take:
        if free_bytes(args.out) < found.bytes() + MARGIN:
            print(no_room([args.out / FOLDER], found.bytes()))
            return 1
        args.out.mkdir(parents=True, exist_ok=True)
        try:
            take_out(found, args.out)
        except Problem as exc:
            print(exc)
            return 1
    for name, source in [] if args.out else sorted(found.take.items()):
        if source.member:
            print('%s: %d bytes, in %s (%s), only checked when it is taken out' % (name, source.files[name].size, source.label(), source.path))
            continue
        try:
            row = copy_out(source, name, None)
        except tru_stfs.Damaged as exc:
            print('%s in %s: %s' % (name, source.path, exc))
            found.bad.append(source)
            continue
        print('%s: %s, %d bytes, MD5 %s, from %s: %s' % (name, 'the known version' if row['known'] else 'ANOTHER VERSION',
                                                         row['size'], row['md5'], source.path, source.text()))
    return 0 if found.take and not found.bad else 1


if __name__ == '__main__':
    sys.exit(main())
