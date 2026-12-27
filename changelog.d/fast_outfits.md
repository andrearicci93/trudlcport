## Converter: outfits of the Xbox packs in a minute - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Tools | `tools/dtpid_sweep.py`: the search `fieldmates` counts each distance once per section. Before, it went through all pointers of the section again for every word; on the state chart of an outfit (46 285 pointers) that was 19 s per word, half an hour per outfit on our PC. New `selftest` | 14 459 made-up words equal its definition; old and new function agree on 21 154 made-up and 177 real words |
| Tools | `tools/hash_index.py` (new): one look-up for the two compact class tables (`dlc_generic.py`, `generic_type0.py`), in place of one numpy search per word | the eight DLC files below |
| Tools | `tools/wave_convert.py` `decode_waves`: many waves per ffmpeg process, used by `assemble_dlc.py` and `wave_swap.py`, in place of one ffmpeg per wave | `wave_swap.py` on `dlc_costume_k` (556 waves): same file, 34 s -> 6 s |
| Result | `dlc_costume_k` / `_p` / `_a` / `_h`: 54 - 59 s each in `convert_dlc.py` (75 - 90 minutes before, measured by LukasKurthRocks). Eight files of the DLCs together: 275 s -> 74 s | offline: the eight files are the same byte for byte with the old and the new converter (`dlc_costume_j`, `dlc_dungeonhalla`, `dlc_dungeon`, `co_dlc_knight_thrall`, `dlc_caverns_hall`, `dlc1_uo_dungeon_final_gate`, `dlc2_machine_room`, `dlc_fx_cine_thrall_death`). No whole pack outfit was made with the old converter to compare |
