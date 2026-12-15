// Offline check of how the photo mode gives the game state back (review of 0.2 on #153): the engine globals the
// plugin reads and writes lie in zeroed memory of the test image (linked at 0x400000, no exe code), the plugin
// source is compiled in as is, and each case sets a game state, runs the plugin code and checks what it leaves.
//   1. a fault inside the photo mode (player pointer unreadable, camera restore not mapped) still unfreezes the game,
//      puts the time scale and Lara's control back and turns the photo mode off;
//   2. leaving while the pause menu is open gives control back; 3. during a cinematic (main state != 1) it does not;
//   4. a time scale the game changed meanwhile is kept; 5. entry is refused in the pause menu, without control, and
//      while the game is frozen; 6. the hide-UI byte is never written with ExperimentalHudFlag=0.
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
    g_pm.timeScaleWas = 1.0f;
    g_pm.timeScaleSet = 0.25f;
    g_pm.hideUiWritten = false;
    At<DWORD>(kStreamFlags) = 0x20 | kFreezeBit;
    At<float>(kTimeScale) = 0.25f;
    At<BYTE>(kPlayerControl) = 0;
    At<DWORD>(kActiveCamera) = kDebugCamera;
}

}  // namespace

int main() {
    strcpy(g_logPath, "state_check.log");
    g_cfg.log = 1;
    g_cfg.pad = 0;
    if (!Covered(0x008ab000, 0x1000) || !Covered(0x00cdc000, 0x1000) || !Covered(0x00e7e000, 0x3000)) return 2;
    At<BYTE>(kHideUi) = 0x5a;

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

    // 2. leave while the pause menu is open (values only: no engine code here)
    Active();
    Playing(1, 6);
    Leave("pause", false);
    Expect(At<BYTE>(kPlayerControl) == 1, "2 pause menu: control given back");
    Expect((At<DWORD>(kStreamFlags) & kFreezeBit) == 0, "2 pause menu: freeze bit cleared");

    // 3. a cinematic started: control stays with the game
    Active();
    Playing(5, 0);
    Leave("cinematic", false);
    Expect(At<BYTE>(kPlayerControl) == 0, "3 cinematic: control left to the game");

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

    // 6. the hide-UI byte was never touched (ExperimentalHudFlag=0)
    Expect(At<BYTE>(kHideUi) == 0x5a, "6 hide-UI byte untouched with ExperimentalHudFlag=0");

    printf("%s\n", g_fails ? "FAIL" : "PASS");
    return g_fails ? 1 : 0;
}
