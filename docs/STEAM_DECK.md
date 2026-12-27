# Steam Deck, Steam Machine and Linux

What was tried with this port, on which device, and what nobody has tried yet.

| | Steam Machine | Steam Deck OLED |
|---|---|---|
| System | SteamOS 3.9.10, Proton 11.0 | SteamOS 3.9.8, Proton 11.0 |
| Install | yes | yes, both ways, 567 of 567 files right |
| Both DLCs | played in parts, both end credits seen | started, seven rooms with 60 fps, see below. **Not played by hand yet** |

Desktop Linux: not tried yet.

**Release candidate 1 on the Steam Deck OLED** (2026-12-26, 1280x800 at 60 Hz, on the charger). A test plugin loaded the rooms, moved Lara and fired:

| Room | Frames per second | GPU load |
|---|---|---|
| Lara's Shadow: start, goo room, machine room, ceremony room | 60 | 27 to 43 %, with 8x anti-aliasing 38 to 61 % |
| Lara's Shadow: hall behind the machine room, two thralls attacking | 59 | 78 % |
| Beneath the Ashes: water wheel, dungeon | 59 to 60 | 41 to 45 %, dungeon with 8x anti-aliasing 64 % |

The picture fills the screen, no crash. Mean values over 15 to 20 seconds: short stutters do not show in them.

## Install

- **From a PC in your network:** the window on the PC does everything, see [INSTALL.md](INSTALL.md#with-the-window).
- **On the device:** `./install.sh` in Desktop Mode. The Steam version needs one step before, see
  [INSTALL.md](INSTALL.md#linux-and-the-steam-version). GOG does not.

Start the game once before the install, so that Steam makes its folders.

## Start

- No launch option is needed: with Proton 11.0 the DLCs are in the menu without one.
- If they are missing there although the install was fine, ModLoader did not load. Put this into *Properties* → *Launch options*:

      WINEDLLOVERRIDES="binkw32=n,b" %command%

- Do **not** copy a `d3d9.dll` from DXVK or dgVoodoo2 into the game folder. Proton brings DXVK with it.
- **Keep the game at 60 fps**, with V-Sync or the frame limit in the quick access menu (`...` button, *Performance*).

## Controls

The game knows Xbox pads only. Use a **gamepad** template of Steam Input. The doppelganger's shadow power is on LB / RB (L1 / R1),
her attacks are on X and Y.

## Where things are

`<library>` is the Steam library with the game: `~/.local/share/Steam`, or the card below `/run/media/deck/`.

| What | Path |
|---|---|
| Game folder | `<library>/steamapps/common/Tomb Raider Underworld/` |
| Saves | `<library>/steamapps/compatdata/8140/pfx/drive_c/users/steamuser/Documents/Eidos/Tomb Raider - Underworld/` |
| Settings | `<library>/steamapps/compatdata/8140/pfx/user.reg`, key `Software\\Crystal Dynamics\\Tomb Raider: Underworld` |

**After you moved the game to another drive** saves and language can be gone: Steam made a new prefix. The old one is still in the
old library, [INSTALL.md](INSTALL.md#6-if-something-goes-wrong) says how to copy the saves.

## Please report

- both DLCs on a Steam Deck, played by hand: the built-in controls, sound, battery, sleep and wake-up
- desktop Linux: distribution, graphics card, Proton version
