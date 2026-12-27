"""Ring menu of the PC game (generalbank script 7 `uipause`, one script for the main menu and the pause menu): QUIT GAME back
in the main menu, on the free ring position at the bottom, with DOWNLOADABLE CONTENT on slot 7 in both menus.

The PC game has QUIT GAME on slot 7 (bottom left) in both menus. The Xbox has DOWNLOADABLE CONTENT there, and so has the port since
B90 (tools/menu_dlc_patch.py). B132 gave the pause menu its QUIT GAME back, the main menu has none since then. The ring has 14
positions: 7 slots and 7 places for the sub-rings. Position 14 (bottom) is not used on PC; it holds the STORAGE DEVICE widgets of
the Xbox (icon 0x7bc, text 0x468, hit area 0x170, disc 0x6b4), hidden and locked. This step uses them for QUIT GAME.

Changes (offsets of the PC script, 197 664 bytes):
  D1  the three places that decide what slot 7 is (func 27 +0x6288, func 35 +0x9688, func 8 +0x188dc): corebase f15 (always false
      on PC) = DOWNLOADABLE CONTENT in both menus. Taken from the PC form (corebase f17) and from the form of B132 (uigamedata f37)
  D2  func 19 +0x3d9c: position 14 is not locked in the base ring (m0xa90[13] = 0)
  D3  func 29 +0x8124: op50 NOT -> line marker, so the icon is placed on position 14 on PC too
  D4  icon 0x7bc: texture 31 -> 26 (the door of slot 7)              D5  text 0x468: 141 STORAGE DEVICE -> 131 QUIT GAME
  D6  disc 0x6b4: texture 16 -> 15 (the disc of the ring slots)      D7  disc 0x6b4: start scale 1.0 -> 3.6, the size of the slot discs
  D8  icon 0x7bc: the two colour words of the start values as on the door 0x738
  B1  code blocks at the end of the script, each reached from a line marker (op63) and jumping back behind it: door and disc are
      hidden when the menu opens, shown as the last step of the ring animation, hidden when the menu closes, and shown and free
      again after a dialog, a screen or a sub-ring locked position 14
  B2  a click on hit area 0x170 while position 14 is free goes to the quit branch the PC script already has (func 8 +0x188f8:
      DialogYesNo, script 128)
  B3  three timelines (disc colour, icon colour, disc scale) copied from those of slot 7, so the door moves in like the other slots
Every word that is replaced must have its expected old value, every call target is copied from an existing call in script 7, no jump of
the script may land in a replaced place. Any other input is refused and nothing is written.

  python -I tools/menu_ring_quit.py fix OUT_DIR GENERALBANK        writes OUT_DIR/<name of GENERALBANK>, then the check of `verify`
  python -I tools/menu_ring_quit.py check GENERALBANK              exit 0 = QUIT GAME is on position 14, 1 = not
  python -I tools/menu_ring_quit.py verify BEFORE AFTER [--words]  AFTER is BEFORE + exactly this change: all other sections equal, every
        changed word and pointer planned, each block read back from AFTER, and every sequence of three instructions in a block exists in the
        script of BEFORE. --words lists every changed word
"""
import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drm_write as DW, drm_reloc as R, script_conv as SC
import menu_dlc_probe as P

SID = 7
PH = 0xBEEBBEEB
COREBASE, UIGAMEDATA = 230, 63
# the places that decide what slot 7 is: key, what, offset, local, jump, line marker
SLOT7 = [('P1', 'func 27 highlight icon', 0x6288, 0xa0, 13, 0x9f2),
         ('P2', 'func 35 PositionMenuItems case 7', 0x9688, 0x9c, 47, 0xbab),
         ('P4', 'func 8 click on slot 7 (hit area 0x138)', 0x188dc, 0xb8, 334, 0x301)]
F15, F17, F37 = 0x218, 0x250, 0x470


def classify(d, ext, base, loc, jz, marker):
    w = [struct.unpack_from('<I', d, base + 4 * k)[0] for k in range(7)]
    pc = [marker, 0x09000000 | loc, 0x66000000, PH, 0x06000000 | loc, 0x64000000 | jz, marker + 1]
    b138 = [0x09000000 | loc, 0x0f000acc, 0x65000000, PH, 0x06000000 | loc, 0x50000000, 0x64000000 | (jz - 1)]
    if w == pc:
        t = ext.get(base + 12)
        if t == (8, COREBASE, F17): return 'pc', w
        if t == (8, COREBASE, F15): return 'f15', w
        return 'unknown (pc layout, call target %s)' % (t,), w
    if w == b138:
        t = ext.get(base + 12)
        if t == (8, UIGAMEDATA, F37): return 'b138', w
        return 'unknown (b138 layout, call target %s)' % (t,), w
    return 'unknown', w


EXTRA = dict(SC.Walk.EXTRA); EXTRA[P.PUSHF] = 1
JUMPS = (0x63, 0x64)
LOCK, HIT14, BG14, ICON14, TEXT14 = 0xa90, 0x170, 0x6b4, 0x7bc, 0x468
DOOR, QUITTEXT = 0x738, 0x3a8
QUIT_FALL = 0x188f8                  # func 8: first statement of the PC quit branch of slot 7 (after the P4 window)
D2 = dict(at=0x3d9c, old=0x04000001, new=0x04000000,
          ctx={0x3d8c: 0x0f000a90, 0x3d90: 0x0300000d, 0x3d94: 0x2100000e, 0x3d98: 0x1e000001, 0x3da0: 0x2e000000})
D3 = dict(at=0x8124, old=0x50000000, new=0x00000b3f,
          ctx={0x8110: 0x00000b3f, 0x8114: 0x09000014, 0x8118: 0x66000000, 0x8120: 0x06000014, 0x8128: 0x64000007,
               0x8130: 0x0f0007bc, 0x8140: 0x68000000})
D4 = dict(member=ICON14, old=31, new=26, donor=DOOR, at=0x22d30)
D5 = dict(member=TEXT14, old=141, new=131, donor=QUITTEXT, at=0x1e450)
D6 = dict(member=BG14, old=16, new=15, donor=0x660, at=0x21870)    # disc of the 7 ring slots (16 = sub-ring disc)
REF_COLOR = (0x7294, {0x7290: 0x0f000618}, 0x65, 'func 28 +0x7290: uibitmap f18 (colour) on background 0x618')
REF_HIDE = (0x46e4, {0x46e0: 0x0f0006b4}, 0x65, 'func 20 +0x46e0: uibitmap f5 (hide) on 0x6b4')
REF_F40 = (0x6304, {0x62fc: 0x090000b4, 0x6300: 0x0f000660}, 0x65, 'func 27 +0x62fc: uibitmap f40 (scale property)')
REF_V3SET = (0x5540, {0x553c: 0x0f000a58}, 0x65, 'func 25 +0x553c: uivec3property f4 (set)')
# func 27 case 7 (links slot 7's set) and func 50 step 7 (plays it): the call shapes of B3
REF_TL_CLEAR = (0x623c, {0x6238: 0x0f000be0}, 0x65, 'func 27 +0x6238: uicolortimeline f12 on 0xbe0')
REF_V3_CLEAR = (0x625c, {0x6258: 0x0f00095c}, 0x65, 'func 27 +0x6258: uivec3timeline f14 on 0x95c')
REF_F43 = (0x6270, {0x6268: 0x09000098, 0x626c: 0x0f000660}, 0x65, 'func 27 +0x6268: uibitmap f43 of 0x660')
REF_TL_LINK = (0x6280, {0x6278: 0x09000098, 0x627c: 0x0f000be0}, 0x65, 'func 27 +0x6278: uicolortimeline f10')
REF_V3_LINK = (0x6314, {0x630c: 0x090000b4, 0x6310: 0x0f00095c}, 0x65, 'func 27 +0x630c: uivec3timeline f12')
REF_TL_PLAY = (0x15164, {0x15160: 0x0f000be0}, 0x65, 'func 50 +0x15160: uicolortimeline f13 on 0xbe0')
REF_V3_PLAY = (0x15184, {0x15180: 0x0f00095c}, 0x65, 'func 50 +0x15180: uivec3timeline f15 on 0x95c')


def local_ut(s, fk, off):
    """userType of the local at frame offset off of function fk (None if there is none)"""
    f = s.arr['funcs'][0] + s.arr['funcs'][2] * fk
    lt = s.it.get(f + 12)
    if lt is None: return None
    for k in range(s.w(lt - 4)):
        e = lt + 20 * k
        if struct.unpack_from('<H', s.d, e + 12)[0] == off: return struct.unpack_from('<H', s.d, e + 4)[0]
    return None
# references copied from existing code: (call word offset, expected words before / at it, what)
REF_SHOW = (0x4668, {0x4664: 0x0f0006b4}, 0x65, 'func 20 +0x4664: uibitmap f4 (show) on background 0x6b4')
REF_F22 = (0x106b0, {0x106ac: 0x0f0007bc}, 0x68, 'func 43 +0x106ac: func 22 (show icon) on 0x7bc')
REF_HIT = (0x188b8, {0x188ac: 0x090000b2, 0x188b0: 0x090000b4, 0x188b4: 0x0f000138}, 0x65,
           'func 8 +0x188ac: hit area f14 of the slot-7 click test')
REF_IN = (0x188c8, {0x188c0: 0x090000b4, 0x188c4: 0x09000000, 0x188d0: 0x060000b2, 0x188d4: 0x6400019e}, 0x65,
          'func 8 +0x188c0: input f0 of the slot-7 click test')
REF_F15 = (0x3cb4, {0x3cb0: 0x0900000c, 0x3cbc: 0x0600000c}, 0x66, 'func 19 +0x3cb0: corebase f15 call')
QUIT_CTX = {0x188f8: 0x00000303, 0x18904: 0x03000002, 0x18908: 0x0f000a88, 0x1890c: 0x65000000,
            0x18944: 0x0f000a90, 0x18948: 0x03000007, 0x18e14: 0x10000af8, 0x18e18: 0x6a000000}
# block sites: key, function, site (op00 marker), marker, back word, (m0xa88 value set before, open script) or None
SITES = [
    dict(key='B1a', func=19, site=0x3da4, marker=0x8a7, back_word=0x000008a8, kind='hide',
         note='func 19 base state: 0x6b4 / 0x7bc hidden until their step of the ring-in (B1f)'),
    dict(key='B1b_options', func=8, site=0x17c10, marker=0x20e, back_word=0x66000000, kind='refree',
         dialog=(0x17710, 2, 0x17c30, 127), note='func 8 options dialog block (m0xa88 = 2, screen script 127)'),
    dict(key='B1b_av', func=8, site=0x18768, marker=0x2dd, back_word=0x66000000, kind='refree',
         dialog=(0x18198, 5, 0x18788, 130), note='func 8 audio / visual dialog block (m0xa88 = 5, script 130)'),
    dict(key='B1b_quit', func=8, site=0x18e04, marker=0x355, back_word=0x66000000, kind='refree',
         dialog=(0x18904, 2, 0x18e18, 128), note='func 8 quit dialog block (m0xa88 = 2, DialogYesNo script 128)'),
    dict(key='B2', func=8, site=0x18f50, marker=0x374, back_word=0x00000375, kind='click',
         note='func 8 after the slot-7 click test: click on 0x170 and position 14 free -> quit fall-through'),
    # the door stays at the bottom while a sub-ring is open (position 14 is unused by
    # every PC sub-ring: func 20 only hides / locks it there) and its colours are re-applied whenever the menu opens
    dict(key='B1c_subring', func=24, site=0x5274, marker=0x98c, back_word=0x0000098d, kind='refree',
         after_call=(0x526c, 20), note='func 24 after func 20 (sub-ring opened: 14 locked, 0x6b4 hidden)'),
    dict(key='B1d_f24', func=24, site=0x52d4, marker=0x997, back_word=0x00000998, kind='refree',
         after_call=(0x52c8, 43), note='func 24 after func 43 (labels of the sub-ring: 0x7bc hidden)'),
    dict(key='B1d_f52', func=52, site=0x1569c, marker=0x1581, back_word=0x00001582, kind='refree',
         after_call=(0x15694, 43), note='func 52 (sub-ring animation state) after func 43'),
    dict(key='B1e_open', func=1, site=0x43ec, marker=0x8d, back_word=0x04000001, kind='hidefree',
         note='func 1 OnOpen before the ring-in state (op7d 1): position 14 free, door + disc hidden until B1f'),
    # the door is the 8th step of the ring-in sweep and leaves with the menu
    dict(key='B1f_step8', func=50, site=0x151b0, marker=0x1541, back_word=0x00001542, kind='play',
         note='func 50 ring-in, after slot 7 and its step wait (m0xa2c * uigamedata f110): '
                                'show door + disc with the slot colours = step 8 of the sweep, no extra wait'),
    dict(key='B1g_close', func=2, site=0x826c, marker=0x95, back_word=0x00000096, kind='hide',
         note='func 2 OnClose (both paths, the f37 jump lands here): hide door + disc'),
    dict(key='B3_link', func=27, site=0x631c, marker=0x9f9, back_word=0x630003b0, kind='link',
         note='func 27 case 7 end (ring-in step 7, after slot 7 is linked): clear + link the door\'s three cloned '
              'timelines to the disc / door as the case links slot 7 (locals 0xbc / 0xd8 / 0xc4 of case 8)'),
]
# colours of the 7 ring slots, from their animation sets (their key at 0.18 s)
ICON_RGB = (0x32 / 255.0, 0x73 / 255.0, 0xb9 / 255.0)   # icon set 0x964 / 0x994 (type 83): ARGB ff3273b9
DISC_RGB = (0xc8 / 255.0, 0xc8 / 255.0, 0xc8 / 255.0)   # background set 0xbb0 (type 83): ARGB ffc8c8c8


def op(o, n=0):
    return ((o & 0xff) << 24) | (n & 0xffffff)


def s24(v):
    v &= 0xffffff
    return v - (1 << 24) if v & 0x800000 else v


class Refuse(Exception):
    """the input is not what the step expects - nothing is written (build) / the check fails (verify)"""


class S7:
    """script 7 of a PC generalbank: words, relocations, element tables, function code ranges"""
    def __init__(self, D):
        self.D = D
        self.idx = {(x.type, x.id): i for i, x in enumerate(D.sections)}
        if (8, SID) not in self.idx: raise Refuse('no script %d' % SID)
        self.k = self.idx[(8, SID)]
        s = D.sections[self.k]
        self.d, self.rel = s.data, R.parse(s.reloc, 'le')
        self.it = dict(self.rel.internal)
        self.ext = {so: (si, do) for si, so, do in self.rel.external}
        self.ids = self.rel.id_offsets()
        self.W = SC.Walk(self.d, self.rel, 'le').run()
        self.arr = {name: (t, n, sz) for name, t, n, sz in self.W.arrays}
        t, n, sz = self.arr['members']
        self.mem = {struct.unpack_from('<H', self.d, t + sz * j + 12)[0]: t + sz * j for j in range(n)}
        self.code = []
        t, n, sz = self.arr['funcs']
        for j in range(n):
            ct = self.it.get(t + sz * j + 0x18)
            if ct is not None:
                self.code.append((j, ct, ct + 4 * self.w(ct - 4)))
        self._nat = {}

    def w(self, a): return struct.unpack_from('<I', self.d, a)[0]

    def func_of(self, a):
        return next((j for j, lo, hi in self.code if lo <= a < hi), None)

    def func_range(self, j):
        return next((lo, hi) for k, lo, hi in self.code if k == j)

    def instrs(self, lo, hi):
        o = lo
        while o < hi:
            w = self.w(o); n = EXTRA.get(w >> 24, 0)
            yield o, w >> 24, w, [o + 4 * (q + 1) for q in range(n)]
            o += 4 * (1 + n)

    def jump_targets(self):
        """{target: [source offsets]} of every op63 / op64 in the code of every function"""
        jt = {}
        for j, lo, hi in self.code:
            for o, opc, w, ex in self.instrs(lo, hi):
                if opc in JUMPS: jt.setdefault(o + 4 + 4 * s24(w), []).append(o)
        return jt

    def target(self, a):
        """external pointer at a -> (type, id, offset)"""
        si, do = self.ext[a]; x = self.D.sections[si]; return x.type, x.id, do

    def native(self, sid):
        """(native name, {function entry offset: index}) of script sid"""
        if sid not in self._nat:
            x = self.D.sections[self.idx[(8, sid)]]
            nm = P.script_info({'data': x.data, 'reloc': x.reloc}, 'le')[1]
            rl = R.parse(x.reloc, 'le')
            W = SC.Walk(x.data, rl, 'le').run()
            fe = {}
            for name, t, n, sz in W.arrays:
                if name == 'funcs': fe = {t + sz * j: j for j in range(n)}
            self._nat[sid] = (nm, fe)
        return self._nat[sid]

    def call_name(self, a):
        """external call operand at a -> 'name fN (+0x..)'"""
        ty, sid, do = self.target(a)
        nm, fe = self.native(sid)
        return '%s f%s (+0x%x)' % (nm or 'script %d' % sid, fe.get(do), do)

    def proto_func(self, t):
        """internal pointer to a prototype -> the function index whose entry points at it"""
        ft, fn, fsz = self.arr['funcs']
        hit = [j for j in range(fn) if self.it.get(ft + fsz * j) == t]
        return hit[0] if len(hit) == 1 else None

    def init_word(self, member, rel_off):
        ini = self.it.get(self.mem[member] + 16)
        base = self.it.get(ini, ini) if ini is not None else None
        return None if base is None else base + rel_off


def expect_words(s, ctx, what):
    for a, v in ctx.items():
        if s.w(a) != v: raise Refuse('%s: +0x%x is %08x, expected %08x - nothing written' % (what, a, s.w(a), v))


DISC_TL = 0x92c                     # uivec3timeline of slot 1's disc (func 27 +0x5df0 / +0x5e5c); its keys:
#                                     init -> node -> (+20) key list (time, x, y, z) x 2: (0, 0, 0, 0), (0.18, 3.6, 3.6, 0)


def disc_scale(s):
    """(x, y) words of the last key of the disc scale timeline 0x92c, read from the data (Refuse if the layout differs)"""
    if DISC_TL not in s.mem: raise Refuse('no member 0x92c')
    root = s.it.get(s.mem[DISC_TL] + 16); node = s.it.get(root) if root is not None else None
    keys = s.it.get(node + 20) if node is not None else None
    if keys is None: raise Refuse('0x92c: key list not found')
    k = [s.w(keys + 4 * j) for j in range(8)]
    t1 = struct.unpack('<f', struct.pack('<I', k[4]))[0]
    if k[:4] != [0, 0, 0, 0] or not 0.0 < t1 < 1.0 or k[5] != k[6] or k[7] != 0:
        raise Refuse('0x92c keys %s not (0,0,0,0) (t, s, s, 0)' % ' '.join('%08x' % x for x in k))
    return k[5], k[6]


def ref_call(s, ref):
    """copy the call target of an existing call: ('ext', si, do) or ('int', target), with the check of its context"""
    a, ctx, opc, what = ref
    expect_words(s, ctx, what)
    if s.w(a) != op(opc): raise Refuse('%s: +0x%x is %08x, not op%02x' % (what, a, s.w(a), opc))
    if opc == 0x68:
        if a + 4 not in s.it: raise Refuse('%s: no internal pointer at +0x%x' % (what, a + 4))
        return ('int', s.it[a + 4])
    if a + 4 not in s.ext: raise Refuse('%s: no external pointer at +0x%x' % (what, a + 4))
    return ('ext',) + s.ext[a + 4]


# B3: the door's own ring-in animation = clones of slot 7's three timeline members (func 27 case 7 links
# 0xbe0 -> colour of disc 0x660, 0x994 -> colour of the slot-7 icon, 0x95c -> scale of 0x660; func 50 step 7 plays
# them). A timeline member = 8 instance bytes, entry {tag, userType, type id (id ref 8:83 / 84), offset, name, init},
# a start-function-info entry (type id, offset) and an init block [-> node][node: 0, flags, mode, -> desc, count,
# -> keys, 0]; desc is shared by all members of one kind (e.g. 0x2f4b0 for every slot scale timeline), keys are
# count x 8 (colour: time, ARGB) or count x 16 (vec3: time, x, y, z) bytes of their own.
CLONE_FROM = ((0xbe0, 'disc colour (as slot 7 0xbe0)'), (0x994, 'door colour (as slot 7 0x994)'),
              (0x95c, 'disc scale (as slot 7 0x95c)'))
KEY_SIZE = {83: 8, 84: 16}


def clone_timelines(D, s, d, r, words):
    """append three timeline members (copies of CLONE_FROM) at the next free instance offsets: new members array
    (old entries + 3), new start-function-info array (3 new entries first, as the pause-menu port), their init nodes
    and key blocks; re-homes the root pointers +0x2c / +0x30, sets the instance size. Records every appended word in
    `words`. Returns ([{off, ty, name, ...}], new instance size)"""
    w = lambda a: struct.unpack_from('<I', s.d, a)[0]
    size, align = struct.unpack_from('<HH', s.d, 0x1c)
    if align != 4: raise Refuse('B3: instance align %d' % align)
    mt, mn, msz = s.arr['members']; st_t, st_n, st_sz = s.arr['sfi']
    if msz != 20 or st_sz != 8: raise Refuse('B3: member / sfi entry sizes %d / %d' % (msz, st_sz))
    # nothing else may point into the arrays that get re-homed; no script may inherit from script 7
    for i, x in enumerate(D.sections):
        if x.type != 8 or not x.data or i == s.k: continue
        rr = R.parse(x.reloc, 'le')
        if 0x18 in rr.id_offsets() and struct.unpack_from('<I', x.data, 0x18)[0] == SID:
            raise Refuse('B3: script %d inherits from script 7' % x.id)
        for si, so, do in rr.external:
            if si == s.k and (mt - 4 <= do < mt + mn * msz or st_t - 4 <= do < st_t + st_n * st_sz):
                raise Refuse('B3: script %d +0x%x points into the script 7 arrays' % (x.id, so))
    for src, tgt in s.rel.internal:
        if (mt - 4 <= tgt < mt + mn * msz and src != 0x2c) or (st_t - 4 <= tgt < st_t + st_n * st_sz and src != 0x30):
            raise Refuse('B3: internal pointer +0x%x -> +0x%x into the members / sfi array' % (src, tgt))
    if s.it.get(0x2c) != mt or s.it.get(0x30) != st_t: raise Refuse('B3: root pointers +0x2c / +0x30 not the arrays')
    # names: Symbols above every member name of script 7 that no script of the file uses as a member, function
    # (prototype) or local name - so the clones cannot collide with any name lookup
    used = set()
    for x in D.sections:
        if x.type != 8 or not x.data: continue
        try:
            rlx = R.parse(x.reloc, 'le'); itx = dict(rlx.internal)
            Wx = SC.Walk(x.data, rlx, 'le').run()
        except Exception:
            continue
        for name, t, n, sz in Wx.arrays:
            if name == 'members':
                used.update(struct.unpack_from('<H', x.data, t + sz * k + 14)[0] for k in range(n))
            elif name == 'protos':
                for k in range(n):
                    used.update(struct.unpack_from('<HH', x.data, t + sz * k + 8))
            elif name == 'funcs':
                for k in range(n):
                    lt = itx.get(t + sz * k + 12)
                    if lt is None or lt < 4: continue
                    nl = struct.unpack_from('<I', x.data, lt - 4)[0]
                    if nl > 4096 or lt + 20 * nl > len(x.data): continue
                    used.update(struct.unpack_from('<H', x.data, lt + 20 * j + 14)[0] for j in range(nl))
    top = max(struct.unpack_from('<H', s.d, mt + msz * k + 14)[0] for k in range(mn))
    names = []
    cand = top + 1
    while len(names) < len(CLONE_FROM):
        if cand not in used: names.append(cand)
        cand += 1
    if names[-1] > max(used): raise Refuse('B3: no unused name Symbol below the highest one in use')
    clones = []
    nxt = (size + 3) & ~3
    for (tmpl, what), name in zip(CLONE_FROM, names):
        a = s.mem[tmpl]
        ty = w(a + 8)
        node = s.it.get(s.it.get(a + 16))
        if ty not in KEY_SIZE or s.ids.get(a + 8) != 8 or node is None:
            raise Refuse('B3: 0x%x is not a timeline member with an init node' % tmpl)
        nw = [w(node + 4 * k) for k in range(7)]
        if [k for k in range(7) if node + 4 * k in s.it] != [3, 5] or nw[6] != 0 or any(
                node + 4 * k in s.ext or node + 4 * k in s.ids for k in range(7)):
            raise Refuse('B3: 0x%x init node layout %s' % (tmpl, nw))
        desc, keys, cnt = s.it[node + 12], s.it[node + 20], nw[4]
        kb = KEY_SIZE[ty] * cnt
        if any(keys <= q < keys + kb for q in list(s.it) + list(s.ext) + list(s.ids)):
            raise Refuse('B3: key block of 0x%x carries relocations' % tmpl)
        others = [e for e in range(a, a + msz, 4) if (e in s.it or e in s.ext or e in s.ids) and e not in (a + 8, a + 16)]
        if others: raise Refuse('B3: member entry of 0x%x has more relocations %s' % (tmpl, others))
        clones.append(dict(tmpl=tmpl, what=what, entry=a, ty=ty, off=nxt, name=name, node=node, nodew=nw,
                           desc=desc, keys=keys, cnt=cnt, kbytes=kb))
        nxt += 8
    new_size = nxt
    if new_size > 0xffff: raise Refuse('B3: instance size')

    def pad():
        while len(d) % 4: d.append(0)

    def note(lo, why):
        pad()
        for q in range(lo - lo % 4, len(d), 4):
            words[q] = (None, struct.unpack_from('<I', d, q)[0], why)

    def dup(lo, hi, delta):
        r.internal += [(a_ + delta, t_) for a_, t_ in list(r.internal) if lo <= a_ < hi]
        r.external += [(si, a_ + delta, dd) for si, a_, dd in list(r.external) if lo <= a_ < hi]
        r.idref += [(t_, a_ + delta) for t_, a_ in list(r.idref) if lo <= a_ < hi]
        r.idref_a += [(t_, a_ + delta) for t_, a_ in list(r.idref_a) if lo <= a_ < hi]

    def idkind(a_):
        for nm in ('idref', 'idref_a'):
            if any(o == a_ for _, o in getattr(r, nm)): return nm
        raise Refuse('B3: no id reference at +0x%x' % a_)

    def retarget(a_, t_):
        n0 = len(r.internal)
        r.internal = [(x, y) for x, y in r.internal if x != a_]
        if len(r.internal) != n0 - 1: raise Refuse('B3: no internal pointer at +0x%x' % a_)
        r.internal.append((a_, t_))

    for c in clones:
        pad(); c['kb_at'] = lo = len(d); d.extend(s.d[c['keys']:c['keys'] + c['kbytes']])
        note(lo, 'B3 %s: key block, copy of +0x%x (%d keys)' % (c['what'], c['keys'], c['cnt']))
        pad(); c['init'] = lo = len(d)
        d.extend(struct.pack('<I', PH)); r.internal.append((lo, lo + 4))
        nw = list(c['nodew']); nw[3] = PH; nw[5] = PH
        d.extend(struct.pack('<7I', *nw))
        r.internal += [(lo + 4 + 12, c['desc']), (lo + 4 + 20, c['kb_at'])]
        note(lo, 'B3 %s: init [-> node][node as 0x%x, desc shared +0x%x, own keys]' % (c['what'], c['tmpl'], c['desc']))
    # members: old entries + 3
    pad(); lo = len(d); d.extend(struct.pack('<I', mn + len(clones))); nmt = len(d)
    d.extend(s.d[mt:mt + msz * mn]); dup(mt, mt + msz * mn, nmt - mt)
    for c in clones:
        e = len(d); d.extend(s.d[c['entry']:c['entry'] + msz])
        struct.pack_into('<HH', d, e + 12, c['off'], c['name']); struct.pack_into('<I', d, e + 16, PH)
        getattr(r, idkind(c['entry'] + 8)).append((8, e + 8)); r.internal.append((e + 16, c['init']))
        c['entry_new'] = e
    note(lo, 'B3 members array: %d old entries + 3 timeline members' % mn)
    retarget(0x2c, nmt)
    # start-function-info: the 3 new entries first (highest offset first), then the old ones
    tmpl_sfi = next(st_t + 8 * k for k in range(st_n) if w(st_t + 8 * k + 4) == CLONE_FROM[0][0])
    pad(); lo = len(d); d.extend(struct.pack('<I', st_n + len(clones))); nst = len(d)
    for c in sorted(clones, key=lambda q: -q['off']):
        e = len(d); d.extend(struct.pack('<II', c['ty'], c['off'])); getattr(r, idkind(tmpl_sfi)).append((8, e))
    d.extend(s.d[st_t:st_t + 8 * st_n]); dup(st_t, st_t + 8 * st_n, nst + 8 * len(clones) - st_t)
    note(lo, 'B3 start-function-info: 3 new entries first, then %d old ones' % st_n)
    retarget(0x30, nst)
    old1c = w(0x1c)
    words[0x1c] = (old1c, (old1c & 0xffff0000) | new_size, 'B3 instance size %d -> %d (3 timeline members at %s)' % (
        size, new_size, ', '.join('0x%x' % c['off'] for c in clones)))
    return clones, new_size


def plan(D):
    """script 7 of D -> (new data, new Reloc, info); Refuse on any mismatch. info['words'] = {offset: (old or None,
    new, why)}, info['ext_changed'] = {src: (old (si, do), new (si, do))}, info['ext_added'] / ['int_added']"""
    s = S7(D)
    d = bytearray(s.d); r = R.parse(D.sections[s.k].reloc, 'le')
    words, ext_changed = {}, {}
    jt = s.jump_targets()
    ci, ui = s.idx.get((8, COREBASE)), s.idx.get((8, UIGAMEDATA))
    if ci is None or ui is None: raise Refuse('corebase / uigamedata script missing')
    f15 = ref_call(s, REF_F15)
    if f15 != ('ext', ci, F15): raise Refuse('func 19 +0x3cb4 does not call corebase f15 +0x218: %s' % (f15,))
    # ---- D1: the three slot-7 sites -> f15 form
    extmap = {so: s.target(so) for so in s.ext}
    forms = []
    for key, what, base, loc, jz, marker in SLOT7:
        f, w0 = classify(s.d, extmap, base, loc, jz, marker)
        forms.append(f)
        if f not in ('b138', 'pc'):
            raise Refuse('D1 %s +0x%x: form %s, expected b138 or pc - nothing written' % (key, base, f))
        bad = [t for t in jt if base < t < base + 28]
        if bad: raise Refuse('D1 %s: jumps land inside the window at %s' % (key, ', '.join('+0x%x' % t for t in bad)))
        new = [marker, op(0x09, loc), op(0x66), PH, op(0x06, loc), op(0x64, jz), marker + 1]
        for q in range(7):
            if w0[q] != new[q]:
                words[base + 4 * q] = (w0[q], new[q], 'D1 %s %s: %s form -> f15 form word %d' % (key, what, f, q))
        so = base + 12
        old = s.ext[so]; nw = (ci, F15)
        if old != nw:
            ext_changed[so] = (old, nw)
            r.external = [(nw[0], x[1], nw[1]) if x[1] == so else x for x in r.external]
    # ---- D2 .. D5
    expect_words(s, D2['ctx'], 'D2 func 19 lock of position 14')
    if s.w(D2['at']) != D2['old'] or s.func_of(D2['at']) != 19:
        raise Refuse('D2: +0x%x is %08x (func %s), expected %08x in func 19' % (D2['at'], s.w(D2['at']),
                     s.func_of(D2['at']), D2['old']))
    words[D2['at']] = (D2['old'], D2['new'], 'D2 func 19 base state: m0xa90[13] (position 14) = 1 -> 0 (free)')
    expect_words(s, D3['ctx'], 'D3 func 29 case 14')
    if s.w(D3['at']) != D3['old'] or s.func_of(D3['at']) != 29 or s.target(0x811c) != (8, COREBASE, F17):
        raise Refuse('D3: +0x%x is %08x, expected op50 after corebase f17 in func 29' % (D3['at'], s.w(D3['at'])))
    if D3['at'] in jt: raise Refuse('D3: a jump lands on +0x%x' % D3['at'])
    words[D3['at']] = (D3['old'], D3['new'], 'D3 func 29 case 14: op50 NOT -> op00 marker (icon 0x7bc placed on PC)')
    for nm, X, kind in (('D4', D4, 'texture'), ('D5', D5, 'text'), ('D6', D6, 'texture')):
        a = s.init_word(X['member'], 0x5c); b = s.init_word(X['donor'], 0x5c)
        if a != X['at']: raise Refuse('%s: init word of 0x%x at %s, expected +0x%x' % (nm, X['member'], a, X['at']))
        if s.w(a) != X['old'] or s.w(b) != X['new']:
            raise Refuse('%s: 0x%x %s %d (donor 0x%x %d), expected %d (%d)' % (nm, X['member'], kind, s.w(a),
                         X['donor'], s.w(b), X['old'], X['new']))
        if kind == 'texture' and (s.ids.get(a) != 5 or s.ids.get(b) != 5):
            raise Refuse('%s: id relocation types %s / %s, expected 5 / 5' % (nm, s.ids.get(a), s.ids.get(b)))
        if kind == 'text' and (a in s.ids or a in s.it or a in s.ext):
            raise Refuse('D5: +0x%x carries a relocation' % a)
        words[a] = (X['old'], X['new'], '%s 0x%x init +0x5c: %s %d -> %d (as 0x%x)' % (nm, X['member'], kind,
                    X['old'], X['new'], X['donor']))
    # D7: disc scale. Init +0x34 / +0x38 = scale x / y (icons 1.8, every background 1.0); the ring slots' discs reach
    # their size only through the scale timeline 0x92c (uivec3timeline, linked by uibitmap f40), last key (3.6, 3.6)
    sx, sy = disc_scale(s)
    for k, v in ((0x34, sx), (0x38, sy)):
        a = s.init_word(BG14, k); b = s.init_word(D6['donor'], k)
        if s.w(a) != 0x3f800000 or s.w(b) != 0x3f800000 or a in s.it or a in s.ext or a in s.ids:
            raise Refuse('D7: 0x6b4 / 0x660 init +0x%x = %08x / %08x (expected 1.0, no relocation)' % (k, s.w(a), s.w(b)))
        words[a] = (0x3f800000, v, 'D7 0x6b4 init +0x%x: scale 1.0 -> %g (last key of the slot disc scale timeline 0x92c)'
                    % (k, struct.unpack('<f', struct.pack('<I', v))[0]))
    # D8: the door's two colour words as on the PC door 0x738 (and every slot icon)
    for k, old, new in ((0x4c, 0xffc0c0c0, 0x00c0c0c0), (0x58, 0x00606060, 0xff606060)):
        a = s.init_word(ICON14, k); b = s.init_word(DOOR, k)
        if s.w(a) != old or s.w(b) != new or a in s.it or a in s.ext or a in s.ids:
            raise Refuse('D8: 0x7bc / 0x738 init +0x%x = %08x / %08x, expected %08x / %08x' % (k, s.w(a), s.w(b), old, new))
        words[a] = (old, new, 'D8 0x7bc init +0x%x: colour %08x -> %08x (as the door 0x738)' % (k, old, new))
    # ---- references for the blocks
    show = ref_call(s, REF_SHOW); f22 = ref_call(s, REF_F22); hit = ref_call(s, REF_HIT); inp = ref_call(s, REF_IN)
    colour = ref_call(s, REF_COLOR); hide = ref_call(s, REF_HIDE); f40 = ref_call(s, REF_F40)
    v3set = ref_call(s, REF_V3SET)
    tl_clear = ref_call(s, REF_TL_CLEAR); v3_clear = ref_call(s, REF_V3_CLEAR); f43 = ref_call(s, REF_F43)
    tl_link = ref_call(s, REF_TL_LINK); v3_link = ref_call(s, REF_V3_LINK)
    tl_play = ref_call(s, REF_TL_PLAY); v3_play = ref_call(s, REF_V3_PLAY)
    for ref, want in ((REF_HIDE, ['uibitmap', 'f5']), (REF_F40, ['uibitmap', 'f40']), (REF_V3SET, ['uivec3property', 'f4']),
                      (REF_TL_CLEAR, ['uicolortimeline', 'f12']), (REF_V3_CLEAR, ['uivec3timeline', 'f14']),
                      (REF_F43, ['uibitmap', 'f43']), (REF_TL_LINK, ['uicolortimeline', 'f10']),
                      (REF_V3_LINK, ['uivec3timeline', 'f12']), (REF_TL_PLAY, ['uicolortimeline', 'f13']),
                      (REF_V3_PLAY, ['uivec3timeline', 'f15'])):
        if s.call_name(ref[0] + 4).split()[:2] != want:
            raise Refuse('%s: %s, expected %s' % (ref[3], s.call_name(ref[0] + 4), ' '.join(want)))
    if s.proto_func(f22[1]) != 22: raise Refuse('func 43 +0x106b0 does not call func 22')
    if s.call_name(REF_COLOR[0] + 4).split()[:2] != ['uibitmap', 'f18']:
        raise Refuse('func 28 +0x7298 is %s, not uibitmap f18' % s.call_name(REF_COLOR[0] + 4))
    if s.call_name(REF_SHOW[0] + 4).split()[:2] != ['uibitmap', 'f4']:
        raise Refuse('func 20 +0x4668 is %s, not uibitmap f4' % s.call_name(REF_SHOW[0] + 4))
    expect_words(s, QUIT_CTX, 'quit fall-through func 8 +0x188f8')
    if s.func_of(QUIT_FALL) != 8 or s.call_name(0x18910).split()[1] != 'f2':
        raise Refuse('quit fall-through: +0x188f8 not in func 8 / no m0xa88 set')
    if s.target(0x18e1c)[:2] != (8, 128): raise Refuse('quit fall-through does not open script 128')
    # ---- blocks
    while len(d) % 4: d.append(0)
    old_len = len(s.d)
    for a in range(old_len - old_len % 4, len(d), 4):
        words[a] = (None, struct.unpack_from('<I', d, a)[0], 'alignment')
    clones, new_size = clone_timelines(D, s, d, r, words)
    NEWBG, NEWIC, NEWSC = (c['off'] for c in clones)
    # element of the lock list: a WRITE is `0f a90; i; 21 14; 1e 1; 04 v; 2e` (func 19 / 20 / 8), a READ is
    # `0f a90; i; 21 14; 1b` (func 14 / 18); with op1e in front, the form for writing, op1b crashes
    lock13 = [(op(0x0f, LOCK), None, 'push member m0xa90 (lock list bool[14])'), (op(0x03, 13), None, 'index 13'),
              (op(0x21, 14), None, 'element of 14')]
    lock13_w = lock13 + [(op(0x1e, 1), None, 'op1e 1 (write form, as func 19 +0x3d98)')]
    def show_tinted(member, what, rgb, why):
        """uibitmap f4 (show) + f18 colour (r, g, b, 1): floats as func 22 pushes them (op02), alpha int 1 -> float"""
        fl = []
        for v, ch in zip(rgb, 'rgb'):
            fl += [(op(P.PUSHF), None, 'push float %s' % ch),
                   (struct.unpack('<I', struct.pack('<f', v))[0], None, '%s = %.5f' % (ch, v))]
        return ([(op(0x0f, member), None, 'push member 0x%x (%s)' % (member, what)), (op(0x65), None, 'native call'),
                 (PH, show, 'uibitmap f4 (show), as func 20 +0x4664')] + fl +
                [(op(0x03, 1), None, 'alpha int 1'), (op(0x5c), None, 'int -> float'),
                 (op(0x0f, member), None, 'push member 0x%x' % member), (op(0x65), None, 'native call'),
                 (PH, colour, 'uibitmap f18 colour: %s' % why)])
    # func 28 leaves every background / icon at alpha 0, the 7 ring slots get theirs from their ring-in animation
    # sets - position 14 has none, so its colours are set here to the resting key colours of those sets
    show_bg = show_tinted(BG14, 'background of position 14, slot disc', DISC_RGB,
                          'ARGB ffc8c8c8, the disc key of animation set 0xbb0')
    show_ic = show_tinted(ICON14, 'icon of position 14, door', ICON_RGB,
                          'ARGB ff3273b9, the icon key of animation sets 0x964 / 0x994')
    hide_both = []
    for m, what in ((ICON14, 'door'), (BG14, 'disc')):
        hide_both += [(op(0x0f, m), None, 'push member 0x%x (%s)' % (m, what)), (op(0x65), None, 'native call'),
                      (PH, hide, 'uibitmap f5 (hide), as func 20 +0x46e0')]
    int_added, ext_added, blocks = [], [], {}
    for st in SITES:
        a = st['site']
        if s.w(a) != op(0, st['marker']) or a in s.it or a in s.ext or a in s.ids or s.func_of(a) != st['func']:
            raise Refuse('%s: +0x%x is %08x (func %s), expected op00 %d in func %d' % (st['key'], a, s.w(a),
                         s.func_of(a), st['marker'], st['func']))
        back = a + 4
        if s.w(back) != st['back_word']: raise Refuse('%s: +0x%x is %08x, expected %08x' % (st['key'], back,
                                                      s.w(back), st['back_word']))
        if back in jt: raise Refuse('%s: jumps from %s land on the return address +0x%x (would skip the block)' % (
            st['key'], ', '.join('+0x%x' % x for x in jt[back]), back))
        if 'dialog' in st:
            set_at, val, open_at, sid = st['dialog']
            lo = set_at
            if s.w(set_at) != op(0x03, val) or s.w(set_at + 4) != op(0x0f, 0xa88) or s.target(open_at + 4)[:2] != (8, sid):
                raise Refuse('%s: no m0xa88 = %d at +0x%x / script %d at +0x%x' % (st['key'], val, set_at, sid, open_at))
            seen = {LOCK: 0, ICON14: 0}
            for o, opc, w, ex in s.instrs(lo, a):
                if opc == 0x0f and (w & 0xffffff) in seen: seen[w & 0xffffff] += 1
            if seen[LOCK] != 7 or seen[ICON14] != 1:
                raise Refuse('%s: block +0x%x..+0x%x has %d lock writes / %d uses of 0x7bc (expected 7 / 1)' % (
                    st['key'], lo, a, seen[LOCK], seen[ICON14]))
            for o, opc, w, ex in s.instrs(back, open_at + 8):
                if opc in (0x0c, 0x0e, 0x0f) and (w & 0xffffff) in (LOCK, ICON14, BG14, HIT14):
                    raise Refuse('%s: +0x%x touches 0x%x after the site' % (st['key'], o, w & 0xffffff))
        if 'after_call' in st:
            ca, fk = st['after_call']
            if s.w(ca) != op(0x68) or s.proto_func(s.it.get(ca + 4)) != fk or s.func_of(ca) != st['func']:
                raise Refuse('%s: +0x%x is not the call of func %d in func %d' % (st['key'], ca, fk, st['func']))
            for o, opc, w, ex in s.instrs(ca + 8, a):
                if opc != 0x00: raise Refuse('%s: +0x%x op%02x between the call and the site' % (st['key'], o, opc))
        code = [(op(0, st['marker']), None, 'the replaced debug line marker op00 %d' % st['marker'])]
        free = lock13_w + [(op(0x04, 0), None, 'value 0'), (op(0x2e), None, 'store: m0xa90[13] = 0 (free)')]
        if st['kind'] == 'show':
            code += show_bg + show_ic
        elif st['kind'] == 'refree':
            code += free + show_bg + show_ic
        elif st['kind'] == 'hide':
            code += hide_both
        elif st['kind'] == 'hidefree':
            code += free + hide_both
        elif st['kind'] == 'link':
            # locals of case 8 (not used on the case-7 path), types as needed: 0xbc / 0xd8 colour property handles
            # (userType 552, as case 7's 0x98), 0xc4 vec3 property handle (420, as case 7's 0xb4)
            for lo_, ut_ in ((0xbc, 552), (0xd8, 552), (0xc4, 420)):
                if local_ut(s, 27, lo_) != ut_: raise Refuse('B3: func 27 local 0x%x is not userType %d' % (lo_, ut_))
            call = lambda what, ref: [(op(0x65), None, 'native call'), (PH, ref, what)]
            code += ([(op(0x0f, NEWBG), None, 'push new timeline 0x%x (disc colour)' % NEWBG)] +
                     call('uicolortimeline f12 (clear), as +0x6238', tl_clear) +
                     [(op(0x0f, NEWIC), None, 'push new timeline 0x%x (door colour)' % NEWIC)] +
                     call('uicolortimeline f12 (clear), as +0x6248', tl_clear) +
                     [(op(0x0f, NEWSC), None, 'push new timeline 0x%x (disc scale)' % NEWSC)] +
                     call('uivec3timeline f14 (clear), as +0x6258', v3_clear))
            for loc, wid, prop, prop_ref, tl, tl_ref, why in (
                    (0xbc, BG14, 'uibitmap f43 (colour property)', f43, NEWBG, tl_link, 'uicolortimeline f10 (link)'),
                    (0xd8, ICON14, 'uibitmap f43 (colour property)', f43, NEWIC, tl_link, 'uicolortimeline f10 (link)'),
                    (0xc4, BG14, 'uibitmap f40 (scale property)', f40, NEWSC, v3_link, 'uivec3timeline f12 (link)')):
                code += ([(op(0x09, loc), None, 'push &local 0x%x' % loc), (op(0x0f, wid), None, 'push 0x%x' % wid)] +
                         call(prop + ', as case 7 +0x626c / +0x6300', prop_ref) +
                         [(op(0x09, loc), None, 'push &local 0x%x' % loc), (op(0x0f, tl), None, 'push 0x%x' % tl)] +
                         call(why + ', as case 7 +0x627c / +0x6310', tl_ref))
        elif st['kind'] == 'play':
            # as func 50 plays slot k: colour timelines f13, scale timeline f15; then show the two widgets
            code += [(op(0x0f, NEWBG), None, 'push 0x%x' % NEWBG), (op(0x65), None, 'native call'),
                     (PH, tl_play, 'uicolortimeline f13 (play), as func 50 +0x15160'),
                     (op(0x0f, NEWIC), None, 'push 0x%x' % NEWIC), (op(0x65), None, 'native call'),
                     (PH, tl_play, 'uicolortimeline f13 (play), as func 50 +0x15170'),
                     (op(0x0f, NEWSC), None, 'push 0x%x' % NEWSC), (op(0x65), None, 'native call'),
                     (PH, v3_play, 'uivec3timeline f15 (play), as func 50 +0x15180'),
                     (op(0x0f, BG14), None, 'push 0x6b4 (disc)'), (op(0x65), None, 'native call'),
                     (PH, show, 'uibitmap f4 (show)'),
                     (op(0x0f, ICON14), None, 'push 0x7bc (door)'), (op(0x65), None, 'native call'),
                     (PH, show, 'uibitmap f4 (show)')]
        else:
            code += [(op(0x09, 0xb2), None, 'push &local 0xb2 (result; the slot-7 test +0x188ac uses it the same way)'),
                     (op(0x09, 0xb4), None, 'push &local 0xb4'), (op(0x0f, HIT14), None, 'push hit area 0x170 (position 14)'),
                     (op(0x65), None, 'native call'), (PH, hit, 'hit area f14, as +0x188b8'),
                     (op(0x09, 0xb4), None, 'push &local 0xb4'), (op(0x09, 0), None, 'push &local 0 (the input event)'),
                     (op(0x65), None, 'native call'), (PH, inp, 'input f0, as +0x188c8'),
                     (op(0x06, 0xb2), None, 'push local 0xb2 (clicked)')]
            code += lock13 + [(op(0x1b), None, 'load m0xa90[13]'), (op(0x50), None, 'NOT (position 14 free)'),
                              (op(0x51), None, 'AND'), (op(0x64, 1), None, 'false -> skip the next jump')]
            code += [(None, ('jmp', QUIT_FALL), 'op63 to the PC quit fall-through +0x%x' % QUIT_FALL)]
        code += [(None, ('jmp', back), 'op63 back to +0x%x' % back)]
        block = len(d)
        for q, (word, rel, why) in enumerate(code):
            at = block + 4 * q
            if rel and rel[0] == 'jmp': word = op(0x63, (rel[1] - (at + 4)) // 4)
            d += struct.pack('<I', word)
            words[at] = (None, word, '%s: %s' % (st['key'], why))
            if rel and rel[0] == 'ext': ext_added.append((rel[1], at, rel[2]))
            elif rel and rel[0] == 'int': int_added.append((at, rel[1]))
        jump = op(0x63, (block - (a + 4)) // 4)
        words[a] = (op(0, st['marker']), jump, '%s: op00 %d -> op63 to the block +0x%x (%s)' % (
            st['key'], st['marker'], block, st['note']))
        blocks[st['key']] = dict(site=a, block=block, words=len(code), back=back)
    for a, (old, new, why) in words.items():
        if a + 4 <= len(d): struct.pack_into('<I', d, a, new)
    r.internal += int_added; r.external += ext_added
    info = dict(words=words, ext_changed=ext_changed, ext_added=ext_added, int_added=int_added, blocks=blocks,
                forms=forms, old_size=old_len, new_size=len(d), clones=clones, inst_size=new_size)
    return bytes(d), r, info


# ---- decode a built file by itself ----------------------------------------------------------------------------

class Secs:
    """D-like view on [(type, id, data, reloc)] as tools/script_func_list.sections returns them"""
    def __init__(self, S):
        import types
        self.sections = [types.SimpleNamespace(type=t, id=i, data=d, reloc=r) for t, i, d, r in S]


def p14_full(st):
    """True when a p14_status() shows the complete stage-light layout"""
    return (st['slot7'] == 'f15' and st['lock14_base'] == 0 and st['place14_pc'] and st['icon14'] == D4['new'] and
            st['text14'] == D5['new'] and st['bg14'] == D6['new'] and st['bg14_scale'] == [3.6, 3.6] and
            st['icon14_colours'] == ['00c0c0c0', 'ff606060'] and
            len(st['blocks']) == len(SITES) and
            len(st['shows']) == sum(x['kind'] in ('show', 'refree', 'play') for x in SITES) and
            len(st['hides']) == sum(x['kind'] in ('hide', 'hidefree') for x in SITES) and
            len(st['refree']) == sum(x['kind'] in ('refree', 'hidefree') for x in SITES) and
            len(st['link']) == sum(x['kind'] == 'link' for x in SITES) and
            len(st['play']) == sum(x['kind'] == 'play' for x in SITES) and st['quit_click'])


def trigrams(s, lo, hi):
    """opcode 3-grams of the instructions in [lo, hi), debug line markers (op00) left out, never across a jump:
    the sequence is cut after every op63 / op64 (the condition is consumed there, the expression stack is empty), so
    the 3-grams describe expression / statement shapes, not the order of the appended control flow"""
    out, run = [], []
    for o, opc, w, ex in s.instrs(lo, hi):
        if opc == 0x00: continue
        run.append(opc)
        if opc in JUMPS:
            out += [tuple(run[k:k + 3]) for k in range(len(run) - 2)]; run = []
    out += [tuple(run[k:k + 3]) for k in range(len(run) - 2)]
    return out


def clone_gate(sb, sa, info):
    """the cloned timeline members, decoded from AFTER alone and compared with their templates in BEFORE: member count
    + 3, instance size, every old member entry unchanged (offset, name, type, init target), each clone = template
    entry with its own offset / name, its init node = template node except the two pointers, desc pointer = the
    template's, key block = a byte copy of the template's keys; start-function-info = old entries + one (type, offset)
    per clone; no clone overlaps the old instance"""
    probs = []
    mb, ma = sb.arr['members'], sa.arr['members']
    if ma[1] != mb[1] + len(info['clones']): probs.append('members %d -> %d' % (mb[1], ma[1]))
    size_b, size_a = struct.unpack_from('<H', sb.d, 0x1c)[0], struct.unpack_from('<H', sa.d, 0x1c)[0]
    if size_a != info['inst_size']: probs.append('instance size %d, planned %d' % (size_a, info['inst_size']))
    ent = lambda S, a: (S.w(a), struct.unpack_from('<H', S.d, a + 4)[0], S.w(a + 8), S.ids.get(a + 8),
                        struct.unpack_from('<HH', S.d, a + 12), S.it.get(a + 16))
    for k in range(mb[1]):
        if ent(sb, mb[0] + 20 * k) != ent(sa, ma[0] + 20 * k): probs.append('old member entry %d changed' % k)
    sfa = {(sa.w(sa.arr['sfi'][0] + 8 * k), sa.w(sa.arr['sfi'][0] + 8 * k + 4)) for k in range(sa.arr['sfi'][1])}
    sfb = [(sb.w(sb.arr['sfi'][0] + 8 * k), sb.w(sb.arr['sfi'][0] + 8 * k + 4)) for k in range(sb.arr['sfi'][1])]
    if sa.arr['sfi'][1] != len(sfb) + len(info['clones']) or not set(sfb) <= sfa:
        probs.append('start-function-info %d -> %d entries' % (len(sfb), sa.arr['sfi'][1]))
    for c in info['clones']:
        if c['off'] < size_b or c['off'] + 8 > size_a: probs.append('0x%x outside the new instance bytes' % c['off'])
        if (c['ty'], c['off']) not in sfa: probs.append('no start-function-info entry for 0x%x' % c['off'])
        a = sa.mem.get(c['off'])
        if a is None: probs.append('member 0x%x missing' % c['off']); continue
        e_new, e_old = ent(sa, a), ent(sb, sb.mem[c['tmpl']])
        if e_new[:4] != e_old[:4] or e_new[4] != (c['off'], c['name']):
            probs.append('member 0x%x entry %s vs template %s' % (c['off'], e_new, e_old))
        node = sa.it.get(e_new[5]); tnode = sb.it.get(e_old[5])
        if node is None or [sa.w(node + 4 * k) for k in (0, 1, 2, 4, 6)] != [sb.w(tnode + 4 * k) for k in (0, 1, 2, 4, 6)]:
            probs.append('member 0x%x init node differs from the template' % c['off']); continue
        if sa.it.get(node + 12) != sb.it.get(tnode + 12): probs.append('member 0x%x desc pointer' % c['off'])
        kn, ko = sa.it.get(node + 20), sb.it.get(tnode + 20)
        nb = KEY_SIZE[c['ty']] * sb.w(tnode + 16)
        if kn is None or kn == ko or sa.d[kn:kn + nb] != sb.d[ko:ko + nb]:
            probs.append('member 0x%x key block not a copy of the template keys' % c['off'])
    return probs


def shape_gate(sb, sa, info):
    """every opcode 3-gram of every appended block must occur in the code of the original script 7 (BEFORE):
    the blocks only re-use statement shapes the compiler produced (catches e.g. a read written with the store prefix
    op1e, which crashes) - returns the problems"""
    known = set()
    for j, lo, hi in sb.code: known.update(trigrams(sb, lo, hi))
    probs = []
    for key, b in info['blocks'].items():
        # the block's last word is our structural return jump (op63 back to the site + 4): not a compiler shape
        for g in trigrams(sa, b['block'], b['block'] + 4 * (b['words'] - 1)):
            if g not in known:
                probs.append('%s block +0x%x: opcode sequence %s does not occur in the original script 7' % (
                    key, b['block'], ' '.join('op%02x' % x for x in g)))
    return probs


def p14_status(D):
    """state of position 14 / slot 7 in script 7 of D, decoded without the plan:
    {'slot7': form, 'lock14_base': value func 19 stores in m0xa90[13], 'place14_pc': bool, 'icon14': texture,
     'text14': locals id, 'shows': [block sites showing 0x7bc], 'refree': [...], 'click': [(site, jump target)]}"""
    s = S7(D)
    extmap = {so: s.target(so) for so in s.ext}
    forms = {classify(s.d, extmap, base, loc, jz, marker)[0] for key, what, base, loc, jz, marker in SLOT7}
    out = dict(slot7=forms.pop() if len(forms) == 1 else 'mixed')
    lo, hi = s.func_range(19)
    vals = []
    ins = list(s.instrs(lo, hi))
    for k, (o, opc, w, ex) in enumerate(ins):
        seq = [x[2] for x in ins[k:k + 6]]
        if seq[:4] == [op(0x0f, LOCK), op(0x03, 13), op(0x21, 14), op(0x1e, 1)] and seq[5] == op(0x2e):
            vals.append(seq[4] & 0xffffff)
    out['lock14_base'] = vals[-1] if vals else None
    out['place14_pc'] = s.w(D3['at']) >> 24 == 0x00 and s.w(D3['at'] + 0xc) == op(0x0f, ICON14)
    out['icon14'] = s.w(s.init_word(ICON14, 0x5c)); out['text14'] = s.w(s.init_word(TEXT14, 0x5c))
    out['bg14'] = s.w(s.init_word(BG14, 0x5c))
    out['icon14_colours'] = ['%08x' % s.w(s.init_word(ICON14, k)) for k in (0x4c, 0x58)]
    out['bg14_scale'] = [round(struct.unpack('<f', struct.pack('<I', s.w(s.init_word(BG14, k))))[0], 4)
                         for k in (0x34, 0x38)]
    end = max(hi for j, lo, hi in s.code)
    blocks, shows, hides, refree, link, play, click = [], [], [], [], [], [], []
    for j, lo, hi in s.code:
        for o, opc, w, ex in s.instrs(lo, hi):
            if opc != 0x63: continue
            t = o + 4 + 4 * s24(w)
            if t < end: continue
            blk = []
            for b, bop, bw, bex in s.instrs(t, len(s.d)):
                blk.append((b, bop, bw, bex))
                if bop == 0x63 and b + 4 + 4 * s24(bw) <= end and b + 4 + 4 * s24(bw) == o + 4: break
                if len(blk) > 64: break
            mem = [bw & 0xffffff for b, bop, bw, bex in blk if bop == 0x0f]
            jumps = [b + 4 + 4 * s24(bw) for b, bop, bw, bex in blk if bop == 0x63]
            calls = []                                     # (member pushed last, call name)
            last = None
            for b, bop, bw, bex in blk:
                if bop == 0x0f: last = bw & 0xffffff
                if bop == 0x65: calls.append((last, ' '.join(s.call_name(bex[0]).split()[:2])))
            here = 'f%d +0x%x' % (j, o)
            blocks.append(here)
            if (ICON14, 'uibitmap f4') in calls: shows.append(here)
            if (ICON14, 'uibitmap f5') in calls: hides.append(here)
            if LOCK in mem and any(bop == 0x2e for b, bop, bw, bex in blk): refree.append(here)
            names_ = [cn for m_, cn in calls]
            if 'uicolortimeline f10' in names_: link.append(here)
            if 'uicolortimeline f13' in names_: play.append(here)
            if HIT14 in mem and LOCK in mem:
                click.append((here, ['+0x%x' % x for x in jumps if x != o + 4]))
    out.update(blocks=blocks, shows=shows, hides=hides, refree=refree, link=link, play=play, click=click)
    out['quit_click'] = any(QUIT_FALL == int(x[1:], 16) for site, js in click for x in js)
    return out


def decode_blocks(s, info):
    """AFTER by itself: every planned site is an op63 into the appended area; the block's instructions resolved to
    (opcode, operand / member / call name / jump target) - compared with the same resolution of the plan's words"""
    probs, rows = [], []
    for key, b in info['blocks'].items():
        j = s.w(b['site'])
        if j >> 24 != 0x63 or b['site'] + 4 + 4 * s24(j) != b['block']:
            probs.append('%s: +0x%x is %08x, not op63 to +0x%x' % (key, b['site'], j, b['block'])); continue
        lo, hi = b['block'], b['block'] + 4 * b['words']
        res = []
        for o, opc, w, ex in s.instrs(lo, hi):
            if opc in (0x65, 0x66): res.append('op%02x %s' % (opc, s.call_name(ex[0])))
            elif opc == 0x68: res.append('op68 func %s' % s.proto_func(s.it.get(ex[0])))
            elif opc in JUMPS: res.append('op%02x -> +0x%x' % (opc, o + 4 + 4 * s24(w)))
            elif opc == P.PUSHF: res.append('op02 %.5f' % struct.unpack('<f', struct.pack('<I', s.w(ex[0])))[0])
            else: res.append('op%02x %d' % (opc, s24(w) if opc in (0x03, 0x04) else w & 0xffffff))
        rows.append((key, b, res))
    return rows, probs


def _tint(member, argb):
    """expected decode of show_tinted(): f4, three float channels of the ARGB key, alpha 1, f18"""
    ch = ['op02 %.5f' % struct.unpack('<f', struct.pack('<f', ((argb >> sh) & 0xff) / 255.0))[0] for sh in (16, 8, 0)]
    return (['op0f %d' % member, 'op65 uibitmap f4 (+0xf4)'] + ch +
            ['op03 1', 'op5c 0', 'op0f %d' % member, 'op65 uibitmap f18 (+0x27c)'])


def expect_b3(kind, bg, ic, sc):
    """expected decode of the B3 link / play blocks (new timeline offsets bg / ic / sc), None for other kinds"""
    if kind == 'link':
        out = ['op00 M', 'op0f %d' % bg, 'op65 uicolortimeline f12 (+0x1b4)', 'op0f %d' % ic,
               'op65 uicolortimeline f12 (+0x1b4)', 'op0f %d' % sc, 'op65 uivec3timeline f14 (+0x1ec)']
        for loc, wid, prop, tl, link in ((0xbc, BG14, 'f43 (+0x538)', bg, 'uicolortimeline f10 (+0x17c)'),
                                         (0xd8, ICON14, 'f43 (+0x538)', ic, 'uicolortimeline f10 (+0x17c)'),
                                         (0xc4, BG14, 'f40 (+0x4e4)', sc, 'uivec3timeline f12 (+0x1b4)')):
            out += ['op09 %d' % loc, 'op0f %d' % wid, 'op65 uibitmap ' + prop, 'op09 %d' % loc, 'op0f %d' % tl,
                    'op65 ' + link]
        return out + ['op63 -> BACK']
    if kind == 'play':
        return ['op00 M', 'op0f %d' % bg, 'op65 uicolortimeline f13 (+0x1d0)', 'op0f %d' % ic,
                'op65 uicolortimeline f13 (+0x1d0)', 'op0f %d' % sc, 'op65 uivec3timeline f15 (+0x208)',
                'op0f %d' % BG14, 'op65 uibitmap f4 (+0xf4)', 'op0f %d' % ICON14, 'op65 uibitmap f4 (+0xf4)',
                'op63 -> BACK']
    return None


_SHOW = _tint(BG14, 0xffc8c8c8) + _tint(ICON14, 0xff3273b9)
EXPECT_BLOCK = {
    'show': ['op00 M'] + _SHOW + ['op63 -> BACK'],
    'refree': ['op00 M', 'op0f 2704', 'op03 13', 'op21 14', 'op1e 1', 'op04 0', 'op2e 0'] + _SHOW + ['op63 -> BACK'],
    'hide': ['op00 M', 'op0f 1980', 'op65 uibitmap f5 (+0x110)', 'op0f 1716', 'op65 uibitmap f5 (+0x110)',
             'op63 -> BACK'],
    'hidefree': ['op00 M', 'op0f 2704', 'op03 13', 'op21 14', 'op1e 1', 'op04 0', 'op2e 0', 'op0f 1980',
                 'op65 uibitmap f5 (+0x110)', 'op0f 1716', 'op65 uibitmap f5 (+0x110)', 'op63 -> BACK'],
    'scale': ['op00 M', 'op09 180', 'op0f 1716', 'op65 uibitmap f40 (+0x4e4)', 'op02 3.60000', 'op02 3.60000',
              'op03 0', 'op5c 0', 'op09 180', 'op65 uivec3property f4 (+0xd4)', 'op63 -> BACK'],
    'click': ['op00 M', 'op09 178', 'op09 180', 'op0f 368', 'op65 HIT', 'op09 180', 'op09 0', 'op65 IN', 'op06 178',
              'op0f 2704', 'op03 13', 'op21 14', 'op1b 0', 'op50 0', 'op51 0', 'op64 -> SKIP',
              'op63 -> +0x188f8', 'op63 -> BACK'],
}


def verify(rb, ra, names=('BEFORE', 'AFTER')):
    """rb / ra raw files -> (report dict, problems)"""
    B, A = DW.read(rb, 'le'), DW.read(ra, 'le')
    bad = []
    rep = dict(before=names[0], after=names[1])
    for k in ('ver', 'names', 'pad', 'u0', 'u1'):
        if getattr(B, k, None) != getattr(A, k, None): bad.append('file header %s differs' % k)
    if len(B.sections) != len(A.sections): bad.append('section count %d -> %d' % (len(B.sections), len(A.sections)))
    same = 0; k7 = None
    for i, (b, a) in enumerate(zip(B.sections, A.sections)):
        hdr = [k for k in ('type', 'id', 'flags', 'ver', 'spec', 'pad') if getattr(b, k, None) != getattr(a, k, None)]
        if hdr: bad.append('section %d (%d:%d): header %s differs' % (i, b.type, b.id, ', '.join(hdr)))
        elif b.type == 8 and b.id == SID: k7 = i
        elif b.data != a.data or b.reloc != a.reloc:
            bad.append('section %d (%d:%d) differs - unexplained' % (i, b.type, b.id))
        else: same += 1
    rep['sections'] = len(B.sections); rep['sections_identical'] = same
    words = []
    try:
        ed, er, info = plan(B)
    except Refuse as e:
        bad.append('BEFORE: %s' % e); info = None
    if info and k7 is not None:
        db, da = B.sections[k7].data, A.sections[k7].data
        if len(da) != len(ed): bad.append('script 7 size %d -> %d, the plan gives %d' % (len(db), len(da), len(ed)))
        n = max(len(db), len(da))
        for off in range(0, n - n % 4, 4):
            old = struct.unpack_from('<I', db, off)[0] if off + 4 <= len(db) else None
            new = struct.unpack_from('<I', da, off)[0] if off + 4 <= len(da) else None
            if old == new and off not in info['words']: continue
            exp = info['words'].get(off)
            if exp is None:
                bad.append('+0x%x: %s -> %s - unexplained word' % (off, '%08x' % old if old is not None else '-',
                           '%08x' % new if new is not None else '-'))
            elif new != exp[1] or (exp[0] is not None and old != exp[0]):
                bad.append('+0x%x: %s -> %s, the plan says %s -> %08x (%s)' % (off, old, new, exp[0], exp[1], exp[2]))
            elif old != new:
                words.append(dict(offset='0x%x' % off, old='%08x' % old if old is not None else None, new='%08x' % new,
                                  why=exp[2]))
        rb_, ra_ = R.parse(B.sections[k7].reloc, 'le'), R.parse(A.sections[k7].reloc, 'le')
        # every relocation list of AFTER = exactly the plan's (built from BEFORE): retargets + appended entries
        for k in ('internal', 'external', 'idref', 'idref_a', 'unk3'):
            if getattr(ra_, k) != getattr(er, k):
                bad.append('relocations %s differ from the plan (%d / planned %d)' % (k, len(getattr(ra_, k)),
                                                                                   len(getattr(er, k))))
        rep['relocations'] = dict(external_retargeted=['+0x%x: (section %d, +0x%x) -> (section %d, +0x%x)' % (
            so, o[0], o[1], nw[0], nw[1]) for so, (o, nw) in sorted(info['ext_changed'].items())],
            counts_before={k: len(getattr(rb_, k)) for k in ('internal', 'external', 'idref', 'idref_a')},
            counts_after={k: len(getattr(ra_, k)) for k in ('internal', 'external', 'idref', 'idref_a')},
            internal_retargeted=sorted('+0x%x' % a_ for a_, t_ in set(rb_.internal) - set(ra_.internal)))
        # AFTER by itself
        try:
            sa, sb = S7(A), S7(B)
            if sa.W.bad != sb.W.bad: bad.append('walker problems %s -> %s' % (sb.W.bad, sa.W.bad))
            rep['walker_problems'] = [list(x) for x in sa.W.bad]
            st = p14_status(A); rep['status'] = st
            if st['slot7'] != 'f15': bad.append('slot 7 sites: %s, expected f15' % st['slot7'])
            if st['lock14_base'] != 0: bad.append('func 19 stores %s in m0xa90[13], expected 0' % st['lock14_base'])
            if not st['place14_pc']: bad.append('func 29 case 14 still gated')
            if (st['icon14'], st['text14'], st['bg14'], st['bg14_scale']) != (D4['new'], D5['new'], D6['new'], [3.6, 3.6]):
                bad.append('icon / text / background / scale %s' % ((st['icon14'], st['text14'], st['bg14'],
                                                                     st['bg14_scale']),))
            if not st['quit_click']: bad.append('no click block to the quit fall-through')
            rows, probs = decode_blocks(sa, info)
            bad += probs
            shape = shape_gate(sb, sa, info)
            bad += shape
            cl = clone_gate(sb, sa, info)
            bad += cl
            rep['clone_gate'] = dict(members=len(info['clones']), problems=len(cl),
                                     clones=['0x%x (%d) as 0x%x name %d' % (c['off'], c['ty'], c['tmpl'], c['name'])
                                             for c in info['clones']])
            rep['shape_gate'] = dict(blocks=len(info['blocks']), unknown_sequences=len(shape))
            dec = {}
            for key, b, res in rows:
                st_ = next(x for x in SITES if x['key'] == key)
                bg_, ic_, sc_ = (c['off'] for c in info['clones'])
                tmpl = expect_b3(st_['kind'], bg_, ic_, sc_) or EXPECT_BLOCK[st_['kind']]
                exp = [x.replace('M', str(st_['marker'])).replace('BACK', '+0x%x' % b['back'])
                       .replace('HIT', 'hit f14').replace('IN', 'in f0') for x in tmpl]
                got = list(res)
                if st_['kind'] == 'click':
                    skip_to = b['block'] + 4 * (b['words'] - 1)
                    exp = [x.replace('SKIP', '+0x%x' % skip_to) for x in exp]
                    hitn, inn = sa.call_name(b['block'] + 4 * 5), sa.call_name(b['block'] + 4 * 9)
                    href, iref = sb.call_name(REF_HIT[0] + 4), sb.call_name(REF_IN[0] + 4)
                    if hitn != href or inn != iref: bad.append('%s: calls %s / %s, slot-7 test %s / %s' % (key, hitn,
                                                               inn, href, iref))
                    got = ['op65 hit f14' if x == 'op65 ' + hitn else 'op65 in f0' if x == 'op65 ' + inn else x
                           for x in res]
                if got != exp: bad.append('%s block +0x%x decodes to %s, expected %s' % (key, b['block'], got, exp))
                dec[key] = dict(site='0x%x' % b['site'], block='0x%x' % b['block'], code=res)
            rep['blocks'] = dec
        except Refuse as e:
            bad.append('AFTER: %s' % e)
    elif k7 is None:
        bad.append('no script 7')
    rep['words'] = words; rep['problems'] = bad; rep['result'] = 'ok' if not bad else 'REFUSED'
    return rep, bad


def print_report(rep, words):
    for x in rep['words'] if words else ():
        print('  +%-7s %s -> %s  %s' % (x['offset'], x['old'] or '--------', x['new'], x['why']))
    for k, v in rep.get('relocations', {}).items() if words else ():
        print('  relocations %s: %s' % (k, v))
    for k, v in rep.get('blocks', {}).items() if words else ():
        print('  %s site +%s -> block +%s: %s' % (k, v['site'], v['block'], ' | '.join(v['code'])))
    if 'status' in rep and words: print('  status: %s' % rep['status'])
    for x in rep['problems']: print('  PROBLEM: ' + x)
    print('verify script 7: %d words changed / appended, %d of %d other sections identical, walker problems %s - %s'
          % (len(rep['words']), rep.get('sections_identical', 0), rep.get('sections', 1) - 1,
             rep.get('walker_problems'), rep['result']))


def fix(out_dir, path):
    raw_in = open(path, 'rb').read(); D = DW.read(raw_in, 'le'); dst = os.path.join(out_dir, os.path.basename(path))
    if os.path.abspath(dst) == os.path.abspath(path): raise Refuse('the output is the input file')
    data, rel, info = plan(D)
    s = D.sections[S7(D).k]; s.data = data; s.reloc = R.write(rel, 'le')
    raw = D.write('le'); out = DW.cdrm_encode(raw, 'le') if raw_in[:4] == b'CDRM' else raw
    infos = [dict(size=len(x.data)) for x in D.sections]
    if any(R.check(R.parse(x.reloc, 'le'), len(x.data), infos) for x in D.sections): raise Refuse('pointers out of bounds')
    rep, bad = verify(raw_in, out, (path, dst))
    if not bad:
        os.makedirs(out_dir, exist_ok=True)
        with open(dst, 'wb') as f: f.write(out)
        print('%s: script 7 %d -> %d bytes, slot 7 was %s' % (dst, info['old_size'], info['new_size'], '/'.join(info['forms'])))
    print_report(rep, False)
    return 1 if bad else 0


def check(path):
    st = p14_status(DW.read(open(path, 'rb').read(), 'le')); good = p14_full(st)
    print('%s: %s' % (path, 'QUIT GAME is on position 14, DOWNLOADABLE CONTENT on slot 7' if good else 'no QUIT GAME on position 14 (slot 7: %s)' % st['slot7']))
    return 0 if good else 1


def main(argv):
    words = '--words' in argv; argv = [a for a in argv if a != '--words']
    try:
        if len(argv) == 3 and argv[0] == 'fix': return fix(argv[1], argv[2])
        if len(argv) == 2 and argv[0] == 'check': return check(argv[1])
        if len(argv) == 3 and argv[0] == 'verify':
            rep, bad = verify(open(argv[1], 'rb').read(), open(argv[2], 'rb').read(), (argv[1], argv[2]))
            print_report(rep, words)
            return 1 if bad else 0
    except Refuse as e:
        print('REFUSED: %s' % e)
        return 1
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
