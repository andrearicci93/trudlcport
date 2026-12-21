// Offline check of the photo-mode panel logic (src/TruPhotoMode_ui.h), compiled alone: no engine, no Windows, no
// Direct3D. Rows wrap, every value stops at its limit (or wraps where it is a list or an angle), values off the grid
// (from the ini) move to their neighbour, the camera row reports a switch, the hint bar follows the device and the
// configured keys, held keys repeat at the promised rate. The expectations are written out here, not computed with the
// module's own helpers.
// Usage: ui_check.exe   (exit 0 = PASS). A variant built with /DTRU_UI_BREAK_CLAMP must FAIL (ui_check.cmd).
#include "../src/TruPhotoMode_ui.h"

#include <stdlib.h>

using namespace pmui;

namespace {

int g_fails;

void Expect(bool ok, const char *what) {
    printf("%s %s\n", ok ? "PASS" : "FAIL", what);
    if (!ok) ++g_fails;
}

bool Near(float a, float b, float eps = 1e-4f) { return fabsf(a - b) <= eps; }

int Deg(float rad) { return static_cast<int>(floorf(rad * 180 / 3.14159265f + 0.5f)); }

// presses `n` times in one direction on row `row`
void Press(Menu &m, Settings &s, int row, int dx, int n) {
    m.sel = row;
    for (int i = 0; i < n; ++i) Navigate(m, s, 0, dx);
}

}  // namespace

int main() {
    Menu m;
    Settings s;

    // rows: wrap both ways, 13 rows
    Expect(kRows == 13, "13 rows (time, slow motion, FOV, roll, 5 x depth of field, camera, speed, collision, size)");
    m.sel = 0;
    unsigned c = Navigate(m, s, -1, 0);
    Expect(m.sel == kRows - 1 && (c & kChangedRow), "up from the first row goes to the last");
    Navigate(m, s, 1, 0);
    Expect(m.sel == 0, "down from the last row goes to the first");
    Navigate(m, s, 3 * kRows + 2, 0);
    Expect(m.sel == 2, "many steps down wrap");

    // time: frozen -> slow -> normal -> frozen (right), the other way (left); running speeds become the resume speed
    s = Settings();
    m.sel = kTime;
    c = Navigate(m, s, 0, 1);
    Expect(s.time == 1 && s.runSpeed == 1 && (c & kChangedTime), "time right: frozen -> slow motion (resume speed slow)");
    Navigate(m, s, 0, 1);
    Expect(s.time == 2 && s.runSpeed == 2, "time right: slow -> normal");
    Navigate(m, s, 0, 1);
    Expect(s.time == 0 && s.runSpeed == 2, "time right: normal -> frozen (resume speed kept)");
    Navigate(m, s, 0, -1);
    Expect(s.time == 2, "time left: frozen -> normal");

    // slow motion: 0.05 steps, 0.05 .. 1.0, off-grid values go to the neighbour in the pressed direction
    s = Settings();
    Press(m, s, kSlowMotion, 1, 1);
    Expect(Near(s.slowMotion, 0.30f), "slow motion 0.25 + one step = 0.30");
    Press(m, s, kSlowMotion, 1, 40);
    Expect(Near(s.slowMotion, 1.0f), "slow motion stops at 1.0");
    Press(m, s, kSlowMotion, -1, 40);
    Expect(Near(s.slowMotion, 0.05f), "slow motion stops at 0.05");
    s.slowMotion = 0.26f;
    Press(m, s, kSlowMotion, 1, 1);
    Expect(Near(s.slowMotion, 0.30f), "slow motion 0.26 right -> 0.30");
    s.slowMotion = 0.26f;
    Press(m, s, kSlowMotion, -1, 1);
    Expect(Near(s.slowMotion, 0.25f), "slow motion 0.26 left -> 0.25");

    // field of view: one degree a step, 0.1 .. 2.6 rad
    s = Settings();
    Press(m, s, kFov, 1, 1);
    Expect(Deg(s.fov) == 46, "FOV 45 deg + one step = 46 deg");
    Press(m, s, kFov, 1, 400);
    Expect(Near(s.fov, 2.6f), "FOV stops at 2.6 rad");
    Press(m, s, kFov, -1, 400);
    Expect(Near(s.fov, 0.1f), "FOV stops at 0.1 rad");

    // roll: one degree a step, through +-180
    s = Settings();
    Press(m, s, kRoll, -1, 1);
    Expect(Deg(s.roll) == -1, "roll 0 - one step = -1 deg");
    s.roll = 179 * 3.14159265f / 180;
    Press(m, s, kRoll, 1, 2);
    Expect(Deg(s.roll) == -179, "roll 179 + 2 steps = -179 (a full turn wraps)");
    Expect(s.roll > -3.1416f && s.roll <= 3.1416f, "roll stays in (-pi, pi]");
    Expect(Near(WrapAngle(7.0f), 7.0f - 2 * 3.14159265f), "WrapAngle(7) = 7 - 2 pi");

    // camera: one press = one switch, two presses in one call = none
    s = Settings();
    m.sel = kCamera;
    c = Navigate(m, s, 0, 1);
    Expect(!s.orbit && (c & kChangedCamera), "camera row: orbit -> free, switch reported");
    c = Navigate(m, s, 0, 2);
    Expect(!s.orbit && !(c & kChangedCamera), "two presses in one loop: no switch");

    // move speed: list 0.1 .. 8, an ini value off the list goes to its neighbour
    s = Settings();
    Press(m, s, kMoveSpeed, 1, 1);
    Expect(Near(s.moveSpeed, 1.5f), "move speed 1.0 -> 1.5");
    Press(m, s, kMoveSpeed, 1, 30);
    Expect(Near(s.moveSpeed, 8.0f), "move speed stops at 8");
    Press(m, s, kMoveSpeed, -1, 30);
    Expect(Near(s.moveSpeed, 0.1f), "move speed stops at 0.1");
    s.moveSpeed = 1.2f;
    Press(m, s, kMoveSpeed, -1, 1);
    Expect(Near(s.moveSpeed, 1.0f), "move speed 1.2 (ini) left -> 1.0");

    // collision: toggles both ways
    s = Settings();
    Press(m, s, kCollision, -1, 1);
    Expect(!s.collision, "collision on -> off");
    Press(m, s, kCollision, 1, 1);
    Expect(s.collision, "collision off -> on");

    // screenshot size: 25 % .. 100 %
    s = Settings();
    Press(m, s, kShotScale, 1, 3);
    Expect(Near(s.shotScale, 1.0f), "screenshot size stops at 100 %");
    Press(m, s, kShotScale, -1, 9);
    Expect(Near(s.shotScale, 0.25f), "screenshot size stops at 25 %");

    // depth of field: three states; a focus row first switches it on, then changes its value
    char v[24];
    s = Settings();
    Press(m, s, kDof, 1, 1);
    Expect(s.dof == kDofOff, "depth of field: as in game -> off");
    Press(m, s, kDof, 1, 2);
    Expect(s.dof == kDofGame, "depth of field: off -> on -> as in game");
    RowValue(kBlur, s, v, sizeof(v));
    Expect(!strcmp(v, "-"), "blur shown as - while it has no effect");
    m.sel = kBlur;
    c = Navigate(m, s, 0, 1);
    Expect(s.dof == kDofOn && Near(s.blur, 0.6f) && (c & kChangedValue), "blur row: the first press switches it on");
    Press(m, s, kBlur, 1, 1);
    Expect(Near(s.blur, 0.7f), "blur 60 % + one step = 70 %");
    Press(m, s, kBlur, 1, 20);
    Expect(Near(s.blur, 1), "blur stops at 100 %");
    Press(m, s, kBlur, -1, 20);
    Expect(Near(s.blur, 0.1f), "blur stops at 10 %");
    s.focusDistance = 400;
    Press(m, s, kFocusDistance, 1, 1);
    Expect(!s.focusLara && Near(s.focusDistance, 420, 0.01f), "focus distance: leaves Lara, 400 + 5 % = 420");
    Press(m, s, kFocusDistance, -1, 1);
    Expect(Near(s.focusDistance, 400, 0.01f), "focus distance: one step back = 400");
    Press(m, s, kFocusDistance, 1, 500);
    Expect(Near(s.focusDistance, 20000), "focus distance stops at 20000");
    Press(m, s, kFocusDistance, -1, 500);
    Expect(Near(s.focusDistance, 20), "focus distance stops at 20");
    Press(m, s, kFocusOn, 1, 1);
    Expect(s.focusLara, "focus on: fixed distance -> Lara");
    Press(m, s, kSharpRange, 1, 1);
    Expect(Near(s.sharpRange, 0.3f), "sharp range 20 % -> 30 %");
    s.dofAvailable = false;
    s.dof = kDofGame;
    Press(m, s, kDof, 1, 1);
    Press(m, s, kFocusOn, 1, 1);
    RowValue(kDof, s, v, sizeof(v));
    Expect(s.dof == kDofGame && s.focusLara && !strcmp(v, "OFF IN GAME OPTIONS"), "no effect made by the game: nothing changes");

    // values as shown
    s = Settings();
    RowValue(kFov, s, v, sizeof(v));
    Expect(!strcmp(v, "45\xb0"), "FOV shown as 45 + degree sign");
    RowValue(kTime, s, v, sizeof(v));
    Expect(!strcmp(v, "FROZEN"), "time shown as FROZEN");
    s.shotScale = 0.5f;
    RowValue(kShotScale, s, v, sizeof(v));
    Expect(!strcmp(v, "50 %"), "screenshot size shown as 50 %");
    RowValue(kSlowMotion, s, v, sizeof(v));
    Expect(!strcmp(v, "0.25x"), "slow motion shown as 0.25x");

    // hint bar: keyboard key names from the configured keys, pad glyphs from the XInput bits
    Keys keys;
    keys.capture = 0x75;  // F6
    keys.time = 'T';
    keys.ui = 'H';
    keys.toggle = 0x79;   // F10
    keys.padToggle = 0x00c0;
    Hint h[kMaxHints];
    int n = BuildHints(kKeyboard, keys, h);
    Expect(n == 8 && !strcmp(h[4].glyph[0], "F6") && !strcmp(h[6].glyph[0], "H") && !strcmp(h[7].glyph[0], "F10") &&
               !strcmp(h[7].label, "EXIT"),
           "keyboard hints: F6 photo, H hide UI, F10 exit");
    Expect(!strcmp(h[0].glyph[0], "WASD") && !strcmp(h[1].glyph[0], "Q") && !strcmp(h[1].glyph[1], "E") &&
               !strcmp(h[1].join, "/") && !strcmp(h[1].label, "DOWN / UP") && !strcmp(h[2].join, "+"),
           "keyboard hints: WASD move, Q / E down / up");
    keys.capture = 0x77;
    BuildHints(kKeyboard, keys, h);
    Expect(!strcmp(h[4].glyph[0], "F8"), "a remapped capture key is shown (F8)");
    n = BuildHints(kPad, keys, h);
    Expect(n == 8 && !strcmp(h[4].glyph[0], "A") && h[6].glyphs == 2 && !strcmp(h[6].glyph[0], "LB") &&
               !strcmp(h[6].glyph[1], "Y") && h[7].glyphs == 2 && !strcmp(h[7].glyph[0], "L3") &&
               !strcmp(h[7].glyph[1], "R3"),
           "pad hints: A photo, LB + Y hide UI, L3 + R3 exit");
    Expect(!strcmp(h[0].glyph[0], "LS") && !strcmp(h[1].glyph[0], "LT") && !strcmp(h[1].glyph[1], "RT") &&
               !strcmp(h[1].join, "/"),
           "pad hints: LS move, LT / RT down / up");
    keys.padToggle = 0;
    n = BuildHints(kPad, keys, h);
    Expect(n == 7, "PadToggle=0: no pad exit hint");
    char name[8];
    KeyName(0x09, name, sizeof(name));
    Expect(!strcmp(name, "TAB"), "key name TAB");
    KeyName(0x7b, name, sizeof(name));
    Expect(!strcmp(name, "F12"), "key name F12");

    // device: the one that gave input; both or none keep the last
    Expect(PickDevice(kKeyboard, false, true) == kPad, "pad input -> pad glyphs");
    Expect(PickDevice(kPad, true, false) == kKeyboard, "keyboard input -> key caps");
    Expect(PickDevice(kPad, true, true) == kPad && PickDevice(kKeyboard, false, false) == kKeyboard,
           "both or none: last device kept");

    // repeat: one step on the press, none until 0.4 s, then one per 0.08 s
    Repeat r;
    int total = RepeatSteps(r, true, 0.016f);
    Expect(total == 1, "repeat: one step on the press");
    for (int i = 0; i < 24; ++i) total += RepeatSteps(r, true, 0.016f);  // 0.384 s held
    Expect(total == 1, "repeat: nothing more before 0.4 s");
    for (int i = 0; i < 25; ++i) total += RepeatSteps(r, true, 0.016f);  // 0.784 s held
    Expect(total == 1 + 5, "repeat: 0.784 s held = press + repeats at 0.40 0.48 0.56 0.64 0.72 s");
    Expect(RepeatSteps(r, false, 0.016f) == 0 && RepeatSteps(r, true, 0.016f) == 1, "released and pressed again: one step");
    Repeat big;
    RepeatSteps(big, true, 0.016f);
    Expect(RepeatSteps(big, true, 1.0f) == 8, "a long loop (1 s) catches up: 1 + (0.6 / 0.08) = 8 steps");

    // screenshot feedback: the flash only fades, both end, the message is full for most of its time
    bool falls = true;
    for (unsigned t = 1; t <= kFlashMs; ++t) falls = falls && FlashAlpha(t) < FlashAlpha(t - 1);
    Expect(falls && FlashAlpha(0) == kFlashPeak && FlashAlpha(kFlashMs) == 0, "flash: fades from its peak to nothing");
    Expect(NoticeAlpha(0) == 1 && NoticeAlpha(kNoticeMs - kNoticeFadeMs) == 1, "message: full until the fade");
    Expect(NoticeAlpha(kNoticeMs - 1) > 0 && NoticeAlpha(kNoticeMs - 1) < 0.01f && NoticeAlpha(kNoticeMs) == 0 &&
               NoticeAlpha(1ull << 40) == 0,
           "message: fades out and ends");

    // the frame the overlay draws
    Frame f;
    s = Settings();
    m.sel = kRoll;
    keys.padToggle = 0x00c0;
    BuildFrame(f, m, s, kPad, keys);
    Expect(f.visible && f.sel == kRoll && f.device == kPad && f.hintCount == 8 && !strcmp(f.value[kCamera], "ORBIT"),
           "frame: visible, selected row, pad hints, values");

    printf("%s\n", g_fails ? "FAIL" : "PASS");
    return g_fails ? 1 : 0;
}
