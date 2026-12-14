"""Fold the changelog fragments changelog.d/<build>.md into CHANGELOG.md (newest first) and remove them.

A pull request adds its entry as changelog.d/<build>.md (format in changelog.d/README.md) and never edits CHANGELOG.md,
so two open pull requests do not conflict on its top lines. At a merge or a release this tool puts the fragments above
the newest entry of CHANGELOG.md: the highest B number first (the number in the file name, B<number>_<name>.md); a
fragment without a B number in its name (for example a release candidate) goes above the numbered ones, in name order.
The entries already in CHANGELOG.md are not touched.

  python -I tools/changelog_assemble.py            fold: write CHANGELOG.md, then delete the folded fragments
  python -I tools/changelog_assemble.py --check    only show the order and the text that would be inserted (exit 1 on a bad fragment)
  python -I tools/changelog_assemble.py --selftest the rules on made-up fragments in a temporary folder
Options: --repo DIR (default: this checkout), --changelog FILE, --dir DIR.
"""
import sys, os, re, glob, argparse, tempfile

HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(HERE)
SKIP = {'readme.md'}


def number(path):
    m = re.match(r'B(\d+)(?:_|\.md$)', os.path.basename(path))
    return int(m.group(1)) if m else None


def fragments(d):
    """the fragment files in the order they go into CHANGELOG.md"""
    paths = [p for p in glob.glob(os.path.join(d, '*.md')) if os.path.basename(p).lower() not in SKIP]
    unnumbered = sorted((p for p in paths if number(p) is None), key=lambda p: os.path.basename(p).lower())
    numbered = sorted((p for p in paths if number(p) is not None), key=lambda p: (-number(p), os.path.basename(p).lower()))
    return unnumbered + numbered


def read_fragment(p):
    """the fragment's lines without leading / trailing blank lines; refused when it is not one or more '## ' entries"""
    with open(p, encoding='utf-8-sig') as f: lines = [x.rstrip() for x in f.read().splitlines()]
    while lines and not lines[0]: lines.pop(0)
    while lines and not lines[-1]: lines.pop()
    if not lines: return None, 'empty'
    if not lines[0].startswith('## '): return None, 'the first line must be a "## " heading (got %r)' % lines[0][:60]
    top = [x for x in lines if x.startswith('# ')]
    if top: return None, 'a "# " heading belongs to CHANGELOG.md only (%r)' % top[0][:60]
    return lines, None


def assemble(changelog, d, check=False, out=print):
    paths = fragments(d)
    if not paths:
        out('changelog_assemble: no fragments in %s, nothing to do' % d); return 0
    blocks, bad = [], 0
    for p in paths:
        lines, err = read_fragment(p)
        if err:
            out('BAD  %s: %s' % (os.path.basename(p), err)); bad += 1; continue
        out('ok   %s  %s' % (os.path.basename(p), lines[0]))
        blocks.append(lines)
    if bad:
        out('changelog_assemble: %d bad fragment(s), nothing written' % bad); return 1
    with open(changelog, encoding='utf-8', newline='') as f: text = f.read()
    nl = '\r\n' if '\r\n' in text else '\n'
    lines = text.split(nl)
    first = next((i for i, x in enumerate(lines) if x.startswith('## ')), None)
    if first is None:
        out('changelog_assemble: %s has no "## " entry to insert above' % changelog); return 1
    new = []
    for b in blocks: new += b + ['']
    if check:
        out('changelog_assemble --check: %d fragment(s) would go above line %d (%s):' % (len(blocks), first + 1, lines[first]))
        for x in new: out('    ' + x)
        return 0
    with open(changelog, 'w', encoding='utf-8', newline='') as f: f.write(nl.join(lines[:first] + new + lines[first:]))
    for p in paths: os.remove(p)
    out('changelog_assemble: %d fragment(s) folded into %s and removed' % (len(blocks), changelog))
    return 0


def selftest():
    head = ['# Changelog', '', 'Intro.', '']
    old = ['## B300_old - Dec 2026', '', '| Build | Change | Status |', '|---|---|---|', '| B300_old | x | y |', '']
    frag = lambda n: '## %s - Dec 2026\n\n| Build | Change | Status |\n|---|---|---|\n| %s | c | s |\n' % (n, n)
    cases = []
    with tempfile.TemporaryDirectory() as t:
        def setup(files, nl='\n'):
            d = os.path.join(t, 'changelog.d'); c = os.path.join(t, 'CHANGELOG.md')
            for p in glob.glob(os.path.join(d, '*')): os.remove(p)
            os.makedirs(d, exist_ok=True)
            with open(c, 'w', encoding='utf-8', newline='') as f: f.write(nl.join(head + old))
            for name, body in files.items():
                with open(os.path.join(d, name), 'w', encoding='utf-8', newline='') as f: f.write(body)
            return c, d
        def run(c, d, check=False):
            log = []; rc = assemble(c, d, check, log.append)
            with open(c, encoding='utf-8', newline='') as f: return rc, f.read(), log, sorted(os.listdir(d))
        def heads(text):
            return [x for x in text.splitlines() if x.startswith('## ')]

        c, d = setup({'B310_b.md': frag('B310_b'), 'B302_a.md': frag('B302_a'), 'RC2.md': frag('RC2'), 'README.md': 'format'})
        rc, text, log, left = run(c, d)
        cases.append(('order: unnumbered, then highest number', rc == 0 and heads(text) ==
                      ['## RC2 - Dec 2026', '## B310_b - Dec 2026', '## B302_a - Dec 2026', '## B300_old - Dec 2026']))
        cases.append(('fragments removed, README kept', left == ['README.md']))
        cases.append(('old entries and intro unchanged', text.endswith('\n'.join(old)) and text.startswith('\n'.join(head))))
        cases.append(('blank line between entries', '| B310_b | c | s |\n\n## B302_a' in text and '| B302_a | c | s |\n\n## B300_old' in text))

        c, d = setup({'B310_b.md': frag('B310_b')}, nl='\r\n')
        rc, text, log, left = run(c, d)
        cases.append(('CRLF changelog stays CRLF', rc == 0 and '\n' not in text.replace('\r\n', '')))

        c, d = setup({'B310_b.md': frag('B310_b')})
        rc, text, log, left = run(c, d, check=True)
        cases.append(('--check writes nothing', rc == 0 and text == '\n'.join(head + old) and left == ['B310_b.md']))

        c, d = setup({'B310_b.md': frag('B310_b'), 'B311_c.md': 'no heading\n'})
        rc, text, log, left = run(c, d)
        cases.append(('bad fragment: exit 1, nothing written', rc == 1 and text == '\n'.join(head + old) and len(left) == 2))

        c, d = setup({'B311_c.md': '# Changelog\n\n## B311_c\n'})
        rc, text, log, left = run(c, d)
        cases.append(('top-level heading refused', rc == 1 and len(left) == 1))

        c, d = setup({})
        rc, text, log, left = run(c, d)
        cases.append(('no fragments: nothing to do', rc == 0 and text == '\n'.join(head + old)))
    bad = 0
    for name, ok in cases:
        bad += not ok; print('%s  %s' % ('ok ' if ok else 'BAD', name))
    print('selftest: %d cases, %d bad' % (len(cases), bad))
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--check', action='store_true'); ap.add_argument('--selftest', action='store_true')
    ap.add_argument('--repo', default=REPO); ap.add_argument('--changelog'); ap.add_argument('--dir')
    a = ap.parse_args()
    if a.selftest: return selftest()
    return assemble(a.changelog or os.path.join(a.repo, 'CHANGELOG.md'), a.dir or os.path.join(a.repo, 'changelog.d'), a.check)


if __name__ == '__main__':
    sys.exit(main())
