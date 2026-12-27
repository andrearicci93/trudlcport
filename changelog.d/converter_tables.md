## Converter: a missing table stops it - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| `animfx.py`, `aidata_fix.py` | without their learned table in `work/generic` they went on with no rules and gave no message. Outfits a, h, k and p then had 19 wrong words in one list of animation sounds (type 7, 1581). Now they stop and name the command that makes the table | tried without and with the table |
