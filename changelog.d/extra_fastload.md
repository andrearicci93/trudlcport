## Extra `fastload` 0.1 - Dec 2026 (plugin, off by default; offline)

| Build | Change | Status |
|---|---|---|
| extra `fastload` (TruFastLoad 0.1) | loading loops no longer wait for one display frame per 512 KB read or 1 MB unpacked; libdeflate for the zlib blocks; optional: no 15 s / 3 s minimum, main thread on every core | offline: the exe's own loading code in a test host, 3 sets of about 100 files, 14.29 / 11.17 / 15.15 s -> 1.20 / 0.84 / 0.78 s, 309 of 309 files identical; not yet played |
