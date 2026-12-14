"""Port the title-update (TU) version of generalbank script 6 (the loading screen) into a PC generalbank.drm, step by
step with the tools below, and check the four words of the golden-shotgun entry and the start-list count in the result.

Why: the TU script 6 has the loading screen's DLC branch (background, intro trigger, DLC titles and descriptions, the
weapon list with the golden shotgun). PC 1.1 (and B281) carry the PC script 6 without it. The DLC converter alone does
not give a script the PC can run: a TU-only native call, the PC parent's extra vtable slot, mixed init blocks and the
string ids of the text records need their own repair, and four words of the golden-shotgun entry need the PC values.

Steps (each tool checks the words it replaces and stops on a difference; intermediate files in OUT_DIR/steps/ or
--work DIR):
  1 base_convert_check    TU generalbank converted with the DLC converter (sections 8:6, 8:20082; loads the generic
                          store); skipped with --converted FILE (the output of an earlier step 1)
  2 script_nop_call       script 6: the call of the TU-only native uigamedata 93 removed (+0x7928)
  3 drm_put_sections      TU script 6 + 20082 (the data script 6 reads) into the PC file (--xbox: call remap;
                          --symbols FILE: extra {xbox: pc} symbol names for names the map does not know)
  4 script_vtable_insert  script 6: the PC parent's extra vtable slot 31 (reference: the PC file)
  5 script_init_from_pc   script 6: member init blocks from the PC script, TU-only members by learned field rules,
                          locals string ids mapped; --sym-fields: label binding path +0x10cfc and count +0xeda4
  6 script_uitext_fix     script 6: string ids in the ported text records
  7 script_word_set       script 6: title records w2 = PC bit (+0xe948, +0xea58), DLC 2 title text 410 -> 432
                          (+0xea50), golden-shotgun label text Xbox 1287 -> PC 5172 (+0xc7e0), menu row word 5 -> 6
                          (+0xed20, the TU value; --rows 5 keeps 5), start-list count 182 -> 193 (+0x11b20)
  8 check                 the four golden-shotgun words and the start-list count of 8:6 (see CHECK); exit 1 on any
                          difference

The start-list count (+0x11b20, the count word of the script's construction list, header +0x30): the TU stores 193
entries and counts 193; step 5 copies the PC init block that ends right before it and brings the PC count 182, so the
engine constructs only the first 182 and the eleven entries behind them (among them six base-game loading
backgrounds) are created later without a parent widget and stay black. 193 = the TU value (tools/script_count_gate.py
compares every count word with the TU, tools/script_sfi_members.py lists the members inside the count).

The four words (section 8:6 of the port, 75 348 bytes; TU = the title update's own value):
  +0xc7e0   label text id of the golden entry   TU 1287 (Xbox id)   -> 5172 (PC id of the weapon's name)
  +0x10cfc  label binding path                  TU [16417, 361]     -> [label member, 363]: the member half must be
                                                                       the name of member 102 of the section (the
                                                                       TU-only label member, Xbox 16417; a DLC-new
                                                                       Symbol, 16897 with the fixed DLC Symbol rule of
                                                                       docs/data/dlc_symbol_shift.json), the field
                                                                       half PC 363
  +0xeda4   binding count                       TU 1                -> 1 (a port that misreads the path zeroes it)
  +0xed20   menu row word                       TU 6 (at +0xed1c)   -> 6 (the PC init block brings 5)
The first three were played in game; the row word 6 is the TU value and was not tested in game. The member half of
+0x10cfc is checked against the name of member 102 of the same section (the member the TU path names), not against a
fixed number and not only against "some DLC-new member": steps 1 and 5 must use the same converter state (step 5 maps
the path through dlc_generic.DlcIds.sym; a step 1 file from another symbol rule gives a path that names another
member or none).

Usage (from the repository root):
  python -I tools/generalbank_s6_port.py OUT_DIR --pc PC_GENERALBANK [--locmap LOCMAP_JSON] [--symbols FILE]
                                         [--converted FILE] [--rows 5|6] [--work DIR]
                                         [--sym-twins FILE] [--sym-base FILE]
      OUT_DIR      new or empty folder; result OUT_DIR/generalbank.drm, log OUT_DIR/build_log.txt
      --pc         the PC generalbank.drm to port into (e.g. the one of your tree); read only
      --locmap     locmap_xbox_to_pc.json written by `tools/locals.py build` (Xbox TU string id -> PC string id);
                   default dlc_generic.locmap_path() (TRUDLC_LOCMAP, else work/generic/locals/)
      --symbols    optional JSON {"symbols": {xbox: pc}} passed to drm_put_sections.py (the chain step passes
                   docs/data/generalbank_s6_symbols.json: two function names of script 87 that no map knows; without
                   them 8 calls of script 6 land on the neighbour function, PC function 33 instead of 35)
      --converted  the converted TU generalbank of an earlier step 1 (skips the generic store, minutes and ~16 GB of memory)
      --rows       the menu row word written at +0xed20 (default 6 = TU; 5 = the PC init block's value)
      --work       folder for the intermediate files (default OUT_DIR/steps; tools/build_chain.py passes {tmp} so that
                   OUT_DIR holds only the result)
      --sym-twins  run every step with TRUDLC_SYM_TWINS=FILE (tools/dlc_generic.py opt-in; the chain step passes
                   docs/data/symbol_twins.json): exact Xbox -> PC Symbols of the base script pairs before any guess.
                   Without it the converter's guess swaps look-alike names that script 6 uses (Xbox 550 / 551 = PC
                   553 / 552 by the twins; guessed the other way round in 45 words of 8:6)
      --sym-base   run every step with TRUDLC_SYM_BASE=FILE (tools/dlc_generic.py opt-in, md5-checked; the chain step
                   passes docs/data/symbol_base_gpda.json, as step GPDA does): the pinned Symbol base map instead of the
                   Symbol part of the local work/generic/idmap.json. Without it a differently learned idmap leaves calls
                   into script 63 unresolved and step 7 stops at the start-list count (+0x11b20)
  python -I tools/generalbank_s6_port.py check DRM [--rows 5|6]
      only step 8 on a finished file (read only)
Exit: 0 = built and checked, 1 = a step failed or a word differs, 2 = usage.
"""
import hashlib
import os
import struct
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drm_write as DW  # noqa: E402
import script_member_pairs as MP  # noqa: E402

TOOLS = os.path.dirname(os.path.abspath(__file__))
SCRIPT = 6
PORT_SIZE = 75348           # section 8:6 of the port; the offsets below belong to this layout
LABEL_TEXT, LABEL_PATH, BINDING_COUNT, ROW_WORD = 0xc7e0, 0x10cfc, 0xeda4, 0xed20
START_COUNT = 0x11b20       # count word of the construction list (sfi): TU 193, the PC init block brings 182
LABEL_FIELD = 363           # PC field name of the binding (TU 361)
PC_SYMBOL_MAX = 16828       # largest PC base-game Symbol (dlc_generic.DlcIds.PC_SYM_MAX): the label member is DLC-new
LABEL_MEMBER = 102          # index of the label member in the member list of script 6 (the TU path [16417, 361] names it)
CHECK = [
    (LABEL_TEXT, 'label text id', 5172),
    (BINDING_COUNT, 'binding count', 1),
]
# step 7: OFFSET=OLD:NEW for script_word_set.py (the old words are checked)
TITLE_WORDS = 'e948=00000000:00010000,ea50=0000019a:000001b0,ea58=00000000:00010000'
LABEL_WORD = 'c7e0=00000507:00001434'
COUNT_WORD = '11b20=000000b6:000000c1'
PORTED = '8:6,8:20082'      # script 6 and the data section it reads (8:20082 refers only to 8:90, which PC has)


def md5(path):
    h = hashlib.md5()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def arg(argv, key, default=None):
    """value of --key (removed from argv) or default"""
    if key not in argv:
        return default
    k = argv.index(key)
    if k + 1 >= len(argv):
        raise SystemExit('%s needs a value\n  see: python -I tools/generalbank_s6_port.py --help' % key)
    value = argv[k + 1]
    del argv[k:k + 2]
    return value


def plan(pc, steps_dir, out, locmap, symbols, converted, rows):
    """[(number, title, [tool, args...], output file)]"""
    S = lambda name: os.path.join(steps_dir, name)
    tu = converted or S('01_tu_generalbank.drm')
    put = ('drm_put_sections.py', pc, S('02_nof93.drm'), S('03_put.drm'), PORTED, '--xbox',
           'generalbank.drm') + (('--symbols', symbols) if symbols else ())
    words = TITLE_WORDS + ',' + LABEL_WORD + (',ed20=00000005:00000006' if rows == 6 else '') + ',' + COUNT_WORD
    steps = [] if converted else [
        (1, 'convert TU generalbank', ('base_convert_check.py', 'generalbank.drm', 'tu', '--ids', PORTED,
                                       '--out', tu), tu)]
    return steps + [
        (2, 'script 6: remove uigamedata 93', ('script_nop_call.py', tu, S('02_nof93.drm'), '6', '0x7928',
                                               '04000000,0f000400,65000000,*'), S('02_nof93.drm')),
        (3, 'put script 6 / 20082', put, S('03_put.drm')),
        (4, 'script 6: vtable slot 31', ('script_vtable_insert.py', S('03_put.drm'), pc, S('04_vtable.drm'), '6', '31'),
         S('04_vtable.drm')),
        (5, 'script 6: init values', ('script_init_from_pc.py', S('04_vtable.drm'), pc, S('05_init.drm'), '6',
                                      '--xbox', 'generalbank.drm', '--locmap', locmap, '--sym-fields'), S('05_init.drm')),
        (6, 'script 6: text record ids', ('script_uitext_fix.py', '--ported', S('05_init.drm'), S('06_uitext.drm'), '6',
                                          '--locmap', locmap), S('06_uitext.drm')),
        (7, 'script 6: title records, golden entry and start-list count', ('script_word_set.py', S('06_uitext.drm'),
                                                                           out, '6', words), out),
    ]


def check(path, rows=6, out=print):
    """the four golden-shotgun words and the start-list count of section 8:6 in path -> number of differences"""
    D = DW.read(open(path, 'rb').read(), 'le')
    secs = [s for s in D.sections if s.type == 8 and s.id == SCRIPT]
    if len(secs) != 1:
        out('check: %d sections 8:%d in %s' % (len(secs), SCRIPT, path))
        return 1
    d = bytes(secs[0].data)
    if len(d) != PORT_SIZE:
        out('check: section 8:6 has %d bytes, the port has %d - the offsets do not apply (not the TU script 6?)'
            % (len(d), PORT_SIZE))
        return 1
    bad = 0
    words = CHECK[:1] + [(LABEL_PATH, None, None)] + CHECK[1:] + [(ROW_WORD, 'menu row word', rows),
                                                                 (START_COUNT, 'start-list count (TU 193)', 193)]
    for off, what, want in words:
        got = struct.unpack_from('<I', d, off)[0]
        if off == LABEL_PATH:
            ok, want_text = label_path_ok(d, bytes(secs[0].reloc), got)
            what = 'label binding path [member, field]'
        else:
            ok, want_text = got == want, '%08x' % want
        bad += not ok
        out('  +0x%05x %-36s %08x (u16 %5d %5d)  want %s  %s' % (off, what, got, got & 0xffff, got >> 16, want_text,
                                                                  'ok' if ok else 'DIFFERS'))
    out('check %s: %s' % (path, 'the five words are the PC values' if not bad else '%d word(s) differ' % bad))
    return bad


def label_path_ok(d, reloc, got):
    """(ok, text): the member half is the name of member LABEL_MEMBER of this section (the TU-only label member, a
    DLC-new Symbol), the field half is LABEL_FIELD"""
    _, entries = MP.entries(d, reloc, 'le')
    names = [e['name'] for e in entries['members']]
    if len(names) <= LABEL_MEMBER:
        return False, '[member %d of 8:6, %d] (the section has %d members)' % (LABEL_MEMBER, LABEL_FIELD, len(names))
    want = names[LABEL_MEMBER]
    member, field = got & 0xffff, got >> 16
    ok = field == LABEL_FIELD and member == want and want > PC_SYMBOL_MAX
    return ok, '[%d = member %d of 8:6, %d]%s' % (want, LABEL_MEMBER, LABEL_FIELD, path_member_note(names, member, want))


def path_member_note(names, member, want):
    """which member the path names when it is not the label member"""
    if member == want:
        return ''
    where = [str(k) for k, name in enumerate(names) if name == member]
    return ' (the path names %s)' % ('member ' + ', '.join(where) if where else 'no member')


def run_step(n, last, title, cmd, made, log, env=None):
    """run one tool -> True when it exited 0 and wrote its output"""
    line = '[%d/%d] %s: %s' % (n, last, title, ' '.join(cmd))
    print(line, flush=True)
    log.write(line + '\n')
    t0 = time.time()
    r = subprocess.run([sys.executable, '-u', '-I', '-X', 'utf8', os.path.join(TOOLS, cmd[0])] + list(cmd[1:]),
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace',
                       env=env)
    log.write(r.stdout)
    for x in [x for x in r.stdout.splitlines() if x.strip()][-3:]:
        print('        ' + x[:240], flush=True)
    if r.returncode != 0 or not os.path.isfile(made):
        msg = 'step %d failed (exit %d, output %s)' % (n, r.returncode, 'present' if os.path.isfile(made) else 'missing')
        print(msg)
        log.write(msg + '\n')
        return False
    msg = '        -> %s md5 %s (%.0f s)' % (made, md5(made), time.time() - t0)
    print(msg, flush=True)
    log.write(msg + '\n')
    return True


def main(argv):
    argv = list(argv)
    if not argv or '-h' in argv or '--help' in argv:
        print(__doc__)
        return 0 if argv else 2
    rows = int(arg(argv, '--rows', '6'))
    if rows not in (5, 6):
        print('--rows must be 5 or 6')
        return 2
    if argv[0] == 'check':
        if len(argv) != 2:
            print(__doc__)
            return 2
        return 1 if check(argv[1], rows) else 0
    pc, locmap = arg(argv, '--pc'), arg(argv, '--locmap')
    symbols, converted, work = arg(argv, '--symbols'), arg(argv, '--converted'), arg(argv, '--work')
    twins, sym_base = arg(argv, '--sym-twins'), arg(argv, '--sym-base')
    if len(argv) != 1 or not pc:
        print('need OUT_DIR and --pc (unknown or missing: %s)\n  see: python -I tools/generalbank_s6_port.py '
              '--help' % ' '.join(argv))
        return 2
    if not locmap:
        import dlc_generic as DG
        locmap = DG.locmap_path()
    for path, what in ((pc, '--pc'), (locmap, '--locmap'), (symbols, '--symbols'), (converted, '--converted'),
                       (twins, '--sym-twins'), (sym_base, '--sym-base')):
        if path and not os.path.isfile(path):
            print('%s not found: %s' % (what, path))
            return 2
    outdir = argv[0]
    if os.path.isdir(outdir) and os.listdir(outdir):
        print('OUT_DIR is not empty: %s (remove it or name a new folder)' % outdir)
        return 2
    steps_dir = work or os.path.join(outdir, 'steps')
    os.makedirs(outdir, exist_ok=True)
    os.makedirs(steps_dir, exist_ok=True)
    out = os.path.join(outdir, 'generalbank.drm')
    pins = {k: os.path.abspath(v) for k, v in (('TRUDLC_SYM_TWINS', twins), ('TRUDLC_SYM_BASE', sym_base)) if v}
    env = dict(os.environ, **pins) if pins else None
    with open(os.path.join(outdir, 'build_log.txt'), 'a', encoding='utf-8') as log:
        log.write('=== generalbank_s6_port %s pc %s (md5 %s) rows %d sym-twins %s\n'
                  % (time.strftime('%Y-%m-%d %H:%M:%S'), pc, md5(pc), rows, twins or '-'))
        steps = plan(pc, steps_dir, out, locmap, symbols, converted, rows)
        for n, title, cmd, made in steps:
            if not run_step(n, 8, title, cmd, made, log, env):
                return 1
        print('[8/8] check', flush=True)
        bad = check(out, rows, lambda x: (print(x), log.write(x + '\n')))
        res = 'result %s md5 %s' % (out, md5(out))
        print(res)
        log.write(res + '\n')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
