# What we know about the game (plain words)

The same knowledge as `docs/ENGINE.md`, without addresses: what the game does and what that means for the DLC port.
Filled topic by topic like `docs/ENGINE.md`. Level of each line: **in game** (seen in a running game), **offline**
(proven by a tool, a data comparison or the code), **hypothesis** (not proven).

## Converted data, byte order

| Topic | What it means | Level | Detail |
|---|---|---|---|
| Learned typing | The converter turns most DLC data round by a table it learned from the base game. Where the base game never showed a field, the table guesses - and some values end up with their bytes in the wrong order | offline | ENGINE 2.2 |
| What the layout tells | Scripts and materials are built so regularly that their layout alone says how every value has to be turned round (apart from the start values of three script types). In the data tables that holds for texts, models and Lara's list of moves; for the rest the installer looks into a small list that names only the kind of each value, never the value | offline | ENGINE 2.3 |
| How a file is put together | A finished DLC file keeps the parts of the Xbox file in their order; only the shader collections move to the end. Which part points to which, how large each part is and even how long a sound is can all be worked out from the Xbox file, so the installer now lays out the whole file itself and the patch only touches up single values | offline | ENGINE 2.4 |
| Other numbers on the PC | The PC game numbers its parts and names in another order than the Xbox game. Every Xbox number has exactly one PC number (two exceptions among 17 718), whichever file it stands in | offline | ENGINE 2.4 |
| Longer lists on the PC | Some data tables grow on the PC, Lara's models among them. The reason is always the same: a list in their head has records that are four bytes longer there. Knowing that, the installer makes these tables itself | offline | ENGINE 2.4, 5.3 |
| Areas, objects and texts have other numbers too | The PC lists of areas, objects and texts are not in the Xbox order. A few steps of a fixed shift each turn one numbering into the other | offline | ENGINE 2.4 |
| Copies of base data | Some DLC data is an exact copy of base-game data (for example colour ramps in the DLC 2 Yggdrasil areas). The PC already has these copies, so the fix takes them word for word | offline | ENGINE 2.2 |
| Area set-up data | Each area lists what it places (objects, markers, water); parts of that list were turned round in 13 DLC areas. A fix tool sets them as the base game stores its own areas | offline | ENGINE 2.2 |
| Switches and machines | One action value of the DLC 2 adrenaline capsule switch and three sound-switch values of the DLC 1 dragon slider were turned round as well | offline | ENGINE 2.2 |
| In game | What each single value changes was not measured in game | hypothesis | ENGINE 2.2 |

## Areas and loading

| Topic | What it means | Level | Detail |
|---|---|---|---|
| Areas | A level is a chain of areas (units) joined by doors (portals). The game holds at most 32 areas at once; the largest level has 23 | offline | ENGINE 4.3, 4.5 |
| Unused DLC slots | The game lists six DLC mission slots, but only DLC 1 and DLC 2 have files; slots 3 to 6 are never shown | offline | ENGINE 4.3 |
| Walking through a door | When Lara crosses a door, the area behind it becomes the main area; its neighbours are loaded and every area that is no neighbour any more is dropped. Distance plays no part, only the door graph | offline | ENGINE 4.4, 4.5 |
| Costume at a DLC start | Starting a DLC mission from the menu clears the chosen costume, so the area's own costume is used (in DLC 2 the doppelganger). Loading a level any other way keeps the chosen costume | offline | ENGINE 4.4 |
| Reload after a death | When the checkpoint's area is still loaded the game reloads in place: the areas stay, only their objects are rebuilt | offline | ENGINE 4.4 |
| Textures of a neighbour area | Textures are requested for the area Lara stands in as the main area. Moved into a neighbour without crossing its door, that area stays dark | in game | ENGINE 4.4 |
| View distance | How far the camera sees is a value of each area (fog end); beyond it the picture shows the fog colour, black for example in the DLC 1 start area | offline | ENGINE 4.5 |
| Out of memory in DLC 2 | The game keeps one fixed memory block of 256 MB. Two DLC 2 crashes "Out of memory" came after many area changes, when an 18 MB terrain block of the machine room or goo room no longer found a free piece large enough; a third one showed the largest free piece shrink from 88 to 16 MB on the way there. Exe stage 53 lets the block grow to 512 MB | in game (the crash); the fix offline | ENGINE 4.5, EXE_PATCHES ours.heap512 |
| Loading a save of the other DLC from the game | The game has room for 3000 animations. Lara needs 1744 and the DLC 2 player 1361; when a DLC 2 save is loaded while DLC 1 is played, both are loaded at once and the game crashes. Exe stage 54 makes room for 6000 | in game (the crash); the fix offline | ENGINE 4.5, EXE_PATCHES ours.animcap |

## Puzzle machines

| Topic | What it means | Level | Detail |
|---|---|---|---|
| Command lists | A moving puzzle object (a machine with several parts) has a small list of commands; a switch sends one line of it, and each line tells each part which step to go to. Every number in that list is a plain 32-bit value, and the PC base game stores all of them turned round from the Xbox | offline | ENGINE 9.1 |
| DLC 2 machine column | In the converted machine column one command was turned round the wrong way, so after the third switch one of the three column parts got a step number it does not know and stayed one stage down; the column was never complete and what follows it (energy pillars, light rays, a yeti) never came. A fix tool turns these numbers round as the base game does - in B281 4 numbers in this one file | offline | ENGINE 9.1 |
| Light inside a switch | The punch switch and the capsule switch of DLC 2 have a light inside that the game fades in and out by giving that part of the model a colour. The shaders the converter had picked do not know this colour, so the light stayed on: the white glow in the column of the machine room. With the Xbox shaders it goes out after the hit (B338_switchglow) | in game | ENGINE 17.5 |
| In game | With the fixed command list the column rose all the way, the room powered down when leaving it and DLC 2 could be played to the end (our build, same rule) | in game | ENGINE 9.1 |

## Saves and checkpoints

| Topic | What it means | Level | Detail |
|---|---|---|---|
| A checkpoint is a copy | Reaching a checkpoint copies the whole current game state into one snapshot; a reload after a death copies it back. There is only one snapshot, the last one | offline | ENGINE 6.2, 6.4 |
| What a reload forgets | Script values of objects are not saved, only the values a script keeps on purpose (stickies); generators and scripts do not repeat their set-up on a reload | offline | ENGINE 6.1, 6.3 |
| Objects that do not come back | A saved object returns only when its area and its object type are loaded and the object it is attached to exists. If that never happens the object stays gone, and an item of the inventory that waits for it stays missing | offline | ENGINE 6.4 |
| Autosave on the PC | Every checkpoint writes the single file `Autosave.TRUSave`; "Continue" takes the last checkpoint of this session or that file, never a manual save | offline | ENGINE 6.2 |
| Autosave on the Xbox | The title update marks saves made in a DLC area, and "Continue" skips marked saves, so after the end of a DLC it goes back to the base game. The PC never sets this mark | offline (Xbox: in game) | ENGINE 6.2 |
| Where saves and settings live (Linux / Proton) | Saves are files in the Proton prefix under `Documents/Eidos/Tomb Raider - Underworld`; their names follow the game language ("gespeichertes Spiel 1" in German, "Savegame 1" in English). Language, subtitles and the other options are registry values in the prefix (`user.reg`, `Software\Crystal Dynamics\Tomb Raider: Underworld`; `Language` 2 = German). After moving the game to another Steam library Steam started it with a new, empty prefix: saves and language seemed gone, and Steam's DirectX setup had to be clicked through once. The old files and the three values (`Language`, `SubtitleLanguage`, `ExtendedDialog`) were copied over with the game closed; whether the game shows them again is not checked yet | in game (Steam Machine, 21.12.2026) | INSTALLER.md "Linux and the Steam Deck" |

## Water

| Topic | What it means | Level | Detail |
|---|---|---|---|
| Water volumes, byte order | A water volume names the object it belongs to (for example the goo surface of a room) and carries a few switches; both are 16-bit values. The base game keeps them as 16-bit pairs in all 55 of its volumes. In the converted DLC data (B270 / B281) 27 of these names in 11 DLC areas were turned round as one 32-bit value, so the game reads "no object" there | offline | ENGINE 11.1 |
| What that changes | Without its object the volume skips the surface settings that only apply with one - the water or goo surface of those areas may look or behave differently from the Xbox | hypothesis | ENGINE 11.1, INVESTIGATION 11 |
| Water levels | Water surfaces are moved by script to the height of placed markers; an unknown marker leaves the level as it is | offline | ENGINE 11.1 |
| DLC 1 dungeon water | Only the sluice gate at the water wheel (second visit) sets the "water flowing" flag; with it the dungeon raises its water, without it the water stays low | offline | ENGINE 11.1 |
| Drowning | Land enemies in deep water die a drown death | offline | ENGINE 11.1 |

## Scripts

| Topic | What it means | Level | Detail |
|---|---|---|---|
| Reading another object's values | A script can look into another object (for example a switch) and read one of its values. It finds the value by its place in that object, counted from the start | offline | ENGINE 7.1 |
| Why places moved | Some objects grew on the PC because the PC version of their base type is bigger, so their own values sit further back. The converter moved them and the object's own code, but not the code of OTHER scripts that read them | offline | ENGINE 7.1 |
| Types rebuilt on the PC | A few base types got a different list of values on the PC. There the fix tool finds the value by its name, but only when the PC name is proven from the base game; a guessed name could point at another value, so such a place is left alone | offline | ENGINE 7.1 |
| Machine room crash | In the DLC 2 machine room the room script reads a saved yes / no flag of a switch 12 bytes too early and gets a different value; the game crashed right after "Machine power turned off". A fix tool corrects this one place in 10 DLC 2 files, as the base game does it in its own scripts | in game (crash) + offline | ENGINE 7.1 |
| In game | With the same correction on our own data the machine room passed, the checkpoint was saved and DLC 2 was played to the end | in game | ENGINE 7.1 |
| Debug text boxes | A few DLC screens carry a small debug text box whose settings (on / off, size, colours) had no example in the base game for the converter to learn from; it turned half of each value into a name number. B281 has 415 such values in 24 DLC files; a converter rule now takes them as the PC stores its own debug text box, and a fix tool corrects them in an already converted tree | offline | ENGINE 7.2 |
| Visible? | These boxes belong to screens the PC game never opens (a "title update missing" error screen and the golden shotgun's unlock screen), so nothing changes on screen | offline | ENGINE 7.2 |
| Lists inside a script | A script stores several lists (values, functions, the start list of a screen) with their length in front. If a length gets converted like an ordinary value, the oldest entries of the list are dropped: a screen element is never drawn or the game crashes (the PDA sonar did). Such lengths must always be taken from the Xbox original | offline | ENGINE 7.8 |
| Achievements | The PC game has the achievement calls but they do nothing; the title update awards five more for the DLCs. Scripts ask "is this an Xbox?" before they award one, and the PC answers no | offline | ENGINE 7.9 |
| Tutorial hints after a finisher | The title update sends three extra messages (33, 34, 38) when a thrall is beaten while regenerating; the DLC 2 tutorial room waits for them to show and close the finisher hint. The PC sends none; all three are needed together, otherwise the hint stays open and the tutorial stops | in game | ENGINE 7.10 |
| No script debugger | The PC game has no script debugger or developer channel; all script log output is thrown away | offline | ENGINE 7.12 |

## Animation and object events

| Topic | What it means | Level | Detail |
|---|---|---|---|
| Event lists | Objects and animations carry small lists of events: when an object starts, or at a frame of an animation, the game plays a sound, starts an effect or runs an action. The base game stores each value of such an entry in one fixed byte order | offline | ENGINE 5.2 |
| Numbers that name a part of the file | One kind of action names another part of the same file by its number, and the game reads that number as one 32-bit value. The base game has no such entry to learn from, so the tool takes this value from how the game reads it; copied from the base-game pattern it would become two swapped half-numbers (an older build of ours crashed on that) | offline; the crash in game (our build) | ENGINE 5.2 |
| DLC data (B281) | In the converted DLC 2 player (the doppelganger) two animation events had their values turned round; the fix tool puts them back as the base game stores them. The object event lists of B281 are already right | offline | ENGINE 5.2 |
| In game | What these two events do, and whether the wrong order shows, was not checked in game | hypothesis | ENGINE 5.2 |

## Enemies

| Topic | What it means | Level | Detail |
|---|---|---|---|
| Enemy brain | Every enemy (26 objects, 4 of them from the DLCs) has a "brain" with its senses, a behaviour tree, a state machine (attack, fall, death, regeneration ...) and its hit points; the title update made the brain larger | offline | ENGINE 13.1, 13.2 |
| Spawned enemies | An enemy created without placement data still gets a full brain and the same hit points, only no patrol or spawn behaviour | offline | ENGINE 13.1 |
| Damage kinds | Every hit carries a kind (light, heavy, fire, fall ...). The DLC 2 player's combo, shadow moves and finisher use new kinds 17 to 27 that PC 1.1 does not know, so on PC 1.1 they hurt no thrall; the exe chain teaches the game these kinds as the title update | in game | ENGINE 13.3 |
| What killed Lara | The game keeps only the kind of the last hit, not who dealt it; scripted deaths write no kind at all | offline | ENGINE 13.3 |
| Thrall pieces | When a thrall breaks apart, its pieces come from a "chunkdoll" object that names the creature it belongs to by object number. In the DLC 2 viking thrall this number was shifted by 5 and names another object (the same shift as in the thrall companions, ENGINE 13.7); a fix tool puts the Xbox number back. What the wrong number does in game has not been watched | offline | ENGINE 13.4 |
| Piece list | Each chunkdoll lists its pieces (which model, which two bones). In the new DLC 2 chunkdolls the converter turned the first value of some pieces round, so a piece asked for model 0 instead of its own; a fix tool sets these values as the base game stores them | offline | ENGINE 13.4.1 |
| Combo attacks | An enemy's close-combat attacks can chain: after one strike it may jump to a follow-up attack. Follow-ups that are only reached this way were converted the wrong way round | offline | ENGINE 13.5 |
| Freezing thralls | With such a broken follow-up the enemy starts an attack that never ends and stands frozen (seen in game). A fix tool sets these values as the base game does; in B281 8 values in the three DLC 2 thralls | offline | ENGINE 13.5 |
| Yeti numbers | A few decimal numbers in the two DLC 2 yetis (such as 10, 90, 199.78) were converted as two half-numbers, so the game reads almost 0. The same number stands correctly a little further on in the same data, which is how a tool finds them; it never fires on the base game. Which yeti setting they are is not known yet | offline | ENGINE 13.6 |
| Yetis in game | With these numbers fixed (our build) the yeti thrall and the armored yeti attack, turn and run normally, without freezing | in game | ENGINE 13.6 |
| Thrall companions | Each DLC 2 thrall brings a hidden companion object (its "extension") with its own data: steps, how it reacts to each kind of hit, a regeneration list and its attacks. Nothing like it exists in the base game, so the converter guessed the byte order word by word and got many of them wrong. A fix tool sets them as the Xbox reads them | offline | ENGINE 13.7 |
| Wrong numbers | In this data one animation number was converted as if it were an object number (108 became 124), and the number of the thrall itself was shifted by 5, so it names another object. The tool puts the Xbox values back; what these two change in game has not been watched | offline | ENGINE 13.7 |
| Difficulty values | The player tailoring has five values (enemy health, ammo, player health, saving grab and a fifth one), each easy / medium / hard, medium by default. They are part of the save and of the checkpoint. Two on / off switches sit beside them: the on-screen button prompts and the training texts | offline | ENGINE 13.14 |
| What each value changes | Enemy health: every enemy has three hit-point values, e.g. DLC 2 thralls 250 / 500 / 750, yetis 500 / 750 / 1000, armoured yetis 750 / 1000 / 1500; changing the step mid-fight rescales living enemies. Ammo: carry limits and pickup caps per step. Player health: Lara's maximum health x 1.3 / 1.0 / 0.8. Saving grab: the time window of the "grab" prompt when Lara slips, 90 / 50 / 15. The fifth value changes nothing in the program; only a Croft Manor script reads it. Nothing else depends on difficulty (no hint timing, auto-aim, checkpoint or spawn change). PC = title update | offline | ENGINE 13.14 |
| An unused hard mode | Both versions still carry an older difficulty table (damage Lara takes, two enemy factors, a chance factor), but the step that selects it is fixed to medium, so it never applies: every hit lowers Lara's health by its listed amount | offline | ENGINE 13.14 |
| Lara's maximum health | Comes from the player health step, Lara's tuning and a bonus that grows with the progress of the save. The title update leaves the bonus out in DLC 2 (doppelganger); PC 1.1 always adds it (not ported). A PC test start of DLC 2 on easy showed 2600 = 1.3 x 2000 | in game | ENGINE 13.14 |

## Ledges and rings

| Topic | What it means | Level | Detail |
|---|---|---|---|
| Ledge lines | Objects carry their own ledge lines (edges and rings Lara can hang from) as a list of points. Each number of a point is one 32-bit value, in the base game without exception | offline | ENGINE 14.2 |
| Goo ring | In our conversion the last point of the upper goo ring in DLC 2 had its height converted as two half-numbers (0 instead of the ring height): the ledge ended at the seam and Lara hung lower on a slanted last piece. Fixed, she climbs all the way round. In B281 this point is already right | in game | ENGINE 14.2 |
| Yellow grapple rings | The grapple rings of DLC 1 are copies of the base game's ring, but their Xbox look had no PC translation, so they were drawn flat yellow. A rule gives them the base game's PC ring look whole (its shaders and textures); with it they look like the base game's rings | in game | ENGINE 17.4 |

## Maps

| Topic | What it means | Level | Detail |
|---|---|---|---|
| Sonar maps | Each area has its own map file with a simplified 3D shape of the rooms; only the PDA sonar uses it | offline | ENGINE 14.1 |
| Collision shapes | The invisible shape Lara walks on is stored the same way in the rooms as in the sonar maps; Xbox and PC differ only in the order of the bytes, the shape itself is the same | offline | ENGINE 14.1 |
| Map byte order | In most DLC map files these shapes were converted the wrong way round: in some the search tree points outside itself (the sonar hung), in others the game does not find the shape at all. A fix tool rewrites them exactly as the base game stores its own maps | offline | ENGINE 14.1 |
| In game | The sonar hang was seen in game; that the fixed maps show every room without a hang is not yet confirmed | hypothesis | ENGINE 14.1 |

## Navigation (where enemies can walk)

| Topic | What it means | Level | Detail |
|---|---|---|---|
| Navigation mesh | Each area carries a net of walkable patches; enemies find their way on the patches of the loaded areas | offline | ENGINE 15.1, 15.2 |
| Byte order | The navigation data is stored the same way on PC and Xbox except one count, which each platform keeps in its own order; turning that count round like the rest breaks the net | offline | ENGINE 15.1 |
| Obstacles | Objects can block patches while the game runs; a fully blocked patch is skipped by the path search | offline | ENGINE 15.1 |
| DLC 1 special patches | Only DLC 1 has hand-made patches, most of them facing down (ceilings) | offline | ENGINE 15.2 |
| Flying and swimming enemies | Bats and sharks use a separate 3D net; the DLC 2 arena has none | offline | ENGINE 15.2 |
| Debug drawing | The game still contains a drawing of the navigation net (patch edges in colours); it can be switched on in memory | in game | ENGINE 15.3 |

## Title update data in the general bank

| Topic | What it means | Level | Detail |
|---|---|---|---|
| Buttons of the DLC 2 player | The title update added six button assignments for Lara (the DLC 2 attacks and the shadow power use the same pad buttons as other moves). The PC never got the title update, so these actions never see a button press. A fix tool adds exactly these six from the title update's own data | offline | ENGINE 21.1 |
| Player list | The game keeps a list of player bodies that must stay loaded when an area unloads. The title update adds the DLC 2 player to it; without it a reload in DLC 2 lost the player and crashed. The same fix tool adds it | offline; crash and fix seen in game (our build) | ENGINE 20.1 |
| Data or exe | Both values are stored in a file the game loads, so the fix belongs into that file; the game program can stay as it is for them | offline | ENGINE 20.1, 21.1 |
| Difficulty at a DLC start from the main menu | The title update sets the player tailoring (enemy health, ammo, Lara's health, saving grab and a fifth value) back to Medium when a DLC level is started from the main menu; the mission screen script does it. The PC script does not, so with enemy health on Easy the DLC 2 thralls have half their hit points. The same fix tool adds the five calls to the PC script | offline; the same block in game on the fork's tree 2026-12-10 | ENGINE 20.3 |
| Camera settings of the doppelganger (data) | The title update ships its own camera settings for the doppelganger (it turns back behind her sooner, and only these settings have values for the climbing modes on the veins) as three records in `generalbank.drm`; the PC file has none of them. The same fix tool adds them; on their own they change nothing, the exe reads them from chain stage 52 on | in game | ENGINE 20.3.1, DATA_FIXES D.gbtu.camera |

## Sound

| Topic | What it means | Level | Detail |
|---|---|---|---|
| Sound trees | A sound is a small tree of nodes: choices, sequences, volume and pitch settings, envelopes, filters, and at the leaves the recorded sounds. Each node kind stores its values with its own widths, so a converter that turns a value round the wrong way can make a sound loop for ever, lose a filter or stay silent | offline | ENGINE 18.3 |
| Who plays a sound | Animations start sounds through events; the sound follows a bone of the object. The title update can mirror that bone (left / right); the PC always uses the bone as stored, so a few sounds come from the other side | offline | ENGINE 18.4 |
| Which sound plays | A sound tree names the sound it plays by a number. A wrong number does not crash the game - the sound just stays silent | offline | ENGINE 18.1 |
| DLC 2 sound numbers | In the converted DLC 2 data 215 of these numbers were wrong (converted like other ids, or not converted at all), so these sounds stay silent: the doppelganger, the goo rooms, machines and bridges. A fix tool sets them as the base game does | offline | ENGINE 18.1 |
| In game | That the sounds are back is not yet confirmed in game | hypothesis | ENGINE 18.1 |
| Energy hum in DLC 2 | Rooms and treadmill blocks of DLC 2 carry small sound trees inside their own data. The fix tools did not look there, so 54 of these sounds (an energy hum) carried the number of something else. They now have the right one | offline; that they were silent: hypothesis | ENGINE 18.1 |
| Sounds of the costume packs | The six outfits of the three separate costume packs bring an older version of Lara's data. After the conversion about 500 sound numbers in each file are wrong: some name another sound, some none. In play Lara may sound wrong or be silent in places (steps, climbing, landing, voice, clothes). A fix tool compares every value with the base game and sets it right | offline (the sounds themselves were compared); in play: hypothesis | ENGINE 18.1 |
| Camera shakes | A shake is a curve of 128 small steps. In three DLC 2 areas a few groups of four steps stood in the wrong order | offline | ENGINE 5.2.1 |
| "Skip the cutscene?" question | The question is a small script of its own. Two of its links to other parts of the screen pointed to nothing in seven DLC 2 rooms. What one sees of that is not known | offline | ENGINE 5.2.2 |
| Objective and hint messages of DLC 2 | Each of these screens names the type of its screen manager. The name was another one than the PC game uses | offline; whether the game reads the name is not known | ENGINE 5.2.2 |
| How a script names an animation | By the number of the object it belongs to and its place in that object, not by a name. The converter took the first number for a name, so one script in five DLC 2 rooms asked a falling block instead of a yeti thrall. What one sees of that is not known | offline | ENGINE 5.2.2 |
| Music and cutscene audio (`.mul`) | The game plays these streams with its own small decoder, not with the sound library it uses for the other sounds. That decoder limits how far the sound may move from one sample to the next. Audio encoded without knowing this limit clicks in loud, sharp parts such as "s" sounds; an encoder that knows the decoder avoids most of it | offline; clicks heard in game in the DLC 1 intro | ENGINE 18.5 |
| Layers of a stream | Every Xbox audio stream of a `.mul` (mono voice lines, layered music with 4 or 6 layers) has its own channel slot in the PC file, in the same order | offline | ENGINE 18.5 |
| Languages of cutscenes and voice lines | The Xbox DLC keeps the DLC cutscenes, Lara's and Zip's radio calls and the doppelganger's lines once per language (English, French, German, Italian, Spanish). The PC game picks a language version by a number added to the file name (`_004` = German); without these files it plays the English one. They are built on the player's PC from the player's Xbox files, nothing of them is in a release | offline; German DLC 1 intro heard in game | ENGINE 18.6 |
| Dutch and other languages | There is no Dutch (or Polish, Russian ...) speech in the Xbox files; such a game plays the English file, as the Xbox does | offline | ENGINE 18.6 |
| Files next to the music | Every music track has two small files beside its sound: a control file (when which layer starts, a list of instruments) and a file with four test tones. The instruments and tones look like left-overs of the tool the music was made with, they are the same in every track. The installer makes both from the player's own files | offline | ENGINE 18.7 |

## Effects and lights

| Topic | What it means | Level | Detail |
|---|---|---|---|
| Particle settings | An object with particle effects carries a list of particle records in its object data; the game reads many of their values as single bytes or 16-bit numbers. The base game stores each place of such a record in one fixed byte order. A wrong order can crash the game (it did once, with dripping goo, in an older build of ours) | offline | ENGINE 5.1 |
| Raft bridge | In the converted DLC 1 raft bridge (both files) one 4-byte value in four particle records was turned round as one 32-bit value. A fix tool puts the bytes back as the Xbox has them | offline | ENGINE 5.1 |
| Area lights | Each area lists its lights; the game reads 16 values of each light one byte at a time, and the base game keeps them exactly as on the Xbox. In two converted DLC 2 areas (treasure room cutscene, level start) one such value of one light was turned round; the fix tool puts it back | offline | ENGINE 4.1 |
| In game | What these values change on screen, and whether it shows, is not yet checked in game | hypothesis | ENGINE 4.1, 5.1 |

## Models (meshes)

| Topic | What it means | Level | Detail |
|---|---|---|---|
| Two small tables | The PC marks each way of laying out a model's corner points with a fixed number, and it stores surface directions (used for shading) in a different packing than the Xbox. The converter needs a table for each: the numbers are read from the player's own PC game, the direction table was learned once from the base game on both platforms and is kept with the tools | offline | ENGINE 16.1 |
| Same as the kit | With these tables the converter makes 330 of the kit's 331 DLC models byte for byte (apart from texture and material numbers, which another table maps); the one left is an empty model whose box values the kit kept in Xbox order. Without the tables almost every model differs from the kit | offline | ENGINE 16.1 |

## Materials and shaders

| Topic | What it means | Level | Detail |
|---|---|---|---|
| Materials | A material names up to four small programs (shaders) for the graphics card, how it blends, and its textures. Xbox and PC shaders are different machine code, so each DLC shader must be replaced by a PC one | offline | ENGINE 17.1, 17.3 |
| Material settings | The numbers a shader reads (colours, scales) are ordered differently on Xbox and PC for each shader family; copying them blindly gives wrong colours | in game | ENGINE 17.1 |
| Same material twice | When two loaded files carry the same material number, the copy loaded first is used | offline | ENGINE 17.2 |
| Doppelganger next to other figures | The doppelganger files share up to 62 materials with Lara's costumes, the DLC 2 thralls and the base game. All of them are the same in every file, so it does not matter which file is loaded first or goes first. Some textures are stored in another compression than in the base game, which is not a fault | offline | ENGINE 17.5 |
| Terrain textures | Terrain pieces pick some textures per piece; the material only holds a fallback texture for them | offline | ENGINE 17.1 |
| Missing shader variants | The PC needs some shader variants the Xbox does not have; if one is missing, that surface is not drawn at all | in game | ENGINE 17.3 |
| Water and goo waves | On the Xbox the graphics card moves many water and goo surfaces of the DLCs up and down in small waves; the borrowed PC shaders left them flat | offline | ENGINE 17.5 |
| Borrowed shaders | Where a DLC material had no PC shader, a similar one of the PC game was used. It does not know what the DLC puts on each texture place, so parts look too dark, too bright or lack a layer. Each one can be replaced by the real one, translated from the Xbox file | offline | ENGINE 17.5 |
| Hair light | The Xbox has a light of its own for hair: soft light that reaches around the head, narrow bands of shine that run across the strands, and a reddish tint in one of them for Lara. The PC game draws all hair with a simpler light and a wide grey shine, so the hair looks less red. That is the PC game itself, not the port; the DLC files get the Xbox light, the base game keeps the PC one | in game (doppelganger), offline | ENGINE 17.5 |

## Costumes

| Topic | What it means | Level | Detail |
|---|---|---|---|
| Doppelganger costume | The extra doppelganger costume has no Xbox file of its own; it is a copy of the doppelganger's normal file with a new object number. Copied before the audio was filled in, it stayed silent - copied afterwards, it has the real sounds | offline | ENGINE 19.1 |
| Costume controls in DLC 1 | The copy carries the DLC 2 player's controls; two of them listened to the left stick, so in DLC 1 the stick fired the grapple. The copy now takes these two from the normal Lara | offline | ENGINE 19.1 |
| Moves in the costume packs | Every outfit file brings the full list of Lara's moves and of what leads from one to the next. In the six outfits of the three separate costume packs this list is the one of the base game, with a name for every move ("ground", "RunningJump"). After the conversion many of its values are wrong, and the game stops when the outfit is put on. A fix tool reads the right values off the base game | the stop: in game; the fix: offline | ENGINE 12.5 |

## Player

| Topic | What it means | Level | Detail |
|---|---|---|---|
| What the DLC 2 player loads | The DLC 2 player (the doppelganger) names a few objects that are loaded with it. Two of these numbers were not translated to the PC numbering, so it names a spear and a thor-bolt projectile instead of the camera shakes and the health pack object. A fix tool translates them as the base game does | offline | ENGINE 12.1 |
| Order of the player's moves | For each move state the game tries the possible next moves in a fixed order and takes the first that fits. In two states of the DLC 2 player two entries were swapped; these two can never fit at the same time, so the swap changes nothing - the fix only restores the Xbox order | offline | ENGINE 12.1 |
| Costume copy | The extra doppelganger costume is a copy of the DLC 2 player and has the same two faults; built again from the fixed file it has them fixed | offline | ENGINE 12.1, 19.1 |
| In game | What the two wrong object numbers change in game was not checked | hypothesis | ENGINE 12.1 |

## The game program (exe)

| Topic | What it means | Level | Detail |
|---|---|---|---|
| Why the exe is patched | The PC game never received the Xbox title update. Rules the DLCs rely on that live in the program itself (new climbing types, new damage types, the doppelganger player) are missing and can only be added by changing bytes of the player's own exe | offline | EXE_PATCHES |
| Exe or data | A wrong value inside the program is fixed in the exe; a wrong value in a DLC file the game loads is fixed by the converter. Writing a corrected DLC value into memory while the game ran changed nothing | in game | EXE_PATCHES "What belongs here" |
| One list of every change | Every exe change of the B-numbered builds, stage by stage, is listed with its bytes, what it is for and how far it is tested; a tool checks any exe against the list; the known exes were rebuilt from the list byte for byte | offline | EXE_PATCHES |
| Ledge depth (B274) | The title update lets Lara grab a ledge above a slightly higher floor than PC 1.1 does. Without it she does not grab one DLC 2 goo-room ledge and falls into the goo; with it she grabs it | in game | EXE_PATCHES B274 |
| Rock-vein jumps (K13a) | DLC 2 adds new climbing types (rock veins). PC 1.1 does not know their jump settings, so a jump from a ledge aimed at the wrong place; with the title-update rule it aims at the vein | in game | EXE_PATCHES ours.k13a |
| Climbing fixes of the title update | The title update fixed three things in Lara's climbing for the whole game: she no longer gets stuck where two ledges meet at a corner (she is nudged onto the next piece), a jump at a pole or pillar finds its catch point by the closest approach of the jump arc instead of a first rough estimate (which can point at the start of the jump), and the ledge search looks in the stick direction only when the stick is pushed (and prefers the later of two equally good edges). PC 1.1 has none of it. Exe stage 46 adds all three, each switchable at run time | offline (exe); the fork's run-time plugin form in game (log lines since 2026-11-13) | EXE_PATCHES ours.climb, ENGINE 20.4 |
| Camera on a vein | While Lara hangs on a vein the title update switches the camera to a climbing mode; PC 1.1 keeps the normal mode | in game | EXE_PATCHES ours.tu5e7db0 |
| Camera of the doppelganger | While the doppelganger is played (DLC 2) the title update gives the camera its own settings (it turns back behind her sooner and has values for the climbing modes on the veins); PC 1.1 has neither these settings in its data nor the code that picks them, so on the PC the climbing mode alone would find no values. Exe stage 52 adds the choice and the climbing mode, the data step adds the three settings records; without the records the stage changes nothing | in game | ENGINE 22.1, EXE_PATCHES ours.veincam |
| Thrall pieces (chunkdoll limit) | A beaten thrall shatters into pieces (a chunkdoll). PC 1.1 and the first Xbox release allow 4 of them at once and skip the next one; the title update allows 8. Exe stage 38 (B294) gives the PC exe the limit 8, switchable at run time | in game (the limit at the same compare; stage exe started, not fought with) | EXE_PATCHES ours.combat, ENGINE 13.8 |
| Punch combo | In DLC 2 Lara chains four punches (X X X X) or punches and a kick. On PC 1.1 only the first punch of a chain hits, because the game remembers the enemy as "already hit" for the whole chain; the title update forgets it at every new punch. Exe stage 40 adds that, switchable at run time | offline (exe not played; the fork's run-time plugin played) | EXE_PATCHES ours.state1004, ENGINE 13.9 |
| Melee hits (splash, impulse, knockback) | The title update changed three things in Lara's melee: a splash attack no longer hits its main target a second time with the area hit; her punch no longer throws up enemies of one flagged kind; and the hit carries the attack force, so enemies of hit types 21 / 26 are knocked back. PC 1.1 has none of the three. Exe stage 41 adds them, each switchable at run time | offline (exe not played; the fork's run-time plugin played) | EXE_PATCHES ours.combat2, ENGINE 13.10 |
| Difficulty at a DLC start from the game | The title update resets the player tailoring (enemy health, ammo, Lara's health, saving grab and a fifth value) to Medium whenever a level is started from the game through the DLC mission screen. PC 1.1 keeps whatever was set, so with enemy health on Easy the DLC 2 thralls have half their hit points. Exe stage 42 adds the reset, switchable at run time | offline (exe not played) | EXE_PATCHES ours.difmedium, ENGINE 13.11 |
| Thrall death chain | A DLC 2 thrall knocked down by an ordinary blow lies and regenerates; the finisher kills it. The title update hangs more on that: the level scripts are told when a thrall goes down (the hall02 finisher hint), when it gets up and when the finisher kills it; a heavy attack lets the thrall regenerate; a thrall killed in the air regenerates at the landing; a lethal kick or shadow move (not on any regeneration list) shatters it at once. PC 1.1 has none of these. Exe stage 44 adds them, each switchable at run time | offline (exe not played; the fork's run-time plugin played) | EXE_PATCHES ours.death, ENGINE 13.12 |
| Thrall melee attack | The title update changed how an enemy's melee attack ends and what may break it: the attack no longer ends on every hit message, only on those without extra data; entering it sets one more flag; and a vault or (for the DLC 2 thralls) the knock-down into regeneration may now interrupt it. PC 1.1 has none of these. Exe stage 45 adds them, switchable at run time | offline (exe not played; the fork's run-time plugin played) | EXE_PATCHES ours.melee, ENGINE 13.13 |
| Thrall hit reactions (K-1) | The DLC 2 thralls carry their own hit reactions for Lara's DLC 2 blows, with their own knock-back strength per blow. The title update reads them: the reaction to a blow (and its animation) comes from the thrall's own table, and the big blows throw it further (strength 9 / 12 / 18 instead of 3). PC 1.1 never reads them, so every DLC 2 blow takes the heavy reaction and the knock-back stays weak or does not run. The title update also passes one more flag to the knock-back (meaning not known). Exe stage 48 adds the three, each switchable at run time | in game (2026-12-12, the same code as stage 47 on stage 46: thralls fall at the end of a combo, a kick throws them far, with the bits off they do not) | EXE_PATCHES ours.hit, ENGINE 13.15 |
| DLC 2 start from the game | Started from inside a game (pause menu, DLC, mission screen, yes), the title update opens DLC 2 (and the units 3 to 6 of its list) without the outfit and weapon screen and as a new game, which clears the outfit chosen earlier in the session; other units keep the screen. It also releases the menu's render hold after the start. PC 1.1 always shows the screen and keeps the earlier outfit, so DLC 2 started from DLC 1 begins with Lara instead of the doppelganger. Exe stage 49 adds both, each switchable at run time. The doppelganger flag of the game tracker needs no fix: PC 1.1 clears it with every new tracker as the title update does | in game (2026-12-12, the same code as stage 48 on the first hit build: DLC 1 -> DLC 2 without the outfit screen, DLC 2 -> DLC 1 with it, with the bits off the screen comes) | EXE_PATCHES ours.mission, ENGINE 13.16 |
| Continue after the DLC credits | The last scene of each DLC sets a checkpoint on the scene itself. PC 1.1 copies it like any checkpoint, so "Continue" in the main menu after the credits puts Lara into the scene's set (DLC 2: the dark treasure room stage without a floor; DLC 1: in the air, black picture), and a moment later the autosave stores that state, so the save stays broken after a restart. The title update never continues into a DLC from the main menu (it skips saves marked as DLC and loads the base game). Exe stage 50 keeps the PC's "Continue" but does not copy the end-scene checkpoints, so it loads the last checkpoint before the end scene; each DLC switchable at run time. An autosave already written in the scene set is not repaired | offline (the fault seen in game 2026-12-13 without plugins; the stage not played) | EXE_PATCHES ours.continue, ENGINE 6.2 |
| Start-up on PCs with many CPU threads | At start the game counts the processor's threads once. Its counting loop cannot end when Windows reports 32 or more threads (a 32-bit game sees at most 32), so on such a PC the game crashes before the first picture; starting it with fewer threads (`start /affinity FFFF`) was the work-around. Exe stage 51 lets the count see only 8 threads when Windows reports 32 or more; with 31 or fewer nothing changes. More threads would not help: with 25 or more the first level load hung, and 8, 16 or 24 loaded equally fast | offline (the crash seen in game on a PC with 36 threads; the same cap as a plugin played there; the stage not played) | EXE_PATCHES ours.threadcap, ENGINE 3.1 |
| Start-up when the sound does not start | On a PC without a sound device the game starts silent, that is built in. When there is a device but the sound system cannot start with it, the game does not look at the error and goes on. Two crashes that follow from it are guarded since October 2026. A third way is left: the device opens but does not start. Then the game crashes while it sets up its sound groups, before the main menu. Exe stage 60 uses the built-in silent start for every such error, so the game runs without sound | in game with the stage 60 exe, 26 December (three levels with sound, and silent with a forced error, where RC1 crashes); offline (emulated with the game's own code; the first two crashes from dumps) | EXE_PATCHES ours.startguard, ENGINE 18.8 |
| Test helpers left in the exe | From the work on the wall run the port's exe still notes three things in memory while it runs: which animation starts, which condition of a move changes its answer, and what the wall test says. Nobody sees it and no file is written. One of the notes reads a value it should not and could crash the game in a rare call, never seen so far. Exe stage 61 switches the three off; moves, conditions and walls work as before | in game with the stage 61 exe, 26 December (three levels, the notes stop; its change on another exe: 64 rooms load); the possible crash offline (emulated) | EXE_PATCHES ours.nodiag, ENGINE 12.4 |
| Crash while loading after a death | When Lara dies in the DLC 1 water area, the game throws away the models of several areas at once and puts them on a list to delete. A water surface on that list throws away its own texture too. If the list is exactly full at that moment (512 entries), it moves, and the game goes on reading the old place: crash. With any other count nothing happens, so the same death mostly passes. The Xbox game keeps these things in a chain and cannot crash this way. Exe stage 55 makes the PC loop follow the list when it moves | in game (the crash, two dumps; the change on another exe); the stage 55 exe offline | EXE_PATCHES ours.releasewalk, ENGINE 17.2.1 |
| Yeti pounce | When a yeti pounces, the game moves it a fixed distance per picture. The Xbox runs at 30 pictures per second; at 60 the same yeti is twice as fast and seems to teleport. The title update multiplies the distance by the time of a picture. Exe stage 56 does the same with two bytes, so the pounce has the Xbox speed at every frame rate | in game at 60 fps (measured with the two bytes in memory); the stage 56 exe offline; other enemies not checked | EXE_PATCHES ours.approach, ENGINE 13.13.1 |
| Golden shotgun in the HUD | The title update taught the HUD one more weapon kind, the golden shotgun; PC 1.1 shows the pistols' icon while it is in hand. A small exe change adds the sixth kind as the title update has it; with it each weapon shows its own icon | in game | EXE_PATCHES ours.tu77bd80, ENGINE 20.2 |
| Sticky grenade in the air | A sticky grenade holds on to whatever it touches first. With the golden shotgun on Lara's back it stayed in the air next to her hand and exploded there; with the normal shotgun it flew. The collision box of the golden shotgun sits 5.7 cm away from the normal one's, and the game keeps a grenade clear only of its launcher, not of the other things Lara wears. The Xbox versions have the same rule, so this is a protection of our own: exe stage 57 lets a grenade, spear or dart pass through what its own thrower carries. Enemies, walls and moving parts stay as they are | in game (the fault, and the stage 57 exe on 2026-12-24) | EXE_PATCHES ours.grenade, ENGINE 13.17 |
| Camera during the shadow power | The shadow power slows the world to three tenths. The title update gives the camera the real time, so it turns, follows and shakes at normal speed while everything else is slow. The PC slows the camera too. Exe stage 58 gives it the real time as the title update does, in every slow motion of the game. The same stage tells the doppelganger's model when a cinematic runs; her materials then leave out an extra light at the edges that the PC kept | in game (camera, 2026-12-25: 233 degrees in 1.5 s, 70 without the stage); the edge light offline | EXE_PATCHES ours.slowcam, ENGINE 22.2 |
| Colour of the shadow meter | In DLC 2 the silhouette in the HUD shows Lara's shadow power. On the Xbox its colour says more than the fill: red means used up, the power cannot start until the meter is back above 15 %; white means more than 75 %, enough for the shadow strike; in between it is orange to yellow. After a costly move the meter waits 6 seconds before it fills at full speed, and the colour pulses meanwhile. PC 1.1 has only one colour rule, the one of the breath bar. Exe stage 59 gives the title update's HUD script the answers it needs, the script itself is a data step | in game (the colours, 2026-12-25); the pulse offline | EXE_PATCHES ours.shadowbar, ENGINE 21.3 |
| Corkscrews of the machine room | Lara turns a corkscrew by climbing along it with the shadow power. Each of her moves tells the level a number; two numbers turn the corkscrew, any other stops it. Most moves have no number of their own and stand for 0. The title update sends the 0, so the corkscrew stops with her. The PC never sends it, so the corkscrew runs to its end by itself. Exe stage 62 sends it as the title update does | in game (the fault on the PC, the stop on the Xbox version; the fix on 26 December, one corkscrew, both directions); the cause offline | EXE_PATCHES ours.notify, ENGINE 7.10 |
| Finisher Y leap | On PC 1.1 the finisher's leap onto a downed thrall follows only the animation, so it can fall short or fly past. The title update steers the leap at the thrall every frame and, when the strike leaves the thrall alive, kills it as the move ends. Exe stage 39 does the same in the PC exe | offline (the fork's run-time version: in game, 5 / 5) | EXE_PATCHES ours.fin1008 |
