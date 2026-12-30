// One site of UpdateLight 0x5c94a0 (retail v1.1 image: Steamless, GOG and the kit's exe chain have the same bytes).
// At 0x5c9504: esi = light instance, edi = scene-light interface, edx = level struct (byte +0x1f8 already tested).
// PC:   SetCastShadow(0); render light -> resource -> SetTexture(0)
// Xbox: SetCastShadow(level byte +0x1f9)                                      (TU 0x82279a24, retail 0x8227cddc)
#pragma once

namespace flash_parity {

const unsigned kSite = 0x005c9504;
const unsigned kSize = 40;

const unsigned char kStock[kSize] = {
    0x8b, 0x07,                                // mov eax, [edi]
    0x8b, 0x50, 0x58,                          // mov edx, [eax+58h]     SetCastShadow
    0x6a, 0x00,                                // push 0
    0x8b, 0xcf, 0xff, 0xd2,                    // mov ecx, edi / call edx
    0x8b, 0x07, 0x8b, 0x50, 0x60,              // mov eax, [edi] / mov edx, [eax+60h]     render light
    0x8b, 0xcf, 0xff, 0xd2,                    // mov ecx, edi / call edx
    0x8b, 0x10, 0x8b, 0xc8, 0x8b, 0x42, 0x1c,  // mov edx, [eax] / mov ecx, eax / mov eax, [edx+1ch]     resource
    0xff, 0xd0,                                // call eax
    0x8b, 0x10, 0x8b, 0xc8, 0x8b, 0x42, 0x20,  // mov edx, [eax] / mov ecx, eax / mov eax, [edx+20h]     SetTexture
    0x6a, 0x00, 0xff, 0xd0};                   // push 0 / call eax

// SetCastShadow(level byte +0x1f9); the beam texture is still removed, as on PC
const unsigned char kShadow[kSize] = {
    0x0f, 0xb6, 0x82, 0xf9, 0x01, 0x00, 0x00,  // movzx eax, byte [edx+1f9h]
    0x50, 0x8b, 0xcf, 0x8b, 0x07,              // push eax / mov ecx, edi / mov eax, [edi]
    0xff, 0x50, 0x58,                          // call [eax+58h]
    0x8b, 0x07, 0x8b, 0xcf, 0xff, 0x50, 0x60,  // mov eax, [edi] / mov ecx, edi / call [eax+60h]
    0x8b, 0x10, 0x8b, 0xc8, 0xff, 0x52, 0x1c,  // mov edx, [eax] / mov ecx, eax / call [edx+1ch]
    0x8b, 0x10, 0x8b, 0xc8, 0x6a, 0x00,        // mov edx, [eax] / mov ecx, eax / push 0
    0xff, 0x52, 0x20,                          // call [edx+20h]
    0x66, 0x90};

// the same, and the beam texture stays, as on the Xbox
const unsigned char kShadowTexture[kSize] = {
    0x0f, 0xb6, 0x82, 0xf9, 0x01, 0x00, 0x00, 0x50, 0x8b, 0xcf, 0x8b, 0x07, 0xff, 0x50, 0x58,
    0xeb, 0x17,                                // jmp 0x5c952c
    0x90, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90,
    0x90, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90};

// Two more sites, only for the test plugin (TruFlashParity 0.2).
// The per-draw light list: call 0x505530(all lights, count, shadow lights, count, x). The selector 0x504cc0 walks "all
// lights" in this order and keeps at most three that cast; the fourth is left out of the draw, light and all (0x504e56).
const unsigned kLightsSite = 0x005076c2;
const unsigned char kLights[5] = {0xe8, 0x69, 0xde, 0xff, 0xff};
// The flashlight's mode picker, once per frame while it is on: cmp byte [0xed00aa], 0 (dark zone). Dark = the spot with
// its shadow (mode 2), bright = a point light only, which never casts (mode 1); PC and Xbox do the same.
const unsigned kZoneSite = 0x006b17ef;
const unsigned char kZone[7] = {0x80, 0x3d, 0xaa, 0x00, 0xed, 0x00, 0x00};

// Only for the test pictures (Pairs): the one call of 0x512f30, scene list 0x400, after the opaque scene is drawn.
const unsigned kListSite = 0x0051538e;
const unsigned char kList[5] = {0xe8, 0x9d, 0xdb, 0xff, 0xff};

}  // namespace flash_parity
