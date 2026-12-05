"""inputmap_evidence.py [TOOLS_DIR] - read-only: which pad sources feed input action records 141 / 145 (the two records
the Xbox TU shadow power S_Update 0x823d7a10 tests for 'held', +0x1a70 / +0x1b30 of the record table) and which PC
actions are bound to the same sources. Reads the Xbox generalbank (TU and retail) and the PC generalbank through
tools/generalbank_tu_data_fix.py (TOOLS_DIR = a checkout's tools/ with real paths; default: the pr_watch worktree).
Prints the bindings and the source descriptors; writes nothing."""
import sys, os, struct
TOOLS = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'tools')
sys.path.insert(0, os.path.abspath(TOOLS))
import generalbank_tu_data_fix as G

X = G.xbox_inputs()
dec = lambda b: tuple(b)          # (action, set, source A, source B)
tu = [dec(b) for b in X['tu_b']]; rt = [dec(b) for b in X['rt_b']]
extra = [dec(b) for b in G.tu_only(X['tu_b'], X['rt_b'])]
print('TU-only bindings (action, set, srcA, srcB):', extra)
used = sorted({x for b in extra for x in b[2:] if x != 0xff})
print('Xbox sources used by them:')
for s in used: print('  src %2d' % s, 'u8 %d u8 %d code %d' % X['tu_s'][s][:3], 'rest', ['%#x' % v for v in X['tu_s'][s][3:]])
print('Xbox retail bindings on the same sources:')
for b in rt:
    if b[2] in used or b[3] in used: print('  action %3d set %2d srcA %3d srcB %3d' % b)
PCD = G.load_generalbank('pc')
m = G.pc_map(PCD)
pcb = [dec(b) for b in m['binds']]
print('PC bindings on the same sources (PC DTP 47):')
for b in pcb:
    if b[2] in used or b[3] in used: print('  action %3d set %2d srcA %3d srcB %3d' % b)
print('PC source descriptors (same index):')
for s in used: print('  src %2d' % s, 'u8 %d u8 %d code %d' % m['srcs'][s][:3], 'rest', ['%#x' % v for v in m['srcs'][s][3:]],
                     'equal to TU' if m['srcs'][s] == X['tu_s'][s] else 'DIFFERENT')
print('PC actions 141..147 bound at all:', [b for b in pcb if 141 <= b[0] <= 147])
print('All Xbox sources (index: u8 u8 code):', ['%d:%d/%d/%d' % ((i,) + X['tu_s'][i][:3]) for i in range(len(X['tu_s']))])
