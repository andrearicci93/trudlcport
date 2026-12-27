// TruDoF_effect.h - writes a focus of our own into the engine's depth-of-field effect. Plain memory work: no Windows and
// no Direct3D here, so test/cine_check.cpp compiles it alone. The same fields as the photo mode's module
// (extras/photomode/src/TruPhotoMode_dof.h, written by the same author), with a longer curve; kept as a copy so that
// neither extra needs the other.
//
// The engine draws a blurred half-size copy of the scene over the scene; its opacity per pixel comes from a 256-byte
// palette over the depth between a near and a far value (0x5177e0). The engine clears the effect for every scene
// (0x517230), so nothing has to be put back.
#pragma once

#include <math.h>
#include <string.h>

namespace dofx {

typedef unsigned char Byte;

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
const unsigned kRadiusScale = 0x1330;  // set at device creation
const unsigned kLookup = 0x1534;       // the palette's texture; made only with the game's depth of field switched on
const unsigned kEffectSize = 0x1540;

const float kBlurMax = 4.0f;           // the blur has four levels (0x519f20 clamps there)
const float kReach = 8.0f;             // fully blurred from this many focus distances on

template <typename T> T &Field(Byte *effect, unsigned at) { return *reinterpret_cast<T *>(effect + at); }

// how blurred a point at view depth z is, 0 .. 1. Grows as a lens does behind the focus (1 - focus / z: half of it at
// twice the distance, the rest slowly), so near and far backgrounds differ; the same curve mirrored in front of it.
// Sharp up to `range` on that scale (0.2: from 0.8 to 1.25 focus distances)
inline float BlurAt(float z, float focus, float range) {
    float d = fabsf(z - focus) / (z > focus ? z : focus);
    d = (d - range) / (1 - 1 / kReach - range);
    d = d < 0 ? 0 : (d > 1 ? 1 : d);
    return d * d * (3 - 2 * d);
}

// the shader holds the last entry beyond far
inline float PaletteFar(float focus) { return focus * kReach; }

inline void MakePalette(float focus, float range, Byte *palette) {
    float far_ = PaletteFar(focus);
    for (int i = 0; i < 256; ++i)
        palette[i] = static_cast<Byte>(BlurAt((i + 0.5f) / 256 * far_, focus, range) * 255 + 0.5f);
    palette[255] = 255;
}

// the blurred copy is taken before the scene's colour curves run, so it needs the same curves, filled up with the
// identity as the engine does for the scene (0x51760d)
inline void MatchGrade(Byte *effect) {
    Byte *to = effect + kBlurCurves;
    const bool grade = Field<Byte>(effect, kGradeOn) != 0;
    float rest = grade ? 1 - Field<float>(effect, kGradeWeight) : 1;
    if (grade) memcpy(to, effect + kGrade, 0x900);
    else memset(to, 0, 0x900);
    if (!(rest > 0)) return;
    for (int c = 0; c < 3; ++c) {
        Byte *row = to + c * 0x400;
        for (int i = 0; i < 256; ++i) {
            int v = row[i] + static_cast<int>(i * rest);
            row[i] = static_cast<Byte>(v > 255 ? 255 : v);
        }
    }
}

inline void Off(Byte *effect) { Field<float>(effect, kAmount) = 0; }  // no blur; the colour curves still run

// blur: 0 .. kBlurMax in blur levels, whatever scale the effect was made with; amount: 0 .. 1, how much of it is laid
// over the scene
inline void Focus(Byte *effect, float focus, float range, float blur, float amount) {
    float scale = Field<float>(effect, kRadiusScale);
    if (!(scale > 0.01f)) scale = 0.75f;
    MakePalette(focus, range, effect + kPalette);
    MatchGrade(effect);
    Field<float>(effect, kNear) = 0;
    Field<float>(effect, kFar) = PaletteFar(focus);
    Field<float>(effect, kRadius) = blur / scale;
    Field<float>(effect, kAmount) = amount;
    Field<unsigned>(effect, kTint) = 0xffffff;
    Field<float>(effect, kBlurWeight) = 1;
    Field<float>(effect, kPaletteWeight) = 1;
    Field<Byte>(effect, kPaletteOn) = 1;
    Field<Byte>(effect, kActive) = 1;
}

}  // namespace dofx
