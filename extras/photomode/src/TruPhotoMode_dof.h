// TruPhotoMode_dof.h - the photo mode's own depth of field, as plain memory work on the engine's effect: no Windows and
// no Direct3D here, so test/dof_check.cpp compiles it alone.
//
// The engine has the effect already (PCColorDOFEffect): a blurred half-size copy of the scene is drawn over the scene,
// its opacity taken for each pixel from a 256-byte palette over the depth between a near and a far value (0x5177e0,
// pixel shader: saturate(depth * c79.x + c79.y) -> palette -> alpha * vertex alpha). The scene's own data only soften the
// far background. The photo mode fills the same fields with a palette made from a focus distance, right before the engine
// queues the draw (0x517570), so nothing has to be put back: the engine resets the effect for every scene (0x517230).
#pragma once

#include <math.h>
#include <string.h>

namespace pmdof {

typedef unsigned char Byte;

// effect fields (offline: 0x516e70 update, 0x517230 reset, 0x517570 finish, 0x5172b0 drawable builder)
const unsigned kBlurWeight = 0x4;      // sum of weights of the blurred copy's curves and tint; the finish fills up to 1
const unsigned kPaletteWeight = 0x8;   // the same for the palette and the near / far values
const unsigned kGradeWeight = 0xc;     // the same for the colour curves
const unsigned kGrade = 0x10;          // colour curves of the scene, 0x900 bytes: 3 x 3 tables of 256
const unsigned kBlurCurves = 0x910;    // the same for the blurred copy
const unsigned kPalette = 0x1210;      // depth -> opacity of the blurred copy
const unsigned kRadius = 0x1310;
const unsigned kAmount = 0x1314;       // 0 .. 1, times the palette
const unsigned kTint = 0x1318;         // multiplied with the blurred copy
const unsigned kPaletteOn = 0x131c;    // byte
const unsigned kGradeOn = 0x131d;      // byte
const unsigned kActive = 0x131e;       // byte: the finish queues the draw only with it
const unsigned kNear = 0x1320, kFar = 0x1324;
const unsigned kRadiusScale = 0x1330;  // set at device creation (0.75 on PC; 2.0 with TruDoF)
const unsigned kLookup = 0x1534;       // the palette's texture; made only with the game's depth of field switched on
const unsigned kEffectSize = 0x1540;

const float kBlurMax = 4.0f;           // the blur has four levels (0x519f20 clamps there)
const float kFocusMin = 20.0f, kFocusMax = 20000.0f;
const float kRamp = 0.5f;              // from sharp to fully blurred, in focus distances

template <typename T> T &Field(Byte *effect, unsigned at) { return *reinterpret_cast<T *>(effect + at); }

// how blurred a point at view depth z is, 0 .. 1: sharp within `range` focus distances of the focus, then a soft ramp
inline float BlurAt(float z, float focus, float range) {
    float d = (fabsf(z - focus) / focus - range) / kRamp;
    d = d < 0 ? 0 : (d > 1 ? 1 : d);
    return d * d * (3 - 2 * d);
}

// the palette covers depth 0 .. far and holds its last value beyond (the shader saturates), so far only has to reach
// the end of the ramp: that keeps the 256 steps fine around the focus
inline float PaletteFar(float focus, float range) { return focus * (1 + range + kRamp) * 1.02f; }

inline void MakePalette(float focus, float range, Byte *palette) {
    float far_ = PaletteFar(focus, range);
    for (int i = 0; i < 256; ++i) {
        float z = (i + 0.5f) / 256 * far_;  // the depth that samples the middle of entry i
        palette[i] = static_cast<Byte>(BlurAt(z, focus, range) * 255 + 0.5f);
    }
    palette[255] = 255;
}

// the blurred copy is taken before the scene's colour curves run, so it needs the same curves: the ones of this frame,
// filled up with the identity as the engine does for the scene (0x51760d); without colour curves the identity
inline void MatchGrade(Byte *effect) {
    Byte *to = effect + kBlurCurves;
    const bool grade = Field<Byte>(effect, kGradeOn) != 0;
    float rest = grade ? 1 - Field<float>(effect, kGradeWeight) : 1;
    if (grade) memcpy(to, effect + kGrade, 0x900);
    else memset(to, 0, 0x900);
    if (!(rest > 0)) return;
    for (int c = 0; c < 3; ++c) {
        Byte *row = to + c * 0x400;  // red from red, green from green, blue from blue
        for (int i = 0; i < 256; ++i) {
            int v = row[i] + static_cast<int>(i * rest);  // cut off, as the engine does (0x512c80)
            row[i] = static_cast<Byte>(v > 255 ? 255 : v);
        }
    }
}

inline void Off(Byte *effect) { Field<float>(effect, kAmount) = 0; }  // the draw skips the blur, colour curves still run

// blur: 0 .. kBlurMax in blur levels, whatever scale the effect was made with
inline void Focus(Byte *effect, float focus, float range, float blur) {
    float scale = Field<float>(effect, kRadiusScale);
    if (!(scale > 0.01f)) scale = 0.75f;
    MakePalette(focus, range, effect + kPalette);
    MatchGrade(effect);
    Field<float>(effect, kNear) = 0;
    Field<float>(effect, kFar) = PaletteFar(focus, range);
    Field<float>(effect, kRadius) = blur / scale;
    Field<float>(effect, kAmount) = 1;
    Field<unsigned>(effect, kTint) = 0xffffff;
    Field<float>(effect, kBlurWeight) = 1;
    Field<float>(effect, kPaletteWeight) = 1;
    Field<Byte>(effect, kPaletteOn) = 1;
    Field<Byte>(effect, kActive) = 1;
}

}  // namespace pmdof
