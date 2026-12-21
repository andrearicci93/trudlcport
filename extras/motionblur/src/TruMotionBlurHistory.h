// TruMotionBlur: the matrices of the last frames per object and batch, and which of them the trail starts from.
// No Windows or D3D types, so test/mb_offline_test.cpp runs it on simulated frame rates.
#pragma once
#include <string.h>
#include <math.h>

const float kShutter = 1.0f / 30.0f;    // the Xbox blurs over one frame at 30 fps, never more than 1/30 s
const float kMaxScale = 3.0f;
const int kSnaps = 10, kEntries = 192;

struct Snap { double t; float vp[16], at[3], pal[42 * 4][4]; };     // at = the object's origin on screen (x / w, y / w, w)

// share of the way back to a sample `age` seconds old: all of it up to the shutter time, less beyond (Xbox: min(1, 1 / (30 dt)))
inline float TrailStrength(float age, float scale) {
    const float shutter = kShutter * scale;
    return age > shutter ? shutter / age : 1.0f;
}

struct Entry {
    unsigned long key, part; long frame; double seen; float at[3];
    int count, head;                    // ring: head = the next slot to write
    Snap snap[kSnaps];

    // the newest sample that is at least as old as the shutter time (5 % tolerance; TrailStrength cuts the rest off), or the
    // oldest one when the history is still shorter; null = no history
    const Snap *Pick(double now, float shutter, float *age) const {
        const Snap *best = nullptr;
        for (int i = 1; i <= count; ++i) {                              // newest first
            best = &snap[(head - i + kSnaps) % kSnaps];
            *age = static_cast<float>(now - best->t);
            if (*age >= shutter * 0.95f) break;
        }
        return best;
    }

    // samples are kept at least a ninth of the shutter time apart, so the ring reaches back far enough at any frame rate
    void Push(double now, float shutter, const float *vp, const float *where, const float *pal, int rows) {
        if (count && now - snap[(head - 1 + kSnaps) % kSnaps].t < shutter / (kSnaps - 1)) return;
        Snap &s = snap[head];
        s.t = now;
        memcpy(s.vp, vp, sizeof(s.vp)); memcpy(s.at, where, sizeof(s.at)); memcpy(s.pal, pal, rows * 4 * sizeof(float));
        head = (head + 1) % kSnaps;
        if (count < kSnaps) ++count;
    }
};

struct History {
    Entry entry[kEntries];

    // the entry of a batch in this frame. Its history is dropped when the batch was not drawn in the previous frame, after a
    // pause, and when the object jumps on screen from one frame to the next (camera cut, teleport)
    Entry *Find(unsigned long key, unsigned long part, long frame, double now, const float *at, bool *cut) {
        Entry *e = nullptr, *old = &entry[0];
        for (Entry &x : entry) {
            if (x.key == key && x.part == part) { e = &x; break; }
            if (x.frame < old->frame) old = &x;
        }
        if (!e) { e = old; e->key = key; e->part = part; e->count = e->head = 0; e->frame = frame - 2; }
        if (e->frame == frame) return e;
        const bool gap = e->frame != frame - 1 || now - e->seen > 0.25;
        const float dx = at[0] - e->at[0], dy = at[1] - e->at[1];
        const bool jump = !gap && at[2] > 0.0f && e->at[2] > 0.0f && (fabsf(at[0]) < 1.5f || fabsf(e->at[0]) < 1.5f) &&
                          (dx * dx + dy * dy > 0.49f || at[2] > 2.0f * e->at[2] || 2.0f * at[2] < e->at[2]);
        if (gap || jump || (at[2] > 0.0f) != (e->at[2] > 0.0f)) { e->count = e->head = 0; if (cut && jump) *cut = true; }
        e->frame = frame; e->seen = now;
        memcpy(e->at, at, sizeof(e->at));
        return e;
    }
};
