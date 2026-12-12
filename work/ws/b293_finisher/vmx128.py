"""vmx128.py - minimal decoder of the Xenon VMX128 forms (opcodes 4/5/6) that capstone does not know.
Encodings and masks as in Xenia's ppc_opcode_table (VX128, VX128_1..5, VX128_P, VX128_R).
Register fields: VD = VD128l(21..25) | VD128h(2..3)<<5, VB = VB128l(11..15) | VB128h(0..1)<<5,
VA = VA128l(16..20) | VA128h(bit5)<<5 | VA128H(bit10)<<6.  decode(word) -> text or None."""
X1 = {3: 'lvsl128', 67: 'lvsr128', 131: 'lvewx128', 195: 'lvx128', 387: 'stvewx128', 451: 'stvx128', 707: 'lvxl128',
      963: 'stvxl128', 1027: 'lvlx128', 1091: 'lvrx128', 1283: 'stvlx128', 1347: 'stvrx128', 1539: 'lvlxl128',
      1603: 'lvrxl128', 1795: 'stvlxl128', 1859: 'stvrxl128'}
V5 = {16: 'vaddfp128', 80: 'vsubfp128', 144: 'vmulfp128', 208: 'vmaddfp128', 272: 'vmaddcfp128', 336: 'vnmsubfp128',
      400: 'vmsum3fp128', 464: 'vmsum4fp128', 512: 'vpkshss128', 528: 'vand128', 576: 'vpkshus128', 592: 'vandc128',
      640: 'vpkswss128', 656: 'vnor128', 704: 'vpkswus128', 720: 'vor128', 768: 'vpkuhum128', 784: 'vxor128',
      832: 'vpkuhus128', 848: 'vsel128', 896: 'vpkuwum128', 912: 'vslo128', 960: 'vpkuwus128', 976: 'vsro128'}
V6 = {208: 'vslw128', 336: 'vsraw128', 464: 'vsrw128', 80: 'vrlw128', 640: 'vmaxfp128', 704: 'vminfp128',
      768: 'vmrghw128', 832: 'vmrglw128', 896: 'vupkhsb128', 960: 'vupklsb128'}
V6_3 = {560: 'vcfpsxws128', 624: 'vcfpuxws128', 688: 'vcsxwfp128', 752: 'vcuxwfp128', 816: 'vrfim128', 880: 'vrfin128',
        944: 'vrfip128', 1008: 'vrfiz128', 1584: 'vrefp128', 1648: 'vrsqrtefp128', 1712: 'vexptefp128',
        1776: 'vlogefp128', 1840: 'vspltw128', 1904: 'vspltisw128', 2032: 'vupkd3d128'}
V6_4 = {1552: 'vpkd3d128', 1808: 'vrlimi128'}
VR = {0: 'vcmpeqfp128', 128: 'vcmpgefp128', 256: 'vcmpgtfp128', 384: 'vcmpbfp128', 512: 'vcmpequw128'}

def decode(w):
    op = w >> 26
    vd = ((w >> 21) & 31) | (((w >> 2) & 3) << 5)
    vb = ((w >> 11) & 31) | ((w & 3) << 5)
    va = ((w >> 16) & 31) | (((w >> 5) & 1) << 5) | (((w >> 10) & 1) << 6)
    ra, rb = (w >> 16) & 31, (w >> 11) & 31
    if op == 4:
        n = X1.get(w & 0x7f3)
        if n: return '%s v%d, r%d, r%d' % (n, vd, ra, rb)
        if (w & 0x10) == 0x10 and False: pass
        return None
    if op == 5:
        if (w & 0x210) == 0:
            return 'vperm128 v%d, v%d, v%d, v%d' % (vd, va, vb, (w >> 6) & 7)
        n = V5.get(w & 0x3d0)
        if n: return '%s v%d, v%d, v%d' % (n, vd, va, vb)
        return None
    if op == 6:
        n = V6_4.get(w & 0x730)
        if n: return '%s v%d, v%d, 0x%x, %d' % (n, vd, vb, (w >> 16) & 31, (w >> 6) & 3)
        if (w & 0x630) == 0x210:
            return 'vpermwi128 v%d, v%d, 0x%02x' % (vd, vb, ((w >> 16) & 31) | (((w >> 6) & 7) << 5))
        n = V6_3.get(w & 0x7f0)
        if n: return '%s v%d, v%d, %d' % (n, vd, vb, (w >> 16) & 31)
        n = VR.get(w & 0x390)
        if n: return '%s%s v%d, v%d, v%d' % (n, '.' if w & 0x40 else '', vd, va, vb)
        n = V6.get(w & 0x3d0)
        if n: return '%s v%d, v%d, v%d' % (n, vd, va, vb)
    return None
