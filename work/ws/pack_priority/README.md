# Names present in two DLC packs: the pack11 copy

With both DLCs installed the Xbox resolves a name present in two packs to the higher pack (pack11 > pack10 > pack2 >
pack1; `docs/FINDINGS.md` "Xbox archive priority"). Our trees shipped the pack10 copy of 9 such names. These scripts
rebuild them from the pack11 copy without losing the post-hoc fixes of the shipped files:

1. `conv.py PACK OUTDIR names...`: fresh conversion of each name from pack10 and from pack11 (same calls as
   `tools/convert_dlc.py`).
2. `build.py FRESH10 FRESH11 TREE OUTDIR names...`: per section key (type, id, occurrence), skeleton and order of the fresh
   pack11 file:
   * a section pack11 did not change (fresh10 == fresh11) is taken from the shipped tree (materials, meshes, real audio and
     every other later fix), with its external relocations remapped to the new section order;
   * a section pack11 changed = the fresh pack11 section plus the shipped-over-fresh10 word delta of that section, applied
     only where the fresh pack11 word equals the fresh pack10 word (otherwise CONFLICT, exit 1);
   * a section new in pack11 = the fresh pack11 section;
   * the shipped ShaderLib sections are kept (fresh conversions need the material / shader store, not always present).
   Sanity mode: FRESH11 = FRESH10 must give back the shipped file byte for byte.

Names: `dlc_fx_goo_dun_ist`, `dlc_fx_goo_tres_ist`, `dlc_fx_goo_tres_line_ist`, `dlc_fx_cine_thrall_death`,
`co_dlc_knight_thrall`, `co_dlc_earphonecam`, `co_dlc_eitr_stone`, `co_dlc_knight_thrall_pieces`, `co_lights`.
`g_pda.drm` (both packs override the base file) is a separate decision and is not rebuilt.
The fresh conversions are game data: keep them outside the repository.
