## Installer: native kernels, shared results, one queue - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Installer | `tools/native/trufast.c` with `tools/trufast.py` (new, optional library): the `game` audio encoder and decoder, the Wave encoder and decoder, texture untiling, DXN to DXT5, inflate and deflate (libdeflate 1.27, source and license in `tools/native/libdeflate`). AVX2 only when the CPU has it. Without the library the Python / numpy code runs as before | `python -I tools/trufast.py --selftest`: 33 / 33, the kernels give the bytes of the numpy code |
| Installer | `tools/run_cache.py` (new): the worker processes share conversion results for the length of one run (17 124 Waves are 2 037 different ones); the folder is removed at the end | `--selftest` 7 / 7 |
| Installer | `scripts/install_dlc.py`: DLC files and language files in one queue, the long ones first, never more big files at a time than fit into the free RAM. This replaces the 800 MB per worker rule | Offline, 6 cores, 7 GB RAM: whole install (483 files and 80 language files) 193 s, all 563 files with the content of the reference install, same `tru.exe`; at most 1.9 GB for all processes. Small kit (22 + 80 files): 36 s, `main` 688 s, same content |
| Installer | A stopped install also goes on with its finished language files. What a stopped run left unfinished is removed from the stage folder before it is built again (it may be a hard link to a file in `mods/`) | Offline: stopped after 68 of 102 files, resumed, same content; the installed files stay as they were |
| Installer | DRMs are packed with libdeflate (same content, other bytes). `--reference-zlib` packs with zlib level 9 as the reference build does; the kit builder's install test uses it | Offline |
