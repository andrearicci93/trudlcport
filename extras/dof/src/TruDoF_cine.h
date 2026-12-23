// TruDoF_cine.h - where the focus of a cutscene shot goes. Reads the game's cutscene object, its actors' bones and the
// active camera; no Windows here, so test/cine_check.cpp compiles it alone and feeds it made-up memory.
//
// The game has its own cutscene focus (0x4547d0: camera key flag bit 6), but no cutscene of the base game or of the DLC
// switches it on, on the Xbox 360 either. So this is an addition (enhancement), off by default: the character that fills
// the shot is kept sharp, and the closer the framing, the softer the rest.
#pragma once

#include "TruDoF_effect.h"

namespace dofcine {

typedef unsigned char Byte;

// cutscene object ([0xe7f1c0]); offsets read from 0x456580 (header), 0x455910 (camera) and 0x453b50 (is it playing)
const unsigned kFrame = 0x2c;       // int, -1 = no frame yet
const unsigned kActorCount = 0x40, kActors = 0x44, kActorSize = 0xb0;
const unsigned kActorId = 0x0, kActorBones = 0x8, kActorInstance = 0x34;
const unsigned kCameraCount = 0x48;  // 0 = a scene without its own camera (in-game talk)
const unsigned kCut = 0xdc;          // byte: this frame is the first of a shot
const unsigned kRuns = 0xdd;         // byte
// instance
const unsigned kInstanceFlags = 0x14, kInstanceHidden = 0x800;
const unsigned kInstanceMatrices = 0x90;  // 64 bytes per bone, translation in column 3 (+0x30)
// camera: transform +0x10 (columns: right, down, forward, position), vertical field of view +0xb0
const unsigned kCamTransform = 0x10, kCamFov = 0xb0;

const int kCharacterBones = 50;     // characters have 63 and more bones, the largest prop 34
const int kMaxBones = 256, kMaxActors = 64;
const float kNearest = 15;          // closer bones are behind the lens
const float kSharpRange = 0.20f;    // kept sharp around the focus: 0.8 .. 1.25 focus distances (dofx::BlurAt)
const float kCloseUp = 260;         // half height of the frame at the subject: full blur up to here, slowly less when wider
const float kFull = 1.2f;           // blur levels at strength 1 (played: 3.0 far too strong, 1.5 still a little)
const float kLeast = 0.25f;         // up to this the scene's own depth of field stays; from here the blur fades in ...
const float kWhole = 0.90f;         // ... and is laid on fully from here, so shots differ in degree, not on / off
const float kGlide = 0.45f;         // seconds: focus pull within a shot
const float kSwitch = 1.6f;         // within a shot another character must fill it this much more to take the focus

template <typename T> const T &At(const Byte *p, unsigned at) { return *reinterpret_cast<const T *>(p + at); }

struct Shot {
    int actor;       // index, -1 = nobody
    unsigned id;
    float depth;     // view depth of the middle of its visible bones
    float score;     // how much it fills the middle of the frame
    float framing;   // half height of the frame at that depth, in world units
};

struct State {
    bool on = false;
    unsigned id = 0;
    float focus = 0, blur = 0;
    float pos[3] = {0, 0, 0}, forward[3] = {0, 0, 0};
};

inline float Dot3(const float *a, const float *b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }

inline float Median(float *v, int n) {  // insertion sort: n is at most 256
    for (int i = 1; i < n; ++i) {
        float x = v[i];
        int k = i - 1;
        for (; k >= 0 && v[k] > x; --k) v[k + 1] = v[k];
        v[k + 1] = x;
    }
    return v[n / 2];
}

// one character: bones inside the frame, each weighted by how near the middle it is
inline bool Look(const Byte *instance, int bones, const float *cam, float tanX, float tanY, Shot *out) {
    const float *m = At<const float *>(instance, kInstanceMatrices);
    if (!m || (At<unsigned>(instance, kInstanceFlags) & kInstanceHidden)) return false;
    if (bones > kMaxBones) bones = kMaxBones;
    float depth[kMaxBones], sum = 0;
    int seen = 0;
    for (int i = 0; i < bones; ++i) {
        const float *t = m + i * 16 + 12;
        float d[3] = {t[0] - cam[12], t[1] - cam[13], t[2] - cam[14]};
        float z = Dot3(d, cam + 8);
        if (!(z > kNearest && z < 1e6f)) continue;
        float x = fabsf(Dot3(d, cam)) / (z * tanX), y = fabsf(Dot3(d, cam + 4)) / (z * tanY);
        if (!(x < 1 && y < 1)) continue;
        sum += (1 - x * x) * (1 - y * y);
        depth[seen++] = z;
    }
    if (seen < 3) return false;
    out->depth = Median(depth, seen);
    out->framing = out->depth * tanY;
    out->score = sum / bones * (out->depth > 1500 ? 1500 / out->depth : 1);
    return true;
}

inline bool Playing(const Byte *cine) {
    return At<Byte>(cine, kRuns) != 0 && At<int>(cine, kFrame) != -1 && At<int>(cine, kCameraCount) > 0;
}

// the character the shot is about; `held` = the one in focus now (0 = none), kept unless another is clearly ahead
inline Shot Choose(const Byte *cine, const Byte *camera, float aspect, unsigned held) {
    Shot best = {-1, 0, 0, 0, 0}, now = best;
    float fov = At<float>(camera, kCamFov);
    if (!(fov > 0.01f && fov < 3.0f)) return best;
    if (!(aspect > 0.5f && aspect < 8)) aspect = 16.0f / 9;
    float tanY = tanf(fov / 2), tanX = tanY * aspect;
    const float *cam = reinterpret_cast<const float *>(camera + kCamTransform);
    float len = Dot3(cam + 8, cam + 8);
    if (!(len > 0.9f && len < 1.1f)) return best;
    int n = At<int>(cine, kActorCount);
    const Byte *actors = At<const Byte *>(cine, kActors);
    if (!actors || n > kMaxActors) return best;
    for (int i = 0; i < n; ++i) {
        const Byte *a = actors + i * kActorSize;
        const Byte *instance = At<const Byte *>(a, kActorInstance);
        int bones = At<int>(a, kActorBones);
        if (!instance || bones < kCharacterBones) continue;
        Shot s = {i, At<unsigned>(a, kActorId), 0, 0, 0};
        if (!Look(instance, bones, cam, tanX, tanY, &s) || s.score < 0.02f) continue;
        if (s.score > best.score) best = s;
        if (held && s.id == held) now = s;
    }
    return now.actor >= 0 && best.score < now.score * kSwitch ? now : best;
}

inline float BlurFor(const Shot &s, float strength) {
    float b = kFull * strength * (s.framing > kCloseUp ? sqrtf(kCloseUp / s.framing) : 1);
    return b > dofx::kBlurMax ? dofx::kBlurMax : b;
}

inline float AmountFor(float blur) {
    float a = (blur - kLeast) / (kWhole - kLeast);
    return a < 0 ? 0 : (a > 1 ? 1 : a);
}

// a new shot: the stream says so, or the camera jumped (a dropped frame can hide the mark)
inline bool IsCut(const Byte *cine, const Byte *camera, const State &st) {
    if (!st.on || At<Byte>(cine, kCut)) return true;
    const float *cam = reinterpret_cast<const float *>(camera + kCamTransform);
    float d[3] = {cam[12] - st.pos[0], cam[13] - st.pos[1], cam[14] - st.pos[2]};
    return Dot3(d, d) > 150.0f * 150.0f || Dot3(cam + 8, st.forward) < 0.95f;
}

// one drawn frame; true = the effect is to be written with st->focus and st->blur
inline bool Step(const Byte *cine, const Byte *camera, float aspect, float strength, float dt, State *st, Shot *shot,
                 bool *cut) {
    *cut = IsCut(cine, camera, *st);
    *shot = Choose(cine, camera, aspect, *cut ? 0 : st->id);
    // nobody in a new shot: no blur; the character has left a running shot: the focus stays where it was
    float blur = shot->actor >= 0 ? BlurFor(*shot, strength) : (*cut ? 0 : st->blur);
    if (*cut) {
        st->focus = shot->depth;
        st->blur = blur;
    } else {
        float k = dt > 0 ? 1 - expf(-dt / kGlide) : 0;
        if (shot->actor >= 0) st->focus = st->focus > 0 ? st->focus + (shot->depth - st->focus) * k : shot->depth;
        st->blur += (blur - st->blur) * k;
    }
    const float *cam = reinterpret_cast<const float *>(camera + kCamTransform);
    memcpy(st->pos, cam + 12, sizeof(st->pos));
    memcpy(st->forward, cam + 8, sizeof(st->forward));
    st->id = shot->id;
    st->on = true;
    return st->blur > kLeast && st->focus > kNearest;
}

}  // namespace dofcine
