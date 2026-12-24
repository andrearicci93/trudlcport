## B325_recordwords - Dec 2026 (data; number provisional; offline)

| Build | Change | Status |
|---|---|---|
| B325_recordwords | B322_pointer + `tools/record_words_fix.py fix`: 432 words in 24 DRMs. 54 sound numbers inside the tables of DLC 2 rooms and treadmill blocks named a data table instead of the sound (8 DRMs). 78 words of other known records had the wrong byte order: lists of level units (28), camera shake and switch curves (22), melee and event records of the DLC 2 thralls (25), intros (2), one sound tree (1). Table 25114 of `doppelganger_casual` and the four thralls held the byte curve of another table (300 words). The byte orders come from the base game's own Xbox / PC pairs, no table of offsets; `docs/data/record_words_base.txt` lists the base files used | offline: `proof` 0 of 1.6 million judged base words against; every changed file read back, only the planned bytes differ, a second scan finds nothing. Not played |
