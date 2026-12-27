## B363_dutchtexts - Dec 2026 (data; number provisional; seen in the game)

| Build | Change | Status |
|---|---|---|
| B363_dutchtexts | B362_hurdle + `tools/locals_dutch_slot.py fix` and `REMOVE`: the Dutch text table is `local/locals.bin_2048` instead of `local/locals.bin_032`, the bytes are the same. The game asks for the number `1 << language`, and Dutch is language 11. With the old name a Dutch game showed "DLC Missie 1 / Unavailable" on the mission screen. Release candidate 1 has it, too | seen in the game (Steam Machine, 2026-12-27): mission screen in German, Italian, Spanish, English and French right before and after, in Dutch only with the new name. Needs a new build plan |
