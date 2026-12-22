#!/usr/bin/env python3
r"""Language tracks of the DLC cutscenes and voice lines (#106 step 2, the language part): the files
<name>.mul_NNN the ModLoader loads instead of <name>.mul on a French, German, Italian or Spanish game, built on the
player's PC from the player's own Xbox DLC packages. Nothing of the game is in the repository: the list
docs/data/lang_variants_md5.tsv holds names and checksums only.

What it writes (80 files, list docs/data/lang_variants_md5.tsv), each in the five Xbox speech languages:
  pack10  cinstream\pdlc1_010_intro, pdlc1_030_finale; the five radio lines audio\streams\vo\dlc1\{lara,zip}\*.mul
  pack11  cinstream\pdlc2_020_ghoul, 030_pod, 040_podon, 045_finale, 050_crush; the four doppelganger lines
          audio\streams\vo\dlc2\doppelganger\i_dg_pdlc2_{cere_02, mach_02, mach_07, mach_08}.mul
  (pdlc2_000_fight has only the language-neutral record ffffffff: no variant.) Without these files every DLC
  cutscene and these voice lines play in English on every game language: a kit or a build tree has only the plain
  name, written from the English record.

Language rule. The Xbox packages keep every localised stream once per language: spec ffffffe1 (English; it also
carries every language bit from 5 up), ffffe002 French, ffffe004 German, ffffe008 Italian, ffffe010 Spanish. The game
sets the specialisation mask 1 << language (SetLanguage 0x49a900); the ModLoader asks for "<path>_%03d" with
mask & 0x7fffffff first, then the plain path. So the suffix is 001 EN, 002 FR, 004 DE, 008 IT, 016 ES. No package has a
speech record for any other language: a Dutch game (language 11) asks for _2048, finds nothing and plays the plain
English file, as the Xbox does. _032 is the Japanese slot (language 5), not Dutch. `check` fails on a _032 or _2048
of any listed stream.

Conversion, per language record (the same two steps as the plain files of the audio route):
  cinstream  tools/mul_convert.convert (PC container, silent audio, subtitles of that language) with the unit id map
             UNIT_IDS below, then tools/mul_audio_nch.swap (the Xbox streams decoded with ffmpeg, one channel slot
             each, encoded for the game's own IMA decoder, #140)
  voice      tools/music_convert.convert_mul (silent PC stream) + mul_audio_nch.swap
The encoder is the one of mul_audio_nch.py (default 'game'); its 64-sample blocks of all files are spread over --jobs
processes (ranges of mul_audio_nch.JOB_BLOCKS blocks), the bytes do not depend on --jobs (mul_audio_nch.py
--selftest; measured here with 1 / 8 / 36 processes). With more than one process the other steps of each file run
in the same processes too (read + ffmpeg, then pack + SNR + write; run_pool), the lines still come in list order.

Gate (build and check; exit 1 unless every row passes):
  ok          md5 and size = the list
  ok-quality  md5 differs, but the container (every byte outside the IMA data) has the listed container md5 and every
              channel decodes, under the game's decoder model, within SNR_MARGIN dB of the listed SNR against the Xbox
              stream. The IMA bytes depend on the PCM that ffmpeg's XMA decoder gives (the list was made with ffmpeg
              9.1; 9.0.2 gave the same bytes on the DLC 1 intro in #140, other builds not checked), so a player's
              ffmpeg may give other bytes of the same quality
  DIFF        anything else; MISSING (not written), FORBIDDEN (_032 / _2048), EXTRA (a file the list does not have,
              build trees only), LIST (the list breaks the language rule)

Usage (from the repository root; paths from tools/settings.py: xbox_dlc_dir, out_dir, game_dir):
  python -I tools/lang_variants_build.py build [--out DIR] [--xbox-dlc DIR] [--jobs N] [--only TEXT[,TEXT]] [--replace]
        writes DIR/mods/<path>_NNN (default DIR: <out_dir>/lang_variants), DIR/lang_variants_report.json and
        DIR/lang_variants_md5.tsv (the list format, for a developer who records a new list), then runs the gate;
        DIR/mods must be empty or absent (--replace: remove it first). --jobs: processes (default 0 = all logical
        CPUs). --only: only the rows whose path contains one of the texts
  python -I tools/lang_variants_build.py check [TREE] [--installed] [--xbox-dlc DIR] [--game DIR] [--report JSON]
        read-only gate of a mods tree (default: <game_dir>/mods, then --installed is implied). --installed: the
        game's mods folder, read by explicit names only (no listing, no EXTRA). A file whose md5 differs gets the
        quality gate when the Xbox packages are known (--xbox-dlc or the setting), else it stays DIFF
  python -I tools/lang_variants_build.py records [--xbox-dlc DIR]
        the language records of every listed stream in the player's packages (and whether the list covers them)
  python -I tools/lang_variants_build.py --selftest
        the language rule, the list in docs/data, container md5, the gate verdicts and a small build on a synthetic
        stream (no game data, no ffmpeg); exit 1 on a failed check
  --list TSV: another expected list (default docs/data/lang_variants_md5.tsv)

Install: this is a step after the plain DLC files are in place (it does not read them): run `build` with the player's
Xbox DLC folder and copy DIR/mods over the game's mods folder; a kit carries none of these files.
"""
import hashlib
import json
import os
import shutil
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import settings as S

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, '..'))
LIST = os.path.join(REPO, 'docs', 'data', 'lang_variants_md5.tsv')
OUT_SUB = 'lang_variants'
COLUMNS = ['md5', 'size', 'path', 'language', 'spec', 'container_md5', 'snr_db']
LANG = {0xffffffe1: 1, 0xffffe002: 2, 0xffffe004: 4, 0xffffe008: 8, 0xffffe010: 16}   # Xbox spec -> ModLoader suffix
LNAME = {1: 'EN', 2: 'FR', 4: 'DE', 8: 'IT', 16: 'ES'}
FORBIDDEN = {'_2048': 'Dutch mask 0x800: no Dutch speech exists, the plain English file is the right fallback',
             '_032': 'Japanese slot (mask 0x20), not Dutch'}
# Unit ids of the cinematic header (type-110 space, StreamUnitID: Xbox and PC number the units differently). These are
# the only ids mul_convert.convert changes for the 35 language records (recorded with dlc_generic.DlcIds: 59 lookups,
# 3 changed, the same value in every language); every other lookup keeps the Xbox id. A player has no learned id map.
UNIT_IDS = {88: 89, 103: 104, 105: 106}
SNR_MARGIN = 1.0           # dB below the listed SNR that still passes the quality gate
LOOKAHEAD = 4              # run_pool: one file per process in work at a time, at least LOOKAHEAD + 1, at most twice
#                            that (measured with 18 processes: 5 files 53.7 s, 10 files 47.4 s, 18 files 47.3 s; the
#                            main process holds the PCM of each: peak working set 0.68 / 0.90 / 1.1 GB)


# ---- list and names --------------------------------------------------------------------------------------------------
def read_list(path=LIST):
    """the expected list -> [row dict] (md5, size, path, language, spec, container_md5, snr_db)"""
    rows = []
    for line in open(path, encoding='utf-8'):
        if not line.strip() or line.startswith('#') or line.startswith('md5\t'):
            continue
        f = line.rstrip('\r\n').split('\t')
        r = dict(zip(COLUMNS, f + [''] * (len(COLUMNS) - len(f))))
        r['size'] = int(r['size'])
        r['snr'] = [float(x) for x in r['snr_db'].split('/')] if r['snr_db'] else []
        rows.append(r)
    return rows


def stream_of(rel):
    """'cinstream/x.mul_004' -> 'cinstream/x.mul'"""
    return rel.rsplit('_', 1)[0]


def suffix_of(rel):
    return int(rel.rsplit('_', 1)[1])


def list_problems(rows):
    """the language rule on the list itself: suffix = the spec's ModLoader number, language name, no forbidden name,
    each path once"""
    bad, seen = [], set()
    for r in rows:
        spec = int(r['spec'], 16)
        num = LANG.get(spec)
        wrong = num is None or suffix_of(r['path']) != num or LNAME[num] != r['language'] or r['path'] in seen
        if wrong or any(r['path'].endswith(s) for s in FORBIDDEN):
            bad.append(r['path'])
        seen.add(r['path'])
    return bad


def xbox_name(stream):
    """'cinstream/x.mul' -> 'xenon-w\\cinstream\\x.mul'"""
    return 'xenon-w\\' + stream.replace('/', '\\')


def kind_of(rel):
    return 'cine' if rel.startswith('cinstream/') else 'voice'


# ---- the player's packages -------------------------------------------------------------------------------------------
class Packages:
    """the Xbox DLC packages below root (packs: their paths below root, default the PACKS of tools/convert_dlc.py,
    pack11 first)"""

    def __init__(self, root, packs=None):
        if packs is None:
            from convert_dlc import PACKS as packs
        self.root, self.packs, self.open = root, list(packs), {}

    def spec(self):
        """what a process needs to open the same packages (packages_of): small and picklable"""
        return self.root, tuple(self.packs)

    def archive(self, p):
        from archive import Archive
        if p not in self.open:
            self.open[p] = Archive(os.path.join(self.root, p), 'be')
        return self.open[p]

    def records(self, stream):
        """(package, {spec: record}) of a stream ('cinstream/x.mul'); the first package that has it"""
        from names import crc
        h = crc(xbox_name(stream))
        for p in self.packs:
            if not os.path.isfile(os.path.join(self.root, p)):
                continue
            recs = {}
            for r in self.archive(p).find(h):
                recs.setdefault(r['spec'], r)          # the index lists some records twice
            if recs:
                return p, recs
        return None, {}

    def read(self, rel, spec):
        """(package file name, Xbox bytes) of the record spec of the stream of rel"""
        p, recs = self.records(stream_of(rel))
        if spec not in recs:
            raise LookupError('%s: no record %08x in your Xbox packages (%s)' % (rel, spec, p or 'stream not found'))
        return p.split('/')[-1], self.archive(p).read(recs[spec])


_PACKAGES = {}             # per process: Packages.spec() -> Packages (each archive index read once per process)


def packages_of(spec):
    """the Packages of a Packages.spec() in this process (None -> None)"""
    if spec is None:
        return None
    if spec not in _PACKAGES:
        _PACKAGES[spec] = Packages(spec[0], spec[1])
    return _PACKAGES[spec]


def pack_root(cli_value=None):
    """--xbox-dlc, the setting xbox_dlc_dir, else convert_dlc.R (as tools/mul_audio_batch.py)"""
    from convert_dlc import R
    return S.setting('xbox_dlc_dir', cli_value, '--xbox-dlc', required=S.is_placeholder(R)) or R


# ---- conversion ------------------------------------------------------------------------------------------------------
def unit_ids(t, v):
    """the id lookup mul_convert.convert makes (type 110 = unit, 113 = actor intro id)"""
    return UNIT_IDS.get(v, v) if t == 110 else v


def stub_of(rel, xd):
    """the silent PC container of one language record"""
    if kind_of(rel) == 'cine':
        import mul_convert as M
        return M.convert(xd, unit_ids)
    import music_convert as MC
    return MC.convert_mul(xd)[0]


def container_md5(pd):
    """md5 of a PC .mul with the IMA data of every audio block set to zero (= the silent stub): what does not depend
    on the decoded audio"""
    import mul_audio_nch as MN
    out = bytearray(pd)
    o = MN.HEADER_SIZE
    while o + 16 <= len(out):
        t, sz = struct.unpack_from('<2I', out, o)
        if t == 0:
            n = struct.unpack_from('<I', out, o + 16)[0]
            out[o + 32:o + 32 + n] = bytes(n)
        o += 16 + sz
    return hashlib.md5(out).hexdigest()


def snr_of(pcm, planes):
    """per channel: SNR (dB) of the planes decoded as the game does against pcm"""
    import mul_audio_nch as MN
    return [MN.metrics(pcm[:, k], MN.decode_game(p))['snr_db'] for k, p in enumerate(planes)]


def load(row, pk, encoder):
    """Xbox record -> (report, silent stub, decoded and fitted PCM)"""
    import mul_audio as MA
    import mul_audio_nch as MN
    spec = int(row['spec'], 16)
    pack, xd = pk.read(row['path'], spec)
    pd = stub_of(row['path'], xd)
    rate, total, pcm = MA.xb_pcm(xd)
    pcm = MN.fit_pcm(pcm, pd)
    rep = dict(path=row['path'], pack=pack, spec=row['spec'], language=row['language'], channels=pcm.shape[1],
               samples=len(pcm), rate=rate, encoder=encoder or 'game')
    return rep, pd, pcm


def finish(rep, pd, pcm, results, mods):
    import mul_audio_nch as MN
    planes = MN.join_planes(results, pcm.shape[1])
    o, nsw = MN.pack_planes(pd, planes)
    q = os.path.join(mods, *rep['path'].split('/'))
    os.makedirs(os.path.dirname(q), exist_ok=True)
    with open(q, 'wb') as f:
        f.write(o)
    rep.update(size=len(o), md5=hashlib.md5(o).hexdigest(), container_md5=container_md5(o), blocks=nsw,
               snr=snr_of(pcm, planes), stub_container_same=container_md5(pd) == container_md5(o))
    return rep


def print_file(rep):
    print('%-62s %-10s %s %d ch  SNR %s dB  md5 %s (%.0f s; prepare %.1f s, finish %.1f s)' % (
          rep['path'], rep['pack'], rep['language'], rep['channels'], '/'.join('%.2f' % x for x in rep['snr']),
          rep['md5'], rep['seconds'], rep['prepare_s'], rep['finish_s']), flush=True)


def print_timing(jobs, reps, total, secs):
    print('Timing language files (%d process%s, %d files, %.1f s): prepare (read + ffmpeg) %.1f s, encode %.1f s, '
          'finish (pack + SNR + write) %.1f s (seconds of all processes); main process waiting %.1f s' % (
              jobs, '' if jobs == 1 else 'es', len(reps), total, secs['prepare'], secs['encode'], secs['finish'],
              secs['wait']), flush=True)


# The steps of one file as functions of their own: a process of the pool imports this module and calls them (spawn:
# Windows, macOS; fork: Linux - the same code either way). Each returns its seconds with the result.
def prepare_job(job):
    """(load function, row, Packages.spec(), encoder) -> (report with prepare_s, stub, PCM)"""
    fn, row, spec, encoder = job
    return prepare_timed(fn, row, packages_of(spec), encoder)


def prepare_timed(fn, row, pk, encoder):
    t = time.perf_counter()
    rep, pd, pcm = fn(row, pk, encoder)
    rep['prepare_s'] = round(time.perf_counter() - t, 2)
    return rep, pd, pcm


def encode_timed(item):
    """mul_audio_nch.encode_job of one range -> (its result, seconds)"""
    import mul_audio_nch as MN
    t = time.perf_counter()
    res = MN.encode_job(item)
    return res, time.perf_counter() - t


def finish_job(job):
    """(report, stub, PCM, encode results, mods) -> report with finish_s (the file is written)"""
    rep, pd, pcm, results, mods = job
    t = time.perf_counter()
    rep = finish(rep, pd, pcm, results, mods)
    rep['finish_s'] = round(time.perf_counter() - t, 2)
    return rep


def run(rows, pk, mods, jobs, encoder=None, fn=None):
    """all rows -> (reports in list order, seconds). jobs > 1: every step of every file in jobs processes (run_pool);
    else this process, file by file. fn: the load function (default load; the selftest gives a synthetic one).
    The bytes do not depend on jobs."""
    if jobs > 1:
        return run_pool(rows, pk, mods, jobs, encoder, fn or load)
    return run_serial(rows, pk, mods, encoder, fn or load)


def run_serial(rows, pk, mods, encoder, fn):
    import mul_audio_nch as MN
    reps, t0 = [], time.perf_counter()
    secs = dict(prepare=0.0, encode=0.0, finish=0.0, wait=0.0)
    for row in rows:
        rep, pd, pcm = prepare_timed(fn, row, pk, encoder)
        secs['prepare'] += rep['prepare_s']
        te = time.perf_counter()
        results = [MN.encode_job(i) for i in MN.plane_jobs(pcm, encoder, tag=row['path'])]
        secs['encode'] += time.perf_counter() - te
        rep = finish_job((rep, pd, pcm, results, mods))
        secs['finish'] += rep['finish_s']
        rep['seconds'] = round(time.perf_counter() - t0, 1)
        print_file(rep)
        reps.append(rep)
    total = time.perf_counter() - t0
    print_timing(1, reps, total, secs)
    return reps, total


def run_pool(rows, pk, mods, jobs, encoder, fn):
    """Reading + ffmpeg (prepare_job), the encode ranges (encode_timed) and packing + SNR + writing (finish_job) of
    every file run in one pool of jobs processes; this process only hands the results on. Up to `window` files are
    in work at a time (memory: their PCM); the lines are printed in list order."""
    import queue
    import mul_audio_nch as MN
    from concurrent.futures import ProcessPoolExecutor
    reps, done, work, t0 = [], {}, {}, time.perf_counter()
    secs = dict(prepare=0.0, encode=0.0, finish=0.0, wait=0.0)
    events = queue.SimpleQueue()                  # (step, row index, future), put by the pool's done callbacks
    spec = pk.spec() if pk is not None else None
    window = min(max(jobs, LOOKAHEAD + 1), 2 * (LOOKAHEAD + 1))
    ex = ProcessPoolExecutor(max_workers=jobs)

    def submit(step, i, func, arg):
        ex.submit(func, arg).add_done_callback(lambda f: events.put((step, i, f)))

    def to_finish(i):
        w = work.pop(i)                           # the submitted work item keeps the data until a process has it
        submit('finish', i, finish_job, (w['rep'], w['pd'], w['pcm'], w['results'], mods))

    def prepared(i, res):
        rep, pd, pcm = res
        secs['prepare'] += rep['prepare_s']
        items = MN.plane_jobs(pcm, encoder, tag=rep['path'])
        work[i] = dict(rep=rep, pd=pd, pcm=pcm, results=[], left=len(items))
        for item in items:
            submit('encode', i, encode_timed, item)
        if not items:
            to_finish(i)

    def encoded(i, res):
        result, s = res
        secs['encode'] += s
        w = work[i]
        w['results'].append(result)
        w['left'] -= 1
        if w['left'] == 0:
            to_finish(i)

    started = min(window, len(rows))
    try:
        for i in range(started):
            submit('prepare', i, prepare_job, (fn, rows[i], spec, encoder))
        while len(reps) < len(rows):
            tw = time.perf_counter()
            step, i, f = events.get()
            secs['wait'] += time.perf_counter() - tw
            res = f.result()                      # a failed step raises here
            if step == 'prepare':
                prepared(i, res)
                continue
            if step == 'encode':
                encoded(i, res)
                continue
            secs['finish'] += res['finish_s']
            done[i] = res
            if started < len(rows):
                submit('prepare', started, prepare_job, (fn, rows[started], spec, encoder))
                started += 1
            while len(reps) in done:
                rep = done.pop(len(reps))
                rep['seconds'] = round(time.perf_counter() - t0, 1)
                print_file(rep)
                reps.append(rep)
    finally:
        ex.shutdown(cancel_futures=True)
    total = time.perf_counter() - t0
    print_timing(jobs, reps, total, secs)
    return reps, total


# ---- gate ------------------------------------------------------------------------------------------------------------
def verdict(want, have):
    """want: list row; have: dict(md5, size[, container_md5, snr]) or None -> (verdict, note)"""
    if have is None:
        return 'MISSING', ''
    if have['md5'] == want['md5'] and have['size'] == want['size']:
        return 'ok', ''
    if not want['container_md5'] or not want['snr']:
        return 'DIFF', 'md5 %s, expected %s (the list has no container md5 / SNR)' % (have['md5'], want['md5'])
    if have.get('container_md5') is None:
        return 'DIFF', 'md5 %s, expected %s (no Xbox packages for the quality gate)' % (have['md5'], want['md5'])
    if have['container_md5'] != want['container_md5']:
        return 'DIFF', 'container md5 %s, expected %s' % (have['container_md5'], want['container_md5'])
    snr = have.get('snr') or []
    low = [k for k, (h, w) in enumerate(zip(snr, want['snr'])) if h < w - SNR_MARGIN]
    if len(snr) != len(want['snr']) or low:
        return 'DIFF', 'SNR %s dB, listed %s dB' % (snr, want['snr'])
    return 'ok-quality', 'other IMA bytes (ffmpeg?), container equal, SNR %s dB, listed %s dB' % (snr, want['snr'])


def gate(rows, have, tree, walk):
    """have: {path: dict or None}; tree: folder for FORBIDDEN / EXTRA; walk: look for files the list does not have"""
    res = [dict(path='(list)', verdict='LIST', note=', '.join(list_problems(rows)[:6]))] if list_problems(rows) else []
    for r in rows:
        v, note = verdict(r, have.get(r['path']))
        res.append(dict(path=r['path'], verdict=v, note=note))
    for s in sorted({stream_of(r['path']) for r in rows}):
        for suf, why in FORBIDDEN.items():
            if os.path.exists(os.path.join(tree, *(s + suf).split('/'))):
                res.append(dict(path=s + suf, verdict='FORBIDDEN', note=why))
    if walk:
        listed = {r['path'] for r in rows} | {x['path'] for x in res}
        for d, _, fs in os.walk(tree):
            for f in fs:
                rel = os.path.relpath(os.path.join(d, f), tree).replace('\\', '/')
                if rel not in listed:
                    res.append(dict(path=rel, verdict='EXTRA', note=''))
    return res


def print_gate(res, label):
    for x in res:
        if x['verdict'] != 'ok':
            print('%-10s %s %s' % (x['verdict'], x['path'], x['note']))
    n = {}
    for x in res:
        n[x['verdict']] = n.get(x['verdict'], 0) + 1
    passed = all(x['verdict'] in ('ok', 'ok-quality') for x in res)
    print('gate %s: %s -> %s' % (label, dict(sorted(n.items())), 'PASS' if passed else 'FAIL'), flush=True)
    return passed


def measure(q, row, pk):
    """md5 / size of a file and, when pk is given and the md5 differs, its container md5 and SNR (game decoder)"""
    if not os.path.isfile(q):
        return None
    pd = open(q, 'rb').read()
    have = dict(md5=hashlib.md5(pd).hexdigest(), size=len(pd))
    if pk is None or have['md5'] == row['md5']:
        return have
    import mul_audio_nch as MN
    _, xd = pk.read(row['path'], int(row['spec'], 16))
    have.update(container_md5=container_md5(pd), snr=[c['game']['snr_db'] for c in MN.check(pd, xd)])
    return have


# ---- commands --------------------------------------------------------------------------------------------------------
def select(rows, only):
    if not only:
        return rows
    keys = [k.strip().lower() for k in only.split(',') if k.strip()]
    return [r for r in rows if any(k in r['path'].lower() for k in keys)]


def write_list(path, reps):
    lines = ['# language tracks of tools/lang_variants_build.py: one row per file; container_md5 = md5 with the IMA data '
             'zeroed; snr_db = per channel, game decoder model against the Xbox stream decoded by ffmpeg',
             '\t'.join(COLUMNS)]
    for r in sorted(reps, key=lambda r: r['path']):
        lines.append('\t'.join([r['md5'], str(r['size']), r['path'], r['language'], r['spec'], r['container_md5'],
                                '/'.join('%.2f' % x for x in r['snr'])]))
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')


def cmd_build(out, dlc, jobs, only, replace, list_path):
    import mul_audio_nch as MN
    rows = select(read_list(list_path), only)
    if list_problems(rows):
        raise SystemExit('the list breaks the language rule: %s' % list_problems(rows)[:6])
    out = out or os.path.join(S.setting('out_dir'), OUT_SUB)
    mods = os.path.join(out, 'mods')
    if os.path.isdir(mods) and os.listdir(mods):
        if not replace:
            raise SystemExit('%s is not empty (use --replace)' % mods)
        shutil.rmtree(mods)
    os.makedirs(mods, exist_ok=True)
    jobs = MN.cpu_jobs(jobs)
    pk = Packages(pack_root(dlc))
    print('%d language files, %d processes, Xbox packages %s' % (len(rows), jobs, pk.root), flush=True)
    reps, seconds = run(rows, pk, mods, jobs)
    write_list(os.path.join(out, 'lang_variants_md5.tsv'), reps)
    have = {r['path']: r for r in reps}
    res = gate(rows, have, mods, walk=True)
    passed = print_gate(res, mods)
    summary = dict(files=len(reps), processes=jobs, seconds=round(seconds, 1), passed=passed,
                   list=os.path.relpath(list_path, REPO).replace('\\', '/'),
                   stub_container_same=sum(r['stub_container_same'] for r in reps))
    with open(os.path.join(out, 'lang_variants_report.json'), 'w', encoding='utf-8') as f:
        json.dump(dict(summary=summary, files=reps, gate=res), f, indent=1)
    print('built %d files in %.1f s with %d processes -> %s' % (len(reps), seconds, jobs, mods))
    return 0 if passed else 1


def cmd_check(tree, installed, dlc, game, report, list_path):
    rows = read_list(list_path)
    if tree is None:
        tree, installed = os.path.join(S.setting('game_dir', game, '--game'), 'mods'), True
    try:
        pk = Packages(pack_root(dlc))
    except SystemExit:
        pk = None
    have = {r['path']: measure(os.path.join(tree, *r['path'].split('/')), r, pk) for r in rows}
    res = gate(rows, have, tree, walk=not installed)
    passed = print_gate(res, tree)
    if report:
        os.makedirs(os.path.dirname(os.path.abspath(report)), exist_ok=True)
        with open(report, 'w', encoding='utf-8') as f:
            json.dump(dict(tree=tree, installed=installed, passed=passed, rows=res), f, indent=1)
    return 0 if passed else 1


def record_state(stream, spec, listed):
    if spec not in LANG:
        return 'neutral' if spec == 0xffffffff else 'not a speech language'
    return 'listed' if '%s_%03d' % (stream, LANG[spec]) in listed else 'NOT LISTED'


def cmd_records(dlc, list_path):
    rows = read_list(list_path)
    listed = {r['path'] for r in rows}
    pk = Packages(pack_root(dlc))
    missing = 0
    for s in sorted({stream_of(r['path']) for r in rows}):
        pack, recs = pk.records(s)
        pack = pack and pack.split('/')[-1]
        specs = sorted(recs)
        names = ['%08x %s' % (sp, record_state(s, sp, listed)) for sp in specs]
        want = [r for r in rows if stream_of(r['path']) == s]
        missing += sum(1 for r in want if int(r['spec'], 16) not in recs)
        print('%-58s %-10s %s' % (s, pack, ' | '.join(names) or 'NOT FOUND'))
    print('streams %d, listed files %d, listed records missing in your packages %d' % (
        len({stream_of(r['path']) for r in rows}), len(rows), missing))
    return 0 if missing == 0 else 1


# ---- selftest (synthetic, no game data) ------------------------------------------------------------------------------
def selftest():
    import tempfile
    import numpy as np
    import mul_audio_nch as MN
    failed = []

    def ok(cond, text):
        print('%s %s' % ('ok  ' if cond else 'FAIL', text), flush=True)
        if not cond:
            failed.append(text)

    rows = read_list()
    ok(len(rows) == 80 and not list_problems(rows), 'list: 80 rows, suffix = spec number, language names, no _032 / _2048')
    ok(len({stream_of(r['path']) for r in rows}) == 16 and all(
        sorted(suffix_of(r['path']) for r in rows if stream_of(r['path']) == s) == [1, 2, 4, 8, 16]
        for s in {stream_of(r['path']) for r in rows}), 'list: 16 streams, each in 001 / 002 / 004 / 008 / 016')
    ok(all(len(r['md5']) == 32 and len(r['container_md5']) == 32 and r['snr'] for r in rows),
       'list: md5, container md5 and SNR in every row')
    bad = [dict(r) for r in rows[:2]]
    bad[0]['path'] = stream_of(bad[0]['path']) + '_032'
    bad[1]['spec'] = 'ffffe004'
    ok(len(list_problems(bad)) == 2, 'language rule: _032 and a suffix that does not fit the spec are refused')
    ok(unit_ids(110, 88) == 89 and unit_ids(110, 7) == 7 and unit_ids(113, 88) == 88, 'unit id map: only type 110')

    pd = MN._stub(nch=2, blocks_per_audio=8, n_audio=4)
    sig = MN._signals(n=64 * 32)[:, :2]
    o, _ = MN.swap_pcm(sig, pd)
    ok(o != pd and container_md5(o) == container_md5(pd) == hashlib.md5(pd).hexdigest(),
       'container md5: audio changes the file, not the container md5 (= md5 of the silent stub)')
    side = bytearray(o)
    side[MN.HEADER_SIZE + 16 + 16 + 8 * 36 * 2 + 16] ^= 1           # first byte of the first non-audio block
    ok(container_md5(bytes(side)) != container_md5(o), 'container md5: a changed non-audio byte changes it')

    planes = MN.plane_blocks(o)
    snr = snr_of(MN.fit_pcm(sig, pd), planes)
    want = dict(path='cinstream/x.mul_004', md5=hashlib.md5(o).hexdigest(), size=len(o), language='DE', spec='ffffe004',
                container_md5=container_md5(o), snr=snr)
    ok(verdict(want, dict(md5=want['md5'], size=len(o)))[0] == 'ok', 'gate: same md5 -> ok')
    other = dict(md5='0' * 32, size=len(o), container_md5=want['container_md5'], snr=[x - 0.5 for x in snr])
    ok(verdict(want, other)[0] == 'ok-quality', 'gate: other md5, same container, SNR 0.5 dB lower -> ok-quality')
    ok(verdict(want, dict(other, snr=[x - 2 for x in snr]))[0] == 'DIFF', 'gate: SNR 2 dB lower -> DIFF')
    ok(verdict(want, dict(other, container_md5='1' * 32))[0] == 'DIFF', 'gate: other container -> DIFF')
    ok(verdict(want, dict(md5='0' * 32, size=len(o)))[0] == 'DIFF', 'gate: other md5 without Xbox packages -> DIFF')
    ok(verdict(want, None)[0] == 'MISSING', 'gate: no file -> MISSING')

    with tempfile.TemporaryDirectory() as tmp:
        q = os.path.join(tmp, 'cinstream', 'x.mul_004')
        os.makedirs(os.path.dirname(q))
        open(q, 'wb').write(o)
        for name in ('x.mul_032', 'x.mul_2048', 'y.mul'):
            open(os.path.join(tmp, 'cinstream', name), 'wb').write(b'x')
        res = gate([want], {want['path']: dict(md5=want['md5'], size=len(o))}, tmp, walk=True)
        got = sorted(x['verdict'] for x in res)
        ok(got == ['EXTRA', 'FORBIDDEN', 'FORBIDDEN', 'ok'], 'gate on a tree: ok, FORBIDDEN _032 / _2048, EXTRA y.mul: %s' % got)
        res = gate([want], {want['path']: dict(md5=want['md5'], size=len(o))}, tmp, walk=False)
        ok(sorted(x['verdict'] for x in res) == ['FORBIDDEN', 'FORBIDDEN', 'ok'], 'gate --installed: no EXTRA (no listing)')

    pcm = MN.fit_pcm(sig, pd)
    one = MN.join_planes([MN.encode_job(i) for i in MN.plane_jobs(pcm, job_blocks=5)], 2)
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(max_workers=3) as ex:
        three = MN.join_planes(list(ex.map(MN.encode_job, MN.plane_jobs(pcm, job_blocks=5))), 2)
    ok(MN.pack_planes(pd, one)[0] == MN.pack_planes(pd, three)[0] == o, 'build path: 1 and 3 processes, same bytes as swap')
    selftest_run(ok)
    print('selftest: %d failed' % len(failed))
    return 1 if failed else 0


def _selftest_load(row, pk, encoder):
    """load() on synthetic data: a stub and two channels of mul_audio_nch._signals, other per row (no packages, no
    ffmpeg); module level, so a pool process finds it"""
    import mul_audio_nch as MN
    k = int(row['path'].split('/')[-1].split('.')[0][1:])
    pd = MN._stub(nch=2, blocks_per_audio=6 + k % 4, n_audio=3 + k % 3)
    pcm = MN.fit_pcm(MN._signals(n=64 * (40 + 7 * k), seed=k)[:, [k % 5, (k + 2) % 5]], pd)
    rep = dict(path=row['path'], pack='synthetic', spec=row['spec'], language=row['language'], channels=2,
               samples=len(pcm), rate=44100, encoder=encoder or 'game')
    return rep, pd, pcm


def selftest_run(ok):
    """run(): one process and a pool of 3 give the same files (= mul_audio_nch.swap_pcm), reports in list order; 9 rows,
    more than the window, so finished files start new ones"""
    import tempfile
    import mul_audio_nch as MN
    rows = [dict(path='cinstream/t%d.mul_004' % k, spec='ffffe004', language='DE') for k in range(9)]
    out = {}
    with tempfile.TemporaryDirectory() as tmp:
        for jobs in (1, 3):
            mods = os.path.join(tmp, 'j%d' % jobs)
            reps, _ = run(rows, None, mods, jobs, fn=_selftest_load)
            files = [open(os.path.join(mods, *r['path'].split('/')), 'rb').read() for r in rows]
            out[jobs] = ([r['path'] for r in reps], [r['md5'] for r in reps], files)
    want = [MN.swap_pcm(pcm, pd)[0] for _, pd, pcm in (_selftest_load(r, None, None) for r in rows)]
    ok(out[1][0] == out[3][0] == [r['path'] for r in rows], 'run: reports in list order with 1 and 3 processes')
    ok(out[1][2] == out[3][2] == want and out[1][1] == out[3][1] == [hashlib.md5(w).hexdigest() for w in want],
       'run: 9 files, 1 process and a pool of 3 (every step in the pool) write the same bytes as swap_pcm')


# ---- command line ----------------------------------------------------------------------------------------------------
def main(argv):
    args = list(argv)

    def opt(name, default=None):
        if name not in args:
            return default
        k = args.index(name)
        v = args[k + 1]
        del args[k:k + 2]
        return v

    def flag(name):
        if name not in args:
            return False
        args.remove(name)
        return True

    if not args or args[0] in ('-h', '--help'):
        print(__doc__)
        return 0 if args else 2
    if args[0] == '--selftest':
        return selftest()
    list_path = opt('--list', LIST)
    dlc = opt('--xbox-dlc')
    cmd = args.pop(0)
    if cmd == 'build':
        out, jobs, only, replace = opt('--out'), opt('--jobs', '0'), opt('--only'), flag('--replace')
        return cmd_build(out, dlc, jobs, only, replace, list_path) if not args else 2
    if cmd == 'check':
        installed, game, report = flag('--installed'), opt('--game'), opt('--report')
        return cmd_check(args[0] if args else None, installed, dlc, game, report, list_path)
    if cmd == 'records':
        return cmd_records(dlc, list_path)
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
