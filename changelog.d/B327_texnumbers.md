## B327_texnumbers - Dec 2026 (data; number provisional)

| Build | Change | Status |
|---|---|---|
| B327_texnumbers | B325_recordwords + `tools/texture_number_fix.py fix`: Xbox texture 997 is PC texture 259 and Xbox 2078 is PC 2224, but the port gave them the free numbers 7915 and 7916. PC materials that name 259 / 2224 had to borrow the texture from another DRM (B89 appended a copy to seven DRMs; `co_dlc_lara_f` and `lara_doppelganger` were left). Now 5 DRMs carry them under the PC number, in `dlc_costume_f` one reference changes. New check `lent`: no DRM may name a texture it does not hold | Offline on the rebuilt tree. In game with our own build, which lacked the B89 copies: `dlc_costume_j`, water wheel -> pillory ended with R6025, with the fix seven changes of room without a fault |
