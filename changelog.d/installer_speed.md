## Installer speed - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Tools | `tools/mul_audio_nch.py` (proposal on top of #140, = #158): beam search with unique integer keys + `np.partition`, back pointers, exact window pruning (`HALF`), `threads=`; `scripts/install_dlc.py`: encode threads on the CPUs `--jobs` leaves free, language files on every CPU, progress line with the time left; `tools/audio_fill.py`: Waves decoded by one ffmpeg per 48, FSB encode / SNR in one pass; `LazyCdrm` for `pc_sections`; zlib level 6 for DRMs whose audio was re-encoded | Offline, Windows laptop (Ryzen 5 4500U, `--jobs 3`): full install 14 715 s -> 5 355 s (files 11 644 -> 4 517 s, language files 3 056 -> 822 s), final check OK, 210 files re-encoded as before, peak private RAM 2.6 GB; encoder 2.4x per core with SNR equal to 0.01 dB; Waves and `pc_sections` same bytes as before; selftests 0 failed / 12 of 12 |
