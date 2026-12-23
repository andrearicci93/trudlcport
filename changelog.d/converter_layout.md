## Converter: the installer lays out the finished DRM by rules - Dec 2026

| Area | Change | Status |
|---|---|---|
| Kit | New install-time sources (#106): `musconv` (`tools/mus_convert.py`, music control files), `fieldtyp` (`tools/field_types.py`, byte order by the layout of scripts, materials, data tables and navigation meshes), `layout` (`tools/pc_layout.py`, the whole finished DRM: order, section table, relocation tables, sound sizes, PC copies). The patches only correct single values | offline: self tests; kits of two builds made and installed, every file by md5 |
| Kit | Three optional tables for what the rules do not know: `docs/data/section_orders.json`, `section_numbers.json`, `section_fixes.json`, made from a finished build by `tools/release/section_*_build.py`. They hold kinds, places and numbers, no values of the game. They belong to one build and are not in the repository; the kit builder uses the ones it finds | offline |
| Installer | Reads the new sources; older kits still install. An older installer says that the kit is too new | offline |
