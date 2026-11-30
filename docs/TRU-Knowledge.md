# What we know about the game (plain words)

The same knowledge as `docs/ENGINE.md`, without addresses: what the game does and what that means for the DLC port.
Filled topic by topic like `docs/ENGINE.md`. Level of each line: **in game** (seen in a running game), **offline**
(proven by a tool, a data comparison or the code), **hypothesis** (not proven).

## Water

| Topic | What it means | Level | Detail |
|---|---|---|---|
| Water volumes, byte order | A water volume names the object it belongs to (for example the goo surface of a room) and carries a few switches; both are 16-bit values. The base game keeps them as 16-bit pairs in all 55 of its volumes. In the converted DLC data (B270 / B281) 27 of these names in 11 DLC areas were turned round as one 32-bit value, so the game reads "no object" there | offline | ENGINE 11.1 |
| What that changes | Without its object the volume skips the surface settings that only apply with one - the water or goo surface of those areas may look or behave differently from the Xbox | hypothesis | ENGINE 11.1, INVESTIGATION 11 |
| Water levels | Water surfaces are moved by script to the height of placed markers; an unknown marker leaves the level as it is | offline | ENGINE 11.1 |
| DLC 1 dungeon water | Only the sluice gate at the water wheel (second visit) sets the "water flowing" flag; with it the dungeon raises its water, without it the water stays low | offline | ENGINE 11.1 |
| Drowning | Land enemies in deep water die a drown death | offline | ENGINE 11.1 |

## Sound

| Topic | What it means | Level | Detail |
|---|---|---|---|
| Which sound plays | A sound tree names the sound it plays by a number. A wrong number does not crash the game - the sound just stays silent | offline | ENGINE 18.1 |
| DLC 2 sound numbers | In the converted DLC 2 data 215 of these numbers were wrong (converted like other ids, or not converted at all), so these sounds stay silent: the doppelganger, the goo rooms, machines and bridges. A fix tool sets them as the base game does | offline | ENGINE 18.1 |
| In game | That the sounds are back is not yet confirmed in game | hypothesis | ENGINE 18.1 |
