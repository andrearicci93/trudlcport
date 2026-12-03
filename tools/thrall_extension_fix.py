"""Thrall extension data (object data type 0x3d) of converted DLC 2 DRMs: every word of the extension data and of the
melee move records it points at, checked against the Xbox original by the byte order its reader or the base game
proves, plus two value rules (anim ids, the owner object id). `proof` re-derives the base tables at run time (pinned
counts); `fix` changes only words a rule wants and proves every write (decoded DRM differs only in the planned bytes,
file / section headers and relocations identical, re-plan 0).

Objects: the DLC 2 thralls carry an `_extension` object (viking_thrall_dlc2_extension 870, also used by the tutorial
viking; yeti_thrall_dlc2_extension 932; yeti_thrall_armored_dlc2_extension 944): the first child with object data
type 0x3d. The Xbox title update creates a companion instance from it (0x822da800) and reads its data (`[comp+0x50]`
= object data, DTP +0xc8 -> root) at 47 places. No base-game object has such data, so the converter typed its words
by its learned table (u32 / u16 pair / raw mixed per word).

Layout of the extension data (root R = target of the internal pointer at DTP +0xc8, u16 R+2 == 0x3d), every field
typed by its title-update reader (Xbox addresses = TU image; `proof --tu-image` checks the instruction words) or - for
the embedded hit reaction struct - by the base game's own Xbox / PC pairs:
  header R+0x00 .. +0x4f
    +00 {u16 1, u16 0x3d}   lhz +2 (0x822da8a0 cmplwi 0x3d)
    +04 u16 0xb00b (+06 unread) generic object data header: lhz +4 == 0xb00b 0x823277a4 / 0x8233e21c
    +08 {u16 id, u16 0}     no reader found; the Xbox value is the object id of the thrall that owns the extension
                            (927 viking_thrall_dlc2_, 931 yeti_thrall_dlc2_, 943 yeti_thrall_armored_dlc2_) - rule ownerid
    +0c u8 (+0d..0f unread) lbz +0x0c 0x82328494
    +10 {u16, u16} anim     lwz +0x10, lhz halves vs current anim 0x8235e568..e58c
    +14 {u16, u16} anim     lhz +0x16 0x8235e184, lwz +0x14 0x8235e190
    +18 u8 (+19..1b unread) lbz +0x18 0x82328d34
    +1c u8 (+1d..1f unread) lbz +0x1c 0x823277c0 / 0x8233e238, compared with 0xff
    +20 ptr / +24 u32 n     step table, entries of 0x14 (lwz +0x24 0x8232b498 / 0x823088fc, lwz +0x20 0x8232b4a8)
    +28 ptr / +2c u32 n     hit records of 0xc4 (lwz +0x2c 0x822f77f8 / 0x82301dfc / 0x82329ce8)
    +30 ptr / +34 u32 n     {kind, value} pairs of 8 (lwz +0x34 0x822f6830)
    +38 u8 lbz +0x38 0x8235e1b4; +39 unread
    +3a {u16, u16} anim pair at +0x3a / +0x3c: addi +0x3a 0x8235e824, lhz +0x3c 0x8235e828, lhz +0x3a 0x8235e834
                            (compared with the playing anim brain+0xe22 / +0xe24); +3e unread
    +40 u32 n / +44 ptr     regeneration list, entries of 0xc (lwz +0x40 0x8235ed5c, +0x44 0x8235ed6c)
    +48 ptr, +4c            (+48 -> move record, see below; +4c no reader found)
  step entry (0x14, 1-based index: 0x8232b4b8 addi -0x14 / 0x8230891c ..)
    +00 {u16, u16} anim     0x822d8100 (lhz +0 0x822d813c, lhz +2 0x822d8130)
    +04 {u16, u16} anim     lhz +6 0x82308928 (cmplwi 0xffff), +4 handed on as anim pair (0x8230891c)
    +08 u32 lwz 0x82308920; +0c f32 lfs 0x82308924; +10 u8 (+11..13 unread) lbz 0x8230892c / 0x8232c108
  hit record (0xc4, looked up by +00 == hit damage type: lwz 0x822f7814 / 0x82301e18 / 0x82329d04, stride addi 0xc4)
    +00 u32 damage type, +04 u8 (lbz 0x82329d38; +05..07 unread), +08 ptr or 0 (lwz 0x82329dac)
    +0c .. +3f = hit reaction struct +0x00 .. +0x33: 0x82301e44 hands rec+0x0c to the same consumer that gets
         D+0x50 + k*0xb4 of the enemy hit switch data D (0x82301ec0 .. 0x82301f7c; PC twin 0x6159a0, the same table)
    +40 f32 (lfs rec+0x40 0x822f783c), inserted into the record only
    +44 .. +c3 = hit reaction struct +0x34 .. +0xb3 (base / DLC enemy D slots hold 0x64 at +0x34 and the 0000ffff
         blocks at +0x50 / +0x78 / +0xa0; the records 3.0 at rec+0x40, 0x64 at rec+0x44, the blocks at rec+0x60 / +0x88 /
         +0xb0); the struct words are typed per word by the base-game pairs (BSTRUCT_TEXT, `proof`)
  pair (8): +00 u32 kind (lwz 0x822f684c), +04 f32 (lfs 0x822f6878)
  regeneration entry (0xc): three u32 (lwz 0x8235ed70 / 0x8235ed8c / 0x8235edc0)

Rules (applied in this order by `fix`):
  ext      every header / step / record / pair / regeneration word above: PC = the reader's width in little-endian
           (u8 raw, u16 swapped on its own, u32 / f32 reversed); struct words by the base table. Bytes no reader
           touches are judged only when the candidate orders give the same bytes, else the word is UNJUDGED and left.
           A word is set when the PC word is another byte order of the wanted bytes. A PC word that is no byte order
           of the Xbox word is VALUE on the reader-typed anim id keys (VALUE_FIX: the Xbox value is written; the TU
           compares these with the playing anim, and the base hit structs keep their anim values) and UNEXPECTED
           elsewhere (never written; the scan fails).
  ownerid  header +08: the PC value is objlists.build_remap(PC base list, Xbox TU list)[Xbox id] - base ids by name,
           DLC ids (>= 822) kept - written as {u16 id, u16 0}, the form the converter uses for this word. The lists are
           read from the archives of locals.SRC ('pcbig', 'tu'). Any other PC id is set; a PC word not of this form
           is UNEXPECTED.
  move     melee move records the extension points at: h+48 and r+08 of every hit record point at a record of the
           enemy melee layout (0x21c B + s16 list; tools/melee_link_record_fix.py). A target is a move record when
           the whole record fits into the section and the Xbox words +0x4c .. +0x57 are the anchor floats 423da225
           42bda225 417cd832 (every base melee record holds them, `proof`); a fitting target without the anchor fails
           (LAYOUT). The link fields +0x1c0 / +0x1c4 / +0x1c8 are followed. Every record word is judged by the type
           table of melee_link_record_fix (re-derived from the base pairs, 0 contradicting); orders the table does not
           tell apart give UNJUDGED (left) or AMBIGUOUS (the scan fails).
Pointers / relocated words are never written.

Inputs (all read with the repository's own loaders; no cache):
  base pairs   tools/locals.py SRC ('tu' / 'xbase2' / 'xbase' against 'pcpatch' / 'pcbig') through
               chunkdoll_record_fix.load_named
  object lists `\\tr8\\<platform>\\objectlist.txt` of SRC 'tu' and 'pcbig'
  DLC packs    tools/convert_dlc.py (R, PACKS): every pack that holds the name, the copy that pairs best is used
  instruction words (optional): --tu-image FILE (Xbox title update image, loaded at 0x82000000), --pc-exe FILE

Modes (from the repository root; read-only except `fix`):
  python -I tools/thrall_extension_fix.py proof [--rules a,b] [--tu-image F] [--pc-exe F] [--report R.json]
        base proof of every rule (pinned counts); exit 1 on any difference or when an input is not readable
  python -I tools/thrall_extension_fix.py scan TREE[,TREE2] [--rules a,b] [--names a.drm,b.drm] [--pack P] [--all]
                                          [--report R.json]
        per DRM / rule the words a fix would change (nothing written); exit 1 when any word is to fix or UNEXPECTED /
        AMBIGUOUS, 2 when no extension DRM found its Xbox original or the base proof failed
  python -I tools/thrall_extension_fix.py fix TREE OUT_DIR [--rules a,b] [--names a.drm,b.drm] [--pack P]
        the rules one after another on every DRM; changed files go to OUT_DIR/<relative path> (each write proven),
        then the written files are re-scanned; exit 1 when a re-scan still finds words or a file was refused
Library: fix_drm(rule, XD, raw) -> (new raw or None, changes, info); proven(rule) -> (ok, lines) once per process.
"""
import sys, os, struct, collections, hashlib, json
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import drm_reloc as R, drm_write as DW

RULES = ('ext', 'ownerid', 'move')
TU_BASE = 0x82000000

ORDERS = {'raw': (0, 1, 2, 3), 'u32': (3, 2, 1, 0), 'u16x2': (1, 0, 3, 2), 'u8u8u16': (0, 1, 3, 2), 'u16u8u8': (1, 0, 2, 3)}
ALL = frozenset(ORDERS)
U32 = frozenset(['u32'])
U16X2 = frozenset(['u16x2'])
U8_ = frozenset(['raw', 'u8u8u16'])         # u8 at byte 0, bytes 1..3 unread (byte 0 stays, 2/3 may swap)
U8_U16 = frozenset(['u8u8u16'])             # u8 at byte 0, byte 1 unread, u16 at bytes 2..3
U16_ = frozenset(['u16x2', 'u16u8u8'])      # u16 at bytes 0..1, bytes 2..3 unread

EXT_TYPE = 0x3d
HDR = 0x50
STEP, REC, PAIR, REGEN = 0x14, 0xc4, 0x8, 0xc
BSTRUCT_AT, BSTRUCT = 0x0c, 0xb4             # hit reaction struct inside a record
REC_INS = 0x40                               # record +0x40: f32 inserted before struct +0x34 (record = 0xc + 0xb4 + 4)
ENEMY_MAGIC = 0xdaf00018                     # enemy data root (u32 on Xbox), [root+0xd4] -> hit switch data D
D_PTR, D_SLOT0, D_SLOTS = 0xd4, 0x50, 11     # D+0x50 + k*0xb4, k = 0..10 (0x82301ec0 .. 0x82301f7c)
OWNER_KEY = 'h+08'

# key -> (orders, reader); 'h' header, 's' step entry, 'r' record outside the struct, 'p' pair, 'g' regen entry
LAYOUT = {
    'h+00': (U16X2, 'lhz +2 == 0x3d 0x822da8a0'),
    'h+04': (U16_, 'lhz +4 == 0xb00b 0x823277a4 / 0x8233e21c (generic data header)'),
    'h+08': (U16_, 'owner object id, rule ownerid (no reader found)'),
    'h+0c': (U8_, 'lbz +0x0c 0x82328494'),
    'h+10': (U16X2, 'lwz +0x10 / lhz halves 0x8235e568..e58c'),
    'h+14': (U16X2, 'lhz +0x16 0x8235e184, lwz +0x14 0x8235e190'),
    'h+18': (U8_, 'lbz +0x18 0x82328d34'),
    'h+1c': (U8_, 'lbz +0x1c 0x823277c0 / 0x8233e238'),
    'h+20': (U32, 'pointer step table'),
    'h+24': (U32, 'lwz +0x24 0x8232b498'),
    'h+28': (U32, 'pointer records'),
    'h+2c': (U32, 'lwz +0x2c 0x822f77f8'),
    'h+30': (U32, 'pointer pairs'),
    'h+34': (U32, 'lwz +0x34 0x822f6830'),
    'h+38': (U8_U16, 'lbz +0x38 0x8235e1b4, lhz +0x3a 0x8235e834 (+0x39 unread)'),
    'h+3c': (U16_, 'lhz +0x3c 0x8235e828 (+0x3e unread)'),
    'h+40': (U32, 'lwz +0x40 0x8235ed5c'),
    'h+44': (U32, 'pointer regen list'),
    'h+48': (U32, 'pointer'),
    'h+4c': (ALL, 'no reader found'),
    's+00': (U16X2, 'anim pair lhz +0 / +2 0x822d813c / 0x822d8130'),
    's+04': (U16X2, 'anim pair lhz +6 0x82308928'),
    's+08': (U32, 'lwz 0x82308920'),
    's+0c': (U32, 'lfs 0x82308924'),
    's+10': (U8_, 'lbz 0x8230892c / 0x8232c108'),
    'r+00': (U32, 'lwz damage type 0x822f7814'),
    'r+04': (U8_, 'lbz +4 0x82329d38'),
    'r+08': (U32, 'lwz +8 0x82329dac (pointer or 0)'),
    'r+40': (U32, 'lfs rec+0x40 0x822f783c'),
    'p+00': (U32, 'lwz kind 0x822f684c'),
    'p+04': (U32, 'lfs value 0x822f6878'),
    'g+00': (U32, 'lwz 0x8235ed70'),
    'g+04': (U32, 'lwz 0x8235ed8c'),
    'g+08': (U32, 'lwz 0x8235edc0'),
}
# Hit reaction struct (0xb4): key 'b+XX' -> orders that explain every base-game word (Xbox x PC, relocated words
# excluded), derived by `proof`; ALL = every base word byte-order invariant there (judged only when the orders agree
# on the bytes); NOTU32 = every order except u32 (base words such as 0000ffff stay 00 00 ff ff, never one u32).
BSTRUCT_TEXT = """
b+00 u16x2
b+04 u16x2
b+08 u16x2
b+0c u16x2
b+10 u16x2
b+14 u32
b+18 u32
b+1c raw u8u8u16
b+20 u32
b+24 u32
b+28 u32
b+2c u32
b+30 u32
b+34 u32
b+38 u32
b+3c ALL
b+40 ALL
b+44 ALL
b+48 ALL
b+4c ALL
b+50 NOTU32
b+54 NOTU32
b+58 NOTU32
b+5c NOTU32
b+60 ALL
b+64 ALL
b+68 ALL
b+6c ALL
b+70 ALL
b+74 ALL
b+78 NOTU32
b+7c NOTU32
b+80 NOTU32
b+84 NOTU32
b+88 ALL
b+8c ALL
b+90 ALL
b+94 ALL
b+98 ALL
b+9c ALL
b+a0 NOTU32
b+a4 NOTU32
b+a8 NOTU32
b+ac NOTU32
b+b0 ALL
"""
# TU readers inside the struct, used only when the base table leaves orders that give different bytes
CODE_TIE = {'b+14': 'u32', 'b+1c': 'raw', 'b+34': 'u32'}
# reader-typed u16 anim ids: the Xbox value is the PC value (the TU compares them with the playing anim brain+0xe22 /
# +0xe24); a VALUE row on one of these keys is fixed, on any other key it is UNEXPECTED
VALUE_FIX = {'h+38', 'h+3c', 'h+10', 'h+14', 's+00', 's+04'}

# instruction words the layout relies on (TU image address -> big-endian word, text); checked by `proof --tu-image`
TU_INSNS = [
    (0x822da8a0, 0xa16b0002, 'lhz r11, 2(r11)  (data type)'), (0x822da8a4, 0x2b0b003d, 'cmplwi cr6, r11, 0x3d'),
    (0x82328494, 0x896b000c, 'lbz r11, 0xc(r11)  (h+0c)'),
    (0x8235e568, 0x81630010, 'lwz r11, 0x10(r3)  (h+10)'), (0x8235e570, 0xa1610062, 'lhz r11, 0x62(r1)'),
    (0x8235e57c, 0xa1010060, 'lhz r8, 0x60(r1)'),
    (0x8235e184, 0xa14b0016, 'lhz r10, 0x16(r11)  (h+14)'), (0x8235e190, 0x816b0014, 'lwz r11, 0x14(r11)'),
    (0x8235e160, 0x816b0050, 'lwz r11, 0x50(r11)  (companion data)'), (0x8235e19c, 0xa14b0012, 'lhz r10, 0x12(r11)'),
    (0x8235e1b4, 0x896b0038, 'lbz r11, 0x38(r11)  (h+38)'),
    (0x823277a4, 0xa14b0004, 'lhz r10, 4(r11)  (data header)'), (0x823277a8, 0x2b0ab00b, 'cmplwi cr6, r10, 0xb00b'),
    (0x8233e21c, 0xa14b0004, 'lhz r10, 4(r11)'),
    (0x823276c8, 0x7d7f5b78, 'mr r31, r11  (companion data)'), (0x823277c0, 0x889f001c, 'lbz r4, 0x1c(r31)  (h+1c)'),
    (0x8233e11c, 0x7d7e5b78, 'mr r30, r11  (companion data)'), (0x8233e238, 0x889e001c, 'lbz r4, 0x1c(r30)  (h+1c)'),
    (0x82328d34, 0x89630018, 'lbz r11, 0x18(r3)  (h+18)'),
    (0x8232b498, 0x81630024, 'lwz r11, 0x24(r3)  (h+24)'), (0x8232b4a8, 0x81630020, 'lwz r11, 0x20(r3)'),
    (0x8232b4b8, 0x386bffec, 'addi r3, r11, -0x14  (step entry, 1-based)'),
    (0x822d8130, 0xa09d0002, 'lhz r4, 2(r29)  (anim pair +2)'), (0x822d813c, 0xa39d0000, 'lhz r28, 0(r29)  (+0)'),
    (0x823088fc, 0x81630024, 'lwz r11, 0x24(r3)'), (0x8230891c, 0x3bcbfff0, 'addi r30, r11, -0x10  (s+04)'),
    (0x82308920, 0x80ebfff4, 'lwz r7, -0xc(r11)  (s+08)'), (0x82308924, 0xc3ebfff8, 'lfs f31, -8(r11)  (s+0c)'),
    (0x82308928, 0xa10bfff2, 'lhz r8, -0xe(r11)  (s+06)'), (0x8230892c, 0x8b8bfffc, 'lbz r28, -4(r11)  (s+10)'),
    (0x8232c108, 0x88aafffc, 'lbz r5, -4(r10)  (s+10)'),
    (0x822f77f8, 0x8123002c, 'lwz r9, 0x2c(r3)  (h+2c)'), (0x822f7814, 0x80cb0000, 'lwz r6, 0(r11)  (r+00)'),
    (0x822f7824, 0x396b00c4, 'addi r11, r11, 0xc4  (record stride)'), (0x822f783c, 0xc1ab0040, 'lfs f13, 0x40(r11)'),
    (0x82301dfc, 0x8103002c, 'lwz r8, 0x2c(r3)'), (0x82301e18, 0x806b0000, 'lwz r3, 0(r11)'),
    (0x82301e44, 0x396b000c, 'addi r11, r11, 0xc  (record +0x0c = hit struct)'),
    (0x82301ec0, 0x39650050, 'addi r11, r5, 0x50  (D slot 0)'), (0x82301f7c, 0x39650758, 'addi r11, r5, 0x758'),
    (0x82301f30, 0x896b001e, 'lbz r11, 0x1e(r11)'), (0x82301f44, 0x896b001c, 'lbz r11, 0x1c(r11)'),
    (0x82301f58, 0x896b001d, 'lbz r11, 0x1d(r11)'), (0x82301f90, 0x816b0014, 'lwz r11, 0x14(r11)'),
    (0x82329ce8, 0x815b002c, 'lwz r10, 0x2c(r27)'), (0x82329d04, 0x80eb0000, 'lwz r7, 0(r11)'),
    (0x82329d38, 0x894b0004, 'lbz r10, 4(r11)  (r+04)'), (0x82329dac, 0x816b0008, 'lwz r11, 8(r11)  (r+08)'),
    (0x822f6830, 0x81230034, 'lwz r9, 0x34(r3)  (h+34)'), (0x822f684c, 0x808b0000, 'lwz r4, 0(r11)  (p+00)'),
    (0x822f685c, 0x396b0008, 'addi r11, r11, 8  (pair stride)'), (0x822f6878, 0xc00b0004, 'lfs f0, 4(r11)  (p+04)'),
    (0x8235e824, 0x388b003a, 'addi r4, r11, 0x3a'), (0x8235e828, 0xa16b003c, 'lhz r11, 0x3c(r11)'),
    (0x8235e834, 0xa1440000, 'lhz r10, 0(r4)'), (0x8235e838, 0xa13e0e22, 'lhz r9, 0xe22(r30)  (playing anim)'),
    (0x8235ed5c, 0x80e30040, 'lwz r7, 0x40(r3)  (h+40)'), (0x8235ed6c, 0x81430044, 'lwz r10, 0x44(r3)'),
    (0x8235ed70, 0x816a0000, 'lwz r11, 0(r10)  (g+00)'), (0x8235ed8c, 0x816a0004, 'lwz r11, 4(r10)  (g+04)'),
    (0x8235edc0, 0x816a0008, 'lwz r11, 8(r10)  (g+08)'),
]
# PC twin of 0x82301dc0 (hit switch slot select): the same D table and the struct +0x14 bit test
PC_INSNS = [(0x6159d2, '8d4750', 'lea eax, [edi + 0x50]'), (0x615a17, '8d8720030000', 'lea eax, [edi + 0x320]'),
            (0x6159b4, '8d873c050000', 'lea eax, [edi + 0x53c]'), (0x615a2f, '81c758070000', 'add edi, 0x758'),
            (0x615a3d, '8b4614', 'mov eax, dword ptr [esi + 0x14]')]
# base-game objects with enemy data (0xdaf00018) and an Xbox + PC copy
BASE_ENEMIES = ['viking_thrall', 'yeti_thrall', 'yeti_thrall_yggdrasil', 'mayan_thrall', 'panther_thrall', 'merc',
                'merc_deux', 'bat_enemy', 'tiger', 'cat_panther', 'small_albino_spider', 'small_brown_spider',
                'small_brown_spider_no_jump', 'shark_blueshark', 'shark_greenland']
# move records: pointers into them and the signature of a melee record (Xbox words +0x4c .. +0x57)
MOVE_HDR_PTR, MOVE_REC_PTR = 0x48, 0x08
MOVE_ANCHOR_AT, MOVE_ANCHOR = 0x4c, bytes.fromhex('423da22542bda225417cd832')

PROOF_EXPECT = {
    # hit reaction struct table: base enemies x (Xbox tu / xbase2 / xbase) x (PC pcpatch / pcbig) pairs with enemy data
    # (19 pairs, all pcbig against xbase / xbase2, 11 structs each)
    'ext': {'pairs': 19, 'structs': 209, 'words': 9405, 'contradicting': 0, 'base_wrong': 0, 'unpaired': 0,
            'table_differences': 0},
    # object lists: Xbox TU 1 045 ids (821 base + 224 DLC), PC base 821; remap by name for the base ids, DLC ids kept
    'ownerid': {'xbox_ids': 1045, 'pc_base_ids': 821, 'by_name': 821, 'kept': 224},
    # meleelink type table re-derived (= melee_link_record_fix.TYPES_TEXT): 22 base pairs, 12 652 tune words; 94 base
    # melee records, all with the anchor; 200 aligned anchor hits in the base enemy sections, 94 of them reached
    'move': {'pairs': 22, 'tune_words': 12652, 'contradicting': 0, 'table_pinned': True, 'records': 94,
             'with_signature': 94, 'anchor_hits': 200, 'anchor_hits_reached': 94, 'list_offset_21c': 'u16p'},
}


def btable():
    t = {}
    for line in BSTRUCT_TEXT.strip().splitlines():
        k, v = line.split(None, 1)
        v = v.strip()
        t[k] = ALL if v == 'ALL' else (ALL - U32 if v == 'NOTU32' else frozenset(v.split()))
    return t


BTYPES = btable()


def perm(w, p):
    return bytes(w[i] for i in p)


def orders_of(xw, pw):
    return frozenset(n for n, p in ORDERS.items() if perm(xw, p) == pw)


def orders_for(key):
    if key.startswith('b+'): return BTYPES.get(key, ALL)
    return LAYOUT[key][0]


def want_of(key, xw):
    """-> (wanted bytes or None, note)"""
    cands = orders_for(key)
    outs = {perm(xw, ORDERS[c]) for c in cands}
    if len(outs) == 1: return next(iter(outs)), ''
    if key in CODE_TIE and CODE_TIE[key] in cands: return perm(xw, ORDERS[CODE_TIE[key]]), 'code tie-break %s' % CODE_TIE[key]
    return None, 'orders %s give different bytes' % '/'.join(sorted(cands))


def judge(key, xw, pw):
    """-> (status, wanted, note): ok / fix:<PC order> / VALUE / UNEXPECTED / UNJUDGED"""
    want, note = want_of(key, xw)
    if want is not None and pw == want: return 'ok', want, note
    od = orders_of(xw, pw)
    if want is None: return ('UNJUDGED' if od else 'UNEXPECTED'), None, note
    if od: return 'fix:%s' % '/'.join(sorted(od)), want, note
    return ('VALUE' if key in VALUE_FIX else 'UNEXPECTED'), want, note


# ------------------------------------------------------------------------------------------------ object lists
_LISTS = None


def object_lists():
    """(Xbox TU list {id: name}, PC base list {id: name}, remap {Xbox id: PC id}) from the archives of locals.SRC
    'tu' and 'pcbig', remap = objlists.build_remap (base ids by name, DLC ids kept); read once per process"""
    global _LISTS
    if _LISTS is None:
        import locals as LC, objlists as OL
        from archive import Archive
        from names import crc

        def one(src):
            path, e, pre = LC.SRC[src]
            A = Archive(path, e)
            r = [x for x in A.find(crc('\\tr8\\' + pre + '\\objectlist.txt')) if x['spec'] == 0xffffffff]
            if not r: raise OSError('%s: no objectlist.txt in %s' % (src, path))
            return OL.read_objectlist(A.read(r[0]))
        xl, pl = one('tu'), one('pcbig')
        _LISTS = (xl, pl, OL.build_remap(pl, xl))
    return _LISTS


def pc_name(pid):
    """name of a PC id in the merged PC list (base ids from the PC list, DLC ids keep the Xbox name)"""
    xl, pl, _ = object_lists()
    return pl.get(pid) if pid <= max(pl) else xl.get(pid)


def judge_owner(xw, pw):
    """h+08 -> (status, wanted, note): ok / ID (PC holds another id: set) / UNJUDGED / UNEXPECTED"""
    xid, xlow = struct.unpack('>HH', xw)
    xl, pl, remap = object_lists()
    if xlow != 0 or xid not in remap:
        return ('UNJUDGED' if orders_of(xw, pw) else 'UNEXPECTED'), None, 'Xbox word is no {u16 object id, 0}'
    want = struct.pack('<HH', remap[xid], 0)
    note = 'Xbox %d %s -> PC %d' % (xid, xl[xid], remap[xid])
    if pw == want: return 'ok', want, note
    pid, plow = struct.unpack('<HH', pw)
    if plow != 0: return 'UNEXPECTED', want, note + '; PC word is no {u16 id, 0}'
    return 'ID', want, note + '; PC holds %d %s' % (pid, pc_name(pid))


def value_note(key, xw, pw):
    """for a VALUE row on an anim id key: name the object id remap when the PC u16 is the remap of the Xbox u16"""
    try:
        xl, pl, remap = object_lists()
    except OSError:
        return ''
    xv = struct.unpack('>H', xw[2:4] if key == 'h+38' else xw[0:2])[0]
    pv = struct.unpack('<H', pw[2:4] if key == 'h+38' else pw[0:2])[0]
    if remap.get(xv) == pv and xv != pv:
        return 'PC = object id remap of the anim id (Xbox object %d %s = PC object %d)' % (xv, xl[xv], pv)
    return ''


# ------------------------------------------------------------------------------------------------ sections
class Sec:
    """one type-7 section: data, endian, pointer slot set, internal pointer map"""
    def __init__(self, typ, sid, data, reloc, endian):
        self.type, self.id, self.data, self.e = typ, sid, bytes(data), endian
        self.E = '>' if endian == 'be' else '<'
        r = R.parse(bytes(reloc), endian)
        self.it = dict(r.internal)
        self.slots = set(r.pointer_offsets()) | set(r.id_offsets())

    def u32(self, o):
        return struct.unpack_from(self.E + 'I', self.data, o)[0]

    def root(self):
        return self.it.get(0xc8)


def secs_of(D, endian):
    return [Sec(s.type, s.id, s.data, s.reloc, endian) if s.type == 7 else None for s in D.sections]


def ext_root(S):
    """root offset when the section holds extension data (type 0x3d), else None"""
    if S is None: return None
    b = S.root()
    if b is None or b + HDR > len(S.data): return None
    return b if struct.unpack_from(S.E + 'H', S.data, b + 2)[0] == EXT_TYPE else None


def enemy_d(S):
    """offset of the hit switch data D when the section holds enemy data (Xbox: u32 root == 0xdaf00018)"""
    if S is None: return None
    b = S.root()
    if b is None or b + D_PTR + 4 > len(S.data): return None
    if S.e == 'be' and S.u32(b) != ENEMY_MAGIC: return None
    if S.e == 'le' and S.data[b:b + 4] not in (struct.pack('<I', ENEMY_MAGIC), struct.pack('<HH', 0xdaf0, 0x18)): return None
    d = S.it.get(b + D_PTR)
    if d is None or d + D_SLOT0 + D_SLOTS * BSTRUCT > len(S.data): return None
    return d


def rec_key(o):
    """record offset -> key: r+00 / r+04 / r+08, b+00 .. b+30 (rec +0x0c .. +0x3f), r+40 (inserted f32), b+34 .. b+b0
    (rec +0x44 .. +0xc3)"""
    if o < BSTRUCT_AT: return 'r+%02x' % o
    if o < REC_INS: return 'b+%02x' % (o - BSTRUCT_AT)
    if o == REC_INS: return 'r+%02x' % o
    return 'b+%02x' % (o - BSTRUCT_AT - 4)


def ext_words(S, b):
    """[(key, offset)] of the extension data at root b, from the section's own pointers / counts (Xbox side)"""
    out = [('h+%02x' % o, b + o) for o in range(0, HDR, 4)]

    def table(poff, coff, esz, keys):
        p = S.it.get(b + poff)
        n = S.u32(b + coff)
        if p is None or not 0 < n < 0x100 or p + n * esz > len(S.data): return 0 if p is None and n == 0 else None
        for j in range(n):
            for o in range(0, esz, 4): out.append((keys(o), p + j * esz + o))
        return n
    ns = table(0x20, 0x24, STEP, lambda o: 's+%02x' % o)
    nr = table(0x28, 0x2c, REC, rec_key)
    npr = table(0x30, 0x34, PAIR, lambda o: 'p+%02x' % o)
    ng = table(0x44, 0x40, REGEN, lambda o: 'g+%02x' % o)
    return out, dict(steps=ns, records=nr, pairs=npr, regen=ng)


def move_records(S, b):
    """move records the extension data at root b reaches (Xbox side): h+48, r+08 of every hit record, then the melee
    link fields -> ({record offset: origins}, notes on targets that are no record, layout faults)"""
    import melee_link_record_fix as ML
    starts, recs, notes, bad = collections.defaultdict(set), {}, [], []
    q = S.it.get(b + MOVE_HDR_PTR)
    if q is not None: starts[q].add('h+48')
    p, n = S.it.get(b + 0x28), S.u32(b + 0x2c)
    if p is not None and 0 < n < 0x100:
        for j in range(n):
            q = S.it.get(p + j * REC + MOVE_REC_PTR)
            if q is not None: starts[q].add('rec %d +08' % j)
    todo, seen = sorted(starts), set()
    while todo:
        r = todo.pop()
        if r in seen: continue
        seen.add(r)
        why = '/'.join(sorted(starts[r]))
        if r + ML.CORE > len(S.data):
            notes.append('+0x%x (%s): no move record (%#x B to the section end)' % (r, why, len(S.data) - r)); continue
        if S.data[r + MOVE_ANCHOR_AT:r + MOVE_ANCHOR_AT + len(MOVE_ANCHOR)] != MOVE_ANCHOR:
            bad.append('+0x%x (%s): 0x21c B fit but no anchor at +0x4c' % (r, why)); continue
        if r + ML.rec_len(S.data, r, S.E) > len(S.data):
            bad.append('+0x%x (%s): s16 list past the section end' % (r, why)); continue
        recs[r] = starts[r]
        for f in ML.LINKS:
            q = S.it.get(r + f)
            if q is None: continue
            starts[q].add('link +0x%x of +0x%x' % (f, r)); todo.append(q)
    return recs, notes, bad


def judge_move(off, xw, pw, T):
    """move record word at record offset off by the meleelink type table T -> (status, wanted, note): ok / fix:<PC
    order> / UNJUDGED (several orders, PC is one of them) / AMBIGUOUS (several orders, PC another one) / UNEXPECTED"""
    import melee_link_record_fix as ML
    cand = T.get(off, ML.ALL)
    wants = {perm(xw, ML.ORDERS[c]) for c in cand}
    od = ML.any_order(xw, pw)
    if len(wants) > 1:
        note = 'orders %s give different bytes' % '/'.join(sorted(cand))
        return ('UNJUDGED' if pw in wants else ('AMBIGUOUS' if od else 'UNEXPECTED')), None, note
    want = next(iter(wants))
    if pw == want: return 'ok', want, ''
    return ('fix:%s' % od) if od else 'UNEXPECTED', want, ''


def move_rows(res, XD, x, p, k, b, words):
    """rows of every move record word of the extension section pair (x, p) at root b"""
    import melee_link_record_fix as ML
    T = ML.types()
    if x.id in {XD.sections[xk].id for xk, _, _ in ML.enemy_dtps(XD, 'be')}:
        res['layout'].append('DTP %d: extension section is also enemy data (melee_link_record_fix)' % x.id); return
    recs, notes, bad = move_records(x, b)
    res['notes'] += ['DTP %d %s' % (x.id, t) for t in notes]
    res['layout'] += ['DTP %d move record %s' % (x.id, t) for t in bad]
    ext_off = {o for _, o in words}
    for r in sorted(recs):
        n = ML.rec_len(x.data, r)
        if ML.rec_len(p.data, r, '<') != n:
            res['layout'].append('DTP %d move record +0x%x: list count Xbox / PC differ' % (x.id, r)); continue
        res['moves'].append(dict(id=x.id, rec=r, len=n, origins=sorted(recs[r])))
        for off in range(0, n, 4):
            o = r + off
            if o in x.slots or o in p.slots:
                if (o in x.slots) != (o in p.slots): res['layout'].append('DTP %d +0x%x: relocation on one side' % (x.id, o))
                continue
            if o in ext_off:
                res['layout'].append('DTP %d +0x%x: move record word is also an extension word' % (x.id, o)); continue
            xw, pw = x.data[o:o + 4], p.data[o:o + 4]
            st, want, note = judge_move(off, xw, pw, T)
            res['rows'].append((k, p.id, o, 'm+%03x' % off, xw, pw, want, st, ('record +0x%x' % r) + ((', ' + note) if note else '')))


def pair_sections(XD, PD, pick):
    """[(Xbox Sec, PC Sec, PC index)] for sections where pick(Xbox Sec) is not None: same id + size + internal pointer
    layout first, else unique size + layout"""
    xs, ps = secs_of(XD, 'be'), secs_of(PD, 'le')
    lay = collections.defaultdict(list)
    for k, s in enumerate(ps):
        if s is not None: lay[len(s.data), tuple(sorted(s.it.items()))].append(k)
    out, used, unpaired = [], set(), []
    for x in xs:
        if x is None or pick(x) is None: continue
        cand = [k for k in lay.get((len(x.data), tuple(sorted(x.it.items()))), []) if k not in used]
        same = [k for k in cand if ps[k].id == x.id]
        k = same[0] if same else (cand[0] if len(cand) == 1 else None)
        if k is None: unpaired.append(x.id); continue
        used.add(k); out.append((x, ps[k], k))
    return out, unpaired


# ------------------------------------------------------------------------------------------------ plan / fix
def plan(rule, XD, PD):
    """-> dict(rows=[(PC section index, section id, offset, key, Xbox word, PC word, wanted, status, note)], exts=[...],
    unpaired=[...], layout=[...], moves=[...], notes=[...]) for one rule"""
    res = dict(rows=[], exts=[], unpaired=[], layout=[], moves=[], notes=[])
    prs, un = pair_sections(XD, PD, ext_root)
    res['unpaired'] += ['ext DTP %d' % i for i in un]
    for x, p, k in prs:
        b = ext_root(x)
        if ext_root(p) != b: res['layout'].append('DTP %d: PC root %s' % (x.id, ext_root(p))); continue
        words, cnt = ext_words(x, b)
        if None in cnt.values(): res['layout'].append('DTP %d: table counts %s' % (x.id, cnt)); continue
        res['exts'].append(dict(id=x.id, pid=p.id, si=k, root=b, **cnt))
        if rule == 'move':
            move_rows(res, XD, x, p, k, b, words); continue
        for key, o in words:
            if (key == OWNER_KEY) != (rule == 'ownerid'): continue
            if o in x.slots or o in p.slots:
                if (o in x.slots) != (o in p.slots): res['layout'].append('DTP %d +0x%x: relocation on one side' % (x.id, o))
                continue
            xw, pw = x.data[o:o + 4], p.data[o:o + 4]
            st, want, note = judge_owner(xw, pw) if rule == 'ownerid' else judge(key, xw, pw)
            if st == 'VALUE': note = value_note(key, xw, pw) or note
            res['rows'].append((k, p.id, o, key, xw, pw, want, st, note))
    return res


STOP = ('UNEXPECTED', 'AMBIGUOUS')           # never written; the scan fails, fix refuses the file


def todo_rows(info):
    return [r for r in info['rows'] if r[7].startswith('fix:') or r[7] in ('VALUE', 'ID')]


def stop_rows(info):
    return [r for r in info['rows'] if r[7] in STOP]


def fix_drm(rule, XD, raw):
    """-> (new raw or None, changes [(section index, offset, old, new, section id, key)], plan info); raises ValueError
    on an UNEXPECTED / AMBIGUOUS word or a layout fault, AssertionError when the write cannot be proven"""
    PD = DW.read(raw, 'le')
    info = plan(rule, XD, PD)
    bad = stop_rows(info)
    if bad or info['layout']:
        raise ValueError('%s: %d UNEXPECTED / AMBIGUOUS word(s) %s, layout %s' % (rule, len(bad), ', '.join(
            'DTP %d +%#x %s %s Xbox %s PC %s' % (r[1], r[2], r[3], r[7], r[4].hex(), r[5].hex()) for r in bad[:10]),
            info['layout'][:5]))
    todo = todo_rows(info)
    if not todo: return None, [], info
    secs, changes = {}, []
    for k, sid, o, key, xw, pw, want, st, note in todo:
        b = secs.setdefault(k, bytearray(PD.sections[k].data))
        assert bytes(b[o:o + 4]) == pw
        b[o:o + 4] = want
        changes.append((k, o, pw, want, sid, key))
    for k, b in secs.items(): PD.sections[k].data = bytes(b)
    new = PD.write('le')
    if raw[:4] == b'CDRM': new = DW.cdrm_encode(new, 'le')
    verify(rule, raw, new, changes, XD)
    return new, changes, info


def verify(rule, raw, new, changes, XD):
    """assert: decoded files differ only in the planned bytes, section headers / relocation blobs / names identical,
    re-plan finds 0 words to fix -> number of differing bytes"""
    A, B = DW.read(raw, 'le'), DW.read(new, 'le')
    assert len(A.sections) == len(B.sections) and A.names == B.names and A.pad == B.pad, 'file layout changed'
    planned = {(k, q + j) for k, q, a, b, *_ in changes for j in range(4) if a[j] != b[j]}
    got = set()
    for k, (a, b) in enumerate(zip(A.sections, B.sections)):
        assert (a.type, a.id, a.flags, a.ver, a.spec, a.pad, bytes(a.reloc), len(a.data)) == \
               (b.type, b.id, b.flags, b.ver, b.spec, b.pad, bytes(b.reloc), len(b.data)), 'section %d header changed' % k
        if a.data != b.data: got |= {(k, i) for i in range(len(a.data)) if a.data[i] != b.data[i]}
    assert got == planned, '%d bytes differ, %d planned' % (len(got), len(planned))
    dec0, dec1 = DW.cdrm_decode(raw, 'le'), DW.cdrm_decode(new, 'le')
    assert len(dec0) == len(dec1), 'decoded size changed'
    nd = sum(1 for i in range(len(dec0)) if dec0[i] != dec1[i])
    assert nd == len(planned), 'decoded byte diff %d != planned %d' % (nd, len(planned))
    again = plan(rule, XD, B)
    assert not (todo_rows(again) or stop_rows(again)), 're-plan finds %d words' % len(todo_rows(again) + stop_rows(again))
    return len(got)


# ------------------------------------------------------------------------------------------------ proof
def check_insns(tu_image, pc_exe):
    """instruction words of TU_INSNS / PC_INSNS in the given files -> (checked, bad, lines); a file not given is not
    checked"""
    checked, bad, lines = 0, 0, []
    if tu_image:
        img = open(tu_image, 'rb').read()
        for a, w, t in TU_INSNS:
            got = struct.unpack_from('>I', img, a - TU_BASE)[0]
            checked += 1; bad += got != w
            lines.append('  TU 0x%08x %08x %s %s' % (a, got, 'ok ' if got == w else 'BAD', t))
    else:
        lines.append('  TU instruction words not checked (no --tu-image)')
    if pc_exe:
        exe = open(pc_exe, 'rb').read()
        secs = pe_sections(exe)
        for a, hx, t in PC_INSNS:
            off = next((rp + a - va for va, rp, sz in secs if va <= a < va + sz), None)
            got = exe[off:off + len(hx) // 2].hex() if off is not None else '?'
            checked += 1; bad += got != hx
            lines.append('  PC 0x%08x %s %s %s' % (a, got, 'ok ' if got == hx else 'BAD', t))
    else:
        lines.append('  PC instruction words not checked (no --pc-exe)')
    return checked, bad, lines


def pe_sections(pe):
    """[(virtual address, raw offset, size)] of the sections of a 32-bit PE"""
    off = struct.unpack_from('<I', pe, 0x3c)[0]
    nsec, opt = struct.unpack_from('<H', pe, off + 6)[0], struct.unpack_from('<H', pe, off + 20)[0]
    base = struct.unpack_from('<I', pe, off + 24 + 28)[0]
    out = []
    for i in range(nsec):
        vsize, va, rsize, rptr = struct.unpack_from('<IIII', pe, off + 24 + opt + i * 40 + 8)
        out.append((base + va, rptr, min(vsize, rsize)))
    return out


def proof_ext(log):
    """hit reaction struct table from every base enemy with hit switch data (Xbox x PC pairs) = BSTRUCT_TEXT"""
    import chunkdoll_record_fix as CR
    sets, seen, informative = {}, collections.Counter(), collections.Counter()
    contra, wrong, unpaired, pairs, nstructs = [], [], [], 0, 0
    for name in BASE_ENEMIES:
        xs = {s: CR.load_named(name, (s,), 'be')[0] for s in ('tu', 'xbase2', 'xbase')}
        ps = {s: CR.load_named(name, (s,), 'le')[0] for s in ('pcpatch', 'pcbig')}
        for p, PV in ps.items():
            if PV is None: continue
            for x, XV in xs.items():
                if XV is None: continue
                prs, un = pair_sections(XV, PV, enemy_d)
                unpaired += ['%s %s/%s DTP %d' % (name, p, x, i) for i in un]
                n0 = nstructs
                for X, P, k in prs:
                    d = enemy_d(X)
                    if enemy_d(P) != d: unpaired.append('%s %s/%s DTP %d: PC D differs' % (name, p, x, X.id)); continue
                    for j in range(D_SLOTS):
                        nstructs += 1
                        for w in range(0, BSTRUCT, 4):
                            o = d + D_SLOT0 + j * BSTRUCT + w
                            if o in X.slots or o in P.slots: continue
                            key = 'b+%02x' % w
                            xw, pw = X.data[o:o + 4], P.data[o:o + 4]
                            od = orders_of(xw, pw)
                            seen[key] += 1
                            if len(od) < len(ORDERS): informative[key] += 1
                            sets[key] = sets.get(key, ALL) & od
                            if not od: contra.append('%s %s/%s DTP %d slot %d %s Xbox %s PC %s' % (name, p, x, X.id, j, key, xw.hex(), pw.hex()))
                            st, want, note = judge(key, xw, pw)
                            if st != 'ok': wrong.append('%s %s/%s DTP %d slot %d %s Xbox %s PC %s %s' % (name, p, x, X.id, j, key, xw.hex(), pw.hex(), st))
                pairs += 1
                log('  %s %s/%s: %d enemy data sections, %d structs' % (name, p, x, len(prs), nstructs - n0))
    if not pairs: raise OSError('no base enemy pair readable - check the archive paths in tools/locals.py (SRC)')
    diff = sorted(k for k in set(sets) | set(BTYPES) if sets.get(k) != BTYPES.get(k))
    for k in sorted(set(sets) | set(BTYPES)):
        log('  %-5s words %5d informative %5d  derived %-34s table %-34s %s' % (
            k, seen[k], informative[k], ' '.join(sorted(sets.get(k, ()))) or '-', ' '.join(sorted(BTYPES.get(k, ()))) or '-',
            'ok' if sets.get(k) == BTYPES.get(k) else 'DIFFERS'))
    for c in contra[:20]: log('  CONTRADICTS %s' % c)
    for w in wrong[:20]: log('  BASE WORD NOT OK %s' % w)
    for u in unpaired[:20]: log('  UNPAIRED %s' % u)
    return dict(pairs=pairs, structs=nstructs, words=sum(seen.values()), contradicting=len(contra), base_wrong=len(wrong),
                unpaired=len(unpaired), table_differences=len(diff))


def proof_ownerid(log):
    xl, pl, remap = object_lists()
    by_name = sum(1 for x in remap if x <= max(pl))
    kept = sum(1 for x, p in remap.items() if x > max(pl) and x == p)
    log('  Xbox TU list %d ids, PC base list %d ids; remap: %d base ids by name, %d DLC ids kept' % (len(xl), len(pl), by_name, kept))
    return dict(xbox_ids=len(xl), pc_base_ids=len(pl), by_name=by_name, kept=kept)


def proof_move(log):
    """the meleelink type table re-derived from the base pairs = melee_link_record_fix.TYPES_TEXT (0 contradicting),
    and every base melee record (tune slot or link) fits into its section and holds MOVE_ANCHOR at +0x4c (Xbox)"""
    import melee_link_record_fix as ML, chunkdoll_record_fix as CR
    pairs = []
    for nm in ML.BASE:
        XD, xs = CR.load_named(nm, ('tu', 'xbase2', 'xbase'), 'be')
        PD, ps = CR.load_named(nm, ('pcpatch', 'pcbig'), 'le')
        if XD is None or PD is None: log('  base %s: Xbox %s PC %s - missing' % (nm, xs, ps)); continue
        pairs.append((nm, XD, PD))
    if not pairs: raise OSError('no base melee pair readable - check the archive paths in tools/locals.py (SRC)')
    T, ev, stats, contra, vdiff, per_link, lk = ML.derive(pairs, lambda s: None)
    same = ML.types_to_text(T) == ML.TYPES_TEXT
    for c in contra: log('  CONTRADICTS %s record +0x%x field +0x%x: Xbox %s PC %s table %s word %s' % c)
    sig = collections.Counter()
    for nm, XD, PD in pairs:
        for xk, xip, root in ML.enemy_dtps(XD, 'be'):
            d = bytes(XD.sections[xk].data)
            recs, _, _ = ML.walk(d, xip, root)
            for r in sorted(recs):
                fits = r + ML.rec_len(d, r) <= len(d) and r + ML.CORE <= len(d)
                anc = d[r + MOVE_ANCHOR_AT:r + MOVE_ANCHOR_AT + len(MOVE_ANCHOR)] == MOVE_ANCHOR
                sig['records'] += 1; sig['anchor'] += anc and fits
                if not (anc and fits): log('  NO SIGNATURE %s DTP %d record +0x%x (fits %s)' % (nm, XD.sections[xk].id, r, fits))
            at = d.find(MOVE_ANCHOR)
            while at >= 0:
                if (at - MOVE_ANCHOR_AT) % 4 == 0:
                    sig['anchor hits'] += 1; sig['anchor hits reached'] += (at - MOVE_ANCHOR_AT) in recs
                at = d.find(MOVE_ANCHOR, at + 1)
    return dict(pairs=stats['pairs'], tune_words=stats['tune words'], contradicting=len(contra), table_pinned=same,
                records=sig['records'], with_signature=sig['anchor'], anchor_hits=sig['anchor hits'],
                anchor_hits_reached=sig['anchor hits reached'], list_offset_21c='/'.join(sorted(T.get(0x21c, ()))))


PROOFS = {'ext': proof_ext, 'ownerid': proof_ownerid, 'move': proof_move}
_PROVEN = {}


def proven(rule, log=None):
    """(ok, lines) of the base proof of one rule, computed once per process"""
    if rule not in _PROVEN:
        lines = []

        def say(s):
            lines.append(s)
            if log: log(s)
        try:
            got = PROOFS[rule](say)
        except OSError as ex:
            say('rule %s: input not readable (%s)' % (rule, ex)); _PROVEN[rule] = (False, lines, None); return _PROVEN[rule][:2]
        ok = got == PROOF_EXPECT[rule]
        say('rule %s: %s  %s%s' % (rule, 'PROVEN' if ok else 'FAILED', got, '' if ok else ' (expected %s)' % PROOF_EXPECT[rule]))
        _PROVEN[rule] = (ok, lines, got)
    return _PROVEN[rule][:2]


def proof(rules, tu_image=None, pc_exe=None, report=None):
    log = lambda s: print(s, flush=True)
    res, ok_all = {}, True
    if 'ext' in rules:
        checked, bad, lines = check_insns(tu_image, pc_exe)
        for l in lines: log(l)
        log('instruction words: %d checked, %d bad' % (checked, bad))
        res['instruction words'] = dict(checked=checked, bad=bad)
        ok_all &= bad == 0
    for r in rules:
        ok, lines = proven(r, log)
        res[r] = dict(result='PROVEN' if ok else 'FAILED', counts=_PROVEN[r][2], lines=lines)
        ok_all &= ok
    log('proof: %s' % ('PROVEN' if ok_all else 'FAILED'))
    if report: json.dump(res, open(report, 'w', encoding='utf-8'), indent=1)
    return 0 if ok_all else 1


# ------------------------------------------------------------------------------------------------ CLI
def xbox_sources(rel, pack=None):
    """[(Xbox Drm, pack)] of every DLC pack of convert_dlc.PACKS that holds the name (sub folder first, then the bare
    name); pack = only that pack (e.g. pack11)"""
    import convert_dlc as CD
    from archive import Archive
    from drm import cdrm_decode
    from names import crc
    out = []
    for p in CD.PACKS:
        label = p.split('/')[-1][:-4]
        if pack and label != pack: continue
        A = Archive(CD.R + p, 'be')
        for n in (rel.replace('/', '\\'), os.path.basename(rel)):
            r = [x for x in A.find(crc('xenon-w\\' + n)) if x['spec'] == 0xffffffff]
            if r: out.append((DW.read(cdrm_decode(A.read(r[0]), 'be'), 'be'), label)); break
    return out


def has_ext(PD):
    return any(ext_root(s) is not None for s in secs_of(PD, 'le'))


def pick_source(rel, PD, pack):
    """(Xbox Drm, pack) whose extension sections pair best with the PC file (most paired, fewest unpaired / layout
    faults / words to fix), or (None, None)"""
    best = None
    for XD, label in xbox_sources(rel, pack):
        info = plan('ext', XD, PD)
        score = (len(info['exts']), -len(info['unpaired']) - len(info['layout']), -len(todo_rows(info)))
        if best is None or score > best[0]: best = (score, XD, label)
    return (best[1], best[2]) if best else (None, None)


def tree_files(tree, names=None):
    """{relative path: file} of every .drm below the trees joined with ',' (a later tree wins)"""
    import dtp_audit as DA
    return sorted(DA.overlay([os.path.abspath(t) for t in tree.split(',')], names).items())


def row_text(r):
    k, sid, o, key, xw, pw, want, st, note = r
    return 'DTP %d sec %d +%#07x %-5s Xbox %s PC %s rule %s %s%s' % (
        sid, k, o, key, xw.hex(), pw.hex(), want.hex() if want else '?',
        'ok' if st == 'ok' else ('WRONG (PC = %s)' % st[4:] if st.startswith('fix:') else st), (' [%s]' % note) if note else '')


def require_proofs(rules):
    for r in rules:
        ok, lines = proven(r)
        if not ok:
            for l in lines[-3:]: print(l)
            print('base proof of rule %s failed - nothing checked (run `proof`)' % r)
            return False
    return True


def scan(tree, rules, names=None, pack=None, show_all=False, report=None):
    """per DRM / rule the words a fix would change -> exit code (0 none, 1 words / stop rows, 2 no source / no proof)"""
    if not require_proofs(rules): return 2
    tot, out = collections.Counter(), []
    files = found = 0
    for rel, path in tree_files(tree, names):
        PD = DW.read(open(path, 'rb').read(), 'le')
        if not has_ext(PD): continue
        files += 1
        XD, label = pick_source(rel, PD, pack)
        if XD is None: print('%s: no Xbox original' % rel); continue
        found += 1
        for r in rules:
            info = plan(r, XD, PD)
            todo, stop = todo_rows(info), stop_rows(info)
            kept = [x for x in info['rows'] if x[7] == 'UNJUDGED']
            tot[r + ' words'] += len(todo); tot[r + ' stop'] += len(stop); tot[r + ' kept'] += len(kept)
            tot[r + ' rows'] += len(info['rows']); tot[r + ' layout'] += len(info['layout']) + len(info['unpaired'])
            tot[r + ' files'] += 1 if todo or stop else 0
            print('%-8s %-45s (%s) %s, %d words, %d to fix, %d stop, %d kept' % (
                r, rel, label, ['DTP %d root +0x%x steps %d records %d pairs %d regen %d' % (
                    e['id'], e['root'], e['steps'], e['records'], e['pairs'], e['regen']) for e in info['exts']],
                len(info['rows']), len(todo), len(stop), len(kept)), flush=True)
            for u in info['unpaired']: print('   UNPAIRED %s' % u)
            for u in info['layout']: print('   LAYOUT %s' % u)
            for m in info['moves']: print('   MOVE RECORD DTP %d +0x%x (%#x B) from %s' % (m['id'], m['rec'], m['len'], ', '.join(m['origins'])))
            for u in info['notes']: print('   NOTE %s' % u)
            for x in (info['rows'] if show_all else [x for x in info['rows'] if x[7] != 'ok']): print('   ' + row_text(x))
            out.append(dict(rule=r, rel=rel, pack=label, words=len(todo), stop=len(stop), kept=len(kept),
                            layout=info['layout'] + info['unpaired'], rows=[row_text(x) for x in info['rows'] if x[7] != 'ok']))
    for r in rules:
        print('rule %-8s %d words to fix in %d DRMs, %d stop, %d kept, %d layout / unpaired' % (
            r, tot[r + ' words'], tot[r + ' files'], tot[r + ' stop'], tot[r + ' kept'], tot[r + ' layout']))
    bad = sum(tot[r + k] for r in rules for k in (' words', ' stop', ' layout'))
    print('scan: %d DRMs with extension data, %d with an Xbox original, %d words to fix, %d stop / layout' % (
        files, found, sum(tot[r + ' words'] for r in rules), bad - sum(tot[r + ' words'] for r in rules)))
    if report: json.dump(dict(totals=dict(tot), files=out), open(report, 'w', encoding='utf-8'), indent=1)
    if files and not found:
        print('scan: no DRM found its Xbox original - check the pack paths in tools/convert_dlc.py (R, PACKS)')
        return 2
    return 1 if bad else 0


def fix_one(XD, raw, rules):
    """the rules one after another on one DRM -> (final raw or None, [(rule, changes)])"""
    cur, done = raw, []
    for r in rules:
        new, ch, info = fix_drm(r, XD, cur)
        if ch:
            cur = new
            done.append((r, ch))
    return (cur if done else None), done


def fix_tree(tree, out_dir, rules, names=None, pack=None):
    """write every DRM of TREE that a rule changes to OUT_DIR/<rel> (each write proven), then re-scan the written
    files: exit 0 = every written file plans 0 words, 1 = a re-scan found words or a file was refused"""
    if not require_proofs(rules): return 2
    tot, written, refused = collections.Counter(), [], 0
    for rel, path in tree_files(tree, names):
        raw = open(path, 'rb').read()
        PD = DW.read(raw, 'le')
        if not has_ext(PD): continue
        XD, label = pick_source(rel, PD, pack)
        if XD is None: print('%s: no Xbox original' % rel); continue
        try:
            new, done = fix_one(XD, raw, rules)
        except (ValueError, AssertionError) as ex:
            print('%s: refused (%s) - not written' % (rel, ex)); refused += 1; continue
        if new is None: continue
        dst = os.path.join(out_dir, rel)
        os.makedirs(os.path.dirname(dst) or '.', exist_ok=True)
        open(dst, 'wb').write(new)
        written.append((rel, dst, XD))
        for r, ch in done:
            tot[r] += len(ch)
            for k, q, a, b, sid, key in ch: print('   %-8s DTP %d %s sec %d +%#07x %s -> %s' % (r, sid, key, k, q, a.hex(), b.hex()))
        print('%-45s (%s) %s, md5 %s (before %s)' % (rel, label, ', '.join('%s %d' % (r, len(ch)) for r, ch in done),
                                                    hashlib.md5(new).hexdigest(), hashlib.md5(raw).hexdigest()), flush=True)
    left = 0
    for rel, dst, XD in written:
        back = open(dst, 'rb').read()
        PD = DW.read(back, 'le')
        n = sum(len(todo_rows(i)) + len(stop_rows(i)) for i in (plan(r, XD, PD) for r in rules))
        if n: print('RE-SCAN %s: %d word(s) left' % (rel, n))
        left += n
    print('fix: %d file(s) written to %s, words %s, re-scan %d word(s) left, refused %d' % (
        len(written), out_dir, dict(tot), left, refused))
    return 1 if left or refused else 0


def opt(a, key):
    if key not in a: return None
    k = a.index(key); v = a[k + 1]; del a[k:k + 2]
    return v


def main(argv):
    a = list(argv)
    rules = (opt(a, '--rules') or ','.join(RULES)).split(',')
    rep, pack = opt(a, '--report'), opt(a, '--pack')
    tu_image, pc_exe = opt(a, '--tu-image'), opt(a, '--pc-exe')
    names = opt(a, '--names')
    names = set(names.split(',')) if names else None
    show_all = '--all' in a
    if show_all: a.remove('--all')
    if any(r not in RULES for r in rules): print(__doc__); return 2
    if a == ['proof']:
        try:
            return proof(rules, tu_image, pc_exe, rep)
        except OSError as ex:
            print('proof: an input is not readable (%s) - see "Inputs" in the module help' % ex); return 1
    if len(a) == 3 and a[0] == 'fix' and \
            os.path.abspath(a[2]) in [os.path.abspath(p) for p in a[1].split(',')]:
        print('OUT_DIR must not be the input tree'); return 2
    try:
        if len(a) == 2 and a[0] == 'scan': return scan(a[1], rules, names, pack, show_all, rep)
        if len(a) == 3 and a[0] == 'fix': return fix_tree(a[1], a[2], rules, names, pack)
    except OSError as ex:
        print('%s: an input is not readable (%s) - see "Inputs" in the module help' % (a[0], ex)); return 2
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
