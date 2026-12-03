"""asmx.py - mini toolchain: assembla sorgente Intel-syntax x86-32 con clang (target i386 ELF),
estrae .text, applica le rilocazioni contro simboli esterni (dict) e restituisce (bytes, etichette globali).
Nessun linker: i simboli non definiti (call ext_xxx, offset sec_xxx) sono risolti dal dict `syms`."""
import subprocess, tempfile, os, struct, re

def assemble(src, base_va, syms):
    with tempfile.TemporaryDirectory() as td:
        sp = os.path.join(td, 'a.s'); op = os.path.join(td, 'a.o')
        open(sp, 'w').write('.intel_syntax noprefix\n.text\n' + src + '\n')
        r = subprocess.run(['clang', '-target', 'i386-pc-linux-gnu', '-c', sp, '-o', op], capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError('clang: ' + r.stderr)
        d = open(op, 'rb').read()
    shoff = struct.unpack_from('<I', d, 0x20)[0]; shentsize, shnum, shstrndx = struct.unpack_from('<HHH', d, 0x2e)
    secs = []
    for i in range(shnum):
        o = shoff + i * shentsize
        name, typ, flags, addr, off, size, link, info, align, entsize = struct.unpack_from('<IIIIIIIIII', d, o)
        secs.append(dict(name=name, typ=typ, off=off, size=size, link=link, info=info))
    strt = secs[shstrndx]
    def nm(tab, n):
        s = d[tab['off'] + n:]; return s[:s.index(0)].decode()
    text = [i for i, s in enumerate(secs) if nm(strt, s['name']) == '.text'][0]
    code = bytearray(d[secs[text]['off']:secs[text]['off'] + secs[text]['size']])
    symtab = [s for s in secs if s['typ'] == 2][0]; symstr = secs[symtab['link']]
    nsym = symtab['size'] // 16
    S = []
    for k in range(nsym):
        st_name, st_value, st_size, st_info, st_other, st_shndx = struct.unpack_from('<IIIBBH', d, symtab['off'] + 16 * k)
        S.append((nm(symstr, st_name), st_value, st_info, st_shndx))
    labels = {n: base_va + v for n, v, info, sh in S if sh == text and (info >> 4) == 1}
    for s in secs:
        if s['typ'] == 9 and s['info'] == text:
            for k in range(s['size'] // 8):
                ro, ri = struct.unpack_from('<II', d, s['off'] + 8 * k)
                t = ri & 255; si = ri >> 8
                name, val, info, sh = S[si]
                if sh == text:
                    tgt = base_va + val
                else:
                    if name not in syms and name in labels: tgt = labels[name]
                    elif name in syms: tgt = syms[name]
                    else: raise KeyError('simbolo non risolto ' + name)
                add = struct.unpack_from('<i', code, ro)[0]
                if t == 2:      # PC32
                    v = tgt + add - (base_va + ro)
                elif t == 1:    # 32
                    v = tgt + add
                else:
                    raise ValueError('reloc type %d sym %s off %#x' % (t, name, ro))
                struct.pack_into('<I', code, ro, v & 0xffffffff)
    return bytes(code), labels
