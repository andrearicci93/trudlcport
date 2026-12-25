## B337_missiontext - Dec 2026 (data; number provisional)

| Build | Change | Status |
|---|---|---|
| B337_missiontext | B336_missionpanel + `tools/mission_text_style.py fix`: title and description on the DLC mission screen look as on the Xbox. The description breaks its lines itself, stands at its old height, and the title is light blue. The hard line breaks of B202 .. B218 and the lowered descriptions are out again: in some languages they left single words alone in a line | in game in German (Steam Machine, 2026-12-25, in one `generalbank.drm` with the dark box of this screen and the hint box of DLC 2): both titles light blue, the text right below. The other five languages not seen. Offline: `generalbank.drm` (24 words of script 104) and six `locals.bin` (texts 456 / 457), nothing else changes; changed inputs are refused, wrong words in the result are found. Needs a new build plan |
