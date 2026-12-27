## Converter: the new section numbers of the DLC files are fixed - Dec 2026 (tools; installed content unchanged)

| Area | Change | Status |
|---|---|---|
| Tools | `docs/data/dlc_new_ids.json` holds the twelve section numbers the files of the build have and that differ from the Xbox ones (six textures, six data tables); `tools/dlc_generic.py` takes them from there. Before, a table made on another PC could give an outfit another number (texture 997: 7908 instead of 7915) or one the build already uses for something else. A table with other numbers is corrected when it is read | offline: `dlc_generic.py --selftest`; a table with other numbers gives all 10 608 ids of ours, without the change 12 differ; our own table stays as it is |
