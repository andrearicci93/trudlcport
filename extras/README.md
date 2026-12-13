# Extras

Optional features on top of the core port. The core is the DLC as on the Xbox with the title update (data build chain
plus exe chain); it is mandatory and never depends on an extra. An extra is:

- **optional and off by default**: the player switches each one on by itself;
- **on top of the core**: it never changes a core file in place (no exe chain stage, no edited DRM); runtime code is an
  ASI plugin that patches `tru.exe` in memory, loaded by the ASI loader (`binkw32.dll`) next to ModLoader;
- **checked**: before it writes, the plugin compares the bytes at every site with the bytes it expects and refuses
  (writes nothing) when they differ; the same sites are listed in its `extra.json`, so `tools/extras_check.py` can
  prove offline that they still match the core exe;
- **removable**: uninstalling it (deleting its files, or a registry value back to the recorded old value) restores
  the core exactly.

Categories (see `AGENTS.md`): `parity` = the Xbox does it and the PC does not, with Xbox evidence (lives on `main`);
`enhancement` = the Xbox does not do it (lives on the `extras-enhancement` branch, opt-in).

## Layout

    extras/<id>/extra.json     manifest (below)
    extras/<id>/src/...        plugin source, ini and README (with the plugin's PR)

## extra.json

| Field | Meaning |
|---|---|
| `id` | short name, also the folder name |
| `name`, `version` | plugin name and version the sites were taken from |
| `category` | `parity` or `enhancement` |
| `source` | where the code comes from (repository URL at a commit), author, licence |
| `exe` | the exe the sites were written against (`steamless-56d1ce2d` = Steam v1.1 Steamless output = normalised GOG) |
| `tested` | list of `{build, core, level, note}`: game build (`steam` / `gog`), core data + exe it ran on, `in game` / `offline` |
| `files` | files the installer copies next to `tru.exe` (e.g. `TruFlashShadow.asi`, `TruFlashShadow.ini`) |
| `registry` | registry values the extra sets (key, name, type, value); the installer records the old value |
| `sites` | every exe location the plugin reads to decide, or writes |

One site:

| Field | Meaning |
|---|---|
| `va` | virtual address (hex string, image base 0x400000) |
| `len` | bytes covered: what the plugin compares, or writes when it writes more than it compares |
| `orig` | the bytes the plugin expects there (hex) |
| `writes` | `true` = the plugin overwrites this range; `false` = it only reads it as a guard |
| `when` | ini condition under which the site is used (`always`, `AddToShadowList=1`, ...) |
| `what` | one line: the instruction or data at the site |
| `calls` | optional: code addresses the hook passes control on to (checked for nearby core patches) |

Only short guard byte strings go into a manifest (instructions, vtable slots), never game data blocks.

## Gate

    python -I tools/extras_check.py EXE [--extras extras] [--catalog docs/data/exe_patches.json] [--json OUT]
    python -I tools/extras_check.py --selftest

Per extra and site: does the exe hold `orig` (`match` / `differs` / `absent`), and does a core patch from the exe
catalogue overlap it (`overlap`) or sit within 16 bytes of it or of a `calls` target (`near`). Exit 0 = every site of
every extra matches with no overlap. Run it on the core exe (the last exe chain stage) before an extra goes to a test.
