// TruCinematics 0.3 - optional enhancement extra for Tomb Raider: Underworld (Steam PC 1.1, x86).
// MIT License (see LICENSE in the repository root).
//
// Makes the orphaned pre-release CINEMATICS gallery in generalbank Script 116 play its entries as the real
// in-game cutscene streams (cinstream\<name>.drm + .mul) instead of showing the dead-end warning:
//  - Script 7 f8 selects member 0xb58 (Script 110, TRAILERS & CREDITS); the plugin rewrites its select word
//    0x10000b58 to 0x10000b54 (Script 116) in memory when Script 7 f8 is called. To keep both screens in the
//    Extras ring, it also patches Script 7 bytecode in memory with small game-heap functions (f20 unlock +
//    disc, f27/f29 icons, f43 show/move labels, f8 click/hide) and reparents the moved Extras widgets between
//    the position-12 and position-13 uimenuitem hit-area groups (see the radial menu section below).
//  - unlockablecinematic f0 is hooked to record the selected gallery index; the record name at +0x14 is the
//    cinstream name.
//  - Script 116 f13 (vtIndex 38) is the warning panel shown on confirm. On confirm the plugin starts the
//    cutscene path: it forces the front-end new-game action 8 with the scene name of the gallery entry, opens
//    the cutscene stream once the scene/player are loaded, waits for the stream audio tracks, activates it,
//    redirects the end-of-cutscene transition (doneType 4) to the front-end (doneType 2), and blocks the
//    level music/ambience stream creators during the gallery session so no level music loop is left behind.
//  - f13's first bytecode word is replaced by a return while the gallery session is active so the warning is
//    not drawn (and restored when the session ends).
//  - Fresh-path entries are started through the scene's own placed Cinematic_Object instance (a table maps
//    each stream to its intro uid, script id, unit env cutscene index and unit id; the object's PlayCinematic
//    is called through the engine's C++-to-script call helper 0x57b380). That lets the scene object's own
//    state machine and engine request create the stream with the real unit id and run the object's
//    Cine_Start/Cine_End hooks. The plugin only allows that one stream create, watches the request handle and
//    globalCine, and leaves the stream to the engine lifecycle. Entries without a mapped object, or when the
//    object cannot be validated, fall back to the direct stream create below; snapshot launches keep it.
//  - Story state snapshots (0.3): when a gallery cinstream name starts during normal gameplay (stream create),
//    the next frame tick calls SAVE_SaveGame(0), writes the snapshot arena (0x140004 bytes) to a sidecar under
//    TruCinematics.states\<name>.sav, and restores both live/snapshot arenas so the player's checkpoint snapshot
//    is unchanged. At gallery launch an existing sidecar is copied into the snapshot arena, SAVE_RestoreGame(1)
//    restores live state, the previous snapshot arena is put back, and the scene is started through the save-load
//    path 0x7743c0 (after stopping the front-end movie loop 0x4a12b0 / 0xa039b8 and setting action byte 4).
//    Entries without a sidecar keep the fresh new-game load path. 040_med_ruin is captured 1.5 s after its
//    cutscene ends because the tomb gate's persistent open state is written by the scene's cutscene-end
//    handler (script 3507 f1), not at cutscene start.
//  - Session save protection: at gallery confirm the player's live/snapshot save arenas and arena misc word are
//    backed up; the pending autosave countdown [0xe7ee5c] is cleared on entry and every active frame (scene
//    checkpoints set it to 5 -> 0x789e40 writes Autosave.TRUSave), and the backed-up arenas/misc are restored
//    on cleanup so a gallery scene cannot overwrite the player's RAM checkpoint snapshot or autosave file.
//  - Scene cutscene suppression: while a gallery session is active, Cinematic_Object.PlayCinematic (room Script
//    3523 f0, prototype +0x2410 vtIndex 57, 41 code words) is recognised on its script call and its first code
//    word is replaced by a return (0x7b000000), so room entry triggers such as L1_Kraken_Room script 4563 cannot
//    stop our gallery stream and start the room's own cutscene over it. The level-local code block is discarded
//    with the level on return to the front end. In addition, the stream-create hook (0x5b2460) blocks any
//    stream create during an active session except the plugin's own gallery create (g_allowStreamCreate):
//    L2_maproom 105 reaches the native cinematic stream starter through another path and tries to create the
//    room stream `095_tha_powerup` near the end; returning 0 makes that native call a harmless no-op and keeps
//    the gallery stream alive until it ends normally.
//  - No gameplay glimpse: while a gallery entry has loaded (main state 1) and its cutscene stream is still
//    loading/activating, the state 1 frame handler's render call 0x5da1c0 (at 0x5e000e) is skipped so no
//    gameplay frame is presented; the loading screen stays on screen until the cutscene activates (or a
//    scene-owned cutscene starts), then rendering resumes with the cutscene.
//
// Every exe site is compared byte for byte before anything is written; with Enabled=0 or any differing byte
// nothing is patched. Enabled in TruCinematics.ini decides at start.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdio.h>
#include <stdarg.h>
#include <string.h>

namespace {

const char kVersion[] = "0.3";

// exe sites (image base 0x400000)
const DWORD kF0Site = 0x0079d8f4;       // call 0x778aa0 inside unlockablecinematic f0 handler 0x79d8f0
const BYTE kF0Bytes[5] = {0xe8, 0xa7, 0xb1, 0xfd, 0xff};
const DWORD kCallSite = 0x0057ad10;     // VM call helper: push ecx; push ebx; push ebp; lea eax,[ecx+0x10]
const BYTE kCallBytes[6] = {0x51, 0x53, 0x55, 0x8d, 0x41, 0x10};
const DWORD kCallLeaveSite = 0x0057af00; // leave-loop variant: push ebx; push ebp; push esi; mov ebx,ecx
const BYTE kCallLeaveBytes[5] = {0x53, 0x55, 0x56, 0x8b, 0xd9};
const DWORD kScriptCallSite = 0x0057b380; // C++ -> script call: push ebp; push esi; mov esi,[esp+0xc]
const BYTE kScriptCallBytes[6] = {0x55, 0x56, 0x8b, 0x74, 0x24, 0x0c};
const DWORD kAction8Site = 0x005dae69;  // movzx ecx, byte ptr [0xfae8da] (front-end action dispatch)
const BYTE kAction8Bytes[7] = {0x0f, 0xb6, 0x0d, 0xda, 0xe8, 0xfa, 0x00};
const DWORD kFrameTickSite = 0x0047afd0; // fld dword ptr [esp+4]; push ecx (global frame tick)
const BYTE kFrameTickBytes[5] = {0xd9, 0x44, 0x24, 0x04, 0x51};
const DWORD kStreamCreateSite = 0x005b2460; // xor ecx,ecx; mov eax,0xda5040 (stream create prologue)
const BYTE kStreamCreateBytes[7] = {0x33, 0xc9, 0xb8, 0x40, 0x50, 0xda, 0x00};
const DWORD kDoneTypeSite = 0x005df811; // push ebx; mov ebx,[esp+8] (transition request 0x5df760)
const BYTE kDoneTypeBytes[5] = {0x53, 0x8b, 0x5c, 0x24, 0x08};
const DWORD kMusicASite = 0x0058ac60;   // mov eax,[0xcd9cac] (music stream creator)
const DWORD kMusicBSite = 0x0058ad60;   // mov eax,[0xcd9cac] (ambience stream creator)
const BYTE kMusicBytes[5] = {0xa1, 0xac, 0x9c, 0xcd, 0x00};
const DWORD kRenderCallSite = 0x005e000e; // call 0x5da1c0 inside state 1 frame handler 0x5dffe0
const BYTE kRenderCallBytes[5] = {0xe8, 0xad, 0xa1, 0xff, 0xff};
const DWORD kDeathStateTickSite = 0x0075aa50; // push ebp; mov ebp,esp; and esp,-16 (DeathState frame handler)
const BYTE kDeathStateTickBytes[6] = {0x55, 0x8b, 0xec, 0x83, 0xe4, 0xf0};
const DWORD kDamageLpSite = 0x006f4f70; // push ecx; test dword ptr [0xfada74], 0x20000 (player LP damage)
const BYTE kDamageLpBytes[11] = {0x51, 0xf7, 0x05, 0x74, 0xda, 0xfa, 0x00, 0x00, 0x00, 0x02, 0x00};
const DWORD kInstantDeathSite = 0x006f55a0; // mov eax,[0xfadb58] (player instant death)
const BYTE kInstantDeathBytes[5] = {0xa1, 0x58, 0xdb, 0xfa, 0x00};
const DWORD kCellSetSite = 0x005b8fc0; // sub esp,8; push ebp; mov ebp,[esp+0x10] (cell streaming set)
const BYTE kCellSetBytes[8] = {0x83, 0xec, 0x08, 0x55, 0x8b, 0x6c, 0x24, 0x10};
const DWORD kMovieSite = 0x004a12b0;    // mov ecx,[esp+4]; mov al,[esp+8] (introduction movie start)
const BYTE kMovieOrig[4] = {0x8b, 0x4c, 0x24, 0x04};
const BYTE kMovieStub[4] = {0x31, 0xc0, 0xc3, 0x90}; // xor eax,eax; ret; nop

// 0x855298: global initial-scene string ("L3_main_bedroom", followed by "medsea_loop"). Script names can be
// longer than this 16-byte slot, so the plugin only overwrites the bytes it needs (name + NUL) and restores
// them as soon as the game leaves the front end (the engine copies the C string first).
const DWORD kSceneSite = 0x00855298;
const size_t kSceneLen = 0x1e;
const BYTE kSceneOrig[kSceneLen] = {
    0x4c, 0x33, 0x5f, 0x6d, 0x61, 0x69, 0x6e, 0x5f, 0x62, 0x65, 0x64, 0x72, 0x6f, 0x6f, 0x6d, 0x00,
    0x6d, 0x65, 0x64, 0x73, 0x65, 0x61, 0x5f, 0x6c, 0x6f, 0x6f, 0x70, 0x00, 0x00, 0x00
};

// exe data (BSS) fields written at run time
const DWORD kMovieFlag = 0x00a039b8; // ubyte = 1 stops the front-end movie loop (uigamedata f22 does this)
const DWORD kActionByte = 0x00fae8da; // front-end action; 4 leaves the menu, the hook forces 8 (new game)
// uigamedata f17/f18 byte: set by l3_main_hall script 11568 f0 before its special load to l1_seatop; the
// loading screen (generalbank Script 6 f2) consumes it to open the white Eidos/Crystal "Present" screen instead
// of the normal loading background. Our gallery redirect skips the l1_seatop load, so the flag must be cleared.
const DWORD kSpecialLoadByte = 0x00fae8db;

// engine functions used by the plugin (all cdecl unless noted)
const DWORD kSlotFind = 0x005b2240;    // slot* (handle): scans the 8 stream slots
const DWORD kStreamOf = 0x005b2280;    // stream* (handle)
const DWORD kStreamCreate = 0x005b2460; // handle (name, word)
const DWORD kStreamActivate = 0x005b2520; // void (handle)
const DWORD kStreamClose = 0x005b2550; // void (handle)
const DWORD kRequestTransition = 0x005df760; // void (doneType); 2 -> front-end state 10
const DWORD kUnlockCount = 0x005d6630; // count of the unlockablecinematic record table
const DWORD kUnlockRecord = 0x005d6670; // record* (index), stride 0x1c, +0x14 = name string
const DWORD kCineReady = 0x00454490;   // bool cine->isReady() (scene unit, actor intros, player)
const DWORD kSaveGame = 0x005570f0;    // void (arg): snapshot instances + game block, live arena -> snapshot arena
const DWORD kSaveRestoreGame = 0x00557130; // bool (arg): snapshot arena -> live arena, stickies, game block
const DWORD kStartLevelFromSave = 0x007743c0; // bool (chapter, unitName): restore then start a save-load level load
const DWORD kGlobalInfo = 0x00e7ee50;  // GlobalInfo* (chapter/level table at +0x10, count at +0xc)
const DWORD kInstanceFind = 0x005b3950; // instance* (uid); uid < 0x4000 uses the small table, else the 1024-entry map
const DWORD kScriptCall = 0x0057b380;   // C++ -> script call: this = ScriptObject, (function entry, arg1..arg3)
const WORD kCinePlayVt = 57;            // Cinematic_Object.PlayCinematic (Script 3523 f0, prototype +0x2410)

// save arenas (0x140000 bytes + 4-byte 0xdeadbeef trailer each)
const DWORD kSaveArenaSnapPtr = 0x00c5925c;
const DWORD kSaveArenaLivePtr = 0x00c59258;
const DWORD kSaveArenaMisc = 0x00c59260;
const DWORD kSaveArenaSize = 0x140000;
const DWORD kSaveArenaTotal = 0x140004;
const size_t kSaveStateHeader = 16;
const char kSaveStateMagic[8] = {'T', 'R', 'U', 'C', 'S', 'T', '0', '1'};

// global state read by the plugin
const DWORD kMainState = 0x00e7ed60;   // 10 front end, 2 load, 1 gameplay
const DWORD kCurLevel = 0x00e7f090;
const DWORD kCurUnit = 0x00e7f148;
const DWORD kPlayer = 0x00e7f094;
const DWORD kGlobalCine = 0x00e7f1c0;
const DWORD kAutoSaveCountdown = 0x00e7ee5c; // checkpoint handler sets 5; frame code counts down to autosave

// generalbank Script 7 f8: word 0x10000b58 (select member 0xb58, Script 110) -> 0x10000b54 (Script 116)
const DWORD kScript7Word = 0x10000b58;
const DWORD kScript7Redirect = 0x10000b54;

// generalbank Script 7 radial menu: restore CINEMATICS (Script 116) at Extras sub-ring position 12 and move
// TRAILERS & CREDITS (Script 110) to position 13 (hit area 0x168). Patches are word edits in the already loaded
// Script 7 code plus seven small bytecode blocks allocated within the script VM's s24 jump range.
// Every room DRM carries Cinematic_Object Script 3523; its prototype at +0x2410 has vtIndex 57
// (PlayCinematic) and maps to function f0 at entry +0xb4 (41 code words). While a gallery stream is playing,
// scene scripts that try to start their own cutscene (for example the room entry triggers in L1_Kraken_Room,
// L2_maproom, L4_ballcourt or L5_StartSnow) are made no-ops by replacing the function's first code word with
// a return, so the room cannot stop our stream and play its own one over it.
const WORD kCinematicPlayVt = 57;
const WORD kScript7F27Vt = 49;
const WORD kScript7F29Vt = 51;
const WORD kScript7F43Vt = 65;
const DWORD kS7CodeOffF8 = 0x16e64;
const DWORD kS7CodeOffF27 = 0x5d94;
const DWORD kS7CodeOffF29 = 0x7cd4;
const DWORD kS7CodeOffF43 = 0x10654;
const DWORD kS7F8Words = 4928;
const DWORD kS7F27Words = 1302;
const DWORD kS7F29Words = 290;
const DWORD kS7F43Words = 3452;

// generalbank Script 116 f13: first two bytecode words (line 0xc5; member_addr 0x1a4)
const WORD kScript7F8Vt = 17;
const WORD kScript116F13Vt = 38;
const DWORD kF13Word0 = 0x000000c5;
const DWORD kF13Word1 = 0x0f0001a4;
const DWORD kReturnWord = 0x7b000000;

// scene unit of each gallery entry (from the cinstream .mul headers; entries 5 and 37 have no stream)
const char *const kSceneNames[46] = {
    "L3_main_bedroom", "l3_main_hall", "L1_seatop", "L1_kraken_entrance", "L1_Kraken_Room",
    "", "L1_baldrs_tomb", "L1_baldrs_tomb", "L1_CineSeaTop", "L1_ship_upper_hallway",
    "l1_ship_natla_room", "l1_cine_ship_sinking", "L2_cliffclimb", "l2_puzzleroom", "L2_norsehall",
    "L2_maproom", "L2_maproom", "l2_maproom", "L2_Cliffclimb", "L3_caverns_start",
    "L3_secretchamber", "L3_secretchamber", "L3_main_hall", "L3_main_hall", "l3_mansion_exterior_afterburn",
    "L4_trailstart", "l4_ballcourt", "l4_ballcourt", "l4_traprooms", "L4_ragnarok_room",
    "l4_pool", "l4_ballcourt", "L5_StartSnow", "L5_valgrind", "l5_valgrind",
    "L5_valaskjalf", "L5_valaskjalf", "", "L6_ship_natla_room", "L7_thin_ice",
    "L7_helheim01", "L7_helheim01", "L7_yggdrasil", "L7_yggdrasil_end", "L7_yggdrasil_end",
    "L7_yggdrasil_end"
};

// First actor position of each cinstream's first data frame (CINE frame blocks, local to the scene unit):
// coach the engine's cell streaming to that cell before playback so its stream groups are loaded from the first shot
// (e.g. 190_mex_mayan's opening shot lives in l4_ballcourt's underground/center_trail cell, not the spawn cell).
struct StartPos {
    const char *name;
    float x, y, z;
};
const StartPos kStartPos[] = {
    {"001_pro_corridor", -4279.34f, 5749.67f, 374.79f},
    {"010_pro_surprise", -4582.00f, -547.44f, 464.67f},
    {"030_med_yacht", -10208.47f, -4429.16f, 1430.69f},
    {"040_med_ruin", 963.70f, -606.43f, 322.84f},
    {"045_med_kraken", -165.12f, 2384.41f, 2335.84f},
    {"050_med_thor", 1459.82f, -3402.52f, 321.56f},
    {"051_med_thor2", 198.55f, 211.27f, 154.62f},
    {"052_med_shipapproach", 4858.36f, 2876.87f, -1317.26f},
    {"055_med_merc", 2094.95f, -16987.90f, 376.29f},
    {"060_med_natla", -473.05f, -235.83f, 2134.36f},
    {"070_med_dive", 5732.58f, 5592.05f, -7814.67f},
    {"080_tha_yacht", 704.85f, -3536.57f, 319.37f},
    {"090_tha_ruins", 364.47f, 1014.01f, 324.19f},
    {"092_tha_arch", -436.41f, -2975.09f, -196.32f},
    {"095_tha_powerup", -20440.80f, 54880.02f, -8453.42f},
    {"100_tha_thor", -1809.27f, 684.95f, -1082.21f},
    {"105_tha_powerdown", -20087.47f, 32226.88f, -8546.33f},
    {"110_tha_yachtexit", 928.30f, -2974.12f, 307.77f},
    {"120_man_vault", -425.38f, -4648.03f, 253.24f},
    {"130_man_study", 1429.60f, -3336.64f, 315.15f},
    {"145_man_powerdown", -28883.07f, -3154.03f, 571.71f},
    {"150_man_pinned", -4581.99f, -547.43f, 464.67f},
    {"160_man_shot", 1126.80f, -4805.10f, 807.52f},
    {"170_man_exit", 3041.34f, 825.82f, 146.99f},
    {"180_mex_intro", 40065.26f, -52704.78f, 1885.01f},
    {"185_mex_calendar", -16510.48f, 10803.73f, 3818.21f},
    {"190_mex_mayan", -5008.12f, 15776.84f, -1436.17f},
    {"195_mex_lords", 8013.71f, -32286.12f, 4702.93f},
    {"200_mex_serpent", -1170.61f, -2138.25f, 309.20f},
    {"210_mex_belt", 2774.08f, -107.06f, 289.63f},
    {"220_mex_exit", -753.15f, 8230.77f, 3899.51f},
    {"230_val_intro", 12110.14f, 13285.39f, -153.12f},
    {"235_val_shaft", -4426.44f, 5556.36f, 24162.82f},
    {"240_val_gate", 430.69f, -3659.20f, 408.80f},
    {"245_val_yeti", -11108.38f, -85812.00f, -11082.84f},
    {"250_val_hammer", 5373.06f, -99182.66f, -6938.15f},
    {"270_shp_escape", 2041.15f, -786.08f, 286.86f},
    {"275_hel_explosion", 6517.10f, -8152.24f, 3761.25f},
    {"280_hel_intro", 1626.98f, 1650.14f, 1503.79f},
    {"290_hel_gate", -1379.75f, -1253.48f, 742.82f},
    {"300_hel_mother", -171.65f, 1195.14f, 500.93f},
    {"320_hel_boss", 1559.93f, 2403.80f, 290.36f},
    {"330_hel_thralls", -31105.52f, -179.87f, 7719.09f},
    {"340_hel_endgame", -15708.01f, 1328.83f, 7247.19f},
};

// Scene cutscene object of each gallery entry, read offline from the unit DRMs: unit id and cutscene index in
// the unit environment block, the placed Cinematic_Object subclass script and the uid of its intro instance
// (object type 113, cinematic_object). A fresh-path entry is started through this instance's own PlayCinematic
// instead of creating the stream directly, so the engine's request (unit id), the object's state machine and
// its Cine_Start / Cine_End hooks run as in story play.
struct SceneCine {
    const char *stream;
    const char *scene;
    int unit;
    int index;
    int scriptId;
    int introUid;
};
const SceneCine kSceneCines[] = {
    {"001_pro_corridor", "L3_main_bedroom", 1, 0, 12097, 4483},
    {"010_pro_surprise", "l3_main_hall", 2, 3, 11568, 4106},
    {"030_med_yacht", "L1_seatop", 3, 0, 5790, 997},
    {"040_med_ruin", "L1_kraken_entrance", 38, 0, 5321, 696},
    {"045_med_kraken", "L1_Kraken_Room", 4, 0, 3593, 84},
    {"050_med_thor", "L1_baldrs_tomb", 5, 1, 3863, 160},
    {"051_med_thor2", "L1_baldrs_tomb", 5, 0, 3507, 42},
    {"052_med_shipapproach", "L1_CineSeaTop", 6, 0, 8003, 1780},
    {"055_med_merc", "L1_ship_upper_hallway", 47, 0, 7428, 1453},
    {"060_med_natla", "l1_ship_natla_room", 44, 0, 6556, 1288},
    {"070_med_dive", "l1_cine_ship_sinking", 41, 0, 6003, 1005},
    {"080_tha_yacht", "L2_cliffclimb", 9, 0, 9512, 2562},
    {"090_tha_ruins", "l2_puzzleroom", 10, 0, 10091, 2936},
    {"092_tha_arch", "L2_norsehall", 53, 0, 9081, 2485},
    {"095_tha_powerup", "L2_maproom", 12, 0, 9622, 2624},
    {"100_tha_thor", "L2_maproom", 12, 1, 9623, 2625},
    {"105_tha_powerdown", "l2_maproom", 12, 2, 9624, 2626},
    {"110_tha_yachtexit", "L2_Cliffclimb", 9, 1, 9515, 2565},
    {"120_man_vault", "L3_caverns_start", 62, 0, 11751, 4318},
    {"130_man_study", "L3_secretchamber", 14, 0, 12371, 4654},
    {"145_man_powerdown", "L3_secretchamber", 14, 1, 12372, 4655},
    {"150_man_pinned", "L3_main_hall", 2, 1, 11569, 4107},
    {"160_man_shot", "L3_main_hall", 2, 2, 11570, 4108},
    {"170_man_exit", "l3_mansion_exterior_afterburn", 15, 0, 11393, 4070},
    {"180_mex_intro", "L4_trailstart", 16, 0, 13926, 5484},
    {"185_mex_calendar", "l4_ballcourt", 17, 0, 15530, 6388},
    {"190_mex_mayan", "l4_ballcourt", 17, 1, 15531, 6389},
    {"195_mex_lords", "l4_traprooms", 18, 0, 14801, 5703},
    {"200_mex_serpent", "L4_ragnarok_room", 19, 0, 14616, 5675},
    {"210_mex_belt", "l4_pool", 20, 0, 14032, 5548},
    {"220_mex_exit", "l4_ballcourt", 17, 2, 13923, 5483},
    {"230_val_intro", "L5_StartSnow", 21, 0, 17780, 7530},
    {"235_val_shaft", "L5_valgrind", 22, 1, 17412, 7403},
    {"240_val_gate", "l5_valgrind", 22, 0, 17465, 7464},
    {"245_val_yeti", "L5_valaskjalf", 23, 1, 16273, 6845},
    {"250_val_hammer", "L5_valaskjalf", 23, 0, 16274, 6846},
    {"270_shp_escape", "L6_ship_natla_room", 25, 0, 7017, 1387},
    {"275_hel_explosion", "L7_thin_ice", 26, 0, 19599, 9071},
    {"280_hel_intro", "L7_helheim01", 27, 0, 19515, 8950},
    {"290_hel_gate", "L7_helheim01", 27, 1, 19516, 8951},
    {"300_hel_mother", "L7_yggdrasil", 28, 0, 19315, 8773},
    {"320_hel_boss", "L7_yggdrasil_end", 29, 0, 18667, 8261},
    {"330_hel_thralls", "L7_yggdrasil_end", 29, 1, 18668, 8262},
    {"340_hel_endgame", "L7_yggdrasil_end", 29, 2, 18669, 8263},
};

typedef DWORD (__cdecl *SlotFindFn)(DWORD handle);
typedef DWORD (__cdecl *StreamOfFn)(DWORD handle);
typedef DWORD (__cdecl *StreamCreateFn)(const char *name, DWORD word);
typedef void (__cdecl *StreamActivateFn)(DWORD handle);
typedef DWORD (__cdecl *StreamCloseFn)(DWORD handle);
typedef DWORD (__cdecl *UnlockCountFn)();
typedef void *(__cdecl *UnlockRecordFn)(int index);
typedef BYTE (__thiscall *CineReadyFn)(void *self);
typedef void (__cdecl *SaveGameFn)(DWORD arg);
typedef BYTE (__cdecl *SaveRestoreGameFn)(DWORD arg);
typedef BYTE (__cdecl *StartLevelFromSaveFn)(int chapter, const char *unitName);
typedef DWORD (__cdecl *InstanceFindFn)(DWORD uid);
typedef void (__thiscall *ScriptCallFn)(void *scriptObj, DWORD funcEntry, DWORD a1, DWORD a2, DWORD a3);

char g_logPath[MAX_PATH];
bool g_enabled = false;
volatile LONG g_busy = 0;

DWORD g_f0Tramp = 0;
DWORD g_callTramp = 0;
DWORD g_callLeaveTramp = 0;
DWORD g_scriptCallTramp = 0;
DWORD g_actionTramp = 0;
DWORD g_frameTramp = 0;
DWORD g_doneTramp = 0;
DWORD g_musicATramp = 0;
DWORD g_musicBTramp = 0;
DWORD g_streamCreateTramp = 0;
DWORD g_renderGateTramp = 0;
DWORD g_deathStateTickTramp = 0;
DWORD g_damageLpTramp = 0;
DWORD g_instantDeathTramp = 0;
DWORD g_cellSetTramp = 0;
volatile LONG g_hideGameplay = 0;
DWORD g_hideStartTick = 0;
volatile LONG g_hideSkips = 0;
bool g_otherBranchLogged = false;
int g_lastState = -1;
int g_lastArmed = -1;

int g_selectedIndex = -1;
bool g_script7MenuDone = false;
BYTE *g_s7Pool = nullptr;
DWORD g_fakeBase = 0;
DWORD g_fakeEnd = 0;
DWORD g_s7Inst = 0;

BYTE *AllocGameHeap(DWORD size);

volatile LONG g_actionArmed = 0;
volatile LONG g_sessionActive = 0;
volatile LONG g_musicBlocked = 0;
volatile LONG g_activated = 0;
volatile LONG g_redirectDone = 0;
volatile LONG g_transitionPending = 0;
volatile LONG g_capturePending = 0;
DWORD g_captureTick = 0;
char g_captureName[96];
bool g_captureAtEnd = false;
bool g_captureSeenCine = false;
DWORD g_captureEndTick = 0;
char g_stateDir[MAX_PATH];
bool g_snapshotPendingLaunch = false;
char g_launchScene[64];

char g_streamName[96];
DWORD g_handle = 0;
DWORD g_streamPtr = 0;
bool g_streamCreated = false;
bool g_streamCreateFailed = false;
bool g_cutsceneActive = false;
bool g_otherCutsceneSeen = false;
bool g_sceneCineSuppressed = false;
volatile LONG g_allowStreamCreate = 0;
// Fresh path: start the cutscene through the scene's own placed cinematic_object (kSceneCines) instead of
// calling the stream create ourselves. g_nativeStart is 1 while the scene object owns the start; 0 for the
// snapshot path, for entries without a mapped object, and after a fallback to the direct stream create.
volatile LONG g_nativeStart = 0;
volatile LONG g_allowOwnPlay = 0;   // window around our own PlayCinematic call (the call hook must not suppress it)
bool g_nativeCalled = false;
bool g_nativeCreateSeen = false;
DWORD g_nativeReq = 0;
DWORD g_nativeStartTick = 0;
bool g_nativeWaitLogged = false;
volatile LONG g_cellOverride = 0;
__declspec(align(16)) float g_cellOverridePos[4];
float g_preloadSpawn[3];
bool g_preloadSpawnValid = false;
DWORD g_preloadTick = 0;
DWORD g_streamLostTick = 0;

BYTE g_sceneBackup[kSceneLen];
size_t g_sceneBackupLen = 0;
bool g_sceneSaved = false;
bool g_moviePatched = false;
DWORD g_f13Code = 0;
BYTE *g_arenaBakSnap = nullptr;
BYTE *g_arenaBakLive = nullptr;
bool g_sessionArenaBak = false;
DWORD g_sessionBakMisc = 0;

struct CallCacheEntry {
    DWORD funcEntry;
    DWORD proto;
    BYTE kind; // 0 normal, 2 Script 116 f13, 3 Script 7 radial menu (patched or refused once)
};
CallCacheEntry g_callCache[2048];

void Log(const char *fmt, ...) {
    if (!g_logPath[0]) return;
    FILE *f = fopen(g_logPath, "a");
    if (!f) return;
    SYSTEMTIME st;
    GetLocalTime(&st);
    fprintf(f, "[%04u-%02u-%02u %02u:%02u:%02u.%03u] ", st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute,
        st.wSecond, st.wMilliseconds);
    va_list ap;
    va_start(ap, fmt);
    vfprintf(f, fmt, ap);
    va_end(ap);
    fputc('\n', f);
    fclose(f);
}

bool Readable(DWORD va, size_t len) {
    if (!va || !len) return false;
    MEMORY_BASIC_INFORMATION mbi;
    if (!VirtualQuery(reinterpret_cast<const void *>(va), &mbi, sizeof(mbi))) return false;
    if (mbi.State != MEM_COMMIT) return false;
    if (mbi.Protect & (PAGE_NOACCESS | PAGE_GUARD)) return false;
    DWORD base = reinterpret_cast<DWORD>(mbi.BaseAddress);
    return va + len >= va && va + len <= base + mbi.RegionSize;
}

bool Holds(DWORD va, const BYTE *bytes, size_t len) {
    return Readable(va, len) && memcmp(reinterpret_cast<const void *>(va), bytes, len) == 0;
}

bool ReadDword(DWORD va, DWORD *out) {
    if (!Readable(va, sizeof(DWORD))) return false;
    *out = *reinterpret_cast<const DWORD *>(va);
    return true;
}

bool WriteBytes(DWORD va, const void *bytes, size_t len);

bool WriteDword(DWORD va, DWORD value) {
    return WriteBytes(va, &value, sizeof(value));
}

bool RemoveChildNode(DWORD listHead, DWORD child, DWORD *outNode) {
    if (!listHead || !Readable(listHead, 12)) return false;
    DWORD node = 0;
    if (!ReadDword(listHead, &node)) return false;
    for (int i = 0; i < 512 && node && node != listHead && Readable(node, 12); ++i) {
        DWORD next = 0, prev = 0, ch = 0;
        ReadDword(node, &next);
        ReadDword(node + 4, &prev);
        ReadDword(node + 8, &ch);
        if (ch == child) {
            if (!prev || !next) return false;
            WriteDword(prev, next);
            WriteDword(next + 4, prev);
            *outNode = node;
            return true;
        }
        node = next;
    }
    return false;
}

bool InsertChildNode(DWORD listHead, DWORD node, DWORD child) {
    if (!listHead || !node || !Readable(listHead, 8) || !Readable(node, 12)) return false;
    DWORD tail = 0;
    if (!ReadDword(listHead + 4, &tail) || !tail) {
        // empty list: sentinel points to itself
        if (!WriteDword(listHead, node) || !WriteDword(listHead + 4, node)) return false;
        WriteDword(node, listHead);
        WriteDword(node + 4, listHead);
        WriteDword(node + 8, child);
        return true;
    }
    WriteDword(node, listHead);
    WriteDword(node + 4, tail);
    WriteDword(node + 8, child);
    WriteDword(tail, node);
    WriteDword(listHead + 4, node);
    return true;
}

bool MoveS7Widget(DWORD inst, DWORD memberOff, DWORD newOwner, const char *name, bool *moved) {
    if (moved) *moved = false;
    DWORD widget = 0;
    if (!ReadDword(inst + memberOff + 4, &widget) || !widget || !Readable(widget, 0x18)) {
        Log("Script 7 radial menu: reparent %s failed (no widget object)", name);
        return false;
    }
    DWORD oldOwner = 0;
    ReadDword(widget + 0x10, &oldOwner);
    if (oldOwner == newOwner) return true;
    DWORD node = 0;
    bool found = false;
    if (oldOwner && Readable(oldOwner + 0x210, 4)) {
        DWORD oldHead = 0;
        ReadDword(oldOwner + 0x210, &oldHead);
        if (oldHead) found = RemoveChildNode(oldHead, widget, &node);
    }
    if (!node) {
        node = reinterpret_cast<DWORD>(AllocGameHeap(16));
        if (node) memset(reinterpret_cast<void *>(node), 0, 16);
    }
    DWORD newHead = 0;
    if (!newHead && Readable(newOwner + 0x210, 4)) ReadDword(newOwner + 0x210, &newHead);
    bool ok = newHead && node && InsertChildNode(newHead, node, widget);
    if (ok) {
        WriteDword(widget + 0x10, newOwner);
        if (moved) *moved = true;
    } else {
        Log("Script 7 radial menu: reparent %s failed (old=0x%08lx new=0x%08lx head=0x%08lx node=0x%08lx)",
            name, (unsigned long)oldOwner, (unsigned long)newOwner, (unsigned long)newHead,
            (unsigned long)node);
    }
    (void)found;
    return ok;
}

void FixRadialWidgetOwners(DWORD inst) {
    if (!inst || !Readable(inst + 0x168, 8)) return;
    DWORD item160 = 0, item168 = 0;
    ReadDword(inst + 0x160, &item160);
    ReadDword(inst + 0x168, &item168);
    if (!item160 || !item168 || !Readable(item160 + 0x210, 4) || !Readable(item168 + 0x210, 4)) {
        Log("Script 7 radial menu: reparent skipped (item160=0x%08lx item168=0x%08lx)",
            (unsigned long)item160, (unsigned long)item168);
        return;
    }
    // position 12 (item160) is now CINEMATICS; position 13 (item168) is TRAILERS. Run this for every menu
    // instance: returning from a gallery scene to the front end rebuilds Script 7 and its widgets.
    bool ok = true, moved = false, m = false;
    ok &= MoveS7Widget(inst, 0x888, item160, "camera icon 0x888", &m);
    moved |= m;
    ok &= MoveS7Widget(inst, 0x4ec, item160, "CINEMATICS text 0x4ec", &m);
    moved |= m;
    ok &= MoveS7Widget(inst, 0x894, item168, "filmstrip icon 0x894", &m);
    moved |= m;
    ok &= MoveS7Widget(inst, 0x4f8, item168, "TRAILERS text 0x4f8", &m);
    moved |= m;
    if (ok && moved) Log("Script 7 radial menu: Extras widget groups moved to positions 12 and 13");
}

bool ReadWord(DWORD va, WORD *out) {
    if (!Readable(va, sizeof(WORD))) return false;
    *out = *reinterpret_cast<const WORD *>(va);
    return true;
}

bool FastReadDword(DWORD va, DWORD *out) {
    __try {
        *out = *reinterpret_cast<const volatile DWORD *>(va);
        return true;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return false;
    }
}

bool WriteBytes(DWORD va, const void *bytes, size_t len) {
    if (!Readable(va, len)) return false;
    DWORD old = 0;
    if (!VirtualProtect(reinterpret_cast<void *>(va), len, PAGE_EXECUTE_READWRITE, &old)) return false;
    memcpy(reinterpret_cast<void *>(va), bytes, len);
    DWORD tmp = 0;
    VirtualProtect(reinterpret_cast<void *>(va), len, old, &tmp);
    FlushInstructionCache(GetCurrentProcess(), reinterpret_cast<void *>(va), len);
    return true;
}

bool WriteByte(DWORD va, BYTE value) {
    if (!Readable(va, 1)) return false;
    *reinterpret_cast<volatile BYTE *>(va) = value;
    return true;
}

bool HookJump(DWORD site, const BYTE *orig, size_t len, void *stub, DWORD *tramp) {
    if (!Holds(site, orig, len)) return false;
    BYTE *t = static_cast<BYTE *>(VirtualAlloc(nullptr, 32, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE));
    if (!t) return false;
    memcpy(t, orig, len);
    t[len] = 0xe9;
    *reinterpret_cast<DWORD *>(t + len + 1) = (site + static_cast<DWORD>(len)) - (reinterpret_cast<DWORD>(t) + static_cast<DWORD>(len) + 5);
    FlushInstructionCache(GetCurrentProcess(), t, 32);
    *tramp = reinterpret_cast<DWORD>(t);
    BYTE jmp[16];
    memset(jmp, 0x90, sizeof(jmp));
    jmp[0] = 0xe9;
    *reinterpret_cast<DWORD *>(jmp + 1) = reinterpret_cast<DWORD>(stub) - (site + 5);
    return WriteBytes(site, jmp, len);
}

// ------------------------------------------------------------------ gallery / playback

void CloseStream() {
    if (!g_handle) return;
    DWORD handle = g_handle;
    DWORD stream = g_streamPtr;
    g_handle = 0;
    g_streamPtr = 0;
    if (g_nativeStart) {
        // The scene's own cinematic object / engine lifecycle owns this stream (as in story play).
        Log("play: leaving native-start stream handle=0x%lx stream=0x%08lx to engine cleanup",
            (unsigned long)handle, (unsigned long)stream);
        return;
    }
    StreamCloseFn closeStream = reinterpret_cast<StreamCloseFn>(kStreamClose);
    Log("play: closing cutscene stream handle=0x%lx stream=0x%08lx", (unsigned long)handle, (unsigned long)stream);
    closeStream(handle);
}

bool EnsureArenaBackups();

void BackupSessionArenas() {
    if (g_sessionArenaBak) return;
    DWORD live = 0, snap = 0;
    if (!ReadDword(kSaveArenaLivePtr, &live) || !ReadDword(kSaveArenaSnapPtr, &snap) ||
        !Readable(live, kSaveArenaTotal) || !Readable(snap, kSaveArenaTotal) || !EnsureArenaBackups()) {
        Log("session: could not back up player save arenas (live=0x%08lx snap=0x%08lx)",
            (unsigned long)live, (unsigned long)snap);
        return;
    }
    memcpy(g_arenaBakLive, reinterpret_cast<const void *>(live), kSaveArenaTotal);
    memcpy(g_arenaBakSnap, reinterpret_cast<const void *>(snap), kSaveArenaTotal);
    ReadDword(kSaveArenaMisc, &g_sessionBakMisc);
    g_sessionArenaBak = true;
}

void RestoreSessionArenas() {
    if (!g_sessionArenaBak) return;
    DWORD live = 0, snap = 0;
    if (ReadDword(kSaveArenaLivePtr, &live) && ReadDword(kSaveArenaSnapPtr, &snap) &&
        Readable(live, kSaveArenaTotal) && Readable(snap, kSaveArenaTotal)) {
        memcpy(reinterpret_cast<void *>(live), g_arenaBakLive, kSaveArenaTotal);
        memcpy(reinterpret_cast<void *>(snap), g_arenaBakSnap, kSaveArenaTotal);
        if (Readable(kSaveArenaMisc, sizeof(DWORD)))
            *reinterpret_cast<volatile DWORD *>(kSaveArenaMisc) = g_sessionBakMisc;
        Log("session: player save arenas restored");
    } else {
        Log("session: save arenas unavailable for restore (live=0x%08lx snap=0x%08lx)",
            (unsigned long)live, (unsigned long)snap);
    }
    g_sessionArenaBak = false;
}

void ClearAutosaveCountdown() {
    if (Readable(kAutoSaveCountdown, sizeof(DWORD)))
        *reinterpret_cast<volatile DWORD *>(kAutoSaveCountdown) = 0;
}

void RestoreSceneLiteral() {
    if (!g_sceneSaved) return;
    if (WriteBytes(kSceneSite, g_sceneBackup, g_sceneBackupLen))
        Log("play: restored initial scene string (%u bytes)", (unsigned)g_sceneBackupLen);
    g_sceneSaved = false;
    g_sceneBackupLen = 0;
}

void RestoreMovieLoop() {
    if (!g_moviePatched) return;
    if (WriteBytes(kMovieSite, kMovieOrig, sizeof(kMovieOrig)))
        Log("play: restored 0x4a12b0 movie start bytes");
    g_moviePatched = false;
}

void RestoreF13Word() {
    if (!g_f13Code) return;
    DWORD w = 0;
    if (ReadDword(g_f13Code, &w) && w == kReturnWord) {
        DWORD orig = kF13Word0;
        if (WriteBytes(g_f13Code, &orig, sizeof(orig)))
            Log("play: restored Script 116 f13 first bytecode word");
    }
    g_f13Code = 0;
}

void CleanupSession(const char *reason) {
    if (!g_sessionActive) return;
    CloseStream();
    RestoreSceneLiteral();
    RestoreMovieLoop();
    RestoreF13Word();
    ClearAutosaveCountdown();
    RestoreSessionArenas();
    g_streamName[0] = 0;
    g_streamCreated = false;
    g_streamCreateFailed = false;
    g_cutsceneActive = false;
    g_otherCutsceneSeen = false;
    g_sceneCineSuppressed = false;
    InterlockedExchange(&g_allowStreamCreate, 0);
    InterlockedExchange(&g_allowOwnPlay, 0);
    InterlockedExchange(&g_nativeStart, 0);
    g_nativeCalled = false;
    g_nativeCreateSeen = false;
    g_nativeReq = 0;
    g_nativeStartTick = 0;
    g_nativeWaitLogged = false;
    InterlockedExchange(&g_cellOverride, 0);
    g_preloadSpawnValid = false;
    g_preloadTick = 0;
    g_streamLostTick = 0;
    InterlockedExchange(&g_actionArmed, 0);
    InterlockedExchange(&g_musicBlocked, 0);
    InterlockedExchange(&g_hideGameplay, 0);
    g_hideStartTick = 0;
    g_otherBranchLogged = false;
    InterlockedExchange(&g_activated, 0);
    InterlockedExchange(&g_redirectDone, 0);
    InterlockedExchange(&g_transitionPending, 0);
    g_snapshotPendingLaunch = false;
    g_launchScene[0] = 0;
    InterlockedExchange(&g_sessionActive, 0);
    Log("play: back in front-end state 10 (%s) - cleanup done", reason);
}

bool OverwriteWithReturn(DWORD funcEntry) {
    DWORD code = 0;
    if (!ReadDword(funcEntry + 0x18, &code) || !Readable(code, 8)) return false;
    DWORD w0 = 0, w1 = 0;
    ReadDword(code, &w0);
    ReadDword(code + 4, &w1);
    if (w0 == kReturnWord) {
        g_f13Code = code;
        return true;
    }
    if (w0 != kF13Word0 || w1 != kF13Word1) {
        Log("Script 116 f13: unexpected first words %08lx %08lx - warning not suppressed",
            (unsigned long)w0, (unsigned long)w1);
        return false;
    }
    DWORD ret = kReturnWord;
    if (!WriteBytes(code, &ret, sizeof(ret))) return false;
    g_f13Code = code;
    Log("Script 116 f13: warning panel suppressed (0x000000c5 -> 0x7b000000)");
    return true;
}

bool GetCode(DWORD funcEntry, DWORD *code, DWORD *count) {
    if (!ReadDword(funcEntry + 0x18, code) || !*code) return false;
    if (!ReadDword(*code - 4, count) || *count < 8 || *count > 100000) return false;
    if (*count > (0xffffffffu / 4)) return false;
    return Readable(*code, static_cast<size_t>(*count) * 4);
}

// Script 116 f13 starts with line 0xc5; member_addr 0x1a4 (stock) or, once suppressed, the return word.
bool IsScript116F13(DWORD funcEntry) {
    DWORD code = 0, count = 0;
    if (!GetCode(funcEntry, &code, &count)) return false;
    DWORD w0 = 0, w1 = 0;
    return ReadDword(code, &w0) && ReadDword(code + 4, &w1) && w1 == kF13Word1 &&
           (w0 == kF13Word0 || w0 == kReturnWord);
}

// Cinematic_Object PlayCinematic (script 3523 f0, prototype vtIndex 57): 41 code words, with only the
// relocation slots and line markers varying. The first word may already be the return installed during a
// gallery session.
bool IsPlayCinematicFunc(DWORD funcEntry) {
    DWORD code = 0, count = 0;
    if (!GetCode(funcEntry, &code, &count) || count != 41) return false;
    static const DWORD expect[][2] = {
        {1, 0x09000000u}, {2, 0x0f000040u}, {3, 0x65000000u}, {5, 0x08000000u},
        {6, 0x5d000000u}, {7, 0x04000000u}, {8, 0x46000000u}, {9, 0x6400000eu}
    };
    DWORD w0 = 0;
    if (!ReadDword(code, &w0) || (w0 != 0 && w0 != kReturnWord)) return false;
    for (size_t i = 0; i < sizeof(expect) / sizeof(expect[0]); ++i) {
        DWORD w = 0;
        if (!ReadDword(code + expect[i][0] * 4, &w) || w != expect[i][1]) return false;
    }
    return true;
}

// The loaded prototype's first word is relocated, so Script 7 functions are recognized by vtIndex, code length
// and one unchanged stock word inside the function code array.
bool IsScript7MenuFunc(DWORD funcEntry, WORD vtIndex) {
    DWORD code = 0, count = 0;
    if (!GetCode(funcEntry, &code, &count)) return false;
    DWORD expectedCount = 0, checkIndex = 0, expectedWord = 0;
    if (vtIndex == kScript7F8Vt) {
        expectedCount = kS7F8Words;
        checkIndex = (0x1b724 - kS7CodeOffF8) / 4;
        DWORD w = 0;
        if (!ReadDword(code + checkIndex * 4, &w)) return false;
        return count == expectedCount && (w == kScript7Word || w == kScript7Redirect);
    } else if (vtIndex == kScript7F27Vt) {
        expectedCount = kS7F27Words;
        checkIndex = (0x66ec - kS7CodeOffF27) / 4;
        expectedWord = 0x00000a3au;
    } else if (vtIndex == kScript7F29Vt) {
        expectedCount = kS7F29Words;
        checkIndex = (0x80e0 - kS7CodeOffF29) / 4;
        expectedWord = 0x00000b38u;
    } else if (vtIndex == kScript7F43Vt) {
        expectedCount = kS7F43Words;
        checkIndex = (0x12d7c - kS7CodeOffF43) / 4;
        expectedWord = 0x000012d8u;
    } else {
        return false;
    }
    DWORD w = 0;
    return count == expectedCount && ReadDword(code + checkIndex * 4, &w) && w == expectedWord;
}

// ------------------------------------------------------------------ Script 7 radial menu (Extras sub-ring)
// Restores the separate CINEMATICS slot before TRAILERS & CREDITS without editing generalbank.drm. Script 7 code
// lives inside the game's fixed 256 MB heap reservation, so no page within the VM's s24 jump range is available.
// The extra actions are small 0/1/4-argument bytecode functions allocated in the game heap: a copied Function
// entry (prototype fields unchanged) points at each block, and existing call sites are retargeted from op68
// (call by prototype) to op66 (call by function entry), which takes an absolute Function entry pointer.
//  - f8 click 0x160 (position 12) selects member 0xb54 (Script 116, CINEMATICS)
//  - f8 click 0x168 (position 13) calls the fake action block opening member 0xb58 (Script 110, TRAILERS)
//  - f8 hide lists call the fake hide block (also hides icon 0x888 and label 0x4ec)
//  - f20 Extras branch unlocks position 13 (m0xa90[12] = 0) and shows disc 0x6a8 instead of hiding it
//  - f43 case 6 replaces the f22(0x894) call with a block showing icons 0x894/0x888 and label 0x4ec and moving
//    label 0x4f8 to position 13 (4.70, 5.15, 22)
//  - f27 links icon 0x888 at position 12 (step 10, timeline 0x974) and icon 0x894 at position 13 (step 9,
//    timeline 0x96c); f29 positions 0x888 at position 12 and 0x894 at position 13
//  - after the f43 block, widget groups are reparented under the ring position items: 0x888/0x4ec under item
//    0x160 (position 12) and 0x894/0x4f8 under item 0x168 (position 13); child-list nodes are moved/reused or
//    allocated from the game heap (the engine frees them when the menu closes)
const DWORD kS7FuncsOff = 0x144; // Section 7 DataMember functions array
const DWORD kS7FuncSize = 28;

struct FakeBlock {
    DWORD w[40];
    int n;
};

void FBAdd(FakeBlock *b, DWORD word) {
    if (b->n < 40) b->w[b->n++] = word;
}
void FBPushMem(FakeBlock *b, DWORD member) { FBAdd(b, 0x0f000000u | (member & 0xffffffu)); }
void FBCallProto(FakeBlock *b, DWORD proto) { FBAdd(b, 0x68000000u); FBAdd(b, proto); }
void FBCallFunc(FakeBlock *b, DWORD entry) { FBAdd(b, 0x66000000u); FBAdd(b, entry); }
void FBCallNative(FakeBlock *b, DWORD entry) { FBAdd(b, 0x65000000u); FBAdd(b, entry); }
void FBPushPtr(FakeBlock *b, DWORD ptr) { FBAdd(b, 0x05000000u); FBAdd(b, ptr); }
void FBPushFloat(FakeBlock *b, float value) {
    DWORD bits = 0;
    memcpy(&bits, &value, sizeof(bits));
    FBAdd(b, 0x02000000u);
    FBAdd(b, bits);
}

void FBCopyEntry(BYTE *mem, DWORD memBase, DWORD entryOff, DWORD base, DWORD srcFunc, DWORD codeAddr) {
    memcpy(mem + entryOff, reinterpret_cast<const void *>(base + kS7FuncsOff + kS7FuncSize * srcFunc),
        kS7FuncSize);
    *reinterpret_cast<DWORD *>(mem + entryOff + 0x18) = codeAddr;
    (void)memBase;
}

void FBWrite(BYTE *mem, DWORD memBase, DWORD off, const FakeBlock *b) {
    (void)memBase;
    memcpy(mem + off, b->w, static_cast<size_t>(b->n) * sizeof(DWORD));
}

BYTE *AllocGameHeap(DWORD size) {
    DWORD mgr = 0, heap = 0, vt = 0, fn = 0;
    if (!ReadDword(0x00cd9cac, &mgr) || !mgr || !ReadDword(mgr + 0x4c, &heap) || !heap ||
        !ReadDword(heap, &vt) || !vt || !ReadDword(vt + 0x34, &fn) || fn != 0x00597430u) {
        Log("Script 7 radial patch: game heap lookup failed (mgr=0x%08lx heap=0x%08lx vt=0x%08lx fn=0x%08lx)",
            (unsigned long)mgr, (unsigned long)heap, (unsigned long)vt, (unsigned long)fn);
        return nullptr;
    }
    typedef void *(__thiscall *GameHeapAllocFn)(void *self, DWORD size, DWORD flags);
    GameHeapAllocFn alloc = reinterpret_cast<GameHeapAllocFn>(fn);
    void *p = alloc(reinterpret_cast<void *>(heap), size, 0);
    if (!p) Log("Script 7 radial patch: game heap allocation of %lu bytes failed", (unsigned long)size);
    return static_cast<BYTE *>(p);
}

bool S7Read(DWORD base, DWORD absOff, DWORD *out) {
    return ReadDword(base + absOff, out);
}

bool S7Expect(DWORD base, DWORD absOff, DWORD expected, const char *what) {
    DWORD w = 0;
    if (!S7Read(base, absOff, &w) || w != expected) {
        Log("Script 7 radial patch refused: %s at +0x%lx is %08lx (expected %08lx)",
            what, (unsigned long)absOff, (unsigned long)w, (unsigned long)expected);
        return false;
    }
    return true;
}

void EnsureScript7MenuPatched(DWORD funcEntry, WORD vtIndex) {
    if (g_script7MenuDone) return;
    g_script7MenuDone = true;
    DWORD code = 0, count = 0;
    if (!GetCode(funcEntry, &code, &count)) {
        Log("Script 7 radial patch refused: code array unavailable");
        return;
    }
    DWORD codeOff = 0;
    if (vtIndex == kScript7F8Vt) codeOff = kS7CodeOffF8;
    else if (vtIndex == kScript7F27Vt) codeOff = kS7CodeOffF27;
    else if (vtIndex == kScript7F29Vt) codeOff = kS7CodeOffF29;
    else if (vtIndex == kScript7F43Vt) codeOff = kS7CodeOffF43;
    else {
        Log("Script 7 radial patch refused: unexpected vtIndex %u", (unsigned)vtIndex);
        return;
    }
    DWORD base = code - codeOff;
    DWORD c8 = 0, c27 = 0, c29 = 0, c43 = 0;
    if (!ReadDword(base + kS7CodeOffF8 - 4, &c8) || c8 != kS7F8Words ||
        !ReadDword(base + kS7CodeOffF27 - 4, &c27) || c27 != kS7F27Words ||
        !ReadDword(base + kS7CodeOffF29 - 4, &c29) || c29 != kS7F29Words ||
        !ReadDword(base + kS7CodeOffF43 - 4, &c43) || c43 != kS7F43Words) {
        Log("Script 7 radial patch refused: function code layout counts differ (%lu/%lu/%lu/%lu)",
            (unsigned long)c8, (unsigned long)c27, (unsigned long)c29, (unsigned long)c43);
        return;
    }
    DWORD f8 = base + kS7CodeOffF8;
    DWORD f27 = base + kS7CodeOffF27;
    DWORD f29 = base + kS7CodeOffF29;
    DWORD f43 = base + kS7CodeOffF43;
    if (!Readable(f8, kS7F8Words * 4) || !Readable(f27, kS7F27Words * 4) ||
        !Readable(f29, kS7F29Words * 4) || !Readable(f43, kS7F43Words * 4) ||
        !Readable(base + kS7FuncsOff, kS7FuncSize * 54)) {
        Log("Script 7 radial patch refused: code arrays are not readable at the expected offsets");
        return;
    }
    DWORD redirect = 0;
    if (!S7Read(base, 0x1b724, &redirect) ||
        (redirect != kScript7Word && redirect != kScript7Redirect)) {
        Log("Script 7 radial patch refused: f8 select word at +0x1b724 is %08lx (expected %08lx or %08lx)",
            (unsigned long)redirect, (unsigned long)kScript7Word, (unsigned long)kScript7Redirect);
        return;
    }
    bool ok = true;
    ok &= S7Expect(base, 0x1b770, 0x00000623, "f8 0x168 click site");
    ok &= S7Expect(base, 0x17918, 0x68000000, "f8 hide list 1 call");
    ok &= S7Expect(base, 0x183a0, 0x68000000, "f8 hide list 2 call");
    ok &= S7Expect(base, 0x18b0c, 0x68000000, "f8 hide list 3 call");
    ok &= S7Expect(base, 0x1b6fc, 0x65000000, "f8 f23 call");
    ok &= S7Expect(base, 0x1b70c, 0x66000000, "f8 uiscreen f7 call");
    ok &= S7Expect(base, 0x1b728, 0x6a000000, "f8 op6a call");
    ok &= S7Expect(base, 0x4638, 0x65000000, "f20 uibitmap f4 show call");
    ok &= S7Expect(base, 0x4a64, 0x04000001, "f20 menu6 lock position 13");
    ok &= S7Expect(base, 0x4ab0, 0x65000000, "f20 menu6 position 13 disc call");
    ok &= S7Expect(base, 0x12dd8, 0x68000000, "f43 f22 call");
    ok &= S7Expect(base, 0x13418, 0x65000000, "f43 uitext f4 call");
    ok &= S7Expect(base, 0x66ec, 0x00000a3a, "f27 case 9 m=6 site");
    ok &= S7Expect(base, 0x6614, 0x65000000, "f27 uibitmap f43 call");
    ok &= S7Expect(base, 0x6624, 0x65000000, "f27 uicolortimeline f10 call");
    ok &= S7Expect(base, 0x68cc, 0x0f000894, "f27 case 10 member");
    ok &= S7Expect(base, 0x80d8, 0x68000000, "f29 f26 call");
    ok &= S7Expect(base, 0x806c, 0x0f000894, "f29 case 12 member");
    if (!ok) return;

    DWORD opF23 = 0, opUIScreenF7 = 0, op6aProto = 0, opUitextF4 = 0;
    DWORD opUiBitmapF43 = 0, opUiColorTLF10 = 0, opUiBitmapF4 = 0, opUiBitmapF5 = 0, oldDisc13Op = 0;
    if (!S7Read(base, 0x1b700, &opF23) || !S7Read(base, 0x1b710, &opUIScreenF7) ||
        !S7Read(base, 0x1b72c, &op6aProto) || !S7Read(base, 0x1341c, &opUitextF4) ||
        !S7Read(base, 0x6618, &opUiBitmapF43) || !S7Read(base, 0x6628, &opUiColorTLF10) ||
        !S7Read(base, 0x463c, &opUiBitmapF4) || !S7Read(base, 0x4ac4, &opUiBitmapF5) ||
        !S7Read(base, 0x4ab4, &oldDisc13Op)) {
        Log("Script 7 radial patch refused: operand read failed");
        return;
    }
    if (oldDisc13Op != opUiBitmapF5) {
        Log("Script 7 radial patch refused: f20 menu6 disc 13 hide call differs (0x%08lx vs 0x%08lx)",
            (unsigned long)oldDisc13Op, (unsigned long)opUiBitmapF5);
        return;
    }
    DWORD protoF21 = 0, protoF22 = 0, protoF26 = 0, protoF30 = 0, protoF31 = 0, protoF4 = 0;
    if (!S7Read(base, kS7FuncsOff + kS7FuncSize * 21, &protoF21) ||
        !S7Read(base, kS7FuncsOff + kS7FuncSize * 22, &protoF22) ||
        !S7Read(base, kS7FuncsOff + kS7FuncSize * 26, &protoF26) ||
        !S7Read(base, kS7FuncsOff + kS7FuncSize * 30, &protoF30) ||
        !S7Read(base, kS7FuncsOff + kS7FuncSize * 31, &protoF31) ||
        !S7Read(base, kS7FuncsOff + kS7FuncSize * 4, &protoF4)) {
        Log("Script 7 radial patch refused: prototype pointers unavailable");
        return;
    }
    DWORD opUitextF3 = opUitextF4 - (0xf4 - 0xd8);
    DWORD opUitextF26 = opUitextF4 + (0x35c - 0xf4);
    DWORD p3 = 0, p4 = 0, p26 = 0;
    WORD v3 = 0, v4 = 0, v26 = 0;
    if (!ReadDword(opUitextF3, &p3) || !Readable(p3, 8) || !ReadWord(p3 + 6, &v3) || v3 != 0xffff ||
        !ReadDword(opUitextF4, &p4) || !Readable(p4, 8) || !ReadWord(p4 + 6, &v4) || v4 != 0xffff ||
        !ReadDword(opUitextF26, &p26) || !Readable(p26, 8) || !ReadWord(p26 + 6, &v26) || v26 != 0xffff ||
        p4 != p3 + (0xf4 - 0xd8) || p26 != p4 + (0x35c - 0xf4)) {
        Log("Script 7 radial patch refused: uitext f3/f4/f26 prototypes differ (f3=0x%08lx f4=0x%08lx f26=0x%08lx)",
            (unsigned long)opUitextF3, (unsigned long)opUitextF4, (unsigned long)opUitextF26);
        return;
    }

    BYTE *mem = AllocGameHeap(0x400u);
    if (!mem) {
        Log("Script 7 radial patch refused: could not allocate fake function memory");
        return;
    }
    DWORD memBase = reinterpret_cast<DWORD>(mem);
    const DWORD offClick = 0x100, offF43 = 0x140, offF27 = 0x1a0, offF29 = 0x1e0, offHide = 0x220;
    const DWORD scratchAddr = memBase + 0x2c0;
    const DWORD offAfter = 0x260;
    const DWORD entryClick = memBase + 0;
    const DWORD entryF43 = memBase + 28;
    const DWORD entryF27 = memBase + 56;
    const DWORD entryF29 = memBase + 84;
    const DWORD entryHide = memBase + 112;

    FakeBlock click, f43b, f27b, f29b, hideb, afterb;
    memset(&click, 0, sizeof(click));
    memset(&f43b, 0, sizeof(f43b));
    memset(&f27b, 0, sizeof(f27b));
    memset(&f29b, 0, sizeof(f29b));
    memset(&hideb, 0, sizeof(hideb));
    memset(&afterb, 0, sizeof(afterb));
    // click 0x168 -> get to the trailers screen
    FBPushMem(&click, 0xacc);
    FBCallNative(&click, opF23);
    FBAdd(&click, 0x66000000u);
    FBAdd(&click, opUIScreenF7);
    FBCallProto(&click, protoF4);
    FBAdd(&click, 0x10000b58u);
    FBAdd(&click, 0x6a000000u);
    FBAdd(&click, op6aProto);
    FBAdd(&click, 0x7b000000u);
    // f43 case 6 -> original f22(0x894) + show 0x888, show 0x4ec, move label 0x4f8
    FBPushMem(&f43b, 0x894);
    FBCallProto(&f43b, protoF22);
    FBPushMem(&f43b, 0x888);
    FBCallProto(&f43b, protoF22);
    FBPushMem(&f43b, 0x4ec);
    FBCallNative(&f43b, opUitextF3);
    FBPushFloat(&f43b, 4.70f);
    FBPushFloat(&f43b, 5.15f);
    FBPushFloat(&f43b, 22.0f);
    FBPushMem(&f43b, 0x4f8);
    FBCallNative(&f43b, opUitextF26);
    FBCallFunc(&f43b, memBase + 140);
    FBAdd(&f43b, 0x7b000000u);
    // f27 case 9 m==6 -> link icon 0x894 to timeline 0x96c
    FBPushPtr(&f27b, scratchAddr);
    FBPushMem(&f27b, 0x894);
    FBCallNative(&f27b, opUiBitmapF43);
    FBPushPtr(&f27b, scratchAddr);
    FBPushMem(&f27b, 0x96c);
    FBCallNative(&f27b, opUiColorTLF10);
    FBAdd(&f27b, 0x7b000000u);
    // f29 case 13 -> fake f29 runs in the f26 frame (4 args), whose x/y/z are locals 0xc/0x10/0x14
    FBPushMem(&f29b, 0x750);
    FBAdd(&f29b, 0x0800000cu);
    FBAdd(&f29b, 0x08000010u);
    FBAdd(&f29b, 0x08000014u);
    FBCallProto(&f29b, protoF26);
    FBPushMem(&f29b, 0x894);
    FBAdd(&f29b, 0x0800000cu);
    FBAdd(&f29b, 0x08000010u);
    FBAdd(&f29b, 0x08000014u);
    FBCallProto(&f29b, protoF26);
    FBAdd(&f29b, 0x7b000000u);
    // f8 hide lists -> hide 0x4f8, 0x4ec and 0x888
    FBPushMem(&hideb, 0x4f8);
    FBCallProto(&hideb, protoF30);
    FBPushMem(&hideb, 0x4ec);
    FBCallProto(&hideb, protoF30);
    FBPushMem(&hideb, 0x888);
    FBCallProto(&hideb, protoF21);
    FBAdd(&hideb, 0x7b000000u);

    FBWrite(mem, memBase, offClick, &click);
    FBWrite(mem, memBase, offF43, &f43b);
    FBWrite(mem, memBase, offF27, &f27b);
    FBWrite(mem, memBase, offF29, &f29b);
    FBWrite(mem, memBase, offHide, &hideb);
    FBAdd(&afterb, 0x7b000000u);
    FBWrite(mem, memBase, offAfter, &afterb);
    *reinterpret_cast<DWORD *>(mem + 0x2c0) = 0;

    FBCopyEntry(mem, memBase, 0, base, 28, memBase + offClick);    // 0 args (f28 prototype)
    FBCopyEntry(mem, memBase, 28, base, 22, memBase + offF43);     // 1 arg (f22 prototype)
    FBCopyEntry(mem, memBase, 56, base, 28, memBase + offF27);     // 0 args (f28 prototype)
    FBCopyEntry(mem, memBase, 84, base, 26, memBase + offF29);     // 4 args (f26 prototype)
    FBCopyEntry(mem, memBase, 112, base, 30, memBase + offHide);   // 1 arg (f30 prototype)
    FBCopyEntry(mem, memBase, 140, base, 28, memBase + offAfter);  // 0 args post-show hook

    DWORD op66Entry[2];
    op66Entry[0] = 0x66000000u;
    op66Entry[1] = entryClick;
    bool written = true;
    written &= WriteBytes(base + 0x1b770, op66Entry, sizeof(op66Entry));
    op66Entry[1] = entryHide;
    written &= WriteBytes(base + 0x17918, op66Entry, sizeof(op66Entry));
    written &= WriteBytes(base + 0x183a0, op66Entry, sizeof(op66Entry));
    written &= WriteBytes(base + 0x18b0c, op66Entry, sizeof(op66Entry));
    op66Entry[1] = entryF43;
    written &= WriteBytes(base + 0x12dd8, op66Entry, sizeof(op66Entry));
    op66Entry[1] = entryF27;
    written &= WriteBytes(base + 0x66ec, op66Entry, sizeof(op66Entry));
    op66Entry[1] = entryF29;
    written &= WriteBytes(base + 0x80d8, op66Entry, sizeof(op66Entry));
    DWORD cinematics = kScript7Redirect; // 0x10000b54 (Script 116)
    WriteBytes(base + 0x1b724, &cinematics, sizeof(DWORD));
    DWORD newMember = 0x0f000888u;
    WriteBytes(base + 0x68cc, &newMember, sizeof(DWORD));
    WriteBytes(base + 0x806c, &newMember, sizeof(DWORD));
    DWORD unlockPos13 = 0x04000000u; // f20 menu 6: m0xa90[12] = 0 instead of 1
    WriteBytes(base + 0x4a64, &unlockPos13, sizeof(DWORD));
    WriteBytes(base + 0x4ab4, &opUiBitmapF4, sizeof(DWORD)); // f20 menu 6: show disc 0x6a8 (position 13)
    if (!written) {
        Log("Script 7 radial patch: some code writes failed");
        return;
    }
    g_fakeBase = memBase;
    g_fakeEnd = memBase + 168;
    Log("Script 7 radial menu: CINEMATICS at position 12 (0x160 -> Script 116), TRAILERS at position 13 "
        "(0x168 -> Script 110), fake functions at 0x%08lx", (unsigned long)memBase);
}

bool ReadName(DWORD ptr, char *out, size_t outSize) {
    if (!ptr || !outSize) return false;
    size_t n = 0;
    while (n + 1 < outSize) {
        unsigned char c = 0;
        if (!Readable(ptr + static_cast<DWORD>(n), 1)) return false;
        c = *reinterpret_cast<const unsigned char *>(ptr + n);
        if (c == 0) break;
        if (c < 0x20 || c > 0x7e) return false;
        if (c == '/' || c == '\\' || c == ':') return false;
        out[n++] = static_cast<char>(c);
    }
    out[n] = 0;
    if (!n || n + 1 >= outSize) return false;
    return strstr(out, "..") == nullptr;
}

bool BuildStatePath(const char *name, char *out, size_t outSize) {
    if (!g_stateDir[0] || !name || !name[0]) return false;
    int n = _snprintf(out, outSize, "%s\\%s.sav", g_stateDir, name);
    return n > 0 && static_cast<size_t>(n) < outSize;
}

bool EnsureStateDir() {
    if (!g_stateDir[0]) return false;
    if (CreateDirectoryA(g_stateDir, nullptr)) return true;
    return GetLastError() == ERROR_ALREADY_EXISTS;
}

bool EnsureArenaBackups() {
    if (!g_arenaBakSnap)
        g_arenaBakSnap = static_cast<BYTE *>(VirtualAlloc(nullptr, kSaveArenaTotal, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE));
    if (!g_arenaBakLive)
        g_arenaBakLive = static_cast<BYTE *>(VirtualAlloc(nullptr, kSaveArenaTotal, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE));
    return g_arenaBakSnap != nullptr && g_arenaBakLive != nullptr;
}

bool SnapshotFileValid(const char *name) {
    char path[MAX_PATH];
    if (!BuildStatePath(name, path, sizeof(path))) return false;
    FILE *f = fopen(path, "rb");
    if (!f) return false;
    char magic[8];
    DWORD size = 0, flags = 0, trailer = 0;
    bool ok = false;
    if (fread(magic, 1, sizeof(magic), f) == sizeof(magic) &&
        fread(&size, sizeof(size), 1, f) == 1 &&
        fread(&flags, sizeof(flags), 1, f) == 1 &&
        memcmp(magic, kSaveStateMagic, sizeof(magic)) == 0 && size == kSaveArenaTotal) {
        if (fseek(f, static_cast<long>(kSaveStateHeader + kSaveArenaSize), SEEK_SET) == 0 &&
            fread(&trailer, sizeof(trailer), 1, f) == 1 && trailer == 0xdeadbeef)
            ok = true;
    }
    fclose(f);
    return ok;
}

bool IsGalleryStreamName(const char *name) {
    if (!name || !name[0]) return false;
    UnlockCountFn unlockCount = reinterpret_cast<UnlockCountFn>(kUnlockCount);
    DWORD count = unlockCount();
    if (count == 0 || count > 1024) return false;
    UnlockRecordFn recordAt = reinterpret_cast<UnlockRecordFn>(kUnlockRecord);
    for (DWORD i = 0; i < count; ++i) {
        DWORD record = reinterpret_cast<DWORD>(recordAt(static_cast<int>(i)));
        if (!Readable(record, 0x18)) continue;
        DWORD namePtr = 0;
        if (!ReadDword(record + 0x14, &namePtr)) continue;
        char recordName[96];
        if (!ReadName(namePtr, recordName, sizeof(recordName))) continue;
        if (strcmp(recordName, name) == 0) return true;
    }
    return false;
}

bool TryLaunchSelected() {
    if (g_sessionActive) return true;
    int index = g_selectedIndex;
    if (index < 0) {
        Log("gallery confirm: no selected gallery index captured yet");
        return false;
    }
    UnlockCountFn unlockCount = reinterpret_cast<UnlockCountFn>(kUnlockCount);
    DWORD count = unlockCount();
    if (count == 0 || count > 1024) {
        Log("gallery confirm: unlockablecinematic record count %lu looks wrong", (unsigned long)count);
        return false;
    }
    if (static_cast<DWORD>(index) >= count) {
        Log("gallery confirm: index %d outside record table (count %lu)", index, (unsigned long)count);
        return false;
    }
    UnlockRecordFn recordAt = reinterpret_cast<UnlockRecordFn>(kUnlockRecord);
    DWORD record = reinterpret_cast<DWORD>(recordAt(index));
    if (!Readable(record, 0x10)) {
        Log("gallery confirm: record %d unavailable", index);
        return false;
    }
    DWORD namePtr = 0;
    ReadDword(record + 0x14, &namePtr);
    char name[96];
    if (!ReadName(namePtr, name, sizeof(name))) {
        Log("gallery confirm: record %d has no usable name pointer (0x%08lx)", index, (unsigned long)namePtr);
        return false;
    }
    const char *scene = (static_cast<DWORD>(index) < 46) ? kSceneNames[index] : "";
    if (!scene || !scene[0]) {
        Log("gallery confirm: item %d '%s' has no cutscene stream (missing beta stream) - warning left", index, name);
        return false;
    }
    size_t sceneLen = strlen(scene);
    if (sceneLen + 1 > kSceneLen) {
        Log("gallery confirm: scene name '%s' too long", scene);
        return false;
    }
    strncpy(g_launchScene, scene, sizeof(g_launchScene) - 1);
    g_launchScene[sizeof(g_launchScene) - 1] = 0;
    strncpy(g_streamName, name, sizeof(g_streamName) - 1);
    g_streamName[sizeof(g_streamName) - 1] = 0;
    bool snapshot = SnapshotFileValid(name);
    BackupSessionArenas();
    ClearAutosaveCountdown();
    if (!snapshot) {
        if (!Holds(kSceneSite, kSceneOrig, kSceneLen)) {
            Log("gallery confirm: scene string site differs - nothing started");
            return false;
        }
        if (!Holds(kMovieSite, kMovieOrig, sizeof(kMovieOrig))) {
            Log("gallery confirm: movie start site differs - nothing started");
            return false;
        }
        g_sceneBackupLen = sceneLen + 1;
        memcpy(g_sceneBackup, reinterpret_cast<const void *>(kSceneSite), g_sceneBackupLen);
        if (!WriteBytes(kSceneSite, scene, g_sceneBackupLen)) {
            Log("gallery confirm: could not write scene string");
            g_sceneBackupLen = 0;
            return false;
        }
        g_sceneSaved = true;
        if (!WriteBytes(kMovieSite, kMovieStub, sizeof(kMovieStub))) {
            RestoreSceneLiteral();
            Log("gallery confirm: could not patch movie start site");
            return false;
        }
        g_moviePatched = true;
        if (!WriteByte(kMovieFlag, 1) || !WriteByte(kActionByte, 4) || !WriteByte(kSpecialLoadByte, 0)) {
            RestoreMovieLoop();
            RestoreSceneLiteral();
            Log("gallery confirm: could not set front-end action state");
            return false;
        }
    } else {
        // Stop the front-end movie loop (0x4a12b0) so the main loop can dispatch the new main state.
        // Patch its entry too: the caller can enter another movie loop after the current one returns.
        if (!Holds(kMovieSite, kMovieOrig, sizeof(kMovieOrig))) {
            Log("gallery confirm: movie start site differs - nothing started");
            return false;
        }
        if (!WriteBytes(kMovieSite, kMovieStub, sizeof(kMovieStub))) {
            Log("gallery confirm: could not patch movie start site");
            return false;
        }
        g_moviePatched = true;
        if (!WriteByte(kMovieFlag, 1) || !WriteByte(kActionByte, 4) || !WriteByte(kSpecialLoadByte, 0)) {
            RestoreMovieLoop();
            Log("gallery confirm: could not set front-end action state");
            return false;
        }
    }
    g_handle = 0;
    g_streamPtr = 0;
    g_streamCreated = false;
    g_streamCreateFailed = false;
    g_cutsceneActive = false;
    g_otherCutsceneSeen = false;
    g_sceneCineSuppressed = false;
    InterlockedExchange(&g_allowStreamCreate, 0);
    InterlockedExchange(&g_allowOwnPlay, 0);
    InterlockedExchange(&g_nativeStart, snapshot ? 0 : 1);
    g_nativeCalled = false;
    g_nativeCreateSeen = false;
    g_nativeReq = 0;
    g_nativeStartTick = 0;
    g_nativeWaitLogged = false;
    InterlockedExchange(&g_cellOverride, 0);
    g_preloadSpawnValid = false;
    g_preloadTick = 0;
    g_streamLostTick = 0;
    InterlockedExchange(&g_capturePending, 0);
    g_captureName[0] = 0;
    InterlockedExchange(&g_activated, 0);
    InterlockedExchange(&g_redirectDone, 0);
    InterlockedExchange(&g_transitionPending, 0);
    InterlockedExchange(&g_actionArmed, snapshot ? 0 : 1);
    InterlockedExchange(&g_musicBlocked, 1);
    g_hideStartTick = 0;
    InterlockedExchange(&g_hideSkips, 0);
    g_otherBranchLogged = false;
    g_lastState = -1;
    g_lastArmed = -1;
    InterlockedExchange(&g_hideGameplay, 1);
    g_snapshotPendingLaunch = snapshot;
    InterlockedExchange(&g_sessionActive, 1);
    Log("gallery confirm: item %d '%s' scene '%s' - %s", index, name, scene,
        snapshot ? "snapshot found, restoring saved scene state" : "starting fresh cutscene path");
    return true;
}

void HandleGalleryConfirm(DWORD funcEntry) {
    if (!g_sessionActive) {
        if (!TryLaunchSelected()) return; // leave the stock warning in place
    }
    OverwriteWithReturn(funcEntry);
}

void __cdecl OnUnlockableF0(void *object) {
    if (!g_enabled || !object) return;
    DWORD index = 0;
    if (ReadDword(reinterpret_cast<DWORD>(object), &index) && index < 4096)
        g_selectedIndex = static_cast<int>(index);
}

void __cdecl OnCallFunction(DWORD arg1, DWORD funcEntry) {
    (void)arg1;
    if (!g_enabled || !funcEntry) return;
    if (g_fakeBase && funcEntry == g_fakeBase + 140 && arg1 && Readable(arg1, 16)) {
        DWORD inst = 0;
        if (ReadDword(arg1 + 12, &inst) && inst) {
            g_s7Inst = inst;
            FixRadialWidgetOwners(inst);
        }
    }
    if (InterlockedCompareExchange(&g_busy, 1, 0) != 0) return;
    CallCacheEntry &ce = g_callCache[((funcEntry >> 2) * 2654435761u >> 21) & 2047];
    DWORD proto = 0;
    BYTE kind = 0;
    bool ok = false;
    if (ce.funcEntry == funcEntry && FastReadDword(funcEntry, &proto) && proto == ce.proto) {
        ok = true;
        kind = ce.kind;
    } else {
        DWORD p = 0;
        if (ReadDword(funcEntry, &p) && Readable(p, 8)) {
            WORD scriptId = 0, vtIndex = 0;
            if (ReadWord(p, &scriptId) && ReadWord(p + 6, &vtIndex)) {
                (void)scriptId;
                ok = true;
                if ((vtIndex == kScript7F8Vt || vtIndex == kScript7F27Vt ||
                     vtIndex == kScript7F29Vt || vtIndex == kScript7F43Vt) &&
                    IsScript7MenuFunc(funcEntry, vtIndex)) {
                    EnsureScript7MenuPatched(funcEntry, vtIndex);
                    kind = 3;
                } else if (vtIndex == kScript116F13Vt && IsScript116F13(funcEntry)) {
                    kind = 2;
                } else if (vtIndex == kCinematicPlayVt && IsPlayCinematicFunc(funcEntry)) {
                    kind = 4;
                }
                ce.funcEntry = funcEntry;
                ce.proto = p;
                ce.kind = kind;
            }
        }
    }
    if (ok && kind == 2) HandleGalleryConfirm(funcEntry);
    if (ok && kind == 4 && g_sessionActive && !g_allowOwnPlay) {
        DWORD code = 0, w0 = 0;
        if (ReadDword(funcEntry + 0x18, &code) && Readable(code, 4) && ReadDword(code, &w0) &&
            w0 != kReturnWord) {
            DWORD ret = kReturnWord;
            if (WriteBytes(code, &ret, sizeof(ret)) && !g_sceneCineSuppressed) {
                g_sceneCineSuppressed = true;
                Log("play: scene PlayCinematic suppressed - gallery stream keeps playing");
            }
        }
    }
    InterlockedExchange(&g_busy, 0);
}

void __cdecl OnAction8Forced() {
    InterlockedExchange(&g_actionArmed, 0);
    Log("play: forced front-end action 8 (new game path)");
}

const SceneCine *FindSceneCine(const char *name) {
    if (!name || !name[0]) return nullptr;
    for (size_t i = 0; i < sizeof(kSceneCines) / sizeof(kSceneCines[0]); ++i) {
        if (strcmp(kSceneCines[i].stream, name) == 0) return &kSceneCines[i];
    }
    return nullptr;
}

// Fresh path: start the selected stream through the scene's own placed Cinematic_Object instance.
// Returns 1 when our PlayCinematic call was issued, 0 while the scene object is not ready yet, -1 when this
// entry has no usable scene object (the caller then falls back to the direct stream create).
int TrySceneCutsceneStart() {
    const SceneCine *sc = FindSceneCine(g_streamName);
    if (!sc) {
        Log("play: no scene cutscene object mapped for '%s' - using direct stream create", g_streamName);
        return -1;
    }
    DWORD now = GetTickCount();
    if (!g_nativeStartTick) {
        g_nativeStartTick = now;
        Log("play: starting '%s' through scene cutscene object (scene '%s' unit %d index %d script %d intro %d)",
            g_streamName, sc->scene, sc->unit, sc->index, sc->scriptId, sc->introUid);
    }
    bool timeout = (now - g_nativeStartTick) > 4000;
    InstanceFindFn findInstance = reinterpret_cast<InstanceFindFn>(kInstanceFind);
    DWORD inst = findInstance(static_cast<DWORD>(sc->introUid));
    if (!inst) {
        if (!g_nativeWaitLogged) {
            g_nativeWaitLogged = true;
            Log("play: cutscene object instance uid %d not loaded yet - waiting", sc->introUid);
        }
        if (timeout) {
            Log("play: cutscene object instance uid %d not found (timeout)", sc->introUid);
            return -1;
        }
        return 0;
    }
    DWORD scriptObj = 0, cdata = 0;
    if (!ReadDword(inst + 0x60, &scriptObj) || !scriptObj ||
        !ReadDword(scriptObj + 0xc, &cdata) || !cdata) {
        if (!g_nativeWaitLogged) {
            g_nativeWaitLogged = true;
            Log("play: cutscene object instance 0x%08lx has no script object/data yet - waiting",
                (unsigned long)inst);
        }
        if (timeout) {
            Log("play: cutscene object instance 0x%08lx has no script object/data (timeout)",
                (unsigned long)inst);
            return -1;
        }
        return 0;
    }
    DWORD req = 0;
    if (!ReadDword(cdata + 4, &req) || !req) {
        if (!g_nativeWaitLogged) {
            g_nativeWaitLogged = true;
            Log("play: cutscene object instance 0x%08lx native cinematic member not ready yet - waiting",
                (unsigned long)inst);
        }
        if (timeout) {
            Log("play: cutscene object instance 0x%08lx native cinematic member not ready (timeout)",
                (unsigned long)inst);
            return -1;
        }
        return 0;
    }
    DWORD reqIndex = 0;
    WORD reqUnit = 0;
    if (!ReadDword(req, &reqIndex) || !ReadWord(req + 8, &reqUnit)) {
        Log("play: cutscene object request 0x%08lx unreadable", (unsigned long)req);
        return -1;
    }
    if (static_cast<int>(reqIndex) != sc->index || static_cast<int>(reqUnit) != sc->unit) {
        Log("play: cutscene object request mismatch (index %lu unit %u, expected %d/%d) - not used",
            (unsigned long)reqIndex, (unsigned)reqUnit, sc->index, sc->unit);
        return -1;
    }
    BYTE stateByte = 0;
    if (Readable(cdata, 1)) stateByte = *reinterpret_cast<const volatile BYTE *>(cdata);
    if (stateByte != 0) {
        Log("play: cutscene object instance 0x%08lx state byte is %u (expected 0) - not used",
            (unsigned long)inst, (unsigned)stateByte);
        return -1;
    }
    // ScriptObject + 0x08 -> class, class + 0x08 -> type data (root layout), type + 0x44 -> vtable of VTE
    // pointers indexed by vtIndex; VTE = {u32 variant count, Function* variants[]}.
    DWORD cls = 0, type = 0, vtable = 0;
    if (!ReadDword(scriptObj + 8, &cls) || !cls || !ReadDword(cls + 8, &type) || !type) {
        Log("play: cutscene object script 0x%08lx has no class/type data", (unsigned long)scriptObj);
        return -1;
    }
    WORD vtableSize = 0;
    if (!ReadWord(type + 0x3c, &vtableSize) || kCinePlayVt >= vtableSize ||
        !ReadDword(type + 0x44, &vtable) || !vtable) {
        Log("play: cutscene object script type 0x%08lx has no usable vtable (size %u, table 0x%08lx)",
            (unsigned long)type, (unsigned)vtableSize, (unsigned long)vtable);
        return -1;
    }
    DWORD vte = 0;
    if (!ReadDword(vtable + static_cast<DWORD>(kCinePlayVt) * 4, &vte) || !vte) {
        Log("play: cutscene object vtable slot %u is empty", (unsigned)kCinePlayVt);
        return -1;
    }
    DWORD variants = 0, entry = 0;
    if (!ReadDword(vte, &variants) || variants == 0 || variants > 64) {
        Log("play: cutscene object vtable entry 0x%08lx has bad variant count %lu",
            (unsigned long)vte, (unsigned long)variants);
        return -1;
    }
    DWORD variant = (stateByte < variants) ? stateByte : 0;
    if (!ReadDword(vte + 4 + variant * 4, &entry) || !entry) {
        Log("play: cutscene object PlayCinematic entry missing (vte=0x%08lx variant=%lu)",
            (unsigned long)vte, (unsigned long)variant);
        return -1;
    }
    if (!IsPlayCinematicFunc(entry)) {
        Log("play: cutscene object vtable slot %u entry 0x%08lx is not PlayCinematic - not called",
            (unsigned)kCinePlayVt, (unsigned long)entry);
        return -1;
    }
    DWORD code = 0, w0 = 0;
    if (!ReadDword(entry + 0x18, &code) || !Readable(code, 4) || !ReadDword(code, &w0)) {
        Log("play: PlayCinematic entry 0x%08lx has no readable code", (unsigned long)entry);
        return -1;
    }
    bool restored = false;
    if (w0 == kReturnWord) {
        // A room trigger already made PlayCinematic a return during this session; re-enable it only for our call.
        DWORD zero = 0;
        if (!WriteBytes(code, &zero, sizeof(zero))) {
            Log("play: could not restore PlayCinematic first word for the scene object call");
            return -1;
        }
        restored = true;
    } else if (w0 != 0) {
        Log("play: PlayCinematic first word is 0x%08lx (unexpected) - not called", (unsigned long)w0);
        return -1;
    }
    g_nativeReq = req;
    g_nativeCalled = true;
    InterlockedExchange(&g_allowOwnPlay, 1);
    ScriptCallFn scriptCall = reinterpret_cast<ScriptCallFn>(kScriptCall);
    Log("play: calling scene object PlayCinematic (instance 0x%08lx script 0x%08lx entry 0x%08lx restored=%d)",
        (unsigned long)inst, (unsigned long)scriptObj, (unsigned long)entry, restored ? 1 : 0);
    scriptCall(reinterpret_cast<void *>(scriptObj), entry, 0, 0, 0);
    InterlockedExchange(&g_allowOwnPlay, 0);
    // Keep the scene's own room entry triggers from calling PlayCinematic over our started cutscene.
    DWORD ret = kReturnWord;
    if (WriteBytes(code, &ret, sizeof(ret))) g_sceneCineSuppressed = true;
    BYTE after = stateByte;
    if (Readable(cdata, 1)) after = *reinterpret_cast<const volatile BYTE *>(cdata);
    Log("play: scene object PlayCinematic returned - state %u -> %u", (unsigned)stateByte, (unsigned)after);
    if (after == stateByte) {
        Log("play: scene object PlayCinematic did not start (already played?) - falling back to direct stream create");
        return -1;
    }
    g_streamCreated = true;
    Log("play: waiting for engine stream create by the scene cutscene object");
    return 1;
}

void StartStreamIfLoaded() {
    if (g_streamCreated || !g_streamName[0] || g_streamCreateFailed) return;
    DWORD ms = 0, curLevel = 0, curUnit = 0xffffffff, player = 0;
    ReadDword(kMainState, &ms);
    ReadDword(kCurLevel, &curLevel);
    ReadDword(kCurUnit, &curUnit);
    ReadDword(kPlayer, &player);
    if (!(ms == 1 && curLevel && static_cast<LONG>(curUnit) >= 0 && player)) return;
    const StartPos *sp = nullptr;
    for (size_t i = 0; i < sizeof(kStartPos) / sizeof(kStartPos[0]); ++i) {
        if (strcmp(kStartPos[i].name, g_streamName) == 0) { sp = &kStartPos[i]; break; }
    }
    if (sp) {
        if (!g_preloadTick) {
            g_preloadTick = GetTickCount();
            DWORD originBits[3] = {0, 0, 0};
            if (Readable(curLevel + 0x80, 12)) {
                ReadDword(curLevel + 0x80, &originBits[0]);
                ReadDword(curLevel + 0x84, &originBits[1]);
                ReadDword(curLevel + 0x88, &originBits[2]);
            }
            float origin[3];
            memcpy(origin, originBits, sizeof(origin));
            g_cellOverridePos[0] = sp->x - origin[0];
            g_cellOverridePos[1] = sp->y - origin[1];
            g_cellOverridePos[2] = sp->z - origin[2];
            g_cellOverridePos[3] = 0.0f;
            if (Readable(player + 0x20, 12)) {
                memcpy(g_preloadSpawn, reinterpret_cast<const void *>(player + 0x20), sizeof(g_preloadSpawn));
                g_preloadSpawnValid = true;
            }
            InterlockedExchange(&g_cellOverride, 1);
            Log("play: pre-streaming '%s' cell at %.1f,%.1f,%.1f (player stays at spawn)",
                g_streamName, g_cellOverridePos[0], g_cellOverridePos[1], g_cellOverridePos[2]);
        }
        if (GetTickCount() - g_preloadTick < 2500) return;
    }
    if (g_nativeStart) {
        int nativeResult = TrySceneCutsceneStart();
        if (nativeResult > 0) return;   // our scene object call is issued; the engine creates the stream
        if (nativeResult == 0) return;  // scene object instance still loading - retry next frame
        InterlockedExchange(&g_nativeStart, 0);
        Log("play: scene cutscene object start unavailable - falling back to direct stream create");
    }
    g_streamCreated = true;
    StreamCreateFn streamCreate = reinterpret_cast<StreamCreateFn>(kStreamCreate);
    StreamOfFn streamOf = reinterpret_cast<StreamOfFn>(kStreamOf);
    InterlockedExchange(&g_allowStreamCreate, 1);
    DWORD handle = streamCreate(g_streamName, 0);
    InterlockedExchange(&g_allowStreamCreate, 0);
    DWORD stream = handle ? streamOf(handle) : 0;
    if (!handle || !stream) {
        g_streamCreateFailed = true;
        Log("play: could not create cutscene stream '%s' (handle=0x%lx stream=0x%08lx)",
            g_streamName, (unsigned long)handle, (unsigned long)stream);
        return;
    }
    g_handle = handle;
    g_streamPtr = stream;
    Log("play: loading finished (state=%lu level=0x%08lx unit=%ld player=0x%08lx) -> create '%s' handle=0x%lx stream=0x%08lx",
        (unsigned long)ms, (unsigned long)curLevel, (long)curUnit, (unsigned long)player,
        g_streamName, (unsigned long)handle, (unsigned long)stream);
}

void ActivateStreamIfReady() {
    if (g_activated || !g_handle || !g_streamPtr) return;
    SlotFindFn slotFind = reinterpret_cast<SlotFindFn>(kSlotFind);
    DWORD slot = slotFind(g_handle);
    DWORD slotStream = 0;
    if (!slot) {
        g_handle = 0;
        g_streamPtr = 0;
        g_streamLostTick = GetTickCount();
        return;
    }
    ReadDword(slot + 0x10, &slotStream);
    if (slotStream != g_streamPtr) {
        g_handle = 0;
        g_streamPtr = 0;
        g_streamLostTick = GetTickCount();
        return;
    }
    DWORD state = 0, cine = 0, audio = 0, acnt = 0, aptr = 0, tc = 0;
    ReadDword(g_streamPtr + 0x18, &state);
    if (state < 2) return;
    ReadDword(g_streamPtr + 0x77c, &cine);
    if (!cine) return;
    CineReadyFn readyFn = reinterpret_cast<CineReadyFn>(kCineReady);
    if (!readyFn(reinterpret_cast<void *>(cine))) return;
    ReadDword(g_streamPtr + 0x778, &audio);
    if (!audio) return;
    ReadDword(audio + 0x18, &acnt);
    ReadDword(audio + 0x14, &aptr);
    if (acnt == 0 || acnt > 64 || aptr == 0) return;
    ReadDword(aptr + 0x0c, &tc);
    if (tc == 0) return;
    DWORD gc = 0;
    ReadDword(kGlobalCine, &gc);
    InterlockedExchange(&g_activated, 1);
    InterlockedExchange(&g_redirectDone, 1);
    StreamActivateFn streamActivate = reinterpret_cast<StreamActivateFn>(kStreamActivate);
    Log("play: activating stream handle=0x%lx stream=0x%08lx cine=0x%08lx globalCine=0x%08lx state=%lu (waiting for state 4 + cine armed)",
        (unsigned long)g_handle, (unsigned long)g_streamPtr, (unsigned long)cine, (unsigned long)gc,
        (unsigned long)state);
    streamActivate(g_handle);
}

void RequestFrontEnd(const char *why) {
    Log("play: %s - returning to front-end", why);
    CloseStream();
    typedef void (__cdecl *TransitionFn)(DWORD doneType);
    TransitionFn request = reinterpret_cast<TransitionFn>(kRequestTransition);
    request(2);
    InterlockedExchange(&g_transitionPending, 1);
}

void CaptureSnapshot(const char *name) {
    DWORD live = 0, snap = 0;
    if (!ReadDword(kSaveArenaLivePtr, &live) || !ReadDword(kSaveArenaSnapPtr, &snap) ||
        !Readable(live, kSaveArenaTotal) || !Readable(snap, kSaveArenaTotal)) {
        Log("capture: save arenas unavailable (live=0x%08lx snap=0x%08lx)", (unsigned long)live, (unsigned long)snap);
        return;
    }
    if (!EnsureArenaBackups()) {
        Log("capture: could not allocate arena backups");
        return;
    }
    memcpy(g_arenaBakLive, reinterpret_cast<const void *>(live), kSaveArenaTotal);
    memcpy(g_arenaBakSnap, reinterpret_cast<const void *>(snap), kSaveArenaTotal);
    DWORD bakMisc = 0;
    ReadDword(kSaveArenaMisc, &bakMisc);

    SaveGameFn saveGame = reinterpret_cast<SaveGameFn>(kSaveGame);
    saveGame(0);

    DWORD trailer = 0;
    ReadDword(snap + kSaveArenaSize, &trailer);
    if (trailer != 0xdeadbeef) {
        Log("capture: snapshot trailer is 0x%08lx (expected 0xdeadbeef) - not saved", (unsigned long)trailer);
    } else if (!EnsureStateDir()) {
        Log("capture: could not create state directory '%s'", g_stateDir);
    } else {
        char path[MAX_PATH];
        if (!BuildStatePath(name, path, sizeof(path))) {
            Log("capture: bad state path for '%s'", name);
        } else {
            FILE *f = fopen(path, "wb");
            DWORD size = kSaveArenaTotal, flags = 0;
            bool ok = false;
            if (f) {
                ok = fwrite(kSaveStateMagic, 1, sizeof(kSaveStateMagic), f) == sizeof(kSaveStateMagic) &&
                     fwrite(&size, sizeof(size), 1, f) == 1 &&
                     fwrite(&flags, sizeof(flags), 1, f) == 1 &&
                     fwrite(reinterpret_cast<const void *>(snap), 1, kSaveArenaTotal, f) == kSaveArenaTotal;
                fclose(f);
            }
            if (ok) Log("capture: snapshot for '%s' saved (%lu-byte arena)", name, (unsigned long)kSaveArenaTotal);
            else Log("capture: could not write snapshot file '%s'", path);
        }
    }
    // Always restore both arenas: SAVE_SaveGame updated live data and copied it over the checkpoint snapshot.
    memcpy(reinterpret_cast<void *>(live), g_arenaBakLive, kSaveArenaTotal);
    memcpy(reinterpret_cast<void *>(snap), g_arenaBakSnap, kSaveArenaTotal);
    if (Readable(kSaveArenaMisc, sizeof(DWORD)))
        *reinterpret_cast<volatile DWORD *>(kSaveArenaMisc) = bakMisc;
    Log("capture: live/snapshot arenas restored after saving '%s'", name);
}

void ProcessCapture() {
    if (!g_capturePending) return;
    DWORD ms = 0, gc = 0;
    ReadDword(kMainState, &ms);
    ReadDword(kGlobalCine, &gc);
    if (ms != 1) {
        if (g_captureAtEnd ? (g_captureEndTick != 0) : (GetTickCount() - g_captureTick > 5000)) {
            Log("capture: gave up on '%s' (state=%lu globalCine=0x%08lx)", g_captureName, (unsigned long)ms, (unsigned long)gc);
            InterlockedExchange(&g_capturePending, 0);
            g_captureName[0] = 0;
        }
        return;
    }
    if (g_captureAtEnd) {
        // 040_med_ruin: the tomb gate's persistent open state (unit sticky bool, terrain group) is written by
        // the cutscene's end handler, so snapshot after the cutscene has ended and settled.
        if (gc != 0) {
            g_captureSeenCine = true;
            g_captureEndTick = 0;
            return;
        }
        if (!g_captureSeenCine) {
            if (GetTickCount() - g_captureTick > 5000) {
                Log("capture: gave up on '%s' (cutscene never became active)", g_captureName);
                InterlockedExchange(&g_capturePending, 0);
                g_captureName[0] = 0;
            }
            return;
        }
        DWORD now = GetTickCount();
        if (g_captureEndTick == 0) {
            g_captureEndTick = now;
            return;
        }
        if (now - g_captureEndTick < 1500) return;
    } else {
        if (gc == 0) {
            if (GetTickCount() - g_captureTick > 5000) {
                Log("capture: gave up on '%s' (state=%lu globalCine=0x%08lx)", g_captureName, (unsigned long)ms, (unsigned long)gc);
                InterlockedExchange(&g_capturePending, 0);
                g_captureName[0] = 0;
            }
            return;
        }
    }
    char name[96];
    strncpy(name, g_captureName, sizeof(name) - 1);
    name[sizeof(name) - 1] = 0;
    InterlockedExchange(&g_capturePending, 0);
    g_captureName[0] = 0;
    CaptureSnapshot(name);
}

DWORD __cdecl OnStreamCreate(const char *name, DWORD caller) {
    if (!g_enabled || !name) return 1;
    if (g_sessionActive) {
        if (g_allowStreamCreate) return 1;
        char diagName[96];
        bool named = ReadName(reinterpret_cast<DWORD>(name), diagName, sizeof(diagName));
        if (g_nativeStart && !g_nativeCreateSeen && named && strcmp(diagName, g_streamName) == 0) {
            g_nativeCreateSeen = true;
            Log("play: scene cutscene object stream create '%s' allowed (caller=0x%08lx)",
                diagName, (unsigned long)caller);
            return 1;
        }
        if (named)
            Log("play: blocked room cutscene stream create '%s' caller=0x%08lx while gallery stream is active",
                diagName, (unsigned long)caller);
        return 0;
    }
    DWORD ms = 0;
    ReadDword(kMainState, &ms);
    if (ms != 1) return 1;
    char tmp[96];
    if (!ReadName(reinterpret_cast<DWORD>(name), tmp, sizeof(tmp))) return 1;
    if (!IsGalleryStreamName(tmp)) return 1;
    if (g_capturePending && strcmp(g_captureName, tmp) == 0) return 1;
    strncpy(g_captureName, tmp, sizeof(g_captureName) - 1);
    g_captureName[sizeof(g_captureName) - 1] = 0;
    g_captureTick = GetTickCount();
    g_captureAtEnd = strcmp(tmp, "040_med_ruin") == 0;
    g_captureSeenCine = false;
    g_captureEndTick = 0;
    InterlockedExchange(&g_capturePending, 1);
    Log("capture: story cutscene stream '%s' started - scene snapshot pending%s", tmp,
        g_captureAtEnd ? " (after cutscene end)" : "");
    return 1;
}

void LaunchFromSnapshot() {
    g_snapshotPendingLaunch = false;
    char path[MAX_PATH];
    if (!BuildStatePath(g_streamName, path, sizeof(path))) {
        Log("play: bad snapshot path for '%s'", g_streamName);
        CleanupSession("snapshot path failed");
        return;
    }
    DWORD live = 0, snap = 0;
    if (!ReadDword(kSaveArenaLivePtr, &live) || !ReadDword(kSaveArenaSnapPtr, &snap) ||
        !Readable(live, kSaveArenaTotal) || !Readable(snap, kSaveArenaTotal) || !EnsureArenaBackups()) {
        Log("play: save arenas unavailable for snapshot restore");
        CleanupSession("snapshot arenas failed");
        return;
    }
    BackupSessionArenas();

    FILE *f = fopen(path, "rb");
    if (!f) {
        Log("play: could not open snapshot '%s'", path);
        CleanupSession("snapshot open failed");
        return;
    }
    char magic[8];
    DWORD size = 0, flags = 0;
    bool ok = fread(magic, 1, sizeof(magic), f) == sizeof(magic) &&
              fread(&size, sizeof(size), 1, f) == 1 &&
              fread(&flags, sizeof(flags), 1, f) == 1 &&
              memcmp(magic, kSaveStateMagic, sizeof(magic)) == 0 && size == kSaveArenaTotal &&
              fread(reinterpret_cast<void *>(snap), 1, kSaveArenaTotal, f) == kSaveArenaTotal;
    fclose(f);
    DWORD trailer = 0;
    if (ok) ReadDword(snap + kSaveArenaSize, &trailer);
    if (!ok || trailer != 0xdeadbeef) {
        if (ok) Log("play: snapshot trailer is 0x%08lx - not restoring", (unsigned long)trailer);
        else Log("play: snapshot file '%s' is invalid", path);
        memcpy(reinterpret_cast<void *>(live), g_arenaBakLive, kSaveArenaTotal);
        memcpy(reinterpret_cast<void *>(snap), g_arenaBakSnap, kSaveArenaTotal);
        CleanupSession("snapshot invalid");
        return;
    }

    SaveRestoreGameFn restoreGame = reinterpret_cast<SaveRestoreGameFn>(kSaveRestoreGame);
    BYTE restored = restoreGame(1);
    if (!restored) {
        Log("play: SAVE_RestoreGame refused the snapshot");
        memcpy(reinterpret_cast<void *>(live), g_arenaBakLive, kSaveArenaTotal);
        memcpy(reinterpret_cast<void *>(snap), g_arenaBakSnap, kSaveArenaTotal);
        CleanupSession("snapshot restore failed");
        return;
    }
    // Put the player's previous checkpoint snapshot back; the restored live arena holds our scene state.
    memcpy(reinterpret_cast<void *>(snap), g_arenaBakSnap, kSaveArenaTotal);

    DWORD gameBlock = 0;
    int chapter = 0;
    ReadDword(0x00c59264, &gameBlock);
    if (Readable(gameBlock + 0x1f2, 2))
        chapter = static_cast<short>(*reinterpret_cast<const WORD *>(gameBlock + 0x1f2));
    DWORD globalInfo = 0, chapterCount = 0;
    if (ReadDword(kGlobalInfo, &globalInfo)) ReadDword(globalInfo + 0x0c, &chapterCount);
    int useChapter = chapter;
    if (useChapter < 0 || static_cast<DWORD>(useChapter) >= chapterCount) {
        Log("play: snapshot chapter %d outside GlobalInfo count %lu - using chapter 0",
            chapter, (unsigned long)chapterCount);
        useChapter = 0;
    }
    StartLevelFromSaveFn startLevel = reinterpret_cast<StartLevelFromSaveFn>(kStartLevelFromSave);
    Log("play: snapshot restored (saved chapter %d, start chapter %d) - loading scene '%s' via save path",
        chapter, useChapter, g_launchScene);
    BYTE started = startLevel(useChapter, g_launchScene);
    DWORD ms1 = 0;
    ReadDword(kMainState, &ms1);
    Log("play: after save-path start state=%lu", (unsigned long)ms1);
    if (!started) {
        Log("play: save-path level start refused scene '%s'", g_launchScene);
        memcpy(reinterpret_cast<void *>(live), g_arenaBakLive, kSaveArenaTotal);
        CleanupSession("snapshot level start failed");
        return;
    }
    Log("play: snapshot level load requested for '%s'", g_launchScene);
}

void OnFrameTick(DWORD caller) {
    (void)caller;
    if (!g_sessionActive) {
        ProcessCapture();
        return;
    }
    ClearAutosaveCountdown();
    if (g_cellOverride && g_preloadSpawnValid) {
        DWORD player = 0;
        if (ReadDword(kPlayer, &player) && player && Readable(player + 0x20, 12)) {
            float cur[3];
            memcpy(cur, reinterpret_cast<const void *>(player + 0x20), sizeof(cur));
            float dx = cur[0] - g_preloadSpawn[0];
            float dy = cur[1] - g_preloadSpawn[1];
            float dz = cur[2] - g_preloadSpawn[2];
            if (dx * dx + dy * dy + dz * dz > 1000000.0f) {
                InterlockedExchange(&g_cellOverride, 0);
                Log("play: cutscene moved player (%.1f,%.1f,%.1f) - cell streaming returned to player position",
                    cur[0], cur[1], cur[2]);
            }
        }
    }
    DWORD ms = 0;
    ReadDword(kMainState, &ms);
    if (g_snapshotPendingLaunch) {
        if (ms == 10) {
            LaunchFromSnapshot();
            return;
        }
        g_snapshotPendingLaunch = false;
    }
    if (g_sceneSaved && ms != 10) RestoreSceneLiteral();
    if (ms == 10) {
        if (g_transitionPending) CleanupSession("returned to menu");
        return; // still in the front end before the launch action is served
    }
    if (g_hideGameplay) {
        const char *why = nullptr;
        if (!g_sessionActive || g_transitionPending) why = "session ending";
        else if (g_streamCreateFailed) why = "stream create failed";
        else if (ms == 1) {
            if (!g_hideStartTick) g_hideStartTick = GetTickCount();
            DWORD doneType = 0;
            ReadDword(0xe7f140, &doneType);
            if (doneType != 0 && !g_otherBranchLogged) {
                g_otherBranchLogged = true;
                Log("play: state 1 branch is 5dab40 (doneType byte=0x%lx) - render gate not on this path",
                    (unsigned long)(doneType & 0xff));
            }
            if (GetTickCount() - g_hideStartTick > 10000) why = "timeout";
        }
        if (why) {
            InterlockedExchange(&g_hideGameplay, 0);
            g_hideStartTick = 0;
            Log("play: gameplay render resumed (%s)", why);
        }
    }
    if (g_transitionPending) return;

    if (g_nativeStart && !g_handle && g_nativeReq) {
        DWORD newHandle = 0;
        if (ReadDword(g_nativeReq + 4, &newHandle) && newHandle) {
            StreamOfFn streamOf = reinterpret_cast<StreamOfFn>(kStreamOf);
            DWORD stream = streamOf(newHandle);
            if (stream) {
                g_handle = newHandle;
                g_streamPtr = stream;
                InterlockedExchange(&g_activated, 1);
                Log("play: scene cutscene object created stream handle=0x%lx stream=0x%08lx",
                    (unsigned long)g_handle, (unsigned long)g_streamPtr);
            }
        }
    }

    DWORD myCine = 0;
    if (g_handle && g_streamPtr) {
        SlotFindFn slotFind = reinterpret_cast<SlotFindFn>(kSlotFind);
        DWORD slot = slotFind(g_handle);
        DWORD slotStream = 0;
        if (!slot || !ReadDword(slot + 0x10, &slotStream) || slotStream != g_streamPtr) {
            Log("play: stream slot lost (handle=0x%lx stream=0x%08lx)",
                (unsigned long)g_handle, (unsigned long)g_streamPtr);
            g_handle = 0;
            g_streamPtr = 0;
            g_streamLostTick = GetTickCount();
        } else {
            ReadDword(slotStream + 0x77c, &myCine);
        }
    }
    if (g_streamPtr) {
        DWORD state = 0, armed = 0, c8 = 0;
        ReadDword(g_streamPtr + 0x18, &state);
        DWORD cine = 0;
        ReadDword(g_streamPtr + 0x77c, &cine);
        if (cine) {
            if (Readable(cine + 0xdd, 1)) armed = *reinterpret_cast<const volatile BYTE *>(cine + 0xdd);
            if (Readable(cine + 0xc8, 1)) c8 = *reinterpret_cast<const volatile BYTE *>(cine + 0xc8);
        }
        if ((int)state != g_lastState || (int)armed != g_lastArmed) {
            g_lastState = (int)state;
            g_lastArmed = (int)armed;
            Log("play: stream state=%lu cine=0x%08lx armed=%lu c8=%lu activated=%ld hidden_frames=%ld",
                (unsigned long)state, (unsigned long)cine, (unsigned long)armed, (unsigned long)c8,
                (long)g_activated, (long)g_hideSkips);
        }
        if (g_hideGameplay && g_activated && (state == 4 || state == 5 || state == 6) && armed) {
            InterlockedExchange(&g_hideGameplay, 0);
            g_hideStartTick = 0;
            Log("play: cutscene playing (state=%lu, cine armed) - render resumed after %ld hidden frame(s)",
                (unsigned long)state, (long)g_hideSkips);
        }
    }

    DWORD gc = 0;
    ReadDword(kGlobalCine, &gc);
    if (gc != 0) {
        g_cutsceneActive = true;
        if (myCine == 0 || gc != myCine) {
            if (!g_otherCutsceneSeen)
                Log("play: scene cutscene active (cine=0x%08lx)", (unsigned long)gc);
            g_otherCutsceneSeen = true;
            if (g_hideGameplay) {
                InterlockedExchange(&g_hideGameplay, 0);
                g_hideStartTick = 0;
                Log("play: gameplay render resumed (scene cutscene active)");
            }
        }
    } else if (g_cutsceneActive) {
        if (g_activated || g_otherCutsceneSeen) {
            RequestFrontEnd("cutscene finished (globalCine=0)");
            return;
        }
        g_cutsceneActive = false; // pending stream was stopped before activation
    }

    if (!g_streamCreated) StartStreamIfLoaded();
    if (!g_nativeStart && !g_activated && g_handle) ActivateStreamIfReady();
    else if (g_streamCreated && !g_handle && !g_cutsceneActive) {
        DWORD now = GetTickCount();
        if (!g_streamLostTick) g_streamLostTick = now;
        else if (now - g_streamLostTick > 5000) RequestFrontEnd("cutscene stream lost");
    }
}

void OnDoneTypeRedirect() {
    Log("play: cutscene ended (transition directed to front-end, doneType 2)");
    BYTE special = 0;
    if (Readable(kSpecialLoadByte, 1)) {
        special = *reinterpret_cast<const volatile BYTE *>(kSpecialLoadByte);
        if (special) {
            WriteByte(kSpecialLoadByte, 0);
            Log("play: cleared special loading-screen byte 0xfae8db (skipped l1_seatop Present screen)");
        }
    }
    InterlockedExchange(&g_redirectDone, 0);
    InterlockedExchange(&g_transitionPending, 1);
    CloseStream();
}

// ------------------------------------------------------------------ hooks

__declspec(naked) void F0Stub() {
    __asm {
        pushad
        pushfd
        push ecx
        call OnUnlockableF0
        add esp, 4
        popfd
        popad
        mov eax, 0x00778aa0
        call eax
        mov ecx, dword ptr [esp + 0x10]
        mov byte ptr [ecx], al
        ret
    }
}

__declspec(naked) void CallFunctionStub() {
    __asm {
        pushad
        pushfd
        push dword ptr [esp + 44]
        push dword ptr [esp + 44]
        call OnCallFunction
        add esp, 8
        popfd
        popad
        jmp dword ptr [g_callTramp]
    }
}

__declspec(naked) void CallLeaveStub() {
    __asm {
        pushad
        pushfd
        push dword ptr [esp + 44]
        push dword ptr [esp + 44]
        call OnCallFunction
        add esp, 8
        popfd
        popad
        jmp dword ptr [g_callLeaveTramp]
    }
}

__declspec(naked) void ScriptCallStub() {
    __asm {
        pushad
        pushfd
        push dword ptr [esp + 40]
        push 0
        call OnCallFunction
        add esp, 8
        popfd
        popad
        jmp dword ptr [g_scriptCallTramp]
    }
}

__declspec(naked) void Action8Stub() {
    __asm {
        cmp dword ptr [g_actionArmed], 0
        je normal_action
        pushad
        pushfd
        call OnAction8Forced
        popfd
        popad
        mov ecx, 8
        mov eax, 0x005dae70
        jmp eax
    normal_action:
        mov eax, 0x00fae8da
        movzx ecx, byte ptr [eax]
        mov eax, 0x005dae70
        jmp eax
    }
}

__declspec(naked) void FrameTickStub() {
    __asm {
        cmp dword ptr [g_sessionActive], 0
        jne do_tick
        cmp dword ptr [g_capturePending], 0
        je tick_pass
    do_tick:
        pushad
        pushfd
        push dword ptr [esp + 36]
        call OnFrameTick
        add esp, 4
        popfd
        popad
    tick_pass:
        fld dword ptr [esp + 4]
        push ecx
        mov eax, 0x0047afd5
        jmp eax
    }
}

__declspec(naked) void StreamCreateStub() {
    __asm {
        pushad
        pushfd
        push dword ptr [esp + 36]
        push dword ptr [esp + 44]
        call OnStreamCreate
        add esp, 8
        test eax, eax
        je block_create
        popfd
        popad
        jmp dword ptr [g_streamCreateTramp]
    block_create:
        popfd
        popad
        xor eax, eax
        ret
    }
}

__declspec(naked) void DoneTypeStub() {
    __asm {
        cmp dword ptr [g_redirectDone], 0
        je done_pass
        pushad
        pushfd
        call OnDoneTypeRedirect
        popfd
        popad
        mov dword ptr [esp + 4], 2
    done_pass:
        jmp dword ptr [g_doneTramp]
    }
}

__declspec(naked) void BlockMusicAStub() {
    __asm {
        cmp dword ptr [g_musicBlocked], 0
        je pass_music_a
        xor eax, eax
        ret
    pass_music_a:
        jmp dword ptr [g_musicATramp]
    }
}

__declspec(naked) void BlockMusicBStub() {
    __asm {
        cmp dword ptr [g_musicBlocked], 0
        je pass_music_b
        xor eax, eax
        ret
    pass_music_b:
        jmp dword ptr [g_musicBTramp]
    }
}

// While a gallery session is active the scene's own hazards are still live (for example l4_pool's goo volumes on
// a fresh load). Its kill-volumes put the player straight into DeathState; skip the DeathState frame handler (which
// starts the black fade and death cleanup) and block direct player damage / instant death while the gallery plays.
__declspec(naked) void DeathStateTickStub() {
    __asm {
        cmp dword ptr [g_sessionActive], 0
        je pass_death_tick
        ret 8
    pass_death_tick:
        jmp dword ptr [g_deathStateTickTramp]
    }
}

__declspec(naked) void DamageLpStub() {
    __asm {
        cmp dword ptr [g_sessionActive], 0
        je pass_damage
        ret
    pass_damage:
        jmp dword ptr [g_damageLpTramp]
    }
}

__declspec(naked) void InstantDeathStub() {
    __asm {
        cmp dword ptr [g_sessionActive], 0
        je pass_death
        ret
    pass_death:
        jmp dword ptr [g_instantDeathTramp]
    }
}

// Feeds the engine's cell streaming (0x5b8fc0(entry, pos)) the cutscene's opening cell position while the gallery
// preloads that cell's stream groups; the player itself stays at spawn so no room triggers fire. The override is
// released once the cutscene relocates the player (beyond 1000 units, well above the idle drift at spawn).
__declspec(naked) void CellSetStub() {
    __asm {
        pushad
        pushfd
        cmp dword ptr [g_cellOverride], 0
        je cell_pass
        mov eax, offset g_cellOverridePos
        mov dword ptr [esp + 44], eax
    cell_pass:
        popfd
        popad
        jmp dword ptr [g_cellSetTramp]
    }
}

// Replaces the call 0x5da1c0 at 0x5e000e inside the state 1 frame handler 0x5dffe0. While a gallery cutscene is
// still loading its stream, the render/UI-present call is skipped (the last presented loading-screen frame stays
// on screen); once the cutscene is activated the call runs normally. The pushed argument is cleaned by the
// original add esp,4 at 0x5e0018.
__declspec(naked) void RenderGateStub() {
    __asm {
        cmp dword ptr [g_hideGameplay], 0
        jne hide_render
        mov eax, 0x005da1c0
        call eax
        push 0x005e0013
        ret
    hide_render:
        inc dword ptr [g_hideSkips]
        mov eax, 0x005cebc0
        push 0
        call eax
        add esp, 4
        mov eax, 0x005c5a30
        push 1
        call eax
        add esp, 4
        push 0x005e0013
        ret
    }
}

struct GuardSite {
    DWORD va;
    const BYTE *bytes;
    size_t len;
    const char *name;
};

bool ValidateSites() {
    const GuardSite sites[] = {
        {kF0Site, kF0Bytes, sizeof(kF0Bytes), "unlockablecinematic f0"},
        {kCallSite, kCallBytes, sizeof(kCallBytes), "VM call helper"},
        {kCallLeaveSite, kCallLeaveBytes, sizeof(kCallLeaveBytes), "VM leave-loop call helper"},
        {kScriptCallSite, kScriptCallBytes, sizeof(kScriptCallBytes), "C++ script call helper"},
        {kAction8Site, kAction8Bytes, sizeof(kAction8Bytes), "front-end action dispatch"},
        {kFrameTickSite, kFrameTickBytes, sizeof(kFrameTickBytes), "frame tick"},
        {kStreamCreateSite, kStreamCreateBytes, sizeof(kStreamCreateBytes), "stream create"},
        {kDoneTypeSite, kDoneTypeBytes, sizeof(kDoneTypeBytes), "transition request"},
        {kMusicASite, kMusicBytes, sizeof(kMusicBytes), "music stream creator"},
        {kMusicBSite, kMusicBytes, sizeof(kMusicBytes), "ambience stream creator"},
        {kRenderCallSite, kRenderCallBytes, sizeof(kRenderCallBytes), "state 1 render call"},
        {kDeathStateTickSite, kDeathStateTickBytes, sizeof(kDeathStateTickBytes), "DeathState frame handler"},
        {kDamageLpSite, kDamageLpBytes, sizeof(kDamageLpBytes), "player LP damage"},
        {kInstantDeathSite, kInstantDeathBytes, sizeof(kInstantDeathBytes), "player instant death"},
        {kCellSetSite, kCellSetBytes, sizeof(kCellSetBytes), "cell streaming set"},
        {kMovieSite, kMovieOrig, sizeof(kMovieOrig), "movie start"},
        {kSceneSite, kSceneOrig, kSceneLen, "initial scene string"},
    };
    for (size_t i = 0; i < sizeof(sites) / sizeof(sites[0]); ++i) {
        if (!Holds(sites[i].va, sites[i].bytes, sites[i].len)) {
            Log("refused: bytes at 0x%08lx (%s) differ - nothing patched",
                (unsigned long)sites[i].va, sites[i].name);
            return false;
        }
    }
    return true;
}

void Install(HMODULE self) {
    char ini[MAX_PATH];
    DWORD n = GetModuleFileNameA(self, ini, MAX_PATH);
    if (n == 0 || n >= MAX_PATH - 4) return;
    char *dot = strrchr(ini, '.');
    if (!dot) return;
    strcpy(g_logPath, ini);
    strcpy(g_logPath + (dot - ini), ".log");
    strcpy(g_stateDir, g_logPath);
    char *stateDot = strrchr(g_stateDir, '.');
    if (stateDot) strcpy(stateDot, ".states");
    strcpy(dot, ".ini");
    g_enabled = GetPrivateProfileIntA("Cinematics", "Enabled", 0, ini) != 0;
    Log("TruCinematics %s - Enabled %d", kVersion, g_enabled ? 1 : 0);
    if (!g_enabled) {
        Log("disabled in the ini - nothing patched");
        return;
    }
    if (!ValidateSites()) return;
    bool ok = true;
    if (!HookJump(kF0Site, kF0Bytes, sizeof(kF0Bytes), reinterpret_cast<void *>(&F0Stub), &g_f0Tramp)) ok = false;
    if (!HookJump(kCallSite, kCallBytes, sizeof(kCallBytes), reinterpret_cast<void *>(&CallFunctionStub), &g_callTramp)) ok = false;
    if (!HookJump(kCallLeaveSite, kCallLeaveBytes, sizeof(kCallLeaveBytes), reinterpret_cast<void *>(&CallLeaveStub), &g_callLeaveTramp)) ok = false;
    if (!HookJump(kScriptCallSite, kScriptCallBytes, sizeof(kScriptCallBytes), reinterpret_cast<void *>(&ScriptCallStub), &g_scriptCallTramp)) ok = false;
    if (!HookJump(kAction8Site, kAction8Bytes, sizeof(kAction8Bytes), reinterpret_cast<void *>(&Action8Stub), &g_actionTramp)) ok = false;
    if (!HookJump(kFrameTickSite, kFrameTickBytes, sizeof(kFrameTickBytes), reinterpret_cast<void *>(&FrameTickStub), &g_frameTramp)) ok = false;
    if (!HookJump(kStreamCreateSite, kStreamCreateBytes, sizeof(kStreamCreateBytes), reinterpret_cast<void *>(&StreamCreateStub), &g_streamCreateTramp)) ok = false;
    if (!HookJump(kDoneTypeSite, kDoneTypeBytes, sizeof(kDoneTypeBytes), reinterpret_cast<void *>(&DoneTypeStub), &g_doneTramp)) ok = false;
    if (!HookJump(kMusicASite, kMusicBytes, sizeof(kMusicBytes), reinterpret_cast<void *>(&BlockMusicAStub), &g_musicATramp)) ok = false;
    if (!HookJump(kMusicBSite, kMusicBytes, sizeof(kMusicBytes), reinterpret_cast<void *>(&BlockMusicBStub), &g_musicBTramp)) ok = false;
    if (!HookJump(kRenderCallSite, kRenderCallBytes, sizeof(kRenderCallBytes), reinterpret_cast<void *>(&RenderGateStub), &g_renderGateTramp)) ok = false;
    if (!HookJump(kDeathStateTickSite, kDeathStateTickBytes, sizeof(kDeathStateTickBytes), reinterpret_cast<void *>(&DeathStateTickStub), &g_deathStateTickTramp)) ok = false;
    if (!HookJump(kDamageLpSite, kDamageLpBytes, sizeof(kDamageLpBytes), reinterpret_cast<void *>(&DamageLpStub), &g_damageLpTramp)) ok = false;
    if (!HookJump(kInstantDeathSite, kInstantDeathBytes, sizeof(kInstantDeathBytes), reinterpret_cast<void *>(&InstantDeathStub), &g_instantDeathTramp)) ok = false;
    if (!HookJump(kCellSetSite, kCellSetBytes, sizeof(kCellSetBytes), reinterpret_cast<void *>(&CellSetStub), &g_cellSetTramp)) ok = false;
    if (!ok) {
        Log("refused: hook installation failed (%lu)", GetLastError());
        return;
    }
    g_enabled = true;
    Log("on: 15 guarded hooks installed (f0, 3 script calls, action8, frame tick, stream create, done type, music A/B, render gate, cell streaming, gallery death guards); movie/scene sites guarded");
}

}  // namespace

BOOL APIENTRY DllMain(HMODULE module, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(module);
        Install(module);
    }
    return TRUE;
}
