#!/usr/bin/env python3
"""docs/data/extras_manifest.json: one list of every extra this installer ships, made from extras/<id>/extra.json (the source;
never edit the list by hand). The update check compares it with the feed of the releases.

  python -I tools/extras_manifest.py            write the list
  python -I tools/extras_manifest.py --check    exit 1 when it is not up to date
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / 'docs' / 'data' / 'extras_manifest.json'
KEEP = ('id', 'name', 'title', 'description', 'version', 'category', 'license', 'files')


def row(data: dict) -> dict:
    """what the list says about one extra"""
    source = data['source']
    texts = {key: value for key, value in sorted(data.items()) if key.startswith(('title_', 'description_'))}
    return dict({key: data[key] for key in KEEP if key in data}, **texts, kind=data.get('kind', 'plugin'),
                default=data.get('default', 'off'), needs_modloader=data.get('kind', 'plugin') == 'plugin',
                authors=[author['name'] for author in data.get('authors') or []], repo=source['repo'], commit=source['commit'],
                asset=source.get('asset'), released=bool(source.get('asset')))


def text() -> str:
    """the list as it has to be"""
    found = [json.loads(path.read_text(encoding='utf-8')) for path in sorted((REPO / 'extras').glob('*/extra.json'))]
    return json.dumps(dict(schema='trudlc_extras/1', extras=[row(data) for data in found]), indent=1, ensure_ascii=False) + '\n'


def main(argv: list[str]) -> int:
    """write, or only compare"""
    wanted = text()
    if '--check' in argv:
        same = OUT.is_file() and OUT.read_text(encoding='utf-8') == wanted
        print('extras_manifest.json: %s' % ('up to date' if same else 'out of date, run tools/extras_manifest.py'))
        return 0 if same else 1
    OUT.write_bytes(wanted.replace('\n', '\r\n').encode('utf-8'))
    print('%d extras -> %s' % (len(json.loads(wanted)['extras']), OUT.relative_to(REPO).as_posix()))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
