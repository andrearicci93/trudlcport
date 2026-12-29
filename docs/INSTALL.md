# Install guide

The installer builds both Xbox 360 DLCs of *Tomb Raider: Underworld* for the PC game, on your PC and from your own files.
It checks every file before it changes anything, keeps your old files and can undo the install.

## 1. What you need

**The games**

| What | Details |
|---|---|
| **Tomb Raider: Underworld for PC**, Steam (exe v1.1) or GOG | `tru.exe` with MD5 `b36da327a320eab8b5c8464b27685840` (Steam) or `76b4da2fd9178299065bb83412f324ef` (GOG). The retail DVD version and changed exes are not supported |
| **Beneath the Ashes** (Xbox 360) | `pack10.000`, `credits_DLC1.wmv` |
| **Lara's Shadow** (Xbox 360) | `pack11.000`, `credits_DLC2.wmv`. Needed even if you only want to play Beneath the Ashes |
| **Title update** (Xbox 360), the official patch of the Xbox game | `TitleUpdate.000`, 1,914,880 bytes, MD5 `9da8461e4d3aaf92117f071ae2e71cd8` |

Put the Xbox files anywhere below one folder; the installer searches it. It takes the packages as they come from the console and
unpacked files, also inside a `.zip`, `.7z`, `.rar` or `.tar`. You do not need the Xbox 360 disc of the game.

**Space:** 6 GB free on the drive of the game. Packages need 2.5 GB more, next to them or on the drive of the game, packages in an
archive 4 GB.

### Where the Xbox files are

The Xbox 360 saves every DLC and every title update as **one package**: a file with a long name and no ending. The files of the
table are inside these packages. The title update is the patch the console offered when you started the game online. It is a
package of its own, so having both DLCs is not enough.

1. Copy the packages of the two DLCs and of the title update from your Xbox 360 to one folder, on a PC or on the Steam Deck.
2. In the installer choose this folder.

**You do not have to unpack them.** The installer knows a package by its content: the name of the file and the folder do not matter.
It checks the package and takes the files out into a folder `trudlcport_xbox_files` next to the packages, or in the game folder when
there is no room. The packages stay as they are. You can delete `trudlcport_xbox_files` after the install.

**An archive is fine, too.** The installer looks into every `.zip`, `.7z`, `.rar`, `.tar`, `.tar.gz`, `.tar.bz2` and `.tar.xz` below the
folder and takes out what it needs. An archive with a password you have to unpack yourself.

**Unpacked files work as before,** and they come first. The emulator [Xenia](https://xenia.jp/) keeps the DLCs in its content
folder. Choose the `content` folder in the installer; packages and unpacked folders in it are both fine. `534307EC` is the number
of the game:

| Below `content\` | What is in it |
|---|---|
| `<profile>\534307EC\00000002\9CA70CF0EDA43654D158C2E37470D301DFA850E753` | Beneath the Ashes: `pack10.000`, `credits_DLC1.wmv` |
| `<profile>\534307EC\00000002\600A12643FCDAC84003E6E0DBD0A1A8F7DAE9DD153` | Lara's Shadow: `pack11.000`, `credits_DLC2.wmv` |
| `0000000000000000\534307EC\000B0000\TU_...` | Title update: `TitleUpdate.000` (and `default.xexp`, not needed) |

**The installer says that a file is another version?** The package is whole, but not the one this port was made with. Please
[report it](https://github.com/andrearicci93/trudlcport/issues) with the line from the log. The installer then looks at every part
the port needs and says whether it fits.

## 2. The tools

The installer uses the tools that are on your PC. It lists the missing ones, asks once and downloads them from the projects'
own release pages. Each file is used only when its checksum is right.

| Tool | What for | Windows | Linux, Steam Deck |
|---|---|---|---|
| [ModLoader](https://github.com/TombRaiderModding/ModLoader/releases) | lets the game read the `mods` folder | downloaded | downloaded |
| [ffmpeg](https://ffmpeg.org/download.html) with the XMA decoder | reads the Xbox sound | downloaded | downloaded |
| Native library of this project | makes the install many times faster | downloaded | downloaded |
| [Steamless](https://github.com/atom0s/Steamless/releases) | unlocks a copy of the Steam `tru.exe`. GOG does not need it | downloaded | by hand, see below |

Python is not on the list: the installer uses yours or sets up a private one.

**If you say no to the download,** get the tools yourself: copy `ModLoader.asi` and `binkw32.dll` into the game folder, install
ffmpeg (Windows: `winget install Gyan.FFmpeg`), and for the Steam version run Steamless on `tru.exe` with the default options.
It writes `tru.exe.unpacked.exe`, leave that file in the game folder.

### Linux and the Steam version

Steamless is a Windows program. There are two ways:

- **With a Windows PC in the same network that has the game too:** install [from its window](#with-the-window) onto the device.
  The PC unlocks a copy of its own `tru.exe` and sends it along, also when the device builds the DLC itself.
- **By hand:** run Steamless once on `tru.exe`, on a Windows PC or under Wine, and put `tru.exe.unpacked.exe` into the game
  folder. We have not tested it under Wine.

## 3. Install

1. Download **Source code (zip)** of the newest [release](https://github.com/andrearicci93/trudlcport/releases) and unzip it.
2. Close the game.
3. Double-click `install.bat`. On Linux and the Steam Deck run `./install.sh`.
4. Answer the questions: what to do, the folder with your Xbox files, and whether it may download the missing tools.
   In the Windows Explorer, *Copy as path* on the folder and a paste into the window are enough.

It then checks your files, asks once more, installs, makes the end credits and checks the result.

### With the window

`install.bat gui` (Linux, Steam Deck: `./install.sh gui`) opens a window instead of the questions. Choose the game folder and the
folder with the Xbox files. The status says **READY** or what is missing; then click **Install**.
Under **Tools** every missing program has a tick with its size and source: **Install now** gets the ticked ones at once, **Install** gets them on the way.

**Onto a Steam Machine or a Steam Deck in your network:**

1. On the device: start the game once and close it. In Desktop Mode, Konsole: `passwd`, then `sudo systemctl enable --now sshd`.
2. In the window: **Install on a Steam Deck / Steam Machine**, then its address, user `deck` and the password. **Connect**.
3. The first time the window shows the fingerprint of the device and asks. With the tick it sets up a key, so the password is needed only once.
4. **QuickCheck** starts by itself and proposes who builds, the PC or the device. You choose, then **Install on the device**. At the end the device checks itself.

### The end credits

Each chapter ends with a credits movie. **Without it the game stays on a black screen after the final cutscene.** The installer
makes both movies from `credits_DLC1.wmv` and `credits_DLC2.wmv`, in a few minutes and on every system. They take 300 MB.

If a `.wmv` is missing, the credits of the main game play instead. To add the right ones later, put the files into the folder
with your Xbox files and start the installer again: it makes only the movies.

### What changes in the game folder

| New | Content | What is kept |
|---|---|---|
| `mods\` | both DLCs | an existing `mods\`, as `mods_backup_<date>` |
| `tru.exe` | made from your own exe | the old one, as `tru.exe.before_trudlcport_<date>` |
| `Movies\credits_DLC1.bik`, `credits_DLC2.bik` | end credits | |
| `ModLoader.asi`, `binkw32.dll` | ModLoader, only if it was missing | the game's own `binkw32.dll`, as `binkw32.dll.before_trudlcport_<date>` |
| `trudlcport_install.json` | a list of every installed file | |

## 4. Play

Start the game as usual: main menu → **Downloadable Content** → **Beneath the Ashes** or **Lara's Shadow**.

- Start a **new** game in the chapter.
- **Keep the game at 60 fps** ([how](TROUBLESHOOTING.md#lock-the-game-to-60-fps)).
- The game has one autosave for everything. Copy your save folder first if you want to keep your progress in the main game:
  `Documents\Eidos\Tomb Raider - Underworld`.

## 5. Check, repair, undo

Start the installer again and choose, or use a command:

| Goal | Command |
|---|---|
| Check the installed files | `install.bat --game "<game folder>" --verify` |
| Install again | `install.bat --game "<game folder>" --dlc "<Xbox files>" --reinstall` |
| Undo the install | `install.bat --game "<game folder>" --restore` |

The undo puts back the old `mods\` and `tru.exe` and renames the credits movies. It deletes nothing. ModLoader stays: to take it
out, remove `ModLoader.asi` and `binkw32.dll` and give `binkw32.dll.before_trudlcport_<date>` its old name.

## 6. If something goes wrong

**In the installer**

| Message | What to do |
|---|---|
| `need the Steamless-unpacked v1.1 exe` | allow the download of Steamless, or run it yourself on the Steam `tru.exe` (step 2) |
| `tru.exe.unpacked.exe is there, but it is not what Steamless makes` | delete that file and run Steamless again |
| `your tru.exe is ..., not the GOG original` | repair the game in GOG Galaxy, then start again |
| `pack11.000 (Lara's Shadow) not found` | put `pack11.000` below the folder with the Xbox files |
| `TitleUpdate.000 ... not found` | it is in the title update, not in the DLCs: [Where the Xbox files are](#where-the-xbox-files-are). Put it below the same folder, or name it with `--xbox-tu <file>` |
| `... is cut off` or `... is damaged` | copy this package from the console again |
| `... cannot be unpacked` | the reason is in the brackets. Damaged or not complete: download or copy the archive again. With a password, or packed in a rare way: unpack it yourself |
| `... is a prototype` | a package from before the release. The port needs the released DLC |
| `not enough free space to unpack the Xbox packages` | make room on one of the drives in the message |
| `source ... has a different MD5` | the file is another version or damaged. On Steam use "Verify integrity of game files" |
| `converted source differs` | please report it with the log file |

**In the game**

| What you see | What to do |
|---|---|
| The DLC is not in the menu | ModLoader is missing: start the installer again and allow the download (step 2) |
| Black screen after a final cutscene | the credits movie is missing: start the installer again (step 3) |
| Linux: a folder `movies` beside `Movies`, the movies of the main game do not play | start the installer again: it moves the credits movies into `Movies` and removes the second folder when it is empty. If other files are in it, it names them: move them into `Movies` yourself |
| No sound at all, now and then | the sound system of the game failed to start. Start the game again |
| "Failed to create autosave file" | Windows or an antivirus keeps the game from writing into Documents, see [TROUBLESHOOTING.md](TROUBLESHOOTING.md#the-game-cannot-save) |
| Boxes, ragdolls or the camera behave strangely | keep the game at 60 fps |
| "A problem has occurred with your display driver" | use DXVK, see [TROUBLESHOOTING.md](TROUBLESHOOTING.md) |
| The DLC stopped loading after Steam verified or moved the game | Steam put back its own files: install again |
| Steam Deck / Linux: saves and language are gone after moving the game | Steam made a new Proton prefix. With the game closed, copy `pfx/drive_c/users/steamuser/Documents/Eidos/Tomb Raider - Underworld` from the old `steamapps/compatdata/8140` into the new one, then set the language again |

More: [TROUBLESHOOTING.md](TROUBLESHOOTING.md). All options of the installer: [INSTALLER.md](INSTALLER.md).

## With a coding agent

Open this repository in your agent (Claude Code, Codex, ...) and say:

> Install the Tomb Raider: Underworld DLC port for me. Follow `docs/INSTALL.md`. My game is in `<folder>` and my Xbox files
> are below `<folder>`. Run the installer with `--check-inputs` first, show me the result, and only then install. Do not delete
> anything.
