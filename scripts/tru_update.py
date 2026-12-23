#!/usr/bin/env python3
"""Is there something newer? Compares the installer's own version and the versions of the extras it ships with a small JSON file
(the feed) of the project's releases. Reads only: nothing is installed or replaced here, nothing about the player is sent.

  docs/data/installer_version.json   version of this installer, "feed" (https address of the feed, empty = not published yet) and
                                     "example" (a made-up feed, used while "feed" is empty and marked as sample data)
  docs/data/extras_manifest.json     the extras this installer ships (tools/extras_manifest.py writes it)
  the feed                           {"schema": "trudlc_update/1", "page": <release page>, "installer": {"version", "date"},
                                      "extras": {<id>: {"version"}}}

  python -I scripts/tru_update.py [--json]     ask now
  python -I scripts/tru_update.py --selftest   made-up feeds, no network
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
import urllib.request
from pathlib import Path
from typing import Callable

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import tru_find  # noqa: E402

DATA = HERE.parent / 'docs' / 'data'
SCHEMA = 'trudlc_update/1'
HOST = 'https://github.com/'
FEED_HOSTS = (HOST, 'https://raw.githubusercontent.com/')
TIMEOUT_S = 6
MAX_BYTES = 256 * 1024


class Problem(Exception):
    """the question cannot be answered (no network, no valid feed)"""


def number(text: object) -> tuple[int, ...]:
    """the version at the start of a text as numbers: '0.7.4 (sites)' -> (0, 7, 4); () without one"""
    found = re.match(r'v?(\d+(?:\.\d+)*)', str(text or ''))
    return tuple(int(part) for part in found.group(1).split('.')) if found else ()


def newer(there: object, here: object) -> bool:
    """is version there higher than here (0.9 = 0.9.0; a text without a version is never newer)"""
    one, two = number(there), number(here)
    size = max(len(one), len(two))
    return bool(one) and one + (0,) * (size - len(one)) > two + (0,) * (size - len(two))


def download(url: str) -> bytes:
    """the feed behind url, at most MAX_BYTES"""
    tru_find.guard_download(url)
    asked = urllib.request.Request(url, headers={'User-Agent': 'trudlc-installer'})
    with urllib.request.urlopen(asked, timeout=TIMEOUT_S) as answer:
        return answer.read(MAX_BYTES + 1)


def load(path: Path) -> dict:
    """a JSON object of the installer's own data"""
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise Problem('%s: %s' % (path.name, exc)) from exc
    if not isinstance(data, dict):
        raise Problem('%s: not a JSON object' % path.name)
    return data


def read_feed(raw: bytes) -> dict:
    """the checked feed: only what is used, every version a version, the page on github.com"""
    if len(raw) > MAX_BYTES:
        raise Problem('the feed is too large')
    try:
        data = json.loads(raw.decode('utf-8'))
    except ValueError as exc:
        raise Problem('the feed is not JSON (%s)' % exc) from exc
    if not isinstance(data, dict) or data.get('schema') != SCHEMA:
        raise Problem('the feed has another format')
    page = data.get('page')
    installer, extras = data.get('installer'), data.get('extras')
    version = installer.get('version') if isinstance(installer, dict) else None
    rows = {str(key): row.get('version') for key, row in extras.items() if isinstance(row, dict)} if isinstance(extras, dict) else {}
    return dict(page=page if isinstance(page, str) and page.startswith(HOST) else '', installer=clean(version),
                extras={key: clean(value) for key, value in rows.items() if clean(value)})


def clean(version: object) -> str:
    """the version as plain digits and dots, '' when it is none"""
    return '.'.join(str(part) for part in number(version))


def check(data: Path = DATA, get: Callable[[str], bytes] = download) -> dict:
    """dict(installer=the newer version or '', extras=[dict(id, title, have, new)], have, page, example=sample data)"""
    own, shipped = load(data / 'installer_version.json'), load(data / 'extras_manifest.json')
    feed, example = str(own.get('feed') or ''), False
    if feed:
        if not feed.startswith(FEED_HOSTS):
            raise Problem('the feed address is not on github.com')
        try:
            raw = get(feed)
        except OSError as exc:
            raise Problem('no answer (%s)' % exc) from exc
    else:
        example = True
        try:
            raw = (data / str(own.get('example'))).read_bytes()
        except OSError as exc:
            raise Problem('no feed yet') from exc
    there = read_feed(raw)
    extras = [dict(id=row['id'], title=row['title'], have=clean(row['version']), new=there['extras'][row['id']])
              for row in shipped.get('extras') or [] if newer(there['extras'].get(row['id']), row['version'])]
    return dict(installer=there['installer'] if newer(there['installer'], own.get('version')) else '',
                have=str(own.get('version')), extras=extras, page=there['page'], example=example)


def lines(found: dict) -> list[str]:
    """the answer as text"""
    head = 'installer %s: %s' % (found['have'], 'new version %s' % found['installer'] if found['installer'] else 'up to date')
    rows = [head] + ['extra %s: %s -> %s' % (row['id'], row['have'], row['new']) for row in found['extras']]
    return rows + (['(sample data: no feed is published yet)'] if found['example'] else ['page: %s' % (found['page'] or '-')])


# ------------------------------------------------------------------ self-test
@tru_find.locked_test
def selftest() -> int:
    """versions, a newer feed, the same one, sample data, broken / foreign / large feeds, no network, the shipped files"""
    fails: list[str] = []

    def ok(good: object, what: str) -> None:
        """one check"""
        if not good:
            fails.append(what)
            print('FAIL', what)

    def problem(call: Callable[[], object]) -> str:
        """the text of the Problem call raises, '' without one"""
        try:
            call()
        except Problem as exc:
            return str(exc)
        return ''
    ok(newer('0.10', '0.9.3') and newer('v1.0', '0.9') and not newer('0.9.0', '0.9') and not newer('', '0.9') and
       not newer('soon', '0.1') and newer('0.7.5', '0.7.4 (sites)'), 'versions compared as numbers')
    good = dict(schema=SCHEMA, page=HOST + 'a/b/releases', installer=dict(version='1.2.0'),
                extras=dict(one=dict(version='2.0'), two=dict(version='1.0'), other=dict(version='9')))
    with tempfile.TemporaryDirectory(prefix='trudlc_update_') as name:
        data = Path(name)

        def write(own: dict) -> None:
            """the installer's own files"""
            (data / 'installer_version.json').write_text(json.dumps(own), encoding='utf-8')
        extras = [dict(id='one', title='One', version='1.9 (x)'), dict(id='two', title='Two', version='1.0')]
        (data / 'extras_manifest.json').write_text(json.dumps(dict(extras=extras)), encoding='utf-8')
        feed = 'https://github.com/a/b/releases/latest/download/update.json'
        write(dict(version='1.1.9', feed=feed))
        found = check(data, lambda url: json.dumps(good).encode())
        ok(found['installer'] == '1.2.0' and [r['id'] for r in found['extras']] == ['one'] and found['page'] == good['page'] and
           not found['example'], 'newer installer and one extra: %s' % found)
        write(dict(version='1.2', feed=feed))
        ok(check(data, lambda url: json.dumps(good).encode())['installer'] == '', 'the same version: nothing new')
        ok(check(data, lambda url: json.dumps(dict(good, page='https://example.org/x')).encode())['page'] == '',
           'a page on another host is left out')
        ok('another format' in problem(lambda: check(data, lambda url: b'{}')) and 'not JSON' in problem(
            lambda: check(data, lambda url: b'<html>')) and 'too large' in problem(lambda: check(data, lambda url: b' ' * (MAX_BYTES + 1))),
           'broken, foreign and large feeds')

        def no_network(url: str) -> bytes:
            """a failed question"""
            raise OSError('no network')
        ok('no network' in problem(lambda: check(data, no_network)), 'no network: said, no crash')
        write(dict(version='1.0', feed='https://example.org/update.json'))
        ok('not on github.com' in problem(lambda: check(data, no_network)), 'a feed on another host is not asked')
        write(dict(version='1.0', feed='', example='sample.json'))
        ok('no feed yet' in problem(lambda: check(data, no_network)), 'neither feed nor sample')
        (data / 'sample.json').write_text(json.dumps(good), encoding='utf-8')
        ok(check(data, no_network)['example'], 'no feed: the sample data, marked, no network')
    ok(check(get=lambda url: json.dumps(good).encode())['have'], 'the shipped files can be read')
    print('tru_update selftest: %s' % ('FAIL' if fails else 'pass'))
    return 1 if fails else 0


def main(argv: list[str]) -> int:
    """command line"""
    if '--selftest' in argv:
        return selftest()
    try:
        found = check()
    except Problem as exc:
        print('update check: %s' % exc)
        return 1
    print(json.dumps(found) if '--json' in argv else '\n'.join(lines(found)))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
