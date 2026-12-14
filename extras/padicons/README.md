# TruPadIcons: controller button icons (design, issue #154)

Optional extra, category `qol` (the Xbox only had Xbox icons; see the category note at the end). Status: **design and
offline findings only, nothing to install yet.** Player-facing name: "PlayStation, Switch, Deck button icons".

Goal: the button prompts in the game's texts ("Press [A] to ...", the cheat codes, the vehicle hints, the menu bar
"[A] EQUIP [B] BACK") show the buttons of the pad the player holds: Xbox 360, PlayStation, Nintendo Switch or Steam
Deck, chosen automatically where possible and by hand in the ini.

Levels as in `AGENTS.md`: **offline** = proven by the exe, the data or a tool here; **in game** = seen; **hypothesis**.

## How the game shows a button prompt

| Fact | Level |
|---|---|
| The UI texts (`locals.bin`) write a prompt as one code point in U+1800..U+182E, the same in the PC files and in the Xbox title update: e.g. `Press U+1828 to accelerate`, `To alter challenge settings, press U+1810`, `U+182A EQUIP`, `U+182B BACK`. 24 different code points are used in the PC English texts | offline (`locals.bin`, PC bigfile and Xbox TU) |
| The font record in `generalbank.drm` (PC DTP 46, Xbox title update DTP 47; 12-byte glyph records: code point, width, x, y) has a glyph for U+1800..U+1825 and U+18AF, on font page texture 110. On the PC that page is a 512 x 256 DXT5 texture holding the **Xbox 360 button pictures** (X, Y, B, A, LB, LT, RB, RT, D-pad arrows, sticks and stick clicks, Start, Back, stick directions, the ringed A); the letters are on page 109 (1024 x 256) | offline (`tools/padicons_sites.py --data`; the page was decoded and looked at, not committed) |
| On the Xbox those code points are drawn as these glyphs: the icons | offline (TU font record; the Xbox draws text through the font only) |
| The PC exe does not draw them. Its prompt expansion (0x5a7c90..0x5a7df2) takes every character in [U+1800, U+18B0) (bounds at 0x851628), maps `char - 0x1800` (at most 0x2e) through the table 0x8a9ef8 to an engine button code (U+1800 -> 1 = X, U+1801 -> 0 = Y, U+1802 -> 2 = B, U+1803 -> 3 = A, U+1804 -> 6 = LB, U+1805 -> 4 = LT, U+1806 -> 7 = RB, U+1807 -> 5 = RT, U+1808..U+180B -> D-pad, U+180E / U+180F -> L3 / R3, U+1810 -> Start, U+1811 -> Back, ...; U+182A..U+182C -> keyboard Enter / Esc / Backspace, turned into A / B / Y while a pad is in use), asks the current input device `[[0xa02b68] + 8]` for the name of that code (vtable +0x20 = 0x483210: `[device + 8 + code * 4]`) and writes the name between two ESC (0x1b) characters instead of the code point | offline (exe, `tools/padicons_sites.py`) |
| The XInput device (`PCXInputDevice`, vtable 0x844dcc) names its buttons in plain English: "X Button", "B Button", "A Button", "Left Trigger", "Right Shoulder", "Start Button", "DPad Up", ... (constructor 0x484540); the keyboard device names its keys | offline (exe) |
| So the PC 1.1 with a pad shows the **name** ("A Button") where the Xbox shows the **picture**, although the picture is in its own font page | hypothesis (to see in game: what a prompt looks like with a pad, and how the ESC part is drawn) |
| The notifier banners fixed in B292 showed in game "with the pad button icon still missing" (`docs/ENGINE.md`, UI init fix rows) - consistent with the above | in game (contributor's tree), cause = hypothesis |

## Design

Two layers, one lever each.

### Layer 1: pictures instead of names (runtime, one hook)

While the XInput pad is the current input device (`[[0xa02b68] + 8]` has the vtable 0x844dcc), the plugin lets a
prompt character whose table entry is a pad code (0..0x18) go to the font unchanged (the path at 0x5a7de1, "append the
character as it is"), so the font draws its own glyph. With the keyboard, or for the keyboard codes > 0x80, nothing
changes (the key names stay). One code write: a 5-byte hook at 0x5a7cc8 (`mov eax, [esi*4 + 0x8a9ef8]`, the point where
the index is known) that jumps to 0x5a7de1 in that case and otherwise replays the instruction. Guards: the seven sites
of `extra.json` (the range test, the index / table read, the device call, the ESC wrapping, the plain path, the name
lookup, the XInput vtable slot) plus the table, the bounds and the name strings by value.

With only this layer the PC shows the Xbox 360 pictures, as the Xbox does.

### Layer 2: other icon sets (runtime page swap, our own art)

The icon set is the 512 x 256 font page 110. A set = a page of the same size and format whose glyph cells (x, y,
width, row height 47 on the PC page) hold another pad's buttons:

| Set | South / east / west / north | Shoulders / triggers | Start / Back | Note |
|---|---|---|---|---|
| Xbox 360 (default) | the game's own page | | | layer 1 only |
| PlayStation | cross / circle / square / triangle | L1 / L2 / R1 / R2 | Options / Share (Create) | shape symbols only, no logo |
| Switch | B / A / Y / X (positional: the south button is B) | L / ZL / R / ZR | + / - | positional, as FusionFix / Unleashed do |
| Steam Deck | A / B / X / Y | L1 / L2 / R1 / R2 | Menu / View | |

- **Mechanism (chosen)**: the plugin swaps the 131 096 bytes of section data of texture 110 when the generalbank
  section is loaded, before the texture is created, with a page built from our art (same PCD9 header, DXT5). The page
  is built once by a tool from our PNG art and **the cell layout read from the player's own generalbank** (the glyph
  table of DTP 46, read by `tools/padicons_sites.py`), so no game data is shipped. Finding the section load point is
  the first research step of layer 2 (a hook where the DRM loader resolves texture sections, guarded like the others).
- **Rejected**: an install-time data extra that rewrites `generalbank.drm`, or a ModLoader whole-file override - the
  core chain already rewrites `generalbank.drm`, and an extra never changes a core file (`extras/README.md`).
- **Art**: Kenney Input Prompts 1.5a (https://kenney.nl/assets/input-prompts), **CC0 1.0**: PlayStation 1-5,
  Switch, Steam Deck, Xbox and generic sets as PNG and SVG. Only CC0 art and our own drawings; no Sony, Nintendo or
  Valve artwork, no platform logos in the release or in this repository (the face-button shapes are used to tell the
  player which button to press). The art goes into `extras/padicons/art/` with Kenney's licence file and the exact
  pack version; credited in the manifest and the release notes although CC0 does not require it.
- **Choice of set** (`TruPadIcons.ini`): `Set=auto|xbox|playstation|switch|deck`. XInput reports every pad as an Xbox
  pad (Steam Input and DS4Windows translate a PlayStation pad into one), so `auto` cannot see the real pad through
  XInput. `auto` therefore: Steam Deck when the environment variable `SteamDeck=1` is set (Steam sets it on the Deck);
  PlayStation / Switch when a HID device with the Sony (054C) / Nintendo (057E) vendor id is present (SetupAPI
  enumeration, which still sees the physical pad behind Steam Input / DS4Windows); else Xbox. The manual setting always
  wins. These `auto` rules are hypotheses until tested on each setup.
- **Stick-direction glyphs** (U+1814..U+1825: a stick with an arrow) are composed from the set's stick picture and an
  arrow, as on the original page.

## Manifest and gate

`extra.json` lists the seven guard sites (no write yet: the layer 1 hook site 0x5a7cc8 lies inside the guarded range
0x5a7cb1); `tools/padicons_sites.py EXE --write extras/padicons/extra.json` regenerates them. `files` is empty until
the plugin exists.

Checks (offline): `tools/padicons_sites.py` 7 sites + table / bounds / names PASS on Steamless `56d1ce2d`, core stage
52 `c2b13f5f` and B270 `2b7ee74c`; `--selftest` PASS (a changed byte in any site or in the table turns it red);
`--data` PASS on the PC bigfile and the Xbox title update (39 button glyphs, page 110 512 x 256 DXT5), and FAIL when one
glyph is removed (harness check). `tools/extras_check.py` on the core exe: see the PR.

## Order of work (one lever at a time)

1. In game, today's PC with a pad: photograph a prompt (a cheat text in the extras menu, the vehicle hint, the menu
   bar) - confirms the "name instead of picture" hypothesis and shows how the ESC part is drawn.
2. Layer 1 plugin (Xbox pictures); one in-game check: the same prompts show the Xbox icons, keyboard unchanged.
3. Layer 2 research: the section load point of texture 110; build tool for a page from PNG art + the player's cell
   layout; Kenney art vendored with its licence.
4. Layer 2 plugin with `Set=`; one in-game check per set; `auto` on Windows (Xbox pad, DualSense via Steam Input) and on
   the Deck.

## Category

`qol` per the research (#154): only the look of the prompts changes, for the pad the player holds. Layer 1 alone
(Xbox pictures instead of English names) is what the Xbox shows, so it could also be filed as `parity` with the
evidence above; the maintainer decides.
