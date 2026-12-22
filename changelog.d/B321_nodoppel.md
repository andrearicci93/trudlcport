## B321_nodoppel - Dec 2026 (data; number provisional; offline)

| Build | Change | Status |
|---|---|---|
| B321_nodoppel | B320_loadscreen without `dlc_doppel_costume_a.drm` (`docs/data/chain/B321_nodoppel.json`, new command `REMOVE` of `tools/build_chain.py`, `--remove` of `tools/baseline_derive.py`). The file was the port's own clone of the DLC 2 player; no Xbox package has it, and its preview image is a 1 472-byte stub there as well (the real previews have 225 628 bytes). The loading screen lists a DLC outfit only when its DRM exists, so the outfit "doppelganger" is no longer offered. DLC 2 itself is not affected: it plays `doppelganger_casual` / `lara_doppelganger` | The fault was seen in game (2026-12-22: no preview, a mix of Lara and the doppelganger that cannot be played properly). The removal is checked offline: the other 492 files are byte-equal, no unit list names the outfit; not played yet |
