#!/usr/bin/env python3
"""inputmap_evidence.py [TOOLS_DIR]  - read-only evidence for stage 47 `padshadow`: which pad sources feed the input
action records 141 / 145 (the records the TU shadow update 0x823d7a10 tests at 0x823d7b6c..0x823d7b98, +0x1a70 /
+0x1b30 of the record table) and which PC actions are bound to the same sources.
Reads the Xbox generalbank (TU and retail, DTP 48) and the PC generalbank (DTP 47) through tools/generalbank_tu_data_fix.py
(TOOLS_DIR = a checkout's tools/ whose /path/to/ placeholders point at real folders; default: the tools/ of this checkout).
Prints the bindings and the source descriptors and checks the facts the stage relies on; writes nothing.
Exit 0 = every fact holds, 1 = one does not, 2 = the game files are not reachable."""
import os
import sys

TOOLS = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'tools')
sys.path.insert(0, os.path.abspath(TOOLS))
import generalbank_tu_data_fix as G  # noqa: E402


def main():
    try:
        X = G.xbox_inputs()
        pc = G.pc_map(G.load_generalbank('pc'))
    except (OSError, AttributeError, TypeError) as e:
        print('game files not reachable: %r' % e)
        return 2
    extra = [tuple(b) for b in G.tu_only(X['tu_b'], X['rt_b'])]
    pcb = [tuple(b) for b in pc['binds']]
    print('TU-only bindings (action, set, source A, source B):', extra)
    for s in (32, 33):
        print('source %d: TU %s, PC %s' % (s, X['tu_s'][s][:3], pc['srcs'][s][:3]))
    print('PC bindings of actions 21 / 22 / 141 / 145:', [b for b in pcb if b[0] in (21, 22, 141, 145)])
    print('PC bindings on sources 32 / 33:', [b for b in pcb if b[2] in (32, 33) or b[3] in (32, 33)])
    facts = [
        ('TU binds 141 <- source 32 and 145 <- source 33 (set 17)', (141, 17, 32, 255) in extra and (145, 17, 33, 255) in extra),
        ('sources 32 / 33 = pad codes 7 / 6 (RIGHT / LEFT_SHOULDER), the same descriptors on the PC',
         X['tu_s'][32][2] == 7 and X['tu_s'][33][2] == 6 and pc['srcs'][32] == X['tu_s'][32] and pc['srcs'][33] == X['tu_s'][33]),
        ('PC set-1 action 22 <- source 32 only, action 21 <- source 33 only (no keyboard source)',
         [b for b in pcb if b[0] == 22] == [(22, 1, 32, 255)] and [b for b in pcb if b[0] == 21] == [(21, 1, 33, 255)]),
        ('no other PC action on sources 32 / 33', sorted(b[0] for b in pcb if b[2] in (32, 33) or b[3] in (32, 33)) == [21, 22]),
    ]
    for name, ok in facts:
        print('%s %s' % ('PASS' if ok else 'FAIL', name))
    print('%d / %d PASS' % (sum(ok for _n, ok in facts), len(facts)))
    return 0 if all(ok for _n, ok in facts) else 1


if __name__ == '__main__':
    sys.exit(main())
