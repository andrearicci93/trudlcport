#!/usr/bin/env python3
"""patch_exe_shadow.py IN.exe OUT.exe --stage {1,2,3,4,5,6} [--vk 0x10] [--no-markup-params]

Porta nel tru.exe PC il minimo del codice C++ del Title Update Xbox per l'aggancio del doppelganger alle rock vein
(DLC2, classe 'doppelganger_casual', flag game+0x1244).  Ogni stadio include i precedenti.  Non scrive mai su IN.

IN  = work/ws/dlc2_tuport/spec_load/out/tru_b158_tuload.exe  (md5 7f3dcdc5eff4ba942620fe1266aa18b0)
      = tru_b157_wall_dlc2data.exe + sezione .tuload (hook A/C + voce classe 38 + W ctor-flag).
OUT = IN + nuova sezione PE ".tuext" (RWX, 0x8000 byte, VA 0x1237000) + patch puntuali, tutte con asserzione sui byte originali.

Dipendenze di build: python3 + pefile non necessario (PE parsato a mano), clang (macOS, target i386) tramite asmx.py
(assembla il sorgente Intel in questo file, applica le rilocazioni).  I byte prodotti sono deterministici; md5 stampato.

STADIO 1 (sicurezza, nessun cambio di comportamento visibile):
  - tabelle condizioni/azioni estese e copiate in .tuext; i 6 'push imm32' di 0x768b60 puntano alle copie.
      cond A 12B (id,group,fn): +13 righe TU-only (0x418-0x420, 0x7d5, 0x7d6, 0x7dd, 0x961), fn = stub 'return 0'
      cond B 12B: +5 righe (0x41f, 0x420, 0x7d5, 0x7dd, 0x961)
      8B A: +0x3f1 +0x40f (fn = ret 0x6457a0 come le altre azioni nop); 8B B: +0x40f
      28B A: +8 righe (0xf3 0xf4 0xf5 0x3f9 0x3fa 0x3fb 0x3fc 0x836), tutti gli slot a 0 (= azione non fa nulla, lo slot nullo e' saltato)
      28B B: invariata (puntatore invariato)
  - guardia nel dispatcher condizioni 0x785920 (0x785967): se fn==0 (id non registrato) la condizione vale FALSE invece di 'call 0' (crash EIP=0).
STADIO 2 (S' + condizioni funzionali): modulo ombra con stato in memoria dedicata (sezione .tuext, NON game+0x508):
  - hook per-frame: 0x7228ae 'call 0x7227d0' (update Lara dentro 0x722870) -> hook_lara = update originale + shadow_update (solo se [game+0x1244]!=0)
  - S (0x80 B, layout Xbox) a .tuext+0x6710, P (parametri statici SPEC_S 3.) a +0x6790, puntatore globale sptr a +0x6700, chiave gkey (= game) a +0x6704:
    S viene (ri)inizializzato quando game cambia (nuova Lara)
  - input 'tenuto' = SHIFT: GetAsyncKeyState(VK_SHIFT) risolta al volo (GetModuleHandleA/GetProcAddress dalla IAT dell'exe), solo se la finestra in primo
    piano e' del processo corrente e [0x8ab4e6]!=0.  IPOTESI: nessun record PC (141/145) e' dimostrabilmente SHIFT.
  - 0x416 / 0x417: ENTRY delle funzioni reali 0x7655c0 / 0x765600 -> jmp a cave che esegue l'istruzione spostata e, se game.flag!=0, risponde con S'.b0 / S'.b6;
    con flag==0 salta a 0x7655c5 / 0x765605 (ramo originale identico)
  - nuove: 0x41f (thunk), 0x420 (thunk), 0x419..0x41e (diretta, group 0x14), 0x961 (diretta, ritorna 0), 0x7d5/0x7dd/0x7d6 (thunk, semplificate), 0x418 (sempre vera)
STADIO 3: azione 0x3fa (update f1=f2, exit f3) funzionale su S' (drain assoluto 0x410 / percentuale 0x411, cooldown 0x414, livello L5 0x413);
  0x3fb 0x3fc 0x3f9 0xf3 0xf4 0xf5 0x836 restano no-op (movimento VMX128 non portato, vedi rapporto).
STADIO 4 (TM nativo a 10 slot, SPEC_TM opzione A): P1 alloc 0x1c->0x28 (0x722631), P2 sette loop 7->10, P3 flag di registrazione 0x71->0x3f1
  (2 siti), P4 getter cfg nuovo (tm_cfg_getter) al posto della call 0x6ecc10 nel ctor TM (0x71dc5d): 0..5 = originale, 6 -> tuning+0x468,
  7 -> tuning+0x478, 8/9 -> tabella override (sec_tmovr, di norma vuota -> cfg 0), P5 'push 6'->'push 7' negli utenti del vecchio slot 6
  (0x765a0d, 0x765a29, 0x76d9b6, 0x71d8c2).  Le cond 0x7d5/0x7dd/0x7d6/0x418 diventano reali (SPEC_COND 3.5, 3.7-3.9): slot 6 = vena;
  G+0x1280 / G+0x1284 (campi TU) NON esistono sul PC (G+0x1280.. sono usati da altro codice PC): shadow in .tuext (sec_g1280/sec_g1284),
  scritti solo dalle azioni non portate (0xf3-0xf5 / 0x3f9) -> restano 0.
STADIO 5 (azioni di movimento reali, SPEC_MOVE 'PRONTO PER IMPLEMENTAZIONE'): 0xf3 0xf4 0xf5 0x3f9 0x3fb 0x3fc 0x836 + helper (stage5_src.py) scrivono il WARP RECORD
  (pos +0x00, quat +0x10, end +0x20, modo +0x24) che il consumer PC 0x43b870 gia' legge; righe 28B registrate al posto dei no-op; sec_g1280 (int steps) e
  sec_g1284 (weakref) ora scritti -> cond 0x418/0x7dd reali.  --vk: VK di 'held' (GetAsyncKeyState) per S' (default 0x10 = SHIFT, ipotesi).
STADIO 6 (markup tipo 22/23 = rock vein / wall run, stage6_src.py): cond 0x262 param 607/608 (0x782810, tabella salti), TRMarkupManager slot 8/0/1/2 + GetMarkupParams 0x5d5930
  come nel TU (vedi stage6_src.py per le 9 patch S6a-S6f).  --no-markup-params omette S6f.
"""
import sys, struct, hashlib, os, json, argparse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from asmx import assemble
from stage5_src import STAGE5_SRC, STAGE5_ACTS, stage5_data
from stage6_src import STAGE6_SRC
from stage7_src import STAGE7_SRC, stage7_data
STAGE8_SRC = r'''
.globl s8_actnull
s8_actnull:                       # S8: sostituisce 'mov edx,[edi+0x4c]; cmp edx,[0xfaf02c]' a 0x785dc6 (loop azioni 0x785cc0): chiave non registrata (edi=0) -> record saltato invece di null deref
  test edi, edi
  je ext_785e01
  mov edx, dword ptr [edi+0x4c]
  cmp edx, dword ptr [ext_faf02c]
  jmp ext_785dcf
'''

IB = 0x400000
IN_MD5 = '7f3dcdc5eff4ba942620fe1266aa18b0'
SEC_NAME = b'.tuext\0\0'
SEC_RVA = 0xE37000
SEC_VA = IB + SEC_RVA
SEC_SIZE = 0xA000
SEC_CHAR = 0xE0000060          # code | init data | exec | read | write

# ---- layout della sezione (offset dal VA di sezione) ----
OFF_A12, OFF_B12, OFF_A8, OFF_B8, OFF_A28 = 0x0000, 0x1000, 0x1600, 0x1B00, 0x1D00
OFF_G12, OFF_G8, OFF_G28 = 0x3200, 0x4200, 0x5000
OFF_DATA = 0x6700
OFF_CODE = 0x6B00
DATA_SZ = 0x400

# ---- tabelle PC originali (VA) e punti di registrazione ----
TAB = dict(A12=0x8B2CE8, B12=0x8B2838, A8=0x8B2280, B8=0x8B26E0, A28=0x8B0A50, B28=0x8B1E00,
           G12=0x8B57E0, G8=0x8B6650, G28=0x8B4200)
PUSH_SITES = {'A12': 0x768B81, 'A8': 0x768B8D, 'A28': 0x768B99, 'B12': 0x768BD6, 'B8': 0x768BE2, 'B28': 0x768BEE,
              'G12': 0x787342, 'G8': 0x787359, 'G28': 0x787369}
UNHANDLED_COND = 0x782140      # fn 'unhandled condition' (default delle tabelle globali)
DEFAULT_ACT = 0x781D10         # fn default degli slot azione (tabelle globali e sentinella)
GENERIC8 = 0x786F30            # fn 8B 'applica markup' generica (equivalente PC di Xbox 0x82488dc0)
DEFAULT8 = 0x784CF0            # fn 8B di default (equivalente PC di Xbox 0x82488d28)
NEW_G12 = [(0x41F, 0x7D0), (0x420, 0x7D0), (0x418, 0x7D0), (0x419, 0x7D0), (0x41A, 0x7D0), (0x41B, 0x7D0), (0x41C, 0x7D0), (0x41D, 0x7D0),
           (0x41E, 0x7D0), (0x7D5, 0x7D0), (0x7DD, 0x7D0), (0x7D6, 0x7D0), (0x961, 0x960)]
NEW_G8 = [(0x11E, GENERIC8), (0x3F1, GENERIC8), (0x40F, DEFAULT8), (0x410, GENERIC8), (0x411, GENERIC8), (0x412, GENERIC8),
          (0x413, GENERIC8), (0x414, GENERIC8), (0x415, GENERIC8)]
NEW_G28 = [0xF3, 0xF4, 0xF5, 0x3FB, 0x3F9, 0x3FA, 0x3FC, 0x836]
SENT12 = (0, 0, 0x782140)
SENT8 = (0, 0x784CF0)
SENT28 = (0, 0x781D10, 0x781D10, 0x781D10, 0x781D10, 0x781D10, 0x781D10)
NOP8 = 0x6457A0

# righe solo-TU (id, group) [SPEC_COND tabs3.py cond_tabs_ok.json]
NEW_A12 = [(0x418, 0x7D0), (0x419, 0x7D0), (0x41A, 0x7D0), (0x41B, 0x7D0), (0x41C, 0x7D0), (0x41D, 0x7D0), (0x41E, 0x7D0),
           (0x41F, 0x7D0), (0x420, 0x7D0), (0x7D5, 0x7D0), (0x7D6, 0x7D0), (0x7DD, 0x7D0), (0x961, 0x960)]
NEW_B12 = [(0x41F, 0x7D0), (0x420, 0x7D0), (0x7D5, 0x7D0), (0x7DD, 0x7D0), (0x961, 0x960)]
NEW_A8 = [0x3F1, 0x40F]
NEW_B8 = [0x40F]
NEW_A28 = [0xF3, 0xF4, 0xF5, 0x3F9, 0x3FA, 0x3FB, 0x3FC, 0x836]

GUARD_SITE = 0x785967
GUARD_ORIG = bytes.fromhex('ff542420' '83c40c')        # call [esp+0x20]; add esp,0xc
GUARD_RET = 0x78596E


class PE:
    def __init__(s, d):
        s.d = bytearray(d); s.pe = struct.unpack_from('<I', s.d, 0x3c)[0]
        assert s.d[s.pe:s.pe + 4] == b'PE\0\0'
        s.n = struct.unpack_from('<H', s.d, s.pe + 6)[0]; s.osz = struct.unpack_from('<H', s.d, s.pe + 20)[0]
        s.sec0 = s.pe + 24 + s.osz; s.opt = s.pe + 24
        s.secs = []
        for i in range(s.n):
            o = s.sec0 + 40 * i; nm = bytes(s.d[o:o + 8]); vs, va, rs, ro = struct.unpack_from('<IIII', s.d, o + 8)
            s.secs.append((nm, vs, va, rs, ro, struct.unpack_from('<I', s.d, o + 36)[0]))

    def off(s, va):
        for nm, vs, v, rs, ro, ch in s.secs:
            if IB + v <= va < IB + v + max(vs, rs):
                assert va - IB - v < rs, hex(va)
                return ro + va - IB - v
        raise KeyError(hex(va))

    def rd(s, va, n): o = s.off(va); return bytes(s.d[o:o + n])
    def wr(s, va, b): o = s.off(va); s.d[o:o + len(b)] = b
    def u32(s, va): return struct.unpack('<I', s.rd(va, 4))[0]


def read_rows(p, va, nfld, term_check):
    rows = []
    while True:
        r = struct.unpack('<%dI' % nfld, p.rd(va, 4 * nfld)); rows.append(r); va += 4 * nfld
        if r[0] == 0: break
        assert len(rows) < 1000
    assert rows[-1] == term_check, (hex(va), rows[-1])
    return rows


def pack_rows(rows): return b''.join(struct.pack('<%dI' % len(r), *r) for r in rows)


class Layout:
    def __init__(s):
        s.sec = bytearray(SEC_SIZE)
        s.syms = {}
        s.data = SEC_VA + OFF_DATA
    def put(s, off, b):
        assert not any(s.sec[off:off + len(b)]), 'sovrapposizione a %#x' % off
        s.sec[off:off + len(b)] = b


def build(inp, outp, stage, vk=0x10, markup_params=True):
    d = open(inp, 'rb').read()
    assert hashlib.md5(d).hexdigest() == IN_MD5, 'IN inatteso ' + hashlib.md5(d).hexdigest()
    p = PE(d)
    assert p.n == 7 and p.secs[-1][0].startswith(b'.tuload')
    nm, vs, va, rs, ro, ch = p.secs[-1]
    assert IB + SEC_RVA == IB + ((va + max(vs, rs) + 0xFFF) & ~0xFFF), 'RVA nuova sezione'
    assert ro + rs == len(d), (hex(ro + rs), hex(len(d)))
    new_ro = len(d); assert new_ro % 0x1000 == 0
    hdr_end = p.sec0 + 40 * p.n
    assert hdr_end + 40 <= 0x1000 and bytes(p.d[hdr_end:hdr_end + 40]) == b'\0' * 40
    L = Layout()
    S = {}      # simboli per assemblaggio
    changes = []   # (va, orig, new, descr)

    def patch(va, orig, new, descr):
        assert p.rd(va, len(orig)) == orig, (descr, hex(va), p.rd(va, len(orig)).hex())
        assert len(orig) == len(new)
        p.wr(va, new); changes.append((va, orig, new, descr))

    # ---------------- codice (assemblato dopo aver fissato le etichette) ----------------
    code_src = [STAGE1_SRC]
    ext = {}
    if stage >= 2:
        code_src.append(STAGE2_SRC)
    if stage >= 3:
        code_src.append(STAGE3_SRC)
    if stage >= 4:
        code_src.append(STAGE4_SRC)
    if stage >= 5:
        code_src.append(STAGE5_SRC)
    if stage >= 6:
        code_src.append(STAGE6_SRC)
    if stage >= 7:
        code_src.append(STAGE7_SRC)
    if stage >= 8:
        code_src.append(STAGE8_SRC)
    # simboli esterni EXT_xxxxxxxx -> indirizzo
    S.update(sec_data=SEC_VA + OFF_DATA)
    code_va = SEC_VA + OFF_CODE
    # il sorgente usa ext_<hex> e sec_<nome>: risolviamo in assemble() con un dict riempito automaticamente
    import re
    src = '\n'.join(code_src)
    for m in set(re.findall(r'\bext_([0-9a-fA-F]+)\b', src)):
        S['ext_' + m] = int(m, 16)
    S.update(data_syms())
    code, labels = assemble(src, code_va, S)
    assert len(code) <= SEC_SIZE - OFF_CODE, len(code)
    if stage >= 5 and vk != 0x10:       # VK di 'held' (sh_held: push 0x10; call [sec_api]) - default SHIFT
        assert 0 < vk < 0xff
        pat = b'\x6a\x10\xff\x15' + struct.pack('<I', S['sec_api'])
        assert code.count(pat) == 1, code.count(pat)
        code = code.replace(pat, b'\x6a' + bytes([vk]) + pat[2:])
    L.put(OFF_CODE, code)

    # ---------------- tabelle estese ----------------
    stub0 = labels['stub_false']
    fnmap = stage_fnmap(stage, labels)
    A12 = read_rows(p, TAB['A12'], 3, SENT12)[:-1]
    B12 = read_rows(p, TAB['B12'], 3, SENT12)[:-1]
    A8 = read_rows(p, TAB['A8'], 2, SENT8)[:-1]
    B8 = read_rows(p, TAB['B8'], 2, SENT8)[:-1]
    A28 = read_rows(p, TAB['A28'], 7, SENT28)[:-1]
    G12 = read_rows(p, TAB['G12'], 3, SENT12)[:-1]
    G8 = read_rows(p, TAB['G8'], 2, SENT8)[:-1]
    G28 = read_rows(p, TAB['G28'], 7, SENT28)[:-1]
    cnt = (len(A12), len(B12), len(A8), len(B8), len(A28), len(G12), len(G8), len(G28))
    assert cnt == (285, 99, 139, 40, 179, 307, 332, 199), cnt
    ids = lambda rows: {r[0] for r in rows}
    for i, g in NEW_A12: assert i not in ids(A12), hex(i)
    for i, g in NEW_B12: assert i not in ids(B12), hex(i)
    for i, g in NEW_G12: assert i not in ids(G12), hex(i)
    for i in NEW_A8: assert i not in ids(A8)
    for i in NEW_B8: assert i not in ids(B8)
    for i, f in NEW_G8: assert i not in ids(G8), hex(i)
    for i in NEW_A28: assert i not in ids(A28)
    for i in NEW_G28: assert i not in ids(G28)
    rows = {
        'A12': A12 + [(i, g, fnmap.get(('c', i), stub0)) for i, g in NEW_A12] + [SENT12],
        'B12': B12 + [(i, g, fnmap.get(('c', i), stub0)) for i, g in NEW_B12] + [SENT12],
        'A8': A8 + [(i, NOP8) for i in NEW_A8] + [SENT8],
        'B8': B8 + [(i, NOP8) for i in NEW_B8] + [SENT8],
        'A28': A28 + [(i, *fnmap.get(('a', i), (0, 0, 0, 0, 0, 0))) for i in NEW_A28] + [SENT28],
        'G12': G12 + [(i, g, UNHANDLED_COND) for i, g in NEW_G12] + [SENT12],
        'G8': G8 + list(NEW_G8) + [SENT8],
        'G28': G28 + [(i, *([DEFAULT_ACT] * 6)) for i in NEW_G28] + [SENT28],
    }
    offs = dict(A12=OFF_A12, B12=OFF_B12, A8=OFF_A8, B8=OFF_B8, A28=OFF_A28, G12=OFF_G12, G8=OFF_G8, G28=OFF_G28)
    limit = dict(A12=OFF_B12, B12=OFF_A8, A8=OFF_B8, B8=OFF_A28, A28=OFF_G12, G12=OFF_G8, G8=OFF_G28, G28=OFF_DATA)
    newva = {}
    for k, r in rows.items():
        b = pack_rows(r)
        L.put(offs[k], b); newva[k] = SEC_VA + offs[k]
        assert offs[k] + len(b) <= limit[k], (k, hex(offs[k] + len(b)))
    # push imm32 di registrazione (B28 non estesa: puntatore invariato)
    for k, site in PUSH_SITES.items():
        orig = b'\x68' + struct.pack('<I', TAB[k])
        if k == 'B28':
            assert p.rd(site, 5) == orig
            continue
        patch(site, orig, b'\x68' + struct.pack('<I', newva[k]), 'push tabella ' + k)
    tabs = {k: (offs[k], r) for k, r in rows.items()}

    # ---------------- guardia dispatcher ----------------
    patch(GUARD_SITE, GUARD_ORIG + b'', jmp_to(GUARD_SITE, labels['guard_cave'], 7), 'guardia fn==0 nel dispatcher 0x785920')
    # (l'originale e' 4+3 byte: call [esp+0x20]; add esp,0xc)

    # ---------------- stadio 2/3: hook ----------------
    if stage >= 2:
        apply_stage2(p, patch, labels, L)
    if stage >= 3:
        apply_stage3(p, patch, labels, L)
    if stage >= 4:
        apply_stage4(p, patch, labels, L)
    if stage >= 5:
        apply_stage5(p, patch, labels, L)
    if stage >= 6:
        apply_stage6(p, patch, labels, L, markup_params)
    if stage >= 7:
        apply_stage7(p, patch, labels, L)
    if stage >= 8:
        apply_stage8(p, patch, labels, L)

    # ---------------- sezione PE ----------------
    hdr = SEC_NAME + struct.pack('<IIIIIIHHI', SEC_SIZE, SEC_RVA, SEC_SIZE, new_ro, 0, 0, 0, 0, SEC_CHAR)
    assert len(hdr) == 40
    p.d[hdr_end:hdr_end + 40] = hdr
    struct.pack_into('<H', p.d, p.pe + 6, p.n + 1)
    soi = p.opt + 56
    assert struct.unpack_from('<I', p.d, soi)[0] == SEC_RVA
    struct.pack_into('<I', p.d, soi, SEC_RVA + SEC_SIZE)
    soc = p.opt + 4
    struct.pack_into('<I', p.d, soc, struct.unpack_from('<I', p.d, soc)[0] + SEC_SIZE)
    p.d += bytes(L.sec)
    open(outp, 'wb').write(p.d)
    md5 = hashlib.md5(p.d).hexdigest()
    meta = dict(stage=stage, vk=vk, markup_params=bool(markup_params), md5=md5, size=len(p.d), labels={k: hex(v) for k, v in labels.items()},
                changes=[(hex(v), o.hex(), n.hex(), dsc) for v, o, n, dsc in changes],
                tables={k: dict(va=hex(newva[k]), rows=len(r[1])) for k, r in tabs.items()}, code_len=len(code))
    json.dump(meta, open(outp + '.json', 'w'), indent=1)
    return meta


def jmp_to(site, target, length):
    assert length >= 5
    return b'\xe9' + struct.pack('<i', target - (site + 5)) + b'\x90' * (length - 5)


# =====================================================================================
# sorgenti assembler
# =====================================================================================
def data_syms():
    """simboli dei dati in sezione (stadio 2+); definiti sempre, innocui nello stadio 1."""
    b = SEC_VA + OFF_DATA
    return dict(sec_sptr=b + 0x00, sec_gkey=b + 0x04, sec_S=b + 0x10, sec_P=b + 0x90, sec_api=b + 0x120, sec_k=b + 0x140,
                sec_s_user32=b + 0x180, sec_s_gaks=b + 0x18b, sec_s_gfw=b + 0x19c, sec_s_gwtp=b + 0x1b0,
                sec_tmovr=b + 0x200, sec_g1280=b + 0x208, sec_g1284=b + 0x20c,
                sec_mv_ident=b + 0x240, sec_mv_zaxis=b + 0x250, sec_mv_k=b + 0x260, sec_mv_c=b + 0x270, sec_mv_dbl=b + 0x280, sec_k1=b + 0x2b0, sec_k2=b + 0x2b4)


def stage_fnmap(stage, labels):
    m = {}
    if stage >= 2:
        for i, lab in STAGE2_CONDS.items():
            m[('c', i)] = labels[lab]
    if stage >= 3:
        for i, slots in STAGE3_ACTS.items():
            m[('a', i)] = tuple(labels[x] if x else 0 for x in slots)
    if stage >= 4:
        for i, lab in STAGE4_CONDS.items():
            m[('c', i)] = labels[lab]          # sostituisce gli stub semplificati dello stadio 2
    if stage >= 5:
        for i, slots in STAGE5_ACTS.items():
            m[('a', i)] = tuple(labels[x] if x else 0 for x in slots)
    return m


STAGE1_SRC = r'''
.globl stub_false
stub_false:                       # bool __cdecl fn(this,cache,rec) -> false
  xor eax, eax
  ret
.globl guard_cave
guard_cave:                       # sostituisce 'call [esp+0x20]; add esp,0xc' a 0x785967
  mov eax, dword ptr [esp+0x20]
  test eax, eax
  je 1f
  call eax
  add esp, 0xc
  jmp ext_78596e
1:
  add esp, 0xc
  xor eax, eax
  jmp ext_78596e
'''
# =====================================================================================
# STADIO 2: modulo ombra S' (stato in memoria dedicata, NON in game+0x508), condizioni funzionali
# Convenzione interna: esi = &S, edi = game ([0xfadb58]); le sh_* preservano esi/edi/ebx e sporcano eax/ecx/edx/xmm0-3.
# S = copia del layout Xbox (SPEC_S 1.): +4 flags, +8 energia, +0xc snapshot, +0x10 cooldown, +0x14 latch, +0x38 timer,
# +0x40.. 7 coppie float (livelli time-scale; solo contabilita', nessun effetto sul mondo), +0x78 non usato.
# P = parametri statici (SPEC_S 3.), in sezione.
# =====================================================================================
def _thunk(name, real):
    return '''
.globl %(n)s
%(n)s:                            # thunk cond: replica 0x7655e0 (wrapper 0x782d70 con realfn)
  mov eax, dword ptr [esp+0xc]
  mov ecx, dword ptr [esp+8]
  mov edx, dword ptr [esp+4]
  .byte 0x68
  .long %(r)s
  push eax
  push ecx
  push edx
  call ext_782d70
  add esp, 0x10
  ret
''' % dict(n=name, r=real)


STAGE2_SRC = r'''
.globl sh_gets
sh_gets:                          # eax = &S se game valido, flag!=0 e S inizializzato per questo game; altrimenti 0
  mov eax, dword ptr [ext_fadb58]
  test eax, eax
  je .Lg0
  cmp byte ptr [eax+0x1244], 0
  je .Lg0
  cmp dword ptr [sec_gkey], eax
  jne .Lg0
  mov eax, dword ptr [sec_sptr]
  ret
.Lg0:
  xor eax, eax
  ret

.globl sh_init
sh_init:                          # edi = game: azzera S, energia 1000, livelli -1.0, pubblica sptr/gkey
  mov edx, edi
  mov edi, offset sec_S
  xor eax, eax
  mov ecx, 0x20
  rep stosd
  mov edi, edx
  mov esi, offset sec_S
  mov eax, 0x447a0000
  mov dword ptr [esi+8], eax
  mov dword ptr [esi+0xc], eax
  mov eax, 0xbf800000
  mov ecx, 14
  lea edx, [esi+0x40]
.Lini:
  mov dword ptr [edx], eax
  add edx, 4
  dec ecx
  jne .Lini
  mov dword ptr [sec_gkey], edi
  mov dword ptr [sec_sptr], esi
  ret

.globl sh_cutscene
sh_cutscene:                      # al=1 se cutscene attiva ([0xe7f1c0] ptr: +0xdd byte != 0 e +0x2c != -1)
  mov eax, dword ptr [ext_e7f1c0]
  test eax, eax
  je .Lcs0
  cmp byte ptr [eax+0xdd], 0
  je .Lcs0
  cmp dword ptr [eax+0x2c], -1
  je .Lcs0
  mov eax, 1
  ret
.Lcs0:
  xor eax, eax
  ret

.globl sh_shcond
sh_shcond:                        # 823df8f8 (ramo flag!=0) = variante di 0x6f2800; edi = game; al
  mov eax, dword ptr [edi+0x500]
  test eax, eax
  je .Lsc0
  cmp dword ptr [edi+0x504], 0
  je .Lsc0
  mov ecx, dword ptr [eax+0x134]
  cmp ecx, 12
  je .Lsc0
  cmp ecx, 7
  je .Lsc0
  mov edx, dword ptr [edi+0x504]
  mov eax, dword ptr [edx+0x1fc]
  test eax, 0x41000600            # bit9 | bit10 | bit24 | bit30
  jne .Lsc1
  cmp ecx, -1
  je .Lsc0
  movss xmm0, dword ptr [edi+0x588]
  xorps xmm1, xmm1
  comiss xmm0, xmm1
  ja .Lsc1
  cmp byte ptr [ext_8ab4e6], 0
  je .Lsc0
  test byte ptr [ext_e7f144], 1
  jne .Lsc0
  cmp byte ptr [ext_e7f143], 4
  je .Lsc0
  mov eax, dword ptr [ext_a02b68]
  mov ecx, dword ptr [eax+0x18]
  mov edx, dword ptr [ecx]
  mov eax, dword ptr [edx+0x630]
  and eax, 4
  shr eax, 2
  ret
.Lsc1:
  mov eax, 1
  ret
.Lsc0:
  xor eax, eax
  ret

.globl sh_held
sh_held:                          # al=1 se SHIFT (VK_SHIFT) e' tenuto, la finestra del gioco e' in primo piano, input abilitato
  push ebx
  cmp byte ptr [ext_8ab4e6], 0
  je .Lh0
  mov eax, dword ptr [sec_api+0xc]
  cmp eax, 1
  je .Lhready
  cmp eax, 2
  je .Lh0
  .byte 0x68
  .long sec_s_user32
  call dword ptr [ext_83e1f4]     # GetModuleHandleA
  test eax, eax
  je .Lhfail
  mov ebx, eax
  .byte 0x68
  .long sec_s_gaks
  push ebx
  call dword ptr [ext_83e08c]     # GetProcAddress
  test eax, eax
  je .Lhfail
  mov dword ptr [sec_api], eax
  .byte 0x68
  .long sec_s_gfw
  push ebx
  call dword ptr [ext_83e08c]
  test eax, eax
  je .Lhfail
  mov dword ptr [sec_api+4], eax
  .byte 0x68
  .long sec_s_gwtp
  push ebx
  call dword ptr [ext_83e08c]
  test eax, eax
  je .Lhfail
  mov dword ptr [sec_api+8], eax
  mov dword ptr [sec_api+0xc], 1
.Lhready:
  call dword ptr [sec_api+4]      # GetForegroundWindow
  test eax, eax
  je .Lh0
  .byte 0x68
  .long sec_api+0x14
  push eax
  call dword ptr [sec_api+8]      # GetWindowThreadProcessId(hwnd, &pid)
  call dword ptr [ext_83e12c]     # GetCurrentProcessId
  cmp eax, dword ptr [sec_api+0x14]
  jne .Lh0
  push 0x10
  call dword ptr [sec_api]        # GetAsyncKeyState(VK_SHIFT)
  movzx eax, ax
  shr eax, 15
  and eax, 1
  pop ebx
  ret
.Lhfail:
  mov dword ptr [sec_api+0xc], 2
.Lh0:
  xor eax, eax
  pop ebx
  ret

.globl sh_canact
sh_canact:                        # CanActivate 823d8120: al
  mov eax, dword ptr [esi+4]
  test eax, 0x200
  je .Lca1
  movss xmm0, dword ptr [esi+8]
  comiss xmm0, dword ptr [sec_P+0x28]
  jbe .Lca0
.Lca1:
  and eax, 0xfffffdff
  mov dword ptr [esi+4], eax
  mov eax, 1
  ret
.Lca0:
  xor eax, eax
  ret

.globl sh_activate
sh_activate:                      # Activate 823d7d40 (senza suoni/HUD/broadcast/time-scale)
  test dword ptr [esi+4], 1
  jne .Lac9
  call sh_cutscene
  test al, al
  jne .Lac9
  movss xmm0, dword ptr [edi+0x628]
  xorps xmm1, xmm1
  comiss xmm0, xmm1
  jbe .Lac9
  mov eax, dword ptr [sec_P+0x40]
  mov dword ptr [esi+0x40], eax
  mov eax, dword ptr [sec_P+0x3c]
  mov dword ptr [esi+0x44], eax
  mov eax, dword ptr [esi+8]
  mov dword ptr [esi+0xc], eax
  or dword ptr [esi+4], 1
.Lac9:
  ret

.globl sh_stopshadow
sh_stopshadow:                    # StopShadow 823d9438
  test dword ptr [esi+4], 0x40
  je .Lss9
  mov eax, 0xbf800000
  mov dword ptr [esi+0x58], eax
  mov dword ptr [esi+0x5c], eax
  and dword ptr [esi+4], 0xffffffbf
.Lss9:
  ret

.globl sh_startshadow
sh_startshadow:                   # StartShadow 823d9348
  test dword ptr [esi+4], 0x40
  jne .Lst9
  test dword ptr [esi+4], 1
  je .Lst9
  mov eax, 0xbf800000
  mov dword ptr [esi+0x58], eax
  mov eax, dword ptr [sec_P+0x38]
  mov dword ptr [esi+0x5c], eax
  or dword ptr [esi+4], 0x40
.Lst9:
  ret

.globl sh_9050
sh_9050:                          # 823d9050 (solo bookkeeping)
  mov eax, 0xbf800000
  mov dword ptr [esi+0x50], eax
  mov dword ptr [esi+0x54], eax
  and dword ptr [esi+4], 0xfffffffb
  ret

.globl sh_stop
sh_stop:                          # Stop 823d7fb8
  test dword ptr [esi+4], 1
  je .Lsp9
  call sh_stopshadow
  test dword ptr [esi+4], 2
  je .Lsp1
  call sh_9050
.Lsp1:
  mov eax, 0xbf800000
  mov dword ptr [esi+0x40], eax
  mov dword ptr [esi+0x44], eax
  movss xmm0, dword ptr [esi+8]
  xorps xmm1, xmm1
  comiss xmm0, xmm1
  ja .Lsp2
  or dword ptr [esi+4], 0x200
.Lsp2:
  and dword ptr [esi+4], 0xfffffffe
  mov eax, 0x447a0000
  mov dword ptr [esi+0xc], eax
.Lsp9:
  ret

.globl sh_drain
sh_drain:                         # Drain 823d8380: xmm0 = quantita'
  movss xmm1, dword ptr [esi+8]
  subss xmm1, xmm0
  xorps xmm2, xmm2
  maxss xmm1, xmm2
  minss xmm1, dword ptr [sec_P+0x10]
  movss dword ptr [esi+8], xmm1
  comiss xmm1, dword ptr [sec_P+0x2c]
  jae .Ldr9
  and dword ptr [esi+4], 0xfffffff7
.Ldr9:
  ret

.globl sh_recharge
sh_recharge:                      # Recharge 823d81a0
  test dword ptr [esi+4], 0x90
  jne .Lrc9
  movss xmm3, dword ptr [esi+8]
  movss xmm0, dword ptr [ext_e7f190]
  mulss xmm0, dword ptr [sec_k+8]
  cmp dword ptr [edi+0xc94], 0
  je .Lrc1
  movss xmm1, dword ptr [sec_P+0x1c]
  jmp .Lrcadd
.Lrc1:
  movss xmm1, dword ptr [esi+0x10]
  xorps xmm2, xmm2
  comiss xmm1, xmm2
  jbe .Lrc2
  subss xmm1, xmm0
  movss dword ptr [esi+0x10], xmm1
  movss xmm1, dword ptr [sec_P+0x20]
  jmp .Lrcadd
.Lrc2:
  movss xmm1, dword ptr [sec_P+0x18]
.Lrcadd:
  mulss xmm1, xmm0
  addss xmm1, xmm3
  movss xmm2, dword ptr [sec_P+0x10]
  comiss xmm1, xmm2
  jb .Lrcnf
  movss dword ptr [esi+8], xmm2
  mov dword ptr [esi+0x10], 0
  jmp .Lrcthr
.Lrcnf:
  movss dword ptr [esi+8], xmm1
.Lrcthr:
  movss xmm0, dword ptr [esi+8]
  comiss xmm0, dword ptr [sec_P+0x2c]
  jb .Lrc9
  or dword ptr [esi+4], 8
.Lrc9:
  ret

.globl sh_shstate
sh_shstate:                       # UpdateShadowState 823d94f8
  movss xmm0, dword ptr [esi+8]
  comiss xmm0, dword ptr [sec_P+0x28]
  jbe .Lsh_off
  test dword ptr [esi+4], 1
  je .Lsh_off
  call sh_shcond
  test al, al
  je .Lsh_off
  mov eax, dword ptr [edi+0x500]
  test eax, eax
  je .Lsh_off
  cmp dword ptr [eax+0x134], 3
  je .Lsh_off
  test dword ptr [esi+4], 2
  jne .Lsh_off
  test dword ptr [esi+4], 0x40
  jne .Lsh_9
  call sh_startshadow
  ret
.Lsh_off:
  test dword ptr [esi+4], 0x40
  je .Lsh_9
  call sh_stopshadow
.Lsh_9:
  ret

.globl shadow_update
shadow_update:                    # S_Update 823d7a10, chiamata ogni frame dopo l'update di Lara se game+0x1244 != 0
  push ebx
  push esi
  push edi
  mov edi, dword ptr [ext_fadb58]
  test edi, edi
  je .Lu9
  cmp byte ptr [edi+0x1244], 0
  je .Lu9
  cmp dword ptr [sec_gkey], edi
  je .Lu1
  call sh_init
.Lu1:
  mov esi, offset sec_S
  call sh_cutscene
  test al, al
  je .Lu2
  call sh_stop
.Lu2:
  call sh_shstate
  test dword ptr [esi+4], 0x90
  jne .Lutimer
  call sh_held
  movzx ebx, al
  test byte ptr [ext_e7f144], 1
  jne .Lurel
  test ebx, ebx
  je .Lurel
  cmp byte ptr [esi+0x14], 0
  jne .Lulatch
  call sh_canact
  test al, al
  je .Lulatch
  call sh_activate
.Lulatch:
  mov byte ptr [esi+0x14], 1
  jmp .Luafter
.Lurel:
  cmp byte ptr [esi+0x14], 1
  jne .Luafter
  test dword ptr [esi+4], 1
  je .Lurel2
  call sh_stop
.Lurel2:
  mov byte ptr [esi+0x14], 0
.Luafter:
  test dword ptr [esi+4], 1
  jne .Luact
  call sh_recharge
  jmp .Lutimer
.Luact:
  xor ebx, ebx
  movss xmm0, dword ptr [esi+8]
  xorps xmm1, xmm1
  comiss xmm0, xmm1
  jbe .Luex
  movss xmm0, dword ptr [ext_e7f190]
  mulss xmm0, dword ptr [sec_k+8]
  mulss xmm0, dword ptr [sec_P+0x14]
  call sh_drain
.Luex:
  movss xmm0, dword ptr [esi+8]
  xorps xmm1, xmm1
  comiss xmm0, xmm1
  ja .Lunex
  or dword ptr [esi+4], 0x200
  mov ebx, 1
.Lunex:
  test ebx, ebx
  jne .Lustop
  test byte ptr [ext_e7f144], 1
  je .Lutimer
.Lustop:
  call sh_stop
.Lutimer:
  movss xmm0, dword ptr [esi+0x38]
  xorps xmm1, xmm1
  comiss xmm0, xmm1
  jbe .Lu9
  subss xmm0, dword ptr [ext_e7f190]
  movss dword ptr [esi+0x38], xmm0
  comiss xmm0, xmm1
  ja .Lu9
  mov eax, 0xbf800000
  mov dword ptr [esi+0x60], eax
  mov dword ptr [esi+0x64], eax
  mov dword ptr [esi+0x38], 0
.Lu9:
  pop edi
  pop esi
  pop ebx
  ret

.globl hook_lara
hook_lara:                        # sostituisce 'call 0x7227d0' a 0x7228ae: update di Lara + update S'
  call ext_7227d0
  jmp shadow_update

.globl cave_416
cave_416:                         # entry di 0x7655c0 (real fn cond 0x416): flag!=0 -> S'.flags bit0
  mov eax, dword ptr [ext_fadb58]  # istruzione originale spostata (a1 58 db fa 00)
  test eax, eax
  je .Lc416o
  cmp byte ptr [eax+0x1244], 0
  je .Lc416o
  call sh_gets
  test eax, eax
  je .Lc416z
  mov eax, dword ptr [eax+4]
  and eax, 1
  ret
.Lc416z:
  xor eax, eax
  ret
.Lc416o:
  jmp ext_7655c5

.globl cave_417
cave_417:                         # entry di 0x765600 (real fn cond 0x417): flag!=0 -> S'.flags bit6
  mov eax, dword ptr [ext_fadb58]
  test eax, eax
  je .Lc417o
  cmp byte ptr [eax+0x1244], 0
  je .Lc417o
  call sh_gets
  test eax, eax
  je .Lc417z
  mov eax, dword ptr [eax+4]
  shr eax, 6
  and eax, 1
  ret
.Lc417z:
  xor eax, eax
  ret
.Lc417o:
  jmp ext_765605

.globl real_41f
real_41f:                         # flag? S'.b2 : Lara+0x1fc bit29
  mov eax, dword ptr [ext_fadb58]
  cmp byte ptr [eax+0x1244], 0
  je .Lr41l
  call sh_gets
  test eax, eax
  je .Lr41z
  mov eax, dword ptr [eax+4]
  shr eax, 2
  and eax, 1
  ret
.Lr41z:
  xor eax, eax
  ret
.Lr41l:
  mov ecx, dword ptr [eax+0x504]
  mov eax, dword ptr [ecx+0x1fc]
  shr eax, 0x1d
  and eax, 1
  ret

.globl real_420
real_420:                         # (E/Emax >= P.f70*0.01) && S'.b0
  call sh_gets
  test eax, eax
  je .Lr420z
  mov ecx, eax
  movss xmm0, dword ptr [ecx+8]
  divss xmm0, dword ptr [sec_P+0x10]
  movss xmm1, dword ptr [sec_P+0x70]
  mulss xmm1, dword ptr [sec_k+0xc]
  comiss xmm0, xmm1
  jb .Lr420z
  test dword ptr [ecx+4], 1
  je .Lr420z
  mov eax, 1
  ret
.Lr420z:
  xor eax, eax
  ret

.globl sh_vtarget
sh_vtarget:                       # bersaglio slot 6 di Lara == bersaglio slot 6 del TM, entrambi validi -> eax=oggetto, altrimenti 0
  push ebx
  mov eax, dword ptr [ext_fadb58]
  test eax, eax
  je .Lvt0
  mov ecx, dword ptr [eax+0x504]
  test ecx, ecx
  je .Lvt0
  push 6
  call ext_71caf0                 # getLaraTarget(L,6): thiscall ecx=L, ret 4
  test eax, eax
  je .Lvt0
  mov ebx, eax
  test dword ptr [ebx+0x14], 0x400000
  jne .Lvt0
  mov ecx, dword ptr [ext_fadfac]
  test ecx, ecx
  je .Lvt0
  push 6
  call ext_71acc0                 # getTMslot(TM,6): thiscall ecx=TM, ret 4 -> ptr weakref
  test eax, eax
  je .Lvt0
  push eax
  call ext_5b39d0                 # deref weakref
  add esp, 4
  cmp eax, ebx
  jne .Lvt0
  test dword ptr [eax+0x14], 0x400000
  jne .Lvt0
  pop ebx
  ret
.Lvt0:
  xor eax, eax
  pop ebx
  ret

.globl real_7d5
real_7d5:                         # 0x7d5 e 0x7dd (versione semplificata): esiste un bersaglio slot 6 valido e coerente col TM
  call sh_vtarget
  test eax, eax
  setne al
  movzx eax, al
  ret

.globl real_7d6
real_7d6:                         # 0x7d6: come sopra + il bersaglio ha extra-data {tipo 0x4F, marker 0xB00B} a obj+0x50
  call sh_vtarget
  test eax, eax
  je .Lr7d6z
  push 0x4f
  push eax
  call ext_4d0d50
  add esp, 8
  movzx eax, al
  ret
.Lr7d6z:
  xor eax, eax
  ret

.globl c418
c418:                             # direct cond (this,cache,rec): versione semplificata = sempre vera
  mov eax, 1
  ret

.globl c419
c419:                             # direct cond per 0x419..0x41e (SPEC_COND 3.6)
  call sh_gets
  test eax, eax
  je .Lc419z
  mov edx, dword ptr [esp+0xc]
  cmp word ptr [edx], 0x14
  jne .Lc419z
  movsx ecx, word ptr [edx+2]
  sub ecx, 0x419
  jl .Lc419z
  cmp ecx, 5
  jg .Lc419z
  movss xmm0, dword ptr [eax+8]
  cmp ecx, 2
  jle .Lc419a
  divss xmm0, dword ptr [sec_P+0x10]
  mulss xmm0, dword ptr [sec_k+0x10]
  sub ecx, 3
.Lc419a:
  movsx eax, word ptr [edx+4]
  cvtsi2ss xmm1, eax
  xor eax, eax
  cmp ecx, 1
  je .Lc419ge
  jg .Lc419le
  ucomiss xmm0, xmm1
  jp .Lc419f
  jne .Lc419f
  jmp .Lc419t
.Lc419ge:
  comiss xmm0, xmm1
  jae .Lc419t
  jmp .Lc419f
.Lc419le:
  comiss xmm1, xmm0
  jae .Lc419t
  jmp .Lc419f
.Lc419t:
  mov eax, 1
.Lc419f:
  movzx ecx, byte ptr [edx+6]
  and ecx, 1
  xor eax, ecx
  ret
.Lc419z:
  xor eax, eax
  ret

.globl c961
c961:                             # direct cond: arma il timer ombra (S+0x38 = param) e il livello L4; ritorna SEMPRE 0
  call sh_gets
  test eax, eax
  je .Lc961z
  mov edx, dword ptr [esp+0xc]
  movsx ecx, word ptr [edx+4]
  cvtsi2ss xmm0, ecx
  movss dword ptr [eax+0x38], xmm0
  mov ecx, dword ptr [sec_P+0x58]
  mov dword ptr [eax+0x60], ecx
  mov ecx, dword ptr [sec_P+0x54]
  mov dword ptr [eax+0x64], ecx
.Lc961z:
  xor eax, eax
  ret
''' + _thunk('thunk_41f', 'real_41f') + _thunk('thunk_420', 'real_420') + _thunk('thunk_7d5', 'real_7d5') \
    + _thunk('thunk_7dd', 'real_7d5') + _thunk('thunk_7d6', 'real_7d6')

STAGE2_CONDS = {0x418: 'c418', 0x419: 'c419', 0x41A: 'c419', 0x41B: 'c419', 0x41C: 'c419', 0x41D: 'c419', 0x41E: 'c419',
                0x41F: 'thunk_41f', 0x420: 'thunk_420', 0x7D5: 'thunk_7d5', 0x7DD: 'thunk_7dd', 0x7D6: 'thunk_7d6', 0x961: 'c961'}

HOOK_LARA_SITE = 0x7228AE
HOOK_LARA_ORIG = bytes.fromhex('e81dffffff')       # call 0x7227d0
C416_SITE, C416_ORIG = 0x7655C0, bytes.fromhex('a158dbfa00')   # mov eax,[0xfadb58]
C417_SITE, C417_ORIG = 0x765600, bytes.fromhex('a158dbfa00')


def stage2_data():
    """dati statici: P (parametri ombra, SPEC_S 3., valori reali del DTP 22497), costanti float, stringhe"""
    f = lambda x: struct.pack('<f', x)
    P = bytearray(0x90)
    for off, v in [(0x10, 1000.0), (0x14, 200.0), (0x18, 200.0), (0x1c, 400.0), (0x20, 75.0), (0x24, 6.0), (0x28, 150.0), (0x2c, 300.0),
                   (0x30, 200.0), (0x34, 500.0), (0x38, 0.1), (0x3c, 0.3), (0x40, 1.2), (0x44, 0.075), (0x48, 1.0), (0x4c, 0.075),
                   (0x50, 0.075), (0x54, 1.0), (0x58, 0.02), (0x60, 25.0), (0x64, 25.0), (0x68, 410.87), (0x6c, 1896.33), (0x70, 75.0), (0x74, 1.0)]:
        P[off:off + 4] = f(v)
    K = bytearray(0x40)
    for off, v in [(0, 0.0), (4, 1.0), (8, 1.0 / 30.0), (0xc, 0.01), (0x10, 100.0), (0x14, -1.0), (0x18, 1000.0), (0x1c, 10.0)]:
        K[off:off + 4] = f(v)
    STR = bytearray(0x80)
    pos = 0
    for s in (b'user32.dll', b'GetAsyncKeyState', b'GetForegroundWindow', b'GetWindowThreadProcessId'):
        STR[pos:pos + len(s)] = s; pos += len(s) + 1
    return {0x90: bytes(P), 0x140: bytes(K), 0x180: bytes(STR)}


def apply_stage2(p, patch, labels, L):
    for off, b in stage2_data().items():
        L.put(OFF_DATA + off, b)
    patch(HOOK_LARA_SITE, HOOK_LARA_ORIG, b'\xe8' + struct.pack('<i', labels['hook_lara'] - (HOOK_LARA_SITE + 5)),
          'hook update Lara: call 0x7227d0 -> hook_lara (update + S\' update)')
    patch(C416_SITE, C416_ORIG, jmp_to(C416_SITE, labels['cave_416'], 5), 'cond 0x416 real fn: ramo flag (S\'.b0)')
    patch(C417_SITE, C417_ORIG, jmp_to(C417_SITE, labels['cave_417'], 5), 'cond 0x417 real fn: ramo flag (S\'.b6)')

STAGE3_SRC = r'''
.globl a_rdf
a_rdf:                            # ebx = ctrl; [esp+4] = id variabile markup -> xmm0 = valore float (0.0 se assente). Percorso PC dei getter 0x784bf0, ma senza il rischio di null-deref
  mov ecx, ebx
  push dword ptr [esp+4]
  call ext_783f50                 # thiscall ecx=ctrl: radice albero variabili (locale se contiene la chiave, altrimenti globale), ret 4
  mov ecx, eax
  push dword ptr [esp+4]
  call ext_784b30                 # thiscall ecx=radice: puntatore alla variabile o 0, ret 4
  xorps xmm0, xmm0
  test eax, eax
  je .Lrdf9
  push eax
  call ext_783680                 # cdecl: valore float in st0
  add esp, 4
  sub esp, 4
  fstp dword ptr [esp]
  movss xmm0, dword ptr [esp]
  add esp, 4
.Lrdf9:
  ret

.globl a_rdb
a_rdb:                            # come a_rdf per variabili bool (getter 0x784c20): al
  mov ecx, ebx
  push dword ptr [esp+4]
  call ext_783f50
  mov ecx, eax
  push dword ptr [esp+4]
  call ext_784b30
  test eax, eax
  je .Lrdb0
  push eax
  call ext_783770
  add esp, 4
  movzx eax, al
  ret
.Lrdb0:
  xor eax, eax
  ret

.globl act_3fa_update
act_3fa_update:                   # azione 0x3fa slot update (f1=f2), 82465078: drena S' secondo il markup dello stato (0x410 assoluto / 0x411 percento), cooldown (0x414), livello L5 (0x413)
  push ebx
  push esi
  push edi
  sub esp, 16
  mov ebx, dword ptr [esp+32]     # ctrl
  call sh_gets
  test eax, eax
  je .Laup9
  mov esi, eax
  mov edi, dword ptr [ext_fadb58]
  push 0x410
  call a_rdf
  add esp, 4
  movss dword ptr [esp], xmm0     # p410
  push 0x411
  call a_rdf
  add esp, 4
  movss dword ptr [esp+4], xmm0   # p411
  push 0x413
  call a_rdf
  add esp, 4
  movss dword ptr [esp+8], xmm0   # p413
  push 0x414
  call a_rdb
  add esp, 4
  mov dword ptr [esp+0xc], eax    # b414
  xorps xmm1, xmm1
  movss xmm0, dword ptr [esp]
  comiss xmm0, xmm1
  jbe .Laup1
  call sh_drain                   # Drain(S, p410)
  jmp .Laup2
.Laup1:
  movss xmm0, dword ptr [esp+4]
  comiss xmm0, xmm1
  jbe .Laup2
  mulss xmm0, dword ptr [sec_k+0xc]   # p411 * 0.01 = frazione
  mulss xmm0, dword ptr [sec_P+0x10]  # * energia massima
  call sh_drain                   # DrainFraction 823d84d0
.Laup2:
  cmp dword ptr [esp+0xc], 0
  je .Laup3
  mov eax, dword ptr [sec_P+0x24]
  mov dword ptr [esi+0x10], eax   # cooldown = P.f24 (6 s)
.Laup3:
  xorps xmm1, xmm1
  movss xmm0, dword ptr [esp+8]
  comiss xmm0, xmm1
  ja .Laup4
  mov eax, 0xbf800000
  mov dword ptr [esi+0x68], eax
  mov dword ptr [esi+0x6c], eax
  jmp .Laup9
.Laup4:
  movss dword ptr [esi+0x6c], xmm0
.Laup9:
  add esp, 16
  pop edi
  pop esi
  pop ebx
  ret

.globl act_3fa_exit
act_3fa_exit:                     # 824651c8: azzera il livello L5 time-scale
  call sh_gets
  test eax, eax
  je .Laex9
  mov ecx, 0xbf800000
  mov dword ptr [eax+0x68], ecx
  mov dword ptr [eax+0x6c], ecx
.Laex9:
  ret
'''
STAGE3_ACTS = {0x3FA: ('act_3fa_update', 'act_3fa_update', 'act_3fa_exit', None, None, None)}


def apply_stage3(p, patch, labels, L): pass


# =====================================================================================
# STADIO 4: target manager nativo a 10 slot (SPEC_TM opzione A) + condizioni vena reali
# =====================================================================================
STAGE4_SRC = r'''
.globl tm_cfg_getter
tm_cfg_getter:                    # cdecl: [esp+4] = idx (s8) -> eax = cfg.  Sostituisce 'call 0x6ecc10' in TM ctor 0x71dc30
  movsx eax, byte ptr [esp+4]
  cmp eax, 6
  jb .Ls4_tco                     # 0..5: originale (+0x460..+0x474)
  je .Ls4_tc6
  cmp eax, 7
  je .Ls4_tc7
  lea ecx, [eax-8]
  cmp ecx, 1
  ja .Ls4_tc0                     # solo 8/9 (e tutto il resto -> 0 come l'originale per idx>6)
  mov edx, dword ptr [sec_tmovr]  # tabella override {u32 idx, ptr cfg} (formato Xbox FUN_82402208 / P+0x90); di norma 0
  test edx, edx
  je .Ls4_tc0
  mov ecx, dword ptr [sec_tmovr+4]
  test ecx, ecx
  je .Ls4_tc0
.Ls4_tcl:
  cmp dword ptr [edx], eax
  je .Ls4_tcf
  add edx, 8
  sub ecx, 1
  jne .Ls4_tcl
.Ls4_tc0:
  xor eax, eax
  ret
.Ls4_tcf:
  mov eax, dword ptr [edx+4]
  ret
.Ls4_tco:
  jmp ext_6ecc10
.Ls4_tc6:
  mov eax, dword ptr [ext_fad764]
  test eax, eax
  je .Ls4_tc0
  mov eax, dword ptr [eax+0x468]  # TU: slot 6 (vena) usa il cfg +0x468 (lo stesso di slot 2)
  ret
.Ls4_tc7:
  mov eax, dword ptr [ext_fad764]
  test eax, eax
  je .Ls4_tc0
  mov eax, dword ptr [eax+0x478]  # TU: slot 7 = vecchio slot 6 PC
  ret

.globl tu_get_handle
tu_get_handle:                    # ecx = L -> eax = weakref* di *(L+0xc) o 0.  Port di Xbox 0x8237e050 (freelist PC 0xcda0c4 = Xbox 0x829beb64)
  mov edx, dword ptr [ecx+0xc]
  test edx, edx
  je .Ls4_gh0
  mov eax, dword ptr [edx]
  test eax, eax
  jne .Ls4_ghr
  add dword ptr [edx+4], -1
  jne .Ls4_gh1
  mov eax, dword ptr [ext_cda0c4]
  mov dword ptr [edx], eax
  mov dword ptr [ext_cda0c4], edx
.Ls4_gh1:
  mov dword ptr [ecx+0xc], 0
.Ls4_gh0:
  xor eax, eax
.Ls4_ghr:
  ret

.globl tu_hands_busy
tu_hands_busy:                    # ecx = L -> al.  Port di Xbox 0x823df8f8 (PC base 0x6f2800): con flag niente stati 3/4 e niente bit21
  push ebx
  mov ebx, dword ptr [ext_fadb58]
  mov eax, dword ptr [ebx+0x500]
  push esi
  mov esi, dword ptr [eax+0x134]
  cmp esi, 0xc
  push edi
  mov edi, ecx
  je .Ls4_hbf
  cmp esi, 7
  je .Ls4_hbf
  cmp byte ptr [ebx+0x1244], 0
  je .Ls4_hbb
  call ext_6f1ed0                 # bit9 | bit10 di L+0x1fc (ecx = L)
  test al, al
  jne .Ls4_hbt
  mov eax, dword ptr [edi+0x1fc]
  mov ecx, eax
  shr ecx, 0x1e
  test cl, 1
  jne .Ls4_hbt
  shr eax, 0x18
  test al, 1
  jne .Ls4_hbt
  jmp ext_6f285d                  # coda comune del base (st==-1, G+0x588, globali); stesso frame (3 push) dell'originale
.Ls4_hbb:
  jmp ext_6f2820                  # flag==0: ramo originale identico
.Ls4_hbt:
  pop edi
  pop esi
  mov al, 1
  pop ebx
  ret
.Ls4_hbf:
  pop edi
  pop esi
  xor al, al
  pop ebx
  ret

.globl tm_accepts6
tm_accepts6:                      # cdecl [esp+4] = obj -> eax (0/1).  Xbox 0x82406618(TM,obj,6) = PC 0x713760 (thiscall ecx=TM, ret 8; usa 0x6ecf20 = Xbox 0x82404430)
  mov ecx, dword ptr [ext_fadfac]
  test ecx, ecx
  je .Ls4_a0
  mov eax, dword ptr [ecx+0x18]   # slot 6
  test eax, eax
  je .Ls4_a0
  cmp dword ptr [eax+0x34], 0     # cfg nullo: 0x713200 lo dereferenzierebbe
  je .Ls4_a0
  push 6
  push dword ptr [esp+8]
  call ext_713760
  movzx eax, al
  ret
.Ls4_a0:
  xor eax, eax
  ret

.globl real_s4_7d5
real_s4_7d5:                      # cond 0x7d5 (Xbox real 0x8246e8e0)
  push ebx
  push esi
  mov esi, dword ptr [ext_fadb58]
  test esi, esi
  je .Ls4_5z
  mov ebx, dword ptr [esi+0x504]
  test ebx, ebx
  je .Ls4_5z
  test dword ptr [ebx+0x1fc], 0x400      # L+0x1fc bit10 (appeso/mano)
  je .Ls4_5b2
  mov ecx, ebx
  call tu_get_handle
  test eax, eax
  je .Ls4_5b2
  mov ecx, ebx
  call tu_get_handle
  test eax, eax
  je .Ls4_5b2
  push eax
  call ext_5b39d0
  add esp, 4
  test eax, eax
  je .Ls4_5b2
  test dword ptr [eax+0x14], 0x400000
  jne .Ls4_5b2
  push eax
  call tm_accepts6
  add esp, 4
  jmp .Ls4_5r
.Ls4_5b2:
  call sh_vtarget                 # ramo 2: bersaglio slot 6 di Lara == bersaglio slot 6 del TM, entrambi validi
  test eax, eax
  setne al
  movzx eax, al
  jmp .Ls4_5r
.Ls4_5z:
  xor eax, eax
.Ls4_5r:
  pop esi
  pop ebx
  ret

.globl real_s4_7dd
real_s4_7dd:                      # cond 0x7dd (Xbox real 0x8246ea30): weakref 'agganciato' (shadow sec_g1284) == bersaglio slot 6 del TM
  push ebx
  .byte 0x68
  .long sec_g1284
  call ext_5b39d0
  add esp, 4
  test eax, eax
  je .Ls4_dz
  test dword ptr [eax+0x14], 0x400000
  jne .Ls4_dz
  mov ebx, eax
  mov ecx, dword ptr [ext_fadfac]
  test ecx, ecx
  je .Ls4_dz
  push 6
  call ext_71acc0                 # getTMslot(TM,6)
  test eax, eax
  je .Ls4_dz
  push eax
  call ext_5b39d0
  add esp, 4
  test eax, eax
  je .Ls4_dz
  test dword ptr [eax+0x14], 0x400000
  jne .Ls4_dz
  cmp eax, ebx
  sete al
  movzx eax, al
  pop ebx
  ret
.Ls4_dz:
  xor eax, eax
  pop ebx
  ret

.globl real_s4_7d6
real_s4_7d6:                      # cond 0x7d6 (Xbox real 0x8246eb08): bersaglio/oggetto in mano con extra-data {tipo 0x4F, marker 0xB00B}
  push ebx
  push esi
  mov esi, dword ptr [ext_fadb58]
  test esi, esi
  je .Ls4_6z
  mov ebx, dword ptr [esi+0x504]
  test ebx, ebx
  je .Ls4_6z
  mov ecx, ebx
  call tu_hands_busy
  test al, al
  je .Ls4_6b2
  mov ecx, ebx
  call tu_get_handle
  test eax, eax
  je .Ls4_6b2
  mov ecx, ebx
  call tu_get_handle
  test eax, eax
  je .Ls4_6z
  push eax
  call ext_5b39d0
  add esp, 4
  test eax, eax
  je .Ls4_6z
  jmp .Ls4_6x                     # ramo 1: nessun controllo 0x400000 (come l'originale)
.Ls4_6b2:
  call sh_vtarget
  test eax, eax
  je .Ls4_6z
.Ls4_6x:
  push 0x4f
  push eax
  call ext_4d0d50                 # obj+0x50 extra-data: s16[+4]==0xB00B && s16[+2]==0x4F
  add esp, 8
  movzx eax, al
  jmp .Ls4_6r
.Ls4_6z:
  xor eax, eax
.Ls4_6r:
  pop esi
  pop ebx
  ret

.globl c418_s4
c418_s4:                          # direct cond (this, cache, rec), Xbox 0x8246ece0: !( (float)G1280*100 > lim del segmento corrente )
  mov ecx, dword ptr [esp+4]
  test ecx, ecx
  je .Ls4_c1
  mov edx, dword ptr [ecx+4]      # Def
  mov eax, dword ptr [ecx+8]      # proprietario (Lara)
  test edx, edx
  je .Ls4_c1
  test eax, eax
  je .Ls4_c1
  movzx edx, word ptr [edx+2]
  imul edx, edx, 0x320
  mov eax, dword ptr [eax+0x280]
  test eax, eax
  je .Ls4_c1
  mov eax, dword ptr [eax+0x14]
  test eax, eax
  je .Ls4_c1
  lea ecx, [eax+edx]              # rec_seg (stride 0x320)
  cmp dword ptr [ecx+0x80], 0
  je .Ls4_c1
  call ext_438910                 # PC: thiscall ecx=rec_seg -> st0 = *(float*)(rec_seg[0x80] + u8[rec_seg+0xf8]*0x70 + 0x28)
  sub esp, 4
  fstp dword ptr [esp]
  movss xmm1, dword ptr [esp]
  add esp, 4
  cvtsi2ss xmm0, dword ptr [sec_g1280]    # shadow di G+0x1280 TU
  mulss xmm0, dword ptr [sec_k+0x10]      # * 100.0
  comiss xmm0, xmm1
  ja .Ls4_c0
.Ls4_c1:
  mov eax, 1
  ret
.Ls4_c0:
  xor eax, eax
  ret
''' + _thunk('thunk_s4_7d5', 'real_s4_7d5') + _thunk('thunk_s4_7dd', 'real_s4_7dd') + _thunk('thunk_s4_7d6', 'real_s4_7d6')

STAGE4_CONDS = {0x418: 'c418_s4', 0x7D5: 'thunk_s4_7d5', 0x7DD: 'thunk_s4_7dd', 0x7D6: 'thunk_s4_7d6'}

# (va, byte originali, byte nuovi, descrizione).  Tutti i siti verificati al disasm di tru_b158_tuload.exe prima di patchare.
S4_PATCHES = [
    (0x722630, '6a1c', '6a28', 'P1 alloc TM 0x1c -> 0x28 (10 puntatori), codice di creazione 0x722600'),
    (0x71dc78, '83fe077cc3', '83fe0a7cc3', 'P2 ctor TM 0x71dc30: loop slot 7->10'),
    (0x71dcce, '83fe077ced', '83fe0a7ced', 'P2 broadcast 0x71dcb0 (msg a tutti gli slot): 7->10'),
    (0x716843, '83f80789442410' '7c95', '83f80a89442410' '7c95', 'P2 dtor TM 0x7167d0: 7->10'),
    (0x716946, '83fe077ce6', '83fe0a7ce6', 'P2 register 0x716860 (set di target-point): 7->10'),
    (0x7169d0, '83fe077ceb', '83fe0a7ceb', 'P2 register 0x716860 (fallback class flags): 7->10'),
    (0x71aca9, '83fe077ce9', '83fe0a7ce9', 'P2 broadcast 0x71ac80 (chiamanti 0x71f8f6/0x71f91c): 7->10'),
    (0x7228a3, '83fe077ce8', '83fe0a7ce8', 'P2 update per-frame 0x722870 (0x71a270 per slot): 7->10'),
    (0x716915, 'bd71000000', 'bdf1030000', 'P3 flag registrazione target-point (set): 0x71 -> 0x3f1'),
    (0x7169a2, 'bf71000000', 'bff1030000', 'P3 flag registrazione (fallback class flags): 0x71 -> 0x3f1'),
    (0x765a0c, '6a06e8dd70fbff', '6a07e8dd70fbff', 'P5 cond 0x7da (0x765a00): getLaraTarget(L,6) -> 7'),
    (0x765a28, '6a06e89152fbff', '6a07e89152fbff', 'P5 cond 0x7da (0x765a00): getTMslot(TM,6) -> 7'),
    (0x76d9b5, '6a06e834f1faff', '6a07e834f1faff', 'P5 0x76d9a0: getLaraTarget(L,6) -> 7'),
    (0x71d8c1, '6a068bf1e8d6f0ffff', '6a078bf1e8d6f0ffff', 'P5 getter 0x71d8c0: getLaraTarget core (L,6) -> 7'),
]
P4_SITE, P4_ORIG = 0x71dc5d, bytes.fromhex('e8aeeffcff')      # call 0x6ecc10


def apply_stage4(p, patch, labels, L):
    for va, o, n, d in S4_PATCHES:
        patch(va, bytes.fromhex(o), bytes.fromhex(n), d)
    assert P4_SITE + 5 + struct.unpack('<i', P4_ORIG[1:])[0] == 0x6ECC10
    patch(P4_SITE, P4_ORIG, b'\xe8' + struct.pack('<i', labels['tm_cfg_getter'] - (P4_SITE + 5)),
          'P4 cfg getter: call 0x6ecc10 -> tm_cfg_getter (6->+0x468, 7->+0x478, 8/9 tabella override)')



def apply_stage5(p, patch, labels, L):
    for off, b in stage5_data().items():
        L.put(OFF_DATA + off, b)


def jcc_to(site, target):
    """spostamento rel32 per un jcc lungo (0f 8x, 6 byte) a 'site'"""
    return struct.pack('<i', target - (site + 6))


def apply_stage6(p, patch, labels, L, markup_params=True):
    # S6a: tabella salti di 0x782810, indici 6 (param 607) e 7 (param 608)
    old = struct.pack('<I', 0x782A19)
    patch(0x782A6C, old, struct.pack('<I', labels['s6_h607']), 'S6a cond 0x262 param 607 (markup tipo 23): ramo unhandled -> s6_h607')
    patch(0x782A70, old, struct.pack('<I', labels['s6_h608']), 'S6a cond 0x262 param 608 (markup tipo 22): ramo unhandled -> s6_h608')
    # S6b: slot 8 del TRMarkupManager: range tipi 1..21 -> 1..23, +2 voci di tabella
    patch(0x5D70AB, b'\x14', b'\x16', 'S6b slot8 0x5d70a0: cmp ecx,0x14 -> 0x16 (tipi 22/23 accettati)')
    patch(0x5D7124, b'\xcc\xcc\xcc\xcc', struct.pack('<I', 0x5D70B5), 'S6b slot8: voce tabella tipo 22 -> 0x5d70b5 (ritorna 1)')
    patch(0x5D7128, b'\xcc\xcc\xcc\xcc', struct.pack('<I', 0x5D70B5), 'S6b slot8: voce tabella tipo 23 -> 0x5d70b5 (ritorna 1)')
    # S6c/d: slot 0 / slot 1: 'jne true; ret 4' -> jmp cave
    patch(0x5D6E68, b'\x75\x03\xc2\x04\x00', jmp_to(0x5D6E68, labels['s6_slot0'], 5), 'S6c slot0 0x5d6e50: OR tipo==22 (cave s6_slot0)')
    patch(0x5D6E98, b'\x75\x03\xc2\x04\x00', jmp_to(0x5D6E98, labels['s6_slot1'], 5), 'S6d slot1 0x5d6e80: OR tipo==23 (cave s6_slot1)')
    # S6e: slot 2: 'je 0x5dbac8' (6 B) -> je cave
    patch(0x5DBA3C, b'\x0f\x84\x86\x00\x00\x00', b'\x0f\x84' + jcc_to(0x5DBA3C, labels['s6_slot2']), 'S6e slot2 0x5dba20: tipo 22 -> ramo polilinea (cave s6_slot2)')
    if markup_params:
        patch(0x5D593F, b'\x83\xf8\x15\x75\x0e', jmp_to(0x5D593F, labels['s6_params'], 5), 'S6f GetMarkupParams 0x5d5930: tipi 22/23 -> P+0xa0 / P+0x140 (cave s6_params)')


def apply_stage7(p, patch, labels, L):
    for off, b in stage7_data().items():
        L.put(OFF_DATA + off, b)
    J = jmp_to
    patch(0x6FEB05, b'\xa1\x94\xf0\xe7\x00', J(0x6FEB05, labels['s7_nrm'], 5), 'S7a 0x6fe7e0: ramo default, tipo 22 -> normale via slot2 (cave s7_nrm)')
    patch(0x6FE798, b'\xf7\xc6\x00\x00\x40\x00\x74\x05', J(0x6FE798, labels['s7_step'], 8), 'S7b 0x6fe790: passo indice, tipo 22 -> -1 (cave s7_step)')
    patch(0x6FE0E5, b'\xf7\x46\x28\x00\x00\x40\x00\x74\x03', J(0x6FE0E5, labels['s7_last'], 9), 'S7c 0x6fe040: ultimo indice -1 anche per tipo 22 (cave s7_last)')
    patch(0x707FC8, b'\x8b\x07\x89\x06\x8b\x4f\x04', J(0x707FC8, labels['s7_att'], 7), 'S7d 0x707c60: punto aggancio tipo 22 = pos + norm(V)*K1, z-=K2 (cave s7_att)')
    patch(0x7117E3, b'\x8b\x07\x89\x06\x8b\x4f\x04', J(0x7117E3, labels['s7_att2'], 7), 'S7e 0x711530: variante 2 vettori tipo 22 = vec + norm(A)*K1 (cave s7_att2)')
    patch(0x7097D0, b'\x0f\x85\xad\x00\x00\x00', J(0x7097D0, labels['s7_scan1'], 6) , 'S7f 0x709500: scansione polilinea (1) tipo 22 (cave s7_scan1)')
    patch(0x709899, b'\x0f\x85\xb4\x00\x00\x00', J(0x709899, labels['s7_scan2'], 6) , 'S7g 0x709500: scansione polilinea (2) tipo 22 (cave s7_scan2)')
    patch(0x74D4B8, b'\xa9\x00\x00\x40\x00\x74\x16', J(0x74D4B8, labels['s7_align'], 7), 'S7h 0x74d390: allineamento, tipo 22 come flags&0x400000 (cave s7_align)')
    patch(0x770DCE, b'\xa8\x10\x74\x0f\x57', J(0x770DCE, labels['s7_frame'], 5), 'S7i 0x770ba0: tipo(game+0xc94)==22 come flags&0x10 (cave s7_frame)')
    patch(0x759B74, b'\x83\xf8\x0f\x75\x25', J(0x759B74, labels['s7_radius'], 5), 'S7j 0x759a90: tipi 22/23 nell elenco del raggio (cave s7_radius)')


def apply_stage8(p, patch, labels, L):
    patch(0x785DC6, bytes.fromhex('8b574c3b152cf0fa00'), jmp_to(0x785DC6, labels['s8_actnull'], 5) + b'\x90' * 4, 'S8 0x785cc0: chiave azione non registrata (edi=0) -> salta il record (cave s8_actnull)')


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('inp'); ap.add_argument('outp'); ap.add_argument('--stage', type=int, required=True, choices=(1, 2, 3, 4, 5, 6, 7, 8))
    ap.add_argument('--vk', type=lambda x: int(x, 0), default=0x10)
    ap.add_argument('--no-markup-params', action='store_true')
    a = ap.parse_args()
    m = build(a.inp, a.outp, a.stage, a.vk, not a.no_markup_params)
    print('OUT', a.outp, 'md5', m['md5'], 'size', hex(m['size']), 'code', m['code_len'])
    for c in m['changes']: print(' ', c)
