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

Categories (see `AGENTS.md`): `parity` = the Xbox does it and the PC does not, with Xbox evidence;
`qol` = only changes how the PC game is operated (e.g. a frame limiter); `cheat` = skips or changes the game's
progression or rules (unlocks, invulnerability, weapons): never on by default, shown in a group of its own in the
installer; `enhancement` = anything else the Xbox does not do.

The manifests of **all** categories go to `main` (pull requests: base `main`): the installer lists only the extras of
its own checkout, so it would not see one on another branch. Being on `main` does not switch an extra on.

## One source per extra, and credits

Each extra has **one** source: the repository of its author. The manifest here points to it at a pinned commit
(`source` below) instead of carrying a second copy of the code that would drift: a new version is a release on the
author's side and a one-line bump of `source` here. The installer fetches exactly that pinned state (the release asset,
checked against its SHA-256) and the gate can read the site list from there. Extras written in this repository point
to this repository (their code is under `extras/<id>/src`).

This repository still lists every extra, so the player sees all of them in one installer, and every manifest names its
`authors` and `license`: the installer shows them next to each switch, and the release notes credit them.

## Layout

    extras/<id>/extra.json     manifest (below)
    extras/<id>/src/...        plugin source, ini and README - only for extras whose source is this repository

## extra.json

| Field | Meaning |
|---|---|
| `id` | short name, also the folder name |
| `name`, `version` | plugin name and version the sites were taken from |
| `title` | what the **player** sees: a short speaking name, at most 40 characters (e.g. "Xbox 360 depth of field"); the technical name (`TruDoF`) and the `id` stay for flags and logs (`--extra dof`) |
| `description` | one or two plain sentences, at most 300 characters: what it does, what the player notices, any requirement or caveat ("needs pack1.000 / pack2.000", "off by default") |
| `title_<lang>`, `description_<lang>` | optional translations, two-letter language code (`title_de`, `description_it`) |
| `category` | `parity`, `qol`, `cheat` or `enhancement` |
| `kind` | optional: `plugin` (default, an ASI plugin with exe `sites`) or `data` (game files built on the player's PC, no exe site: `sites` is `[]`, `files` and `inputs` are required, the gate reports it OK) |
| `authors` | who wrote it: list of `{name, github, role}` (at least one); shown by the installer and in the credits |
| `license` | the plugin's licence (SPDX id, e.g. `MIT`) |
| `source` | the one place the code lives, pinned (table below) |
| `exe` | the exe the sites were written against (`steamless-56d1ce2d` = Steam v1.1 Steamless output = normalised GOG) |
| `tested` | list of `{build, core, level, note}`: game build (`steam` / `gog`), core data + exe it ran on, `in game` / `offline` |
| `files` | files the installer copies next to `tru.exe` (e.g. `TruFlashShadow.asi`, `TruFlashShadow.ini`) |
| `registry` | registry values the extra sets (key, name, type, value); the installer records the old value |
| `inputs` | `data` extras: the player's own source files, list of `{pack, content, official_name, drm}` (see `extras/costumes`) |
| `compose` | optional, plugin extras: pictures that contain game art, built on the player's PC (below) |
| `sites` | every exe location the plugin reads to decide, or writes; may be left out when `source.sites_path` names the list in the author's repository |

`source`:

| Field | Meaning |
|---|---|
| `repo` | GitHub repository URL (`https://github.com/<owner>/<name>`) |
| `commit` | full 40-character commit the manifest is pinned to (tags can move, commits cannot) |
| `tag` | the release tag of that commit; required together with `asset` (the installer downloads the file from this release) |
| `path` | folder of the plugin inside the repository |
| `sites_path` | optional: JSON site list inside the repository (a list of sites, or `{"sites": [...]}`), read at `commit` |
| `asset` | optional until the author publishes a release: `{name, sha256}` of the release file the installer downloads |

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

### Pictures with game art (`compose`)

A picture that contains a picture of the game cannot be shipped. The author ships PNG strips (8-bit RGBA, transparent
where the game's picture goes) and a recipe; `scripts/tru_art.py` reads the game's picture from the player's `patch.000` /
`bigfile.000`, enlarges it into its place, lays the strips over it and writes the PNG.

    "compose": {
      "recipe": "recipe.json",
      "stock": {
        "pda":  {"file": "pc-w\\image\\pda_bg_1280.raw", "format": "bgra", "header": 128, "size": [1280, 720], "md5": "..."},
        "lens": {"file": "pc-w\\g_binoculars.drm", "format": "texture", "id": 649, "size": [1024, 512], "md5": "..."}
      },
      "pictures": [
        {"out": "TruAspect/PDA/pda_21x9.png", "strips": "pda_21x9_strips.png", "recipe": "pda_21x9", "stock": "pda"}
      ]
    }

- `stock`: the game's pictures. `bgra` = a raw file (`header` bytes, then BGRA), `md5` of the whole file; `texture` = the
  texture section `id` of a DRM, `md5` of that section. Any other content is refused (another mod changed it).
- `pictures`: `out` = path under the game folder; `strips` and the `recipe` file are part of the author's release (found by
  name, not copied to the game). One entry of the recipe: `canvas` [w, h], `stock_size` [w, h], `x` (`y`), `resampler`
  (`bilinear` / `bicubic`).

## Gate

    python -I tools/extras_check.py EXE [--extras extras] [--catalog docs/data/exe_patches.json] [--json OUT]
    python -I tools/extras_check.py --selftest

    python -I tools/extras_check.py EXE --fetch      (also download `source.sites_path` lists at their commit)

Per extra and site: does the exe hold `orig` (`match` / `differs` / `absent`), and does a core patch from the exe
catalogue overlap it (`overlap`) or sit within 16 bytes of it or of a `calls` target (`near`). Exit 0 = every site of
every extra matches with no overlap. Run it on the core exe (the last exe chain stage) before an extra goes to a test.

A site list named by `source.sites_path` is read from `build/extras_cache/<id>/<commit>/sites.json`; `--fetch`
downloads it first from `raw.githubusercontent.com` at the pinned commit (parsed as JSON data only, validated like an
inline list). Without `--fetch` and without a cached copy the extra fails as `unresolved`.

## Installer

`scripts/install_dlc.py` installs the extras with the core (backend: `scripts/tru_extras.py`; the guided mode
`--wizard` and the launchers `install.bat` / `install.sh` use the same options, see `docs/INSTALLER.md`).

    python -I scripts/install_dlc.py --list-extras [--game G] [--allow-cheats]   title, description, category, authors,
                                                                                licence, default, release, gate, installed
    python -I scripts/install_dlc.py --game G --dlc D --kit K [--extra ID ...] [--no-extra ID ...]
    python -I scripts/install_dlc.py --game G --extras-only --extra ID | --no-extra ID          on an installed build

- **Which**: the extras with `"default": "on"` (the 60 fps limiter), plus every `--extra <id>`, minus every
  `--no-extra <id>`; `--no-extras` installs none. Cheats need `--allow-cheats` (and are hidden from the list without
  it). Two extras that clash (`tools/extras_check.py`) are refused together. The player sees `title` and
  `description`; the `id` is only for flags and logs.
- **Where the files come from**: the pinned release file `source.asset` (from `--extras-dir`, the cache
  `build/extras_cache/<id>/<commit>/`, or downloaded from the author's release at `source.tag`), always checked
  against its SHA-256; a `.zip` asset provides the `files` by name. An extra with no release yet installs only from a
  local build in `--extras-dir` (`<dir>/<id>/` or `<dir>/`), recorded as "local build (unpinned)". `--offline` never
  downloads.
- **Before anything is written** (also with `--check`): every chosen extra is fetched and checked; a plugin extra must
  pass the gate against the `tru.exe` this install leaves behind (every site `match`, no core overlap). An extra asked
  for by name that fails stops the run; a default extra that is not available (no release yet) is skipped with a note.
- **Plugin extras**: the `files` are copied next to `tru.exe`; a file of the same name already there (e.g. the player's
  own ini) is kept as `<name>.before_trudlcport_<time>`. `registry` values are written on Windows with their old value
  recorded; on Linux / Steam Deck (Proton prefix) an extra with registry values is refused for now.
- **Pictures** (`compose`): built before anything is written (also with `--check`), then recorded, verified and restored
  like the plugin's own files.
- **Data extras** (`kind: data`, e.g. the costume packs): the release asset is a small kit (`manifest.json` +
  `patches/`, kit format 3) rebuilt from the player's files listed in `inputs` (found under `--dlc`), exactly like the
  core files, into `mods/`; a file the kit writes must be listed in `files`. A pack the player does not have is skipped
  with its outfits.
- **Record**: every extra goes into `trudlcport_install.json` under `extras` (version, commit, asset SHA-256, origin,
  md5 of every file, backups, registry values). `--verify` checks them with the core files; `--restore` takes them out
  first (files renamed `*.removed_<time>`, backups and registry values put back). A new core install takes the previous
  install's extras out and installs this run's choice. Nothing is deleted.
- **Self test**: `python -I scripts/tru_extras.py --selftest` (synthetic manifests, files, exe and a data kit; no game
  data, no network).
