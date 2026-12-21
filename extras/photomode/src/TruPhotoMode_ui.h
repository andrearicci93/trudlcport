// TruPhotoMode_ui.h - the photo-mode panel and hint bar as plain logic: which rows there are, how up / down / left /
// right move through them and change their values (with the limits), what each row shows, which controls the hint bar
// lists for the keyboard or the pad, key repeat. No engine and no Windows code here, so test/ui_check.cpp compiles it
// alone; the plugin copies its state in and out (TruPhotoMode.cpp) and the overlay draws a Frame
// (TruPhotoMode_overlay.h).
#pragma once

#include <math.h>
#include <stdio.h>
#include <string.h>

namespace pmui {

const float kUiPi = 3.14159265f;

enum Row { kTime, kSlowMotion, kFov, kRoll, kDof, kFocusOn, kFocusDistance, kSharpRange, kBlur, kCamera, kMoveSpeed,
           kCollision, kShotScale, kRows };
enum DofMode { kDofGame, kDofOff, kDofOn, kDofModes };  // as the scene has it / none / focus set here
enum Device { kKeyboard, kPad };

// what the panel shows and changes; the plugin fills it from its own state and takes it back after Navigate
struct Settings {
    int time = 0;              // 0 = frozen, 1 = slow motion, 2 = normal speed
    int runSpeed = 2;          // the speed the time key resumes at (1 or 2)
    float slowMotion = 0.25f;  // time scale of slow motion
    float fov = kUiPi / 4;     // radians
    float roll = 0;            // radians, kept in (-pi, pi]
    bool orbit = true;
    float moveSpeed = 1.0f;    // initial camera distances per second
    bool collision = true;
    float shotScale = 1.0f;
    int dof = kDofGame;
    bool dofAvailable = true;  // the game made the effect (its own depth-of-field option is on)
    bool focusLara = true;     // focus follows Lara, else it stays at focusDistance
    float focusDistance = 300; // from the camera along the view, game units
    float sharpRange = 0.2f;   // sharp in front of and behind the focus, in focus distances
    float blur = 0.6f;         // 0 .. 1 of the strongest blur
};

// limits (the FOV range is the one the camera controls clamp to)
const float kFovMin = 0.1f, kFovMax = 2.6f;
const float kSlowMin = 0.05f, kSlowMax = 1.0f, kSlowStep = 0.05f;
const float kDegree = kUiPi / 180;
const float kMoveSteps[] = {0.1f, 0.2f, 0.35f, 0.5f, 0.75f, 1.0f, 1.5f, 2.0f, 3.0f, 4.0f, 6.0f, 8.0f};
const float kShotSteps[] = {0.25f, 0.5f, 0.75f, 1.0f};
const float kFocusMin = 20, kFocusMax = 20000, kFocusStep = 0.05f;  // 5 % of the distance a step
const float kRangeSteps[] = {0.02f, 0.05f, 0.1f, 0.15f, 0.2f, 0.3f, 0.4f, 0.6f, 0.8f, 1.0f, 1.5f, 2.0f, 3.0f};
const float kBlurStep = 0.1f;

inline float UiClamp(float v, float lo, float hi) {
#ifdef TRU_UI_BREAK_CLAMP
    (void)lo;
    (void)hi;
    return v;  // harness sanity only (test/ui_check.cmd): the limit checks must fail
#else
    return v < lo ? lo : (v > hi ? hi : v);
#endif
}

// an angle into (-pi, pi]
inline float WrapAngle(float a) {
    if (!(a == a)) return 0;
    a = fmodf(a, 2 * kUiPi);
    if (a <= -kUiPi) a += 2 * kUiPi;
    if (a > kUiPi) a -= 2 * kUiPi;
    return a;
}

// the next entry of a sorted list above (dir > 0) or below (dir < 0) the value; the ends hold. A value off the list
// (from the ini) moves to its neighbour, never past it
template <size_t N> float StepList(const float (&list)[N], float v, int dir) {
    if (dir > 0) {
        for (size_t i = 0; i < N; ++i)
            if (list[i] > v + 1e-4f) return list[i];
        return list[N - 1];
    }
    for (size_t i = N; i-- > 0;)
        if (list[i] < v - 1e-4f) return list[i];
    return list[0];
}

// the next point of the grid `step` in direction dir; a value off the grid goes to its neighbour in that direction
inline float GridStep(float v, float step, int dir) {
    float q = v / step;
    float g = (dir > 0 ? ceilf(q - 1e-3f) : floorf(q + 1e-3f)) * step;
    if (fabsf(g - v) < step * 1e-3f) g += dir * step;
    return g;
}

enum Change { kChangedNothing = 0, kChangedTime = 1, kChangedCamera = 2, kChangedValue = 4, kChangedRow = 8 };

struct Menu {
    int sel = 0;
};

// dy: rows down (+) / up (-), wrapping; dx: value right (+) / left (-) on the selected row. Lists (time, camera,
// collision) wrap, numbers stop at their limits. Returns the Change bits; kChangedCamera means "switch orbit / free"
// (s.orbit is flipped here, the plugin switches with its own logic that keeps the view)
inline unsigned Navigate(Menu &m, Settings &s, int dy, int dx) {
    unsigned changed = kChangedNothing;
    if (dy) {
        int sel = ((m.sel + dy) % kRows + kRows) % kRows;
        if (sel != m.sel) changed |= kChangedRow;
        m.sel = sel;
    }
    if (!dx) return changed;
    int dir = dx > 0 ? 1 : -1;
    if (m.sel >= kDof && m.sel <= kBlur) {
        if (!s.dofAvailable) return changed;
        if (m.sel != kDof && s.dof != kDofOn) {  // a focus row while the photo mode does not focus: that comes on first
            s.dof = kDofOn;
            return changed | kChangedValue;
        }
    }
    for (int n = dx > 0 ? dx : -dx; n > 0; --n) {
        switch (m.sel) {
        case kTime:
            s.time = ((s.time + dir) % 3 + 3) % 3;
            if (s.time) s.runSpeed = s.time;
            changed |= kChangedTime;
            break;
        case kSlowMotion:
            s.slowMotion = UiClamp(GridStep(s.slowMotion, kSlowStep, dir), kSlowMin, kSlowMax);
            changed |= kChangedValue;
            break;
        case kFov:  // one degree a step
            s.fov = UiClamp(GridStep(s.fov / kDegree, 1, dir) * kDegree, kFovMin, kFovMax);
            changed |= kChangedValue;
            break;
        case kRoll:  // one degree a step, through +-180 (a full turn)
            s.roll = WrapAngle(GridStep(s.roll / kDegree, 1, dir) * kDegree);
            changed |= kChangedValue;
            break;
        case kDof:
            s.dof = ((s.dof + dir) % kDofModes + kDofModes) % kDofModes;
            changed |= kChangedValue;
            break;
        case kFocusOn:
            s.focusLara = !s.focusLara;
            changed |= kChangedValue;
            break;
        case kFocusDistance:  // from where the focus is now; it no longer follows Lara
            s.focusLara = false;
            s.focusDistance = UiClamp(s.focusDistance * (dir > 0 ? 1 + kFocusStep : 1 / (1 + kFocusStep)), kFocusMin,
                                      kFocusMax);
            changed |= kChangedValue;
            break;
        case kSharpRange:
            s.sharpRange = StepList(kRangeSteps, s.sharpRange, dir);
            changed |= kChangedValue;
            break;
        case kBlur:
            s.blur = UiClamp(GridStep(s.blur, kBlurStep, dir), kBlurStep, 1);
            changed |= kChangedValue;
            break;
        case kCamera:
            s.orbit = !s.orbit;
            changed ^= kChangedCamera;  // two presses in one call cancel out
            break;
        case kMoveSpeed:
            s.moveSpeed = StepList(kMoveSteps, s.moveSpeed, dir);
            changed |= kChangedValue;
            break;
        case kCollision:
            s.collision = !s.collision;
            changed |= kChangedValue;
            break;
        case kShotScale:
            s.shotScale = StepList(kShotSteps, s.shotScale, dir);
            changed |= kChangedValue;
            break;
        }
    }
    return changed;
}

inline const char *RowLabel(int row) {
    static const char *const kLabels[kRows] = {"TIME", "SLOW MOTION", "FIELD OF VIEW", "ROLL", "DEPTH OF FIELD",
                                               "FOCUS ON", "FOCUS DISTANCE", "SHARP RANGE", "BLUR", "CAMERA",
                                               "MOVE SPEED", "COLLISION", "SCREENSHOT SIZE"};
    return row >= 0 && row < kRows ? kLabels[row] : "";
}

// the value text of a row ('\xb0' = degree sign, Latin-1: the overlay's font covers 0x20..0x7e and 0xb0)
inline void RowValue(int row, const Settings &s, char *out, size_t size) {
    if (row > kDof && row <= kBlur && (!s.dofAvailable || s.dof != kDofOn)) {
        snprintf(out, size, "-");  // no effect now
        return;
    }
    switch (row) {
    case kDof:
        snprintf(out, size, "%s", !s.dofAvailable ? "OFF IN GAME OPTIONS"
                                  : (s.dof == kDofGame ? "AS IN GAME" : (s.dof == kDofOff ? "OFF" : "ON")));
        break;
    case kFocusOn:
        snprintf(out, size, "%s", s.focusLara ? "LARA" : "FIXED DISTANCE");
        break;
    case kFocusDistance:
        snprintf(out, size, "%d", static_cast<int>(s.focusDistance + 0.5f));
        break;
    case kSharpRange:
        snprintf(out, size, "%d %%", static_cast<int>(s.sharpRange * 100 + 0.5f));
        break;
    case kBlur:
        snprintf(out, size, "%d %%", static_cast<int>(s.blur * 100 + 0.5f));
        break;
    case kTime:
        snprintf(out, size, "%s", s.time == 0 ? "FROZEN" : (s.time == 1 ? "SLOW MOTION" : "NORMAL"));
        break;
    case kSlowMotion:
        snprintf(out, size, "%.2fx", s.slowMotion);
        break;
    case kFov:
        snprintf(out, size, "%d\xb0", static_cast<int>(floorf(s.fov / kDegree + 0.5f)));
        break;
    case kRoll:
        snprintf(out, size, "%d\xb0", static_cast<int>(floorf(s.roll / kDegree + 0.5f)));
        break;
    case kCamera:
        snprintf(out, size, "%s", s.orbit ? "ORBIT" : "FREE");
        break;
    case kMoveSpeed:
        snprintf(out, size, "%.2fx", s.moveSpeed);
        break;
    case kCollision:
        snprintf(out, size, "%s", s.collision ? "ON" : "OFF");
        break;
    case kShotScale:
        snprintf(out, size, "%d %%", static_cast<int>(s.shotScale * 100 + 0.5f));
        break;
    default:
        if (size) out[0] = 0;
    }
}

// --------------------------------------------------------------- hint bar

// a control in the hint bar: up to three glyphs, joined by '+' (pressed together) or '/' (one or the other), and a label. Glyph tokens: on the keyboard a key name
// ("F6", "TAB") or "UD" / "LR" (arrow pairs); on the pad "A" "B" "X" "Y" (round, Xbox colours), "LB" "RB" "LT" "RT"
// "L3" "R3" "LS" "BACK" "START" and "DUD" / "DLR" (D-pad pairs)
struct Hint {
    char glyph[3][8];
    int glyphs;
    char join[2];
    char label[20];
};

// the configured controls, as virtual-key codes and XInput bits
struct Keys {
    int toggle = 0x79, capture = 0x75, time = 'T', ui = 'H';
    int padToggle = 0x00c0;
};

// a key name for the hint bar; Windows virtual-key numbers spelled out (this header does not include windows.h)
inline void KeyName(int vk, char *out, size_t size) {
    if (vk >= 0x70 && vk <= 0x87) snprintf(out, size, "F%d", vk - 0x6f);
    else if ((vk >= 'A' && vk <= 'Z') || (vk >= '0' && vk <= '9')) snprintf(out, size, "%c", vk);
    else if (vk >= 0x60 && vk <= 0x69) snprintf(out, size, "NUM%d", vk - 0x60);
    else if (vk == 0x09) snprintf(out, size, "TAB");
    else if (vk == 0x20) snprintf(out, size, "SPACE");
    else if (vk == 0x0d) snprintf(out, size, "ENTER");
    else if (vk == 0x08) snprintf(out, size, "BKSP");
    else if (vk == 0x2d) snprintf(out, size, "INS");
    else if (vk == 0x2e) snprintf(out, size, "DEL");
    else if (vk == 0x24) snprintf(out, size, "HOME");
    else if (vk == 0x23) snprintf(out, size, "END");
    else snprintf(out, size, "0x%02X", vk & 0xff);
}

// XInput button bits -> pad glyph tokens (in the order the XInput header lists them)
inline int PadNames(int bits, char (*out)[8], int max) {
    static const struct {
        int bit;
        const char *name;
    } kButtons[] = {{0x0001, "DU"}, {0x0002, "DD"}, {0x0004, "DL"}, {0x0008, "DR"}, {0x0010, "START"},
                    {0x0020, "BACK"}, {0x0040, "L3"}, {0x0080, "R3"}, {0x0100, "LB"}, {0x0200, "RB"},
                    {0x1000, "A"}, {0x2000, "B"}, {0x4000, "X"}, {0x8000, "Y"}};
    int n = 0;
    for (const auto &b : kButtons)
        if ((bits & b.bit) && n < max) snprintf(out[n++], 8, "%s", b.name);
    return n;
}

inline void SetHint(Hint &h, const char *label, const char *g0, const char *g1 = nullptr, const char *g2 = nullptr) {
    const char *g[3] = {g0, g1, g2};
    h.glyphs = 0;
    snprintf(h.join, sizeof(h.join), "+");
    for (const char *t : g)
        if (t) snprintf(h.glyph[h.glyphs++], sizeof(h.glyph[0]), "%s", t);
    snprintf(h.label, sizeof(h.label), "%s", label);
}

const int kMaxHints = 10;

// two controls for the two directions of a label ("Q / E  DOWN / UP")
inline void SetPair(Hint &h, const char *label, const char *g0, const char *g1) {
    SetHint(h, label, g0, g1);
    snprintf(h.join, sizeof(h.join), "/");
}

// the hint bar for the device used last: camera first, then the panel, photo, time, hide UI, exit
inline int BuildHints(Device device, const Keys &keys, Hint *out) {
    int n = 0;
    if (device == kPad) {
        SetHint(out[n++], "MOVE", "LS");
        SetPair(out[n++], "DOWN / UP", "LT", "RT");
        SetHint(out[n++], "SELECT", "DUD");
        SetHint(out[n++], "CHANGE", "DLR");
        SetHint(out[n++], "PHOTO", "A");
        SetHint(out[n++], "TIME", "B");
        SetHint(out[n++], "HIDE UI", "LB", "Y");
        char names[3][8];
        int k = PadNames(keys.padToggle, names, 3);
        if (k > 0) {
            Hint &h = out[n++];
            SetHint(h, "EXIT", names[0], k > 1 ? names[1] : nullptr, k > 2 ? names[2] : nullptr);
        }
    } else {
        char name[4][8];
        KeyName(keys.capture, name[0], sizeof(name[0]));
        KeyName(keys.time, name[1], sizeof(name[1]));
        KeyName(keys.ui, name[2], sizeof(name[2]));
        KeyName(keys.toggle, name[3], sizeof(name[3]));
        SetHint(out[n++], "MOVE", "WASD");
        SetPair(out[n++], "DOWN / UP", "Q", "E");
        SetHint(out[n++], "SELECT", "UD");
        SetHint(out[n++], "CHANGE", "LR");
        SetHint(out[n++], "PHOTO", name[0]);
        SetHint(out[n++], "TIME", name[1]);
        SetHint(out[n++], "HIDE UI", name[2]);
        SetHint(out[n++], "EXIT", name[3]);
    }
    return n;
}

// the device the hint bar follows: the one that gave input this loop; both or neither keep the last one
inline Device PickDevice(Device last, bool keyboardInput, bool padInput) {
    if (keyboardInput && !padInput) return kKeyboard;
    if (padInput && !keyboardInput) return kPad;
    return last;
}

// --------------------------------------------------------------- key repeat

// a held direction: one step on the press, then after kRepeatDelay one step every kRepeatRate seconds
const float kRepeatDelay = 0.4f, kRepeatRate = 0.08f;

struct Repeat {
    float held = -1;  // seconds held, -1 = up
};

inline int RepeatSteps(Repeat &r, bool down, float dt) {
    if (!down) {
        r.held = -1;
        return 0;
    }
    if (r.held < 0) {
        r.held = 0;
        return 1;
    }
    float before = r.held;
    r.held += dt;
    if (r.held < kRepeatDelay) return 0;
    // repeats due up to now minus those due up to the last loop
    int now = static_cast<int>((r.held - kRepeatDelay) / kRepeatRate) + 1;
    int was = before < kRepeatDelay ? 0 : static_cast<int>((before - kRepeatDelay) / kRepeatRate) + 1;
    return now - was;
}

// --------------------------------------------------------------- what the overlay draws

struct Frame {
    bool visible = false;
    Device device = kKeyboard;
    int sel = 0;
    char value[kRows][24];
    Hint hints[kMaxHints];
    int hintCount = 0;
    // feedback of a screenshot, drawn also while the panel is hidden
    float flash = 0;         // white over the scene, 0 .. 1
    float notice = 0;        // opacity of the message, 0 .. 1; 0 = none
    char noticeTitle[24] = "";
    char noticeText[64] = "";
};

// a photo was taken: a short flash, then a message for a few seconds once the file is written (or not). Real time in
// milliseconds since each began, so both also run while the game is frozen
const unsigned kFlashMs = 280;
const float kFlashPeak = 0.55f;
const unsigned kNoticeMs = 2600, kNoticeFadeMs = 350;

inline float FlashAlpha(unsigned long long ms) {
    if (ms >= kFlashMs) return 0;
    float left = 1 - static_cast<float>(ms) / kFlashMs;
    return kFlashPeak * left * left;
}

inline float NoticeAlpha(unsigned long long ms) {
    if (ms >= kNoticeMs) return 0;
    unsigned left = kNoticeMs - static_cast<unsigned>(ms);
    return left >= kNoticeFadeMs ? 1.0f : static_cast<float>(left) / kNoticeFadeMs;
}

inline void BuildFrame(Frame &f, const Menu &m, const Settings &s, Device device, const Keys &keys) {
    f.visible = true;
    f.device = device;
    f.sel = m.sel;
    for (int r = 0; r < kRows; ++r) RowValue(r, s, f.value[r], sizeof(f.value[r]));
    f.hintCount = BuildHints(device, keys, f.hints);
}

}  // namespace pmui
