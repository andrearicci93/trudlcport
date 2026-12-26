#!/usr/bin/env python3
"""exe_patches.py - catalogue of every patch site of the PC tru.exe: check an exe, diff two, list the catalogue.

The catalogue is docs/data/exe_patches.json (human view: docs/EXE_PATCHES.md). One entry per patch (upstream chain
stage, title-update translation, crash guard, own fix), each with one or more sites:
  va        virtual address (header bytes: image base + file offset)
  len       bytes at the site
  file_off  file offset of the site in the patched layout (sections added by a patch are appended to the file)
  orig      expected original bytes (hex), or orig_md5 for long sites; kind "section" = absent in the original
  patched   patched bytes (hex), or patched_md5 for long sites (compared by md5)
Entries may name `requires` (other entries that must be in the same exe) and `conflicts` (alternatives; `check`
reports the unused side as `replaced`).
A section site (kind "section") holds the md5 of the section as its entry writes it; a later entry may write inside that
section with its own hex sites: `check` reverts those sites to their `orig` bytes (only where they read as patched)
before it compares the section md5.
Every entry names `needed_for` (base game / DLC 1 / DLC 2 / DLCs / tool / unknown) with `needed_for_evidence`;
`list` counts them and refuses (exit 1) a catalogue with a missing or unknown value. Top-level `candidates`: TU
functions without evidence, not patched (listed only).
`takes_over` (list of entry ids): a later entry rewrites header fields of an earlier entry at the same va / len (one more
new section grows NumberOfSections / SizeOfImage again); `check` reads the earlier site as patched while the later twin is
patched, and the later twin as original while it holds the earlier entry's original bytes. The same for a section site
(a later stage adds code to an earlier stage's section): the later twin reads as original while the section is the
earlier entry's patched one.

Commands (from the repository root):
  python -I tools/exe_patches.py check EXE [--json OUT] [--catalog CAT]
      every entry: original / patched / mixed / unknown (other bytes), then a summary and the matching profile.
      Exit 0 = every entry is in a known state (original or patched), 1 = at least one mixed / unknown.
  python -I tools/exe_patches.py diff OLD_EXE NEW_EXE [--gap N] [--json OUT]
      changed ranges (gap <= N merged, default 8) and new sections; per range the catalogue entry (ID) or "new".
  python -I tools/exe_patches.py list [--catalog CAT]          entries, profiles, Needed for / origin counts,
                                                                candidates; exit 1 = an entry without a valid Needed for
  python -I tools/exe_patches.py --selftest                     synthetic PE + catalogue, no game data; exit 0 = pass
The tool only reads exes; it never writes one. Only addresses, lengths, md5 values and states are printed - never
game bytes.
"upstream" in IDs and texts = this repository's exe chain (work/ws/exe_chain/CATENA.md, tools/chain.py).
"""
import argparse
import hashlib
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
DEFAULT_CATALOG = os.path.join(REPO, 'docs', 'data', 'exe_patches.json')
LONG_ORIG = 64        # original bytes longer than this are kept as md5 only (game code)
LONG_PATCHED = 256    # patched bytes longer than this are kept as md5 only (compared by md5)
NEEDED_FOR = ('base game', 'DLC 1', 'DLC 2', 'DLCs', 'tool', 'unknown')


def md5(data):
    return hashlib.md5(data).hexdigest()


# ---------------------------------------------------------------- PE layout

class Pe:
    """Section table of a 32-bit PE image held in memory."""

    def __init__(self, data):
        self.data = data
        if data[:2] != b'MZ':
            raise ValueError('not a PE file (no MZ)')
        self.pe = struct.unpack_from('<I', data, 0x3c)[0]
        if data[self.pe:self.pe + 4] != b'PE\0\0':
            raise ValueError('not a PE file (no PE signature)')
        nsec = struct.unpack_from('<H', data, self.pe + 6)[0]
        opt = struct.unpack_from('<H', data, self.pe + 20)[0]
        self.base = struct.unpack_from('<I', data, self.pe + 0x34)[0]
        self.headers = struct.unpack_from('<I', data, self.pe + 0x54)[0]
        self.sections = []
        for index in range(nsec):
            entry = self.pe + 24 + opt + 40 * index
            name = data[entry:entry + 8].rstrip(b'\0').decode('latin-1')
            vsize, rva, rsize, rptr = struct.unpack_from('<IIII', data, entry + 8)
            self.sections.append((name, self.base + rva, vsize, rptr, rsize))

    def va2off(self, va):
        """file offset of va, or None when va has no file bytes (absent section / bss)"""
        if self.base <= va < self.base + self.headers:
            return va - self.base
        for _, sva, _, rptr, rsize in self.sections:
            if sva <= va < sva + rsize:
                return rptr + va - sva
        return None

    def off2va(self, off):
        if off < self.headers:
            return self.base + off
        for _, sva, _, rptr, rsize in self.sections:
            if rptr <= off < rptr + rsize:
                return sva + off - rptr
        return None

    def section_of(self, va):
        for name, sva, vsize, _, rsize in self.sections:
            if sva <= va < sva + max(vsize, rsize):
                return name
        return 'header' if self.base <= va < self.base + self.headers else '?'

    def read(self, va, length):
        off = self.va2off(va)
        if off is None or self.va2off(va + length - 1) != off + length - 1:
            return None
        return bytes(self.data[off:off + length])


# ---------------------------------------------------------------- catalogue

def load_catalog(path):
    with open(path, 'r', encoding='utf-8') as handle:
        cat = json.load(handle)
    for entry in cat['patches']:
        for site in entry['sites']:
            site['va_int'] = int(site['va'], 16)
    return cat


def entry_map(cat):
    return {entry['id']: entry for entry in cat['patches']}


def chain_key(cat, name):
    """sort key of the profiles in chain order: the newest entry (highest `order`), then the number of entries. The
    number alone does not do: a stage can take entries out (`nodiag`)."""
    order = {entry['id']: entry['order'] for entry in cat['patches']}
    ids = cat['profiles'][name]['ids']
    return max((order[ident] for ident in ids), default=0), len(ids), name


def matches(have, hexval, md5val):
    if have is None:
        return False
    if hexval is not None:
        return have == bytes.fromhex(hexval)
    if md5val is not None:
        return md5(have) == md5val
    return False


def site_state(pe, site, cat=None):
    """original / patched / unknown for one site in the exe"""
    if site.get('kind') == 'section':
        have = pe.read(site['va_int'], site['len'])
        if have is None:
            return 'original'
        if not matches(have, site.get('patched'), site.get('patched_md5')) and cat is not None:
            have = section_without_later(pe, cat, site, have)
        return 'patched' if matches(have, site.get('patched'), site.get('patched_md5')) else 'unknown'
    have = pe.read(site['va_int'], site['len'])
    if have is None:
        return 'original'     # the site lies in a section this exe does not have (yet)
    if matches(have, site.get('patched'), site.get('patched_md5')):
        return 'patched'
    if matches(have, site.get('orig'), site.get('orig_md5')):
        return 'original'
    return 'unknown'


def section_without_later(pe, cat, section, have):
    """section bytes with every patched hex site of another entry inside it put back to its orig bytes"""
    lo, hi = section['va_int'], section['va_int'] + section['len']
    out = bytearray(have)
    for entry in cat['patches']:
        for site in entry['sites']:
            if site is section or site.get('kind') == 'section' or site.get('orig') is None:
                continue
            if lo <= site['va_int'] and site['va_int'] + site['len'] <= hi and site_state(pe, site) == 'patched':
                start = site['va_int'] - lo
                out[start:start + site['len']] = bytes.fromhex(site['orig'])
    return bytes(out)


def entry_state(pe, entry, cat=None):
    states = [site_state(pe, site, cat) for site in entry['sites']]
    if not states:
        return 'original', states
    if 'unknown' in states:
        return 'unknown', states
    if all(state == 'patched' for state in states):
        return 'patched', states
    if all(state == 'original' for state in states):
        return 'original', states
    return 'mixed', states


def check_exe(cat, data):
    pe = Pe(data)
    rows = []
    for entry in cat['patches']:
        state, states = entry_state(pe, entry, cat)
        rows.append({'id': entry['id'], 'state': state, 'sites': len(states),
                     'sites_patched': states.count('patched'), 'sites_unknown': states.count('unknown')})
    mark_replaced(cat, rows)
    mark_taken_over(cat, pe, rows)
    mark_replaced(cat, rows)                 # again: an alternative may only now read as patched
    patched = sorted(row['id'] for row in rows if row['state'] == 'patched')
    profile = None
    for name, prof in cat.get('profiles', {}).items():
        if sorted(prof['ids']) == patched:
            profile = name
    return rows, profile


def mark_replaced(cat, rows):
    """an entry whose site is overwritten by a patched alternative (conflicts) is 'replaced', a known state"""
    entries = entry_map(cat)
    state = {row['id']: row['state'] for row in rows}
    for row in rows:
        if row['state'] not in ('unknown', 'mixed'):
            continue
        winners = [other for other in entries[row['id']].get('conflicts', []) if state.get(other) == 'patched']
        if winners:
            row['state'] = 'replaced'
            row['by'] = winners


def mark_taken_over(cat, pe, rows):
    """`takes_over`: a later entry rewrites header fields of an earlier one at the same va / len (one more new section
    moves NumberOfSections / SizeOfImage again). Such a site of the earlier entry reads as patched while the later
    entry's twin site reads as patched; the later entry's twin site reads as original while it holds the earlier
    entry's original bytes (an exe from before both). A row is re-judged only when every one of its unknown sites is
    such a twin site; the state of every other site stays as check_exe counted it."""
    entries = entry_map(cat)
    for row in rows:
        if row['state'] != 'unknown':
            continue
        twins = [site for site in entries[row['id']]['sites'] if site_state(pe, site, cat) == 'unknown']
        resolved = [taken_over_state(pe, entries, row['id'], site) for site in twins]
        if len(twins) != row['sites_unknown'] or None in resolved:
            continue
        patched = row['sites_patched'] + resolved.count('patched')
        row['sites_patched'], row['sites_unknown'] = patched, 0
        row['state'] = 'patched' if patched == row['sites'] else 'original' if patched == 0 else 'mixed'


def taken_over_state(pe, entries, ident, site):
    """patched / original for an unknown site rewritten by a takes_over pair, else None. A header site of the later
    entry is original while it holds the earlier entry's original bytes; a section site (the later entry adds code to
    the earlier entry's section) is original while the section is the earlier entry's patched one."""
    for other in entries.values():
        if ident in other.get('takes_over', []) and twin_state(pe, other, site) == 'patched':
            return 'patched'
    before = 'patched' if site.get('kind') == 'section' else 'original'
    for earlier in entries[ident].get('takes_over', []):
        if earlier in entries and twin_state(pe, entries[earlier], site) == before:
            return 'original'
    return None


def twin_state(pe, entry, site):
    """state of the site of `entry` at the same va and len as `site`, or None"""
    for twin in entry['sites']:
        if twin['va_int'] == site['va_int'] and twin['len'] == site['len']:
            return site_state(pe, twin)
    return None


def selftest_takes_over(base, table, expect):
    """self-test only: a later entry adds one more section and grows the section count of `newsec` again"""
    cat, section = synth_catalog(base, table)
    sec2 = bytes(reversed(section))
    table2 = bytearray(40)
    table2[0:8] = b'.new2\0\0\0'
    struct.pack_into('<IIII', table2, 8, 0x200, 0x4000, 0x200, 0x1800)
    cat['patches'].append(site_entry('grow', 6, [
        {'va': '0x%x' % (0x400000 + 0x86), 'len': 2, 'file_off': '0x86', 'orig': '0300', 'patched': '0400'},
        {'va': '0x%x' % (0x400000 + table + 120), 'len': 40, 'file_off': '0x%x' % (table + 120), 'orig': '00' * 40,
         'patched': bytes(table2).hex()},
        {'va': '0x404000', 'len': 0x200, 'file_off': '0x1800', 'kind': 'section', 'patched_md5': md5(sec2)}],
        requires=['newsec']))
    cat['patches'][-1]['takes_over'] = ['newsec']
    cat['profiles']['grow'] = {'ids': ['laa', 'hook', 'inplace', 'newsec', 'grow']}
    prepare(cat)
    payload = bytearray(base) + bytearray(0x400)
    payload[0x1600:0x1800] = section
    payload[0x1800:0x1a00] = sec2
    out = selftest_patch(cat, base, cat['profiles']['grow']['ids'], bytes(payload))
    rows, profile = check_exe(cat, out)
    states = {r['id']: r['state'] for r in rows}
    expect('takes_over: one more section -> newsec and grow patched, profile grow',
           states['newsec'] == 'patched' and states['grow'] == 'patched' and profile == 'grow' and not unknown_rows(rows))
    rows_p, _ = check_exe(cat, base)
    expect('takes_over: plain exe -> grow original (its count site holds the original of newsec)',
           {r['id']: r['state'] for r in rows_p}['grow'] == 'original')
    rows_a, prof_a = check_exe(cat, selftest_patch(cat, base, cat['profiles']['all']['ids'], bytes(payload)))
    expect('takes_over: exe without grow -> profile all, grow original',
           prof_a == 'all' and {r['id']: r['state'] for r in rows_a}['grow'] == 'original')
    alt = json.loads(json.dumps(cat))        # an unselected alternative of newsec, which only reads as patched through grow
    alt['patches'].append(site_entry('altsec', 9, [{'va': '0x%x' % (0x400000 + 0x86), 'len': 2, 'file_off': '0x86', 'orig': '0200',
                                                    'patched': '0900'}]))
    alt['patches'][-1]['conflicts'] = ['newsec']
    prepare(alt)
    rows_alt, _ = check_exe(alt, out)
    expect('takes_over: an alternative of the entry taken over reads as replaced',
           {r['id']: r['state'] for r in rows_alt}['altsec'] == 'replaced')
    odd = bytearray(out)
    odd[0x86] = 0x05
    expect('takes_over: a count no entry writes still reads as unknown',
           {r['id']: r['state'] for r in check_exe(cat, bytes(odd))[0]}['newsec'] == 'unknown')
    selftest_takes_over_section(cat, base, payload, out, expect)


def selftest_takes_over_section(cat, base, payload, grown, expect):
    """self-test only: a still later entry adds code to the section of `grow` (same va / len, other md5)"""
    sec3 = bytearray(payload[0x1800:0x1a00])
    sec3[0x100] ^= 0xff
    cat['patches'].append(site_entry('more', 7, [
        {'va': '0x404000', 'len': 0x200, 'file_off': '0x1800', 'kind': 'section', 'patched_md5': md5(bytes(sec3))}],
        requires=['grow']))
    cat['patches'][-1]['takes_over'] = ['grow']
    cat['profiles']['more'] = {'ids': cat['profiles']['grow']['ids'] + ['more']}
    prepare(cat)
    payload3 = bytearray(payload)
    payload3[0x1800:0x1a00] = sec3
    rows, profile = check_exe(cat, selftest_patch(cat, base, cat['profiles']['more']['ids'], bytes(payload3)))
    states = {r['id']: r['state'] for r in rows}
    expect('takes_over section: code added to the section -> grow and more patched, profile more',
           states['grow'] == 'patched' and states['more'] == 'patched' and profile == 'more' and not unknown_rows(rows))
    rows_g, prof_g = check_exe(cat, grown)
    expect('takes_over section: exe with grow only -> more original, profile grow',
           {r['id']: r['state'] for r in rows_g}['more'] == 'original' and prof_g == 'grow' and not unknown_rows(rows_g))
    odd = bytearray(payload3)
    odd[0x1900] ^= 0x55
    rows_o, _ = check_exe(cat, selftest_patch(cat, base, cat['profiles']['more']['ids'], bytes(odd)))
    expect('takes_over section: a section no entry writes still reads as unknown',
           {r['id']: r['state'] for r in rows_o}['grow'] == 'unknown')


def unknown_rows(rows):
    return [row['id'] for row in rows if row['state'] in ('mixed', 'unknown')]


def print_check(path, data, rows, profile):
    print('exe %s  md5 %s  %d bytes' % (os.path.basename(path), md5(data), len(data)))
    for row in rows:
        extra = ''
        if row['state'] in ('mixed', 'unknown'):
            extra = '  (%d / %d sites patched, %d other bytes)' % (row['sites_patched'], row['sites'], row['sites_unknown'])
        if row['state'] == 'replaced':
            extra = '  (by %s)' % ', '.join(row['by'])
        print('  %-9s %-22s %d site(s)%s' % (row['state'], row['id'], row['sites'], extra))
    count = {}
    for row in rows:
        count[row['state']] = count.get(row['state'], 0) + 1
    print('entries %d: %s' % (len(rows), ', '.join('%s %d' % (k, count[k]) for k in sorted(count))))
    print('profile: %s' % (profile or 'none (no catalogue profile has exactly these patched entries)'))


# ---------------------------------------------------------------- diff

def changed_ranges(old, new, gap):
    """[(kind, va, length, section)] - byte ranges that differ at the same VA, and sections only in NEW"""
    pe_old, pe_new = Pe(old), Pe(new)
    ranges = diff_span(pe_old, pe_new, pe_new.base, 0, 0, min(pe_old.headers, pe_new.headers, len(old), len(new)))
    old_secs = {sva: (rptr, rsize) for _, sva, _, rptr, rsize in pe_old.sections}
    for name, sva, _, rptr, rsize in pe_new.sections:
        if sva not in old_secs:
            if rsize:     # a section without bytes in the file only shows in the header, which is compared above
                ranges.append(('section', sva, rsize, name))
            continue
        optr, osize = old_secs[sva]
        ranges.extend(diff_span(pe_old, pe_new, sva, optr, rptr, min(rsize, osize)))
    return merge(ranges, gap)


def diff_span(pe_old, pe_new, va, off_old, off_new, length):
    out = []
    block = 4096
    for start in range(0, length, block):
        a = pe_old.data[off_old + start:off_old + min(start + block, length)]
        b = pe_new.data[off_new + start:off_new + min(start + block, length)]
        if a == b:
            continue
        for index in range(len(a)):
            if a[index] != b[index]:
                out.append(('bytes', va + start + index, 1, pe_new.section_of(va + start + index)))
    return out


def merge(ranges, gap):
    ranges = sorted(ranges, key=lambda r: r[1])
    merged = []
    for kind, va, length, sec in ranges:
        if merged and kind == 'bytes' and merged[-1][0] == 'bytes' and merged[-1][3] == sec \
                and va <= merged[-1][1] + merged[-1][2] + gap:
            last = merged[-1]
            merged[-1] = (last[0], last[1], max(last[1] + last[2], va + length) - last[1], sec)
            continue
        merged.append((kind, va, length, sec))
    return merged


def owners(cat, va, length):
    hits = []
    for entry in cat['patches']:
        for site in entry['sites']:
            if site['va_int'] < va + length and va < site['va_int'] + site['len']:
                hits.append(entry['id'])
                break
    return hits


def covered(cat, va, length):
    spans = [(s['va_int'], s['va_int'] + s['len']) for e in cat['patches'] for s in e['sites']]
    return all(any(lo <= addr < hi for lo, hi in spans) for addr in range(va, va + length))


def range_status(cat, ids, exact, va, length):
    """catalogued when every changed byte (gap 0) inside the merged range lies in a catalogue site"""
    if not ids:
        return 'new (candidate)'
    inner = [(v, n) for _, v, n, _ in exact if va <= v < va + length]
    return 'catalogued' if all(covered(cat, v, n) for v, n in inner) else 'partly catalogued'


def run_diff(args, cat):
    old, new = open(args.old, 'rb').read(), open(args.new, 'rb').read()
    ranges = changed_ranges(old, new, args.gap)
    exact = changed_ranges(old, new, 0)
    print('old %s md5 %s; new %s md5 %s' % (os.path.basename(args.old), md5(old), os.path.basename(args.new), md5(new)))
    rows = []
    for kind, va, length, sec in ranges:
        ids = owners(cat, va, length)
        status = range_status(cat, ids, exact, va, length)
        rows.append({'kind': kind, 'va': '0x%x' % va, 'len': length, 'section': sec, 'ids': ids, 'status': status})
        print('  %-7s 0x%08x %6d %-8s %-18s %s' % (kind, va, length, sec, status, ','.join(ids)))
    new_count = sum(1 for row in rows if row['status'] != 'catalogued')
    print('ranges %d (gap %d): catalogued %d, new or partly %d' % (len(rows), args.gap, len(rows) - new_count, new_count))
    if args.json:
        write_json(args.json, {'old_md5': md5(old), 'new_md5': md5(new), 'gap': args.gap, 'ranges': rows})
    return 0


# ---------------------------------------------------------------- misc

def write_json(path, obj):
    with open(path, 'w', encoding='utf-8', newline='\n') as handle:
        json.dump(obj, handle, indent=1)
        handle.write('\n')


def run_check(args, cat):
    data = open(args.exe, 'rb').read()
    rows, profile = check_exe(cat, data)
    print_check(args.exe, data, rows, profile)
    if args.json:
        write_json(args.json, {'exe_md5': md5(data), 'profile': profile, 'entries': rows})
    return 1 if unknown_rows(rows) else 0


def needed_for_problems(cat):
    """entries without a valid needed_for value or without evidence"""
    bad = []
    for entry in cat['patches']:
        if entry.get('needed_for') not in NEEDED_FOR:
            bad.append('%s: needed_for %r' % (entry['id'], entry.get('needed_for')))
            continue
        if not str(entry.get('needed_for_evidence', '')).strip():
            bad.append('%s: no needed_for_evidence' % entry['id'])
    return bad


def tally(cat, key):
    count = {}
    for entry in cat['patches']:
        count[entry.get(key, '-')] = count.get(entry.get(key, '-'), 0) + 1
    return ', '.join('%s %d' % (name, count[name]) for name in sorted(count))


def run_list(cat):
    for entry in cat['patches']:
        print('%-22s %-9s %-10s %-10s %2d site(s)  %s' % (entry['id'], entry['origin'], entry.get('fixed_since', '-'),
                                                          entry.get('needed_for', '-'), len(entry['sites']), entry['title']))
    for name, prof in cat.get('profiles', {}).items():
        print('profile %-14s %3d entries  md5 %s' % (name, len(prof['ids']), prof.get('md5') or '-'))
    print('needed for: %s' % tally(cat, 'needed_for'))
    print('origin: %s' % tally(cat, 'origin'))
    for cand in cat.get('candidates', []):
        print('candidate TU %s / PC %s: %s (%s)' % (cand['tu'], cand['pc'], cand['needed_for'], cand['state']))
    bad = needed_for_problems(cat)
    for text in bad:
        print('NEEDED FOR %s' % text)
    return 1 if bad else 0


# ---------------------------------------------------------------- self-test (synthetic data only)

def synth_pe():
    """PE with .text (0x1000 @ 0x400) and .data (0x200 @ 0x1400); image base 0x400000"""
    data = bytearray(0x1600)
    data[0:2] = b'MZ'
    struct.pack_into('<I', data, 0x3c, 0x80)
    data[0x80:0x84] = b'PE\0\0'
    struct.pack_into('<HH', data, 0x84, 0x14c, 2)
    struct.pack_into('<H', data, 0x94, 0xe0)
    struct.pack_into('<H', data, 0x96, 0x103)
    struct.pack_into('<I', data, 0x80 + 0x34, 0x400000)
    struct.pack_into('<I', data, 0x80 + 0x54, 0x400)
    table = 0x80 + 24 + 0xe0
    data[table:table + 8] = b'.text\0\0\0'
    struct.pack_into('<IIII', data, table + 8, 0x1000, 0x1000, 0x1000, 0x400)
    data[table + 40:table + 48] = b'.data\0\0\0'
    struct.pack_into('<IIII', data, table + 48, 0x200, 0x2000, 0x200, 0x1400)
    for index in range(0x400, 0x1400):
        data[index] = (index * 7 + 3) & 0xff
    return bytes(data), table


def synth_catalog(base, table):
    pe = Pe(base)
    code = pe.read(0x401010, 6)
    long_code = pe.read(0x401100, 80)
    new_table = bytearray(40)
    new_table[0:8] = b'.new\0\0\0\0'
    struct.pack_into('<IIII', new_table, 8, 0x100, 0x3000, 0x200, 0x1600)
    section = bytes(range(256)) * 2
    return {'base': {'steamless_md5': md5(base)},
            'patches': [
                site_entry('laa', 1, [{'va': '0x%x' % (0x400000 + 0x96), 'len': 2, 'file_off': '0x96',
                                       'orig': '0301', 'patched': '2301'}]),
                site_entry('hook', 2, [{'va': '0x401010', 'len': 6, 'file_off': '0x410', 'orig': code.hex(),
                                        'patched': 'e9eb0f000090'}], requires=['newsec']),
                site_entry('inplace', 3, [{'va': '0x401100', 'len': 80, 'file_off': '0x500', 'orig_md5': md5(long_code),
                                           'patched': ('90' * 80)}], conflicts=['inplace2']),
                site_entry('inplace2', 4, [{'va': '0x401100', 'len': 80, 'file_off': '0x500', 'orig_md5': md5(long_code),
                                            'patched': ('cc' * 80)}], conflicts=['inplace']),
                site_entry('newsec', 5, [{'va': '0x%x' % (0x400000 + 0x86), 'len': 2, 'file_off': '0x86', 'orig': '0200',
                                          'patched': '0300'},
                                         {'va': '0x%x' % (0x400000 + table + 80), 'len': 40, 'file_off': '0x%x' % (table + 80),
                                          'orig': '00' * 40, 'patched': bytes(new_table).hex()},
                                         {'va': '0x403000', 'len': 0x200, 'file_off': '0x1600', 'kind': 'section',
                                          'patched_md5': md5(section)}]),
                site_entry('later', 6, [{'va': '0x403010', 'len': 2, 'file_off': '0x1610', 'orig': section[0x10:0x12].hex(),
                                         'patched': 'abcd'}], requires=['newsec']),
            ],
            'profiles': {'all': {'ids': ['laa', 'hook', 'inplace', 'newsec']}, 'small': {'ids': ['laa']},
                         'later': {'ids': ['laa', 'hook', 'inplace', 'newsec', 'later']}}}, section


def site_entry(ident, order, sites, requires=(), conflicts=()):
    return {'id': ident, 'title': ident, 'origin': 'test', 'order': order, 'sites': sites,
            'requires': list(requires), 'conflicts': list(conflicts), 'needed_for': 'tool',
            'needed_for_evidence': 'synthetic'}


def prepare(cat):
    for entry in cat['patches']:
        for site in entry['sites']:
            site['va_int'] = int(site['va'], 16)
            site['file_off_int'] = int(site['file_off'], 16)
    return cat


def selftest_patch(cat, data, ids, payload):
    """self-test only: the synthetic PE with the patched bytes of the entries `ids` at their file offsets"""
    entries = entry_map(cat)
    out = bytearray(data)
    for ident in ids:
        for site in entries[ident]['sites']:
            write_site(out, site, payload)
    return bytes(out)


def write_site(out, site, payload):
    """self-test only: hex sites from the catalogue, md5-only sites from the synthetic payload at the same offset"""
    off = site['file_off_int']
    end = off + site['len']
    if len(out) < end:
        out.extend(bytes(end - len(out)))
    if site.get('patched') is not None:
        out[off:end] = bytes.fromhex(site['patched'])
        return
    out[off:end] = payload[off:end]


def selftest():
    base, table = synth_pe()
    cat, section = synth_catalog(base, table)
    prepare(cat)
    payload = bytearray(base) + bytearray(0x200)
    payload[0x1600:0x1800] = section
    results = []

    def expect(name, cond):
        results.append((name, bool(cond)))
        print('  %s %s' % ('ok  ' if cond else 'FAIL', name))

    rows, _ = check_exe(cat, base)
    expect('check: plain exe = every entry original', all(r['state'] == 'original' for r in rows))
    out = selftest_patch(cat, base, cat['profiles']['all']['ids'], bytes(payload))
    rows, profile = check_exe(cat, out)
    expect('check: exe with every entry of profile all patched -> profile all', profile == 'all')
    expect('check: Pe sees the appended section (3 sections)', len(Pe(out).sections) == 3)
    states = {r['id']: r['state'] for r in rows}
    expect('check: unselected alternative inplace2 reads as replaced (by inplace)', states['inplace2'] == 'replaced')
    expect('check: patched exe has no mixed / unknown entry', not unknown_rows(rows))
    broken = bytearray(base)
    broken[0x410] ^= 0xff
    rows_b, _ = check_exe(cat, bytes(broken))
    expect('check: foreign bytes read as unknown', {r['id']: r['state'] for r in rows_b}['hook'] == 'unknown')
    out_l = selftest_patch(cat, base, cat['profiles']['later']['ids'], bytes(payload))
    rows_l, prof_l = check_exe(cat, out_l)
    states_l = {r['id']: r['state'] for r in rows_l}
    expect('check: entry written inside a new section -> section and entry patched, profile later',
           states_l['newsec'] == 'patched' and states_l['later'] == 'patched' and prof_l == 'later')
    foreign = bytearray(out_l)
    foreign[0x1620] ^= 0xff
    expect('check: other bytes changed inside the section still read as unknown',
           {r['id']: r['state'] for r in check_exe(cat, bytes(foreign))[0]}['newsec'] == 'unknown')
    half = bytearray(base)
    half[0x96:0x98] = bytes.fromhex('2301')
    rows_h, prof_h = check_exe(cat, bytes(half))
    expect('check: only laa patched -> profile small', prof_h == 'small')
    ranges = changed_ranges(base, out, 8)
    kinds = [(k, va) for k, va, _, _ in ranges]
    expect('diff: new section reported', ('section', 0x403000) in kinds)
    expect('diff: hook range catalogued as hook', any(owners(cat, va, n) == ['hook'] for k, va, n, _ in ranges if va == 0x401010))
    exact = changed_ranges(base, out, 0)
    expect('diff: every merged range of the fully patched exe is catalogued',
           all(range_status(cat, owners(cat, va, n), exact, va, n) == 'catalogued' for _, va, n, _ in ranges))
    extra = bytearray(out)
    extra[0x420] ^= 0x55
    ranges2 = changed_ranges(base, bytes(extra), 0)
    expect('diff: unknown change reported as candidate', any(not owners(cat, va, n) for _, va, n, _ in ranges2))
    expect('merge: two ranges 3 bytes apart merge with gap 8',
           len(merge([('bytes', 0x10, 1, 's'), ('bytes', 0x14, 1, 's')], 8)) == 1)
    expect('needed for: every synthetic entry has a valid value', not needed_for_problems(cat))
    cat['patches'][0]['needed_for'] = 'DLC 3'
    cat['patches'][1]['needed_for_evidence'] = ''
    expect('needed for: invalid value and empty evidence reported', len(needed_for_problems(cat)) == 2)
    selftest_takes_over(base, table, expect)
    failed = [name for name, ok in results if not ok]
    print('selftest: %d checks, %d failed' % (len(results), len(failed)))
    return 1 if failed else 0


# ---------------------------------------------------------------- main

def parse_args(argv):
    ap = argparse.ArgumentParser(description='tru.exe patch catalogue: check / diff / list / --selftest')
    ap.add_argument('--selftest', action='store_true')
    ap.add_argument('--catalog', default=DEFAULT_CATALOG)
    sub = ap.add_subparsers(dest='cmd')
    c = sub.add_parser('check')
    c.add_argument('exe')
    c.add_argument('--json')
    d = sub.add_parser('diff')
    d.add_argument('old')
    d.add_argument('new')
    d.add_argument('--gap', type=int, default=8)
    d.add_argument('--json')
    sub.add_parser('list')
    return ap.parse_args(argv)


def main(argv):
    args = parse_args(argv)
    if args.selftest:
        return selftest()
    if not args.cmd:
        print(__doc__)
        return 2
    cat = load_catalog(args.catalog) if os.path.isfile(args.catalog) else {'patches': [], 'profiles': {}, 'base': {}}
    if args.cmd == 'check':
        return run_check(args, cat)
    if args.cmd == 'diff':
        return run_diff(args, cat)
    return run_list(cat)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
