// Offline check of how the photo mode gives the game state back (review of 0.2 on #153): the engine globals the
// plugin reads and writes lie in zeroed memory of the test image (linked at 0x400000, no exe code), the plugin
// source is compiled in as is, and each case sets a game state, runs the plugin code and checks what it leaves.
//   1. a fault inside the photo mode (player pointer unreadable, camera restore not mapped) still unfreezes the game,
//      puts the time scale and Lara's control back and turns the photo mode off;
//   2. leaving while the pause menu is open gives control back; 3. during a cinematic (main state != 1) it does not;
//   4. a time scale the game changed meanwhile is kept; 5. entry is refused in the pause menu, without control, and
//      while the game is frozen; 6. the hide-UI byte 0xcdc9a0 is never written;
//   7. button prompts: every live prompt gets the hidden flag, a stale handle and a prompt the game hid itself are left
//      alone, a prompt born later is found, and leaving takes the flag only from the same instances;
//   8. the game's HUD (script UI draw) is left out only in the frame drawn right after a photo-mode loop, never in a loading
//      screen (main state not 1), in a frame drawn inside the loop, or after leaving;
//   9. depth of field: only the main scene's effects are changed, only in the frame after a photo-mode loop, never in the
//      "as in game" state or after leaving, and not without the game's own options.
// Usage: state_check.exe   (exit 0 = PASS)
#include "../src/TruPhotoMode.cpp"

namespace {

int g_fails;

void Expect(bool ok, const char *what) {
    printf("%s %s\n", ok ? "PASS" : "FAIL", what);
    if (!ok) ++g_fails;
}

// the test image is linked at the exe's own base (0x400000, fixed) with this zeroed block in .bss, so the engine
// addresses the plugin uses (0x8ab4e6 .. 0xe80de0) fall inside memory the test owns
unsigned char g_engine[0xc00000];

bool Covered(DWORD va, DWORD size) {
    DWORD lo = reinterpret_cast<DWORD>(g_engine), hi = lo + sizeof(g_engine);
    if (va >= lo && va + size <= hi) return true;
    printf("%08lx is outside the test block %08lx..%08lx\n", va, lo, hi);
    return false;
}

void Playing(int state, BYTE mode) {
    At<int>(kMainState) = state;
    At<BYTE>(kGameMode) = mode;
}

// the photo mode as it is after a frozen loop
void Active() {
    g_pm.active = true;
#ifdef BREAK_LEAVE
    g_pm.froze = false;  // harness sanity: Leave then does not know the bit is the plugin's, cases 1 and 2 must fail
#else
    g_pm.froze = true;
#endif
    g_pm.clockHeld = true;
    At<BYTE>(kRenderPause) = 1;
    g_pm.timeScaleWas = 1.0f;
    g_pm.timeScaleSet = 0.25f;
    At<DWORD>(kStreamFlags) = 0x20 | kFreezeBit;
    At<float>(kTimeScale) = 0.25f;
    At<BYTE>(kPlayerControl) = 0;
    At<DWORD>(kActiveCamera) = kDebugCamera;
}

// 7. a list like the engine's: head node, then nodes {next, prev, handle}
struct Node { void *next, *prev; Handle *handle; };
unsigned char g_inst[5][0x60];

DWORD &Field(int i, DWORD at) { return *reinterpret_cast<DWORD *>(g_inst[i] + at); }

void Prompts() {
    Node head = {}, node[5] = {};
    Handle handle[5];
    for (int i = 0; i < 5; ++i) {
        Field(i, kInstanceFlags) = 0x20000;
        Field(i, kInstanceId) = 100 + i;
        handle[i] = {g_inst[i], 100u + i};
        node[i].handle = &handle[i];
    }
    handle[1].id = 7;                                        // stale: the instance was reused
    Field(2, kInstanceFlags) |= kInstanceHidden;             // hidden by the game
    handle[3].instance = nullptr;                            // removed prompt, node still there
    head.next = &node[0];
    for (int i = 0; i < 3; ++i) node[i].next = &node[i + 1];
    node[3].next = &head;
    At<Node *>(kPromptList) = nullptr;
    HideGameHud();                                           // no list yet
    Expect(g_hiddenCount == 0, "7 no list: nothing hidden");
    At<Node *>(kPromptList) = &head;
    HideGameHud();
    HideGameHud();
    Expect(Field(0, kInstanceFlags) == (0x20000 | kInstanceHidden), "7 live prompt hidden");
    Expect(Field(1, kInstanceFlags) == 0x20000, "7 stale handle: the other instance is not touched");
    Expect(g_hiddenCount == 1, "7 a second loop does not take it twice; the game's hidden prompt is not taken");
    node[3].next = &node[4];
    node[4].next = &head;
    HideGameHud();
    Expect((Field(4, kInstanceFlags) & kInstanceHidden) != 0, "7 a prompt born later is hidden");
    Field(4, kInstanceId) = 555;                             // that one died, its slot holds another hidden instance
    Active();
    Playing(1, 0);
    Leave("prompts", false);
    Expect(Field(0, kInstanceFlags) == 0x20000, "7 leaving: prompt back, other flags kept");
    Expect(Field(2, kInstanceFlags) == (0x20000 | kInstanceHidden), "7 leaving: the game's own hidden prompt stays hidden");
    Expect((Field(4, kInstanceFlags) & kInstanceHidden) != 0, "7 leaving: a reused instance is not touched");
    // more prompts than the table holds: the rest stays visible, nothing is written beyond the table
    static unsigned char many[40][0x60];
    static Handle hm[40];
    static Node nm[40];
    head.next = &nm[0];
    for (int i = 0; i < 40; ++i) {
        *reinterpret_cast<DWORD *>(many[i] + kInstanceId) = 1000 + i;
        hm[i] = {many[i], 1000u + i};
        nm[i].handle = &hm[i];
        nm[i].next = i < 39 ? static_cast<void *>(&nm[i + 1]) : &head;
    }
    HideGameHud();
    Expect(g_hiddenCount == 32, "7 table full: 32 hidden");
    ShowGameHud();
    int left = 0;
    for (int i = 0; i < 40; ++i) left += (*reinterpret_cast<DWORD *>(many[i] + kInstanceFlags) & kInstanceHidden) != 0;
    Expect(left == 0 && g_hiddenCount == 0, "7 all given back");
    At<Node *>(kPromptList) = nullptr;
}

// 8. the engine's UI draw is a counter here; the call goes through the detour as at 0x5c5a35
volatile int g_draws;

bool Drawn() {
    int was = g_draws;
    UiDrawDetour();
    return g_draws == was + 1;
}

void HudDraw() {
    DWORD old = 0;
    BYTE *draw = reinterpret_cast<BYTE *>(kUiDraw);
    if (!VirtualProtect(draw, 16, PAGE_EXECUTE_READWRITE, &old)) {
        Expect(false, "8 VirtualProtect");
        return;
    }
    draw[0] = 0xff;                                          // inc dword ptr [g_draws]; ret
    draw[1] = 0x05;
    *reinterpret_cast<volatile int **>(draw + 2) = &g_draws;
    draw[6] = 0xc3;
    Playing(1, 0);
    At<DWORD>(kDrawnFrames) = 41;
    Expect(Drawn(), "8 photo mode off: drawn");
    HideGameHud();
    Expect(Drawn(), "8 a frame drawn inside the game loop: drawn");
    At<DWORD>(kDrawnFrames) = 42;                            // the frame draw counted up
    Expect(!Drawn(), "8 the frame after a photo-mode loop: left out");
    At<int>(kMainState) = 2;
    Expect(Drawn(), "8 loading screen (main state 2): drawn");
    At<int>(kMainState) = 1;
    ShowGameHud();
    Expect(Drawn(), "8 after leaving: drawn");
}

// 9. the engine's two functions are stubs here; the calls go through the detours as at 0x5da128 and 0x512fc4
BYTE g_device[0x10000], g_dm[0x300], g_manager[0x20], g_effects[2][pmdof::kEffectSize];
int g_scenes[2];

float Finish(int scene) {  // the main scene's settings arrive, then the scene ends; returns the first effect's amount
    for (auto &e : g_effects) {
        memset(e, 0, 0x1330);
        pmdof::Field<float>(e, pmdof::kAmount) = 0.36f;  // the scene's own setting
    }
    *reinterpret_cast<int **>(g_device + 0xfa50) = &g_scenes[0];
    FlushDetour();
    FinishDetour(g_manager, nullptr, nullptr, &g_scenes[scene]);
    return pmdof::Field<float>(g_effects[0], pmdof::kAmount);
}

float Second() { return pmdof::Field<float>(g_effects[1], pmdof::kAmount); }

void DepthOfField() {
    DWORD old = 0;
    BYTE *flush = reinterpret_cast<BYTE *>(kFlush), *finish = reinterpret_cast<BYTE *>(kFinish);
    if (!VirtualProtect(flush, 16, PAGE_EXECUTE_READWRITE, &old) || !VirtualProtect(finish, 16, PAGE_EXECUTE_READWRITE, &old)) {
        Expect(false, "9 VirtualProtect");
        return;
    }
    flush[0] = 0xc3;                                         // ret
    finish[0] = 0xc2;                                        // ret 8
    finish[1] = 8;
    At<BYTE *>(kRenderDevice) = g_device;
    At<BYTE *>(kDeviceManager) = g_dm;
    *reinterpret_cast<BYTE **>(g_device + 0xfdd4) = g_manager;
    g_manager[0] = 1;
    *reinterpret_cast<BYTE **>(g_manager + 0xc) = g_effects[0];
    *reinterpret_cast<BYTE **>(g_manager + 0x10) = g_effects[1];
    for (auto &e : g_effects) {
        pmdof::Field<float>(e, pmdof::kRadiusScale) = 2.0f;
        pmdof::Field<BYTE *>(e, pmdof::kLookup) = g_dm;
    }
    g_dm[0x181] = g_dm[0x182] = 1;
    g_dofReady = true;
    g_pm.active = true;
    g_pm.focus = 300;
    At<DWORD>(kDrawnFrames) = 7;
    g_dofFrame = 7;
    g_cfg.dofMode = pmui::kDofGame;
    Expect(Finish(0) == 0.36f && Second() == 0.36f, "9 as in game: untouched");
    g_cfg.dofMode = pmui::kDofOff;
    Expect(Finish(0) == 0 && Second() == 0, "9 off: both effects without blur");
    g_cfg.dofMode = pmui::kDofOn;
    Expect(Finish(0) == 1 && Second() == 0 && g_effects[0][pmdof::kActive] == 1 && g_effects[1][pmdof::kActive] == 0,
           "9 on: the first effect is ours, the second has no blur");
    Expect(fabsf(pmdof::Field<float>(g_effects[0], pmdof::kRadius) * 2 - 0.6f * 4) < 1e-4f,
           "9 on: the blur does not depend on the scale TruDoF sets");
    Expect(Finish(1) == 0.36f, "9 another scene: untouched");
    At<DWORD>(kDrawnFrames) = 8;
    Expect(Finish(0) == 0.36f, "9 a frame without a photo-mode loop: untouched");
    At<DWORD>(kDrawnFrames) = 7;
    g_pm.active = false;
    Expect(Finish(0) == 0.36f, "9 after leaving: untouched");
    g_pm.active = true;
    g_dm[0x182] = 0;
    Expect(!DofAvailable() && Finish(0) == 0.36f, "9 switched off in the game's options: untouched");
    g_dm[0x182] = 1;
    *reinterpret_cast<BYTE **>(g_manager + 0xc) = reinterpret_cast<BYTE *>(0x10);
    FlushDetour();
    FinishDetour(g_manager, nullptr, nullptr, &g_scenes[0]);
    Expect(!DofAvailable(), "9 a fault: caught, the depth of field stays as in the game for the session");
    g_pm.active = false;
    // focus on Lara: her depth along the view
    g_pm.pitch = -kPi / 2;
    g_pm.yaw = 0;                                            // looking along +y
    g_pm.pos = {0, 0, 50};
    g_pm.entry[5] = 100;
    g_cfg.focusLara = 1;
    FollowFocus({80, 250, 0});
    Expect(fabsf(g_pm.focus - 250) < 0.01f, "9 focus on Lara: depth along the view, not the distance");
    g_cfg.focusLara = 0;
    FollowFocus({0, 900, 0});
    Expect(fabsf(g_pm.focus - 250) < 0.01f, "9 fixed focus: Lara's move changes nothing");
}

}  // namespace

int main() {
    strcpy(g_logPath, "state_check.log");
    g_cfg.log = 1;
    g_cfg.pad = 0;
    if (!Covered(0x008ab000, 0x1000) || !Covered(0x00cdc000, 0x1000) || !Covered(0x00e7e000, 0x3000) || !Covered(kRenderPause, 1) || !Covered(kPromptList, 4) ||
        !Covered(kUiDraw, 16) || !Covered(kFlush, 16) || !Covered(kFinish, 16) || !Covered(kRenderDevice, 4) ||
        !Covered(kDeviceManager, 4)) return 2;
    At<BYTE>(0x00cdc9a0) = 0x5a;

    // 1. fault in the loop: the player pointer is unreadable, the camera restore (engine code) is not mapped
    Active();
    Playing(1, 0);
    g_pm.player = reinterpret_cast<void *>(0x10);
    At<DWORD>(kPlayerInstance) = 0x10;
    g_broken = false;
    SafeLoop();
    Expect(g_broken, "1 the fault is caught and the photo mode is switched off for the session");
    Expect(!g_pm.active, "1 the photo mode is left");
    Expect((At<DWORD>(kStreamFlags) & kFreezeBit) == 0 && (At<DWORD>(kStreamFlags) & 0x20), "1 freeze bit cleared, other flags kept");
    Expect(At<float>(kTimeScale) == 1.0f, "1 time scale back to 1.0");
    Expect(At<BYTE>(kPlayerControl) == 1, "1 Lara's control back");
    Expect(At<BYTE>(kRenderPause) == 0, "1 the render clock runs again");

    // 2. leave while the pause menu is open (values only: no engine code here)
    Active();
    Playing(1, 6);
    Leave("pause", false);
    Expect(At<BYTE>(kPlayerControl) == 1, "2 pause menu: control given back");
    Expect((At<DWORD>(kStreamFlags) & kFreezeBit) == 0, "2 pause menu: freeze bit cleared");
    Expect(At<BYTE>(kRenderPause) == 1, "2 pause menu: the render clock stays stopped (the menu's own setting)");

    // 3. a cinematic started: control stays with the game
    Active();
    Playing(5, 0);
    Leave("cinematic", false);
    Expect(At<BYTE>(kPlayerControl) == 0, "3 cinematic: control left to the game");
    Expect(At<BYTE>(kRenderPause) == 0, "3 cinematic: the render clock runs again");
    Active();
    Playing(1, 0);
    g_pm.clockHeld = false;
    Leave("not held", false);
    Expect(At<BYTE>(kRenderPause) == 1, "3 a clock the photo mode did not stop is left alone");
    At<BYTE>(kRenderPause) = 0;

    // 3b. frozen / running: the world and the render clock (water) stop and run together, a step is one running frame
    At<DWORD>(kStreamFlags) = 0x20;
    HoldWorld(true);
    Expect(At<DWORD>(kStreamFlags) == (0x20 | kFreezeBit) && At<BYTE>(kRenderPause) == 1, "3 frozen: world and render clock stopped");
    HoldWorld(false);
    Expect(At<DWORD>(kStreamFlags) == 0x20 && At<BYTE>(kRenderPause) == 0, "3 running or one step: both run");
    HoldWorld(true);
    Expect(At<BYTE>(kRenderPause) == 1, "3 frozen again after a step");
    HoldWorld(false);

    // 4. the game changed the time scale meanwhile: kept
    Active();
    Playing(1, 0);
    At<float>(kTimeScale) = 0.5f;
    Leave("time scale", false);
    Expect(At<float>(kTimeScale) == 0.5f, "4 a time scale set by the game is kept");

    // 5. entry refused outside plain gameplay (each case refuses before any engine call)
    g_pm.active = false;
    At<DWORD>(kStreamFlags) = 0;
    At<BYTE>(kPlayerControl) = 1;
    Playing(1, 6);
    Enter();
    Expect(!g_pm.active, "5 refused in the pause menu");
    Playing(2, 0);
    Enter();
    Expect(!g_pm.active, "5 refused during a level load / cinematic (main state != 1)");
    Playing(1, 0);
    At<BYTE>(kPlayerControl) = 0;
    Enter();
    Expect(!g_pm.active, "5 refused without player control");
    At<BYTE>(kPlayerControl) = 1;
    At<DWORD>(kStreamFlags) = kFreezeBit;
    Enter();
    Expect(!g_pm.active, "5 refused while the game is frozen");

    // 6. the hide-UI byte was never touched
    Expect(At<BYTE>(0x00cdc9a0) == 0x5a, "6 hide-UI byte untouched");

    Prompts();
    HudDraw();
    DepthOfField();

    printf("%s\n", g_fails ? "FAIL" : "PASS");
    return g_fails ? 1 : 0;
}
