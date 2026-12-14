# Steam Deck and Linux (Proton): player guide

> [!WARNING]
> **Nobody has run the port on a Steam Deck or under Proton yet.** This page collects what is known about the stock
> game under Proton and what follows from how the port is built. Every point carries its level:
> **[tested]** = seen by a player of the stock game (source given), **[offline]** = follows from our code or files,
> **[untested]** = our best guess, not yet tried with the port. If you try it, please report in an issue (and say
> Deck or desktop Linux, Proton version, Steam or GOG): every report moves a point up.

## 1. The stock game under Proton

- Tomb Raider: Underworld is Steam app **8140** [tested: store page `store.steampowered.com/app/8140`].
- ProtonDB rates it **Gold** with strong confidence (99 reports, trending Platinum; checked 2026-12-15)
  [tested: <https://www.protondb.com/app/8140>]. No single Proton version is singled out in what we could read.
  Start with Steam's default Proton; if the game does not start, try *Proton Experimental*, then GE-Proton.
  Record the version that works in your report.
- Proton already translates Direct3D 9 to Vulkan with DXVK. Do **not** copy DXVK's or dgVoodoo's `d3d9.dll`
  into the game folder (those are Windows workarounds, see [TROUBLESHOOTING.md](TROUBLESHOOTING.md)) [offline].
- On first start the game opens a small setup dialog. It needs a mouse: on the Deck use the right trackpad (and R2
  or the trackpad click to press buttons) [tested: ProtonDB report, via our research notes].

## 2. ModLoader under Proton

ModLoader is an `.asi` plugin. Its release loads it through the Ultimate ASI Loader, shipped as **`binkw32.dll`** in
the game folder (it proxies the game's Bink video DLL) [offline: `docs/INSTALL.md`, ModLoader's `premake5.lua`].

Wine has no built-in `binkw32`, so the DLL in the game folder should load without any setting. If the DLC entries do
not appear under *Downloadable content*, ModLoader did not load: add this launch option (game *Properties* →
*General* → *Launch options*) [untested]:

```
WINEDLLOVERRIDES="binkw32=n,b" %command%
```

The same pattern is the known fix for proxies named `dinput8.dll` [tested by other mod communities, not for TRU].

## 3. Controls and Steam Input

TRU reads **XInput only**: it sees an Xbox 360 pad or nothing.

- **Desktop Linux with an Xbox-type pad:** turn Steam Input **off** for the game (*Properties* → *Controller* →
  *Disable Steam Input*). One ProtonDB report saw the pad detected but its inputs ignored with Steam Input on
  [tested: one report]; a Windows player also found the game smoother with it off [tested: Steam discussion
  `steamcommunity.com/app/8140/discussions/0/777534280312032726`].
- **Steam Deck built-in controls:** these always go through Steam Input; there is nothing to switch off. Pick a
  **gamepad** template (*Gamepad with Mouse Trackpad* keeps the trackpad for the setup dialog) so the game sees an
  Xbox 360 pad [untested with TRU].
- **Trade-off:** Steam Input off is the safe path, but you lose remapping, gyro, the Deck's back buttons and
  keyboard keys on the pad. Steam Input on gives you all of these, at the risk of the input problem above.

### Recommended community layout (Deck)

Only the publisher can set the official layout for app 8140, so this is a layout you build yourself and can share as a
community layout [untested]. The Deck's face buttons, bumpers and triggers sit where the Xbox 360 pad's do, so keep
them as **gamepad** buttons and add only:

| Deck control | Binding | Why |
|---|---|---|
| A / B / X / Y, L1 / R1, L2 / R2, sticks, D-pad | the same gamepad buttons | stock Xbox 360 layout |
| Right trackpad | mouse (click = left click) | first-run setup dialog, menus |
| Gyro (optional) | *as mouse*, while touching the right stick | fine aiming |
| L4 (back button) | keyboard **F10** | photo mode on / off (only if you installed it, see below) |
| R4 (back button) | keyboard **Left Shift** | DLC 2 shadow power, if the pad bumpers do not work for you |

**DLC 2 (Lara's Shadow), the doppelganger** [offline unless noted]:

- **Shadow power: hold RB or LB** (exe chain stage 47 `padshadow`, B308; Left Shift on the keyboard still works).
  Stage 47 was built and checked offline; the pad path has not been played yet.
- The attacks the DLC 2 player gained with the Xbox title update (records 141..147) read the same pad sources as on
  the Xbox: **X** and **Y** (keyboard **Q** and **E**), the shadow power on **RB / LB** (keyboard **Left Shift**), see
  `docs/ENGINE.md` 21.1. On the keyboard these were played in game (Q / E, Shift+E, finisher); the pad buttons
  through the same records are offline only.

**Photo mode** (`TruPhotoMode`, an optional `enhancement` extra, PR #153, not part of the port): version 0.1 is
keyboard only. **F10** enters and leaves it; inside it, W / A / S / D move, Q / E go down / up, the arrow keys look,
Z / C roll, X resets the roll, PgUp / PgDn change the field of view, Tab switches orbit / free camera, Backspace goes
back to the start view, Shift / Ctrl go fast / slow. On the Deck, bind these in a second **action layer** that L4
turns on together with F10 (for example: left stick = W A S D, right stick = arrow keys, L1 / R1 = Q / E,
D-pad up / down = PgUp / PgDn, A = Tab, B = Backspace) [untested]. Pad controls are planned for a later version.

## 4. 60 fps and the 1280×800 screen

- **Lock the game to 60 fps** (physics and camera are tied to the frame rate, see
  [TROUBLESHOOTING.md](TROUBLESHOOTING.md)).
  - Deck: *Quick Access* (`…` button) → *Performance* → *Framerate limit* **60** (refresh rate 60 Hz) [untested with TRU].
  - Desktop Linux: in-game V-Sync on a 60 Hz display, or the launch option `DXVK_FRAME_RATE=60 %command%` (DXVK's own
    limiter), or MangoHud's `fps_limit=60` [untested with TRU]. Combine with the ModLoader option as
    `DXVK_FRAME_RATE=60 WINEDLLOVERRIDES="binkw32=n,b" %command%`.
  - The `TruQoL` frame limiter extra (draft PR #135) has not been measured above 60 fps on any PC yet; do not rely on it.
- **Resolution:** choose **1280×800** in the setup dialog. The Deck screen is 16:10; the stock game's handling of 16:10
  (picture and HUD) has not been checked for the port. The `TruAspect` extra (PR #144) is the place for a fix; its
  16:10 check is still pending [untested].

## 5. Where things are on the Deck / Linux

`<library>` is the Steam library that holds the game: the internal drive is `~/.local/share/Steam`; a microSD card is
mounted under `/run/media/` (for example `/run/media/deck/<card name>/`, older SteamOS `/run/media/mmcblk0p1/`).

| What | Path |
|---|---|
| Game folder (`tru.exe`, `mods/`, `binkw32.dll`, `ModLoader.asi`) | `<library>/steamapps/common/Tomb Raider Underworld/` |
| Proton prefix ("the Windows of this game") | `<library>/steamapps/compatdata/8140/pfx/` |
| Saves (`Autosave.TRUSave`, `Savegame N.TRUSave`) | `<prefix>/drive_c/users/steamuser/Documents/Eidos/Tomb Raider - Underworld/` |
| Game settings (Windows registry) | `<prefix>/user.reg`, key `Software\\Crystal Dynamics\\Tomb Raider: Underworld` |
| Steam screenshots (Steam + R1 on the Deck, F12 on desktop) | `~/.local/share/Steam/userdata/<your id>/760/remote/8140/screenshots/` |

The save folder is the one the Windows game uses (`Documents\Eidos\Tomb Raider - Underworld`) [offline: Steam PC];
inside the prefix it is [untested]. The DLC writes its progress into `Autosave.TRUSave`: **back up the save folder**
before you play it. In desktop mode, Dolphin shows hidden folders (`.local`) with Ctrl+H.

## 6. Installing the port on Linux / Deck

The released installer is `install_dlc.py` (Python), described in [INSTALL.md](INSTALL.md) for Windows. A Linux / Deck
path (an `install.sh` plus a Python wizard) is **being prepared and is not final**; until it lands, follow INSTALL.md
with Linux paths. What is known:

- The offline tools run on Linux and macOS; the converter's audio step has been run on a Linux PC and on macOS
  [offline: PR #149]. Install the Python packages in a venv (`python3 -m venv venv && venv/bin/pip install bsdiff4
  numpy`); on the Deck do this in desktop mode, in your home folder (the SteamOS root is read-only).
- **Steamless** (step 2 of INSTALL.md) is a Windows .NET program. Run it on any Windows PC (the output is the same
  file, MD5 `56d1ce2dffa62f16354063da2df44d5a`) or under Wine [untested]. The GOG exe needs no Steamless.
- **ffmpeg with the XMA decoder** is needed for the DLC audio once the converter builds it on your PC (PR #149), and for
  the credits. We never ship it. On SteamOS: a static Linux build (for example BtbN's `ffmpeg-master-latest-linux64-gpl`
  from <https://github.com/BtbN/FFmpeg-Builds/releases>, unpacked in your home folder and passed with `--ffmpeg`), or
  a distribution package on desktop Linux. Check that the decoder is there: `ffmpeg -hide_banner -decoders | grep xma`
  must list `xma1`. Note: XMA decoding is not bit-exact across ffmpeg builds and CPUs; the installer's quality gate
  accepts that [offline: PR #149].
- The **credits movies** need RAD Video Tools, which is Windows only. Build them on a Windows PC and copy
  `credits_DLC1.bik` / `credits_DLC2.bik` into `mods/`, or try RAD under Wine [untested]. Without them the game stays
  black after each DLC's final cutscene.

## Open points (please report)

1. Does ModLoader load under Proton without `WINEDLLOVERRIDES`?
2. Which Proton version runs the port (start, menu, DLC 1, DLC 2)?
3. Pad on the Deck: all buttons, DLC 2 shadow power on RB / LB, attacks on X / Y.
4. The Deck's 60 fps limit and `DXVK_FRAME_RATE=60`: do boxes, ragdolls and the camera behave?
5. 1280×800: picture and HUD; with and without `TruAspect`.
6. Save path inside the prefix.
