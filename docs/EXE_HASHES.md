# Exe hash list: which build is my `tru.exe`?

`docs/data/exe_hash_list.tsv` lists the MD5 of every exe the exe chain (`work/ws/exe_chain/`) produces from the
published git history: each stage of the main line, the stage branches as they were proposed, and the run-time mask
variants of the stages that have a mask word. It holds only MD5 values and metadata, no exe bytes.

## Check your exe

1. MD5 of the exe (game folder):
   - Windows PowerShell: `Get-FileHash -Algorithm MD5 tru.exe`
   - Linux / macOS: `md5sum tru.exe` / `md5 tru.exe`
2. Look the MD5 up in the first column of `docs/data/exe_hash_list.tsv` (case does not matter).
   - Found: the row names the stage (`46 climb`), the branches and the first commit that build it, the MD5 of the exe
     the stage was applied to (`input_md5`) and the stage script.
   - Not found: the exe was not made by the published chain as it is. Typical causes: Steamless without
     "Realign sections" (output `2d3d469f...` instead of `56d1ce2d...`; every stage refuses it), a stage script changed
     locally, an extra patch of your own, or a different assembler for the stages that assemble with clang.

When you report a crash, give the MD5 of `tru.exe` and, if it is not in the list, also: the MD5 of the Steam
`tru.exe` (`b36da327...` for Steam v1.1) and of the Steamless output, the commit you built from (`git rev-parse HEAD`),
the table `rebuild.py catena` printed (or `work/ws/exe_chain/rebuild/catena/esito_catena.tsv`), `clang --version`,
and the output of `python -I tools/exe_patches.py check tru.exe` (entry states only, no game bytes).

## Columns

| Column | Meaning |
|---|---|
| `md5` | MD5 of the exe |
| `stage` | chain position and stage name from `tools/chain.py` (`input` = not built, `mask` = mask variant) |
| `chain_or_branch` | branches (`origin:<branch>`) whose chain builds this exe, then how many `main` commits do (first .. last) |
| `commit` / `date` | first commit (by commit date) whose chain builds it |
| `input_md5` | the exe the stage was applied to (for `mask` rows: the chain exe whose mask word was changed) |
| `script` | stage script (`builtin laa` = the flag set by `rebuild.py`), or the mask word and value |
| `note` | `expected md5` = the MD5 that state's `chain.py` expects; number of commits that build it |

Mask rows: stages 44 / 45 / 46, 48 .. 52 and 57 .. 59 keep a run-time mask word in their section (`NEW.json` of the stage:
`data.mask_file_offset`, `mask_default`). The list has the exe with that word 0, with one default bit cleared, and
for masks of up to 4 bits every subset. Such an exe is not a chain output; it means the word was changed in the file.

## How the list is made

`work/ws/exe_chain/tools/build_variants.py` (see its docstring):

    python -I -B work/ws/exe_chain/tools/build_variants.py plan --repo . --out PLAN.json --since 2026-12-03 --reflog
    python -I -B work/ws/exe_chain/tools/build_variants.py build --plan PLAN.json --repo . --wt-root WT --out OUT
        --steamless <Steamless exe> --xenia <TRU_XENIA> --xbox-base <TRU_XBOX_BASE> --clang <CLANG_DIR> --jobs 16
    python -I -B work/ws/exe_chain/tools/build_variants.py masks --out OUT
    python -I -B work/ws/exe_chain/tools/build_variants.py list --plan PLAN.json --out OUT --tsv docs/data/exe_hash_list.tsv
        --public --only-remote origin --repo .

`plan` groups the git states by the chain's script files (same scripts = same exes), `build` runs one worktree per
group in parallel with that worktree's own `rebuild.py`, then runs every stage script on every other exe of the stage
before it (cross builds). The exes stay in `OUT` (game-derived, never in the repository).

Run of 2026-12-13 (offline, one Windows PC, clang 23.1.7, Python 3.14): 266 git states with a chain (main since
2026-12-03, stage branches and their earlier heads), 100 groups, 102 chain builds (2 determinism controls with the same
MD5s), 39 cross builds, 517 s with 16 workers. Result: 60 distinct chain exes, 55 of them from published states (the
list; `9b92cf01` appears twice: stage 45 `melee` on 44 `death` and the older order 45 `k2` on 44 `melee` give the
same bytes), plus 205 mask variants (163 of them of published exes). Every cross build was refused by the stage's input
check, so each stage output depends only on its script version and its input. States before 2026-12-03 have a
`chain.py` with absolute paths of one machine and do not build in another checkout (`fmod_init_guard.py` not found);
they end at stage 36 `tu616` anyway.

Added 2026-12-14 without a new full run: stage 51 `threadcap` (#126, `6751d4f8`) and the proposed stage 52 `veincam`
(#128, `c2b13f5f`), each the output its stage script expects, plus their 48 mask variants (`build_variants.py masks`
on the two exes: mask word 0, or one of the 22 / 24 default bits cleared). The list then had 272 rows, 271 distinct MD5s.

Added 2026-12-22 without a new full run: the proposed stage 53 `heap512` (`7f81a629`), the output its stage script expects.
It has no mask bit of its own, so it adds no mask rows. The list then had 273 rows, 272 distinct MD5s.

Added 2026-12-24 without a new full run: the proposed stage 54 `animcap` (`6d3a3a2a`), the output its stage script expects.
It has no mask bit of its own, so it adds no mask rows. The list then had 274 rows, 273 distinct MD5s.

Added 2026-12-24: the proposed stage 55 `releasewalk` (`d65cfb62`), the output its stage script expects. It has no mask bit
of its own either. The list then had 275 rows, 274 distinct MD5s.

Added 2026-12-24: the proposed stage 56 `approach` (`b1b592f5`), the output its stage script expects. It has no mask bit of
its own. The list then had 276 rows, 275 distinct MD5s.

Added 2026-12-24: the proposed stage 57 `grenade` (`c1f86845`), the output its stage script expects, plus its 26 mask variants
(mask word 0, or one of the 25 default bits cleared; the same calculation gives the 25 rows of stage 52 again). The list then
had 303 rows, 302 distinct MD5s.

Added 2026-12-26: the proposed stage 58 `slowcam` (`ddc07aaa`) with its 28 mask variants (mask word 0, or one of the 27 default
bits cleared), and the proposed stage 59 `shadowbar` (`628efba8`) with one (its own mask cell 0). The list then had 334 rows,
333 distinct MD5s.

Added 2026-12-26: the proposed stage 60 `startguard` (`9d12a21d`), the output its stage script expects. It has no mask bit of
its own. The list then had 335 rows, 334 distinct MD5s.

Added 2026-12-26: the proposed stage 61 `nodiag` (`318e5595`), the output its stage script expects. It has no mask bit either.
The list then had 336 rows, 335 distinct MD5s.

Added 2026-12-26: the proposed stage 62 `notify` (`074981bd`) with its 29 mask variants (mask word 0, or one of the 28 default
bits cleared). The list then had 366 rows, 365 distinct MD5s.

Added 2026-12-30: the proposed stages 63 `veinreach` (`71ec42c5`), 64 `shadowshot` (`e711d27e`) and 65 `shadowcam` (`96c66d2c`), the
outputs their stage scripts expect. They have no mask bit of their own. The list then had 369 rows, 368 distinct MD5s.

Added 2026-12-30: the proposed stage 66 `lightorder` (`4ccbee9f`), the output its stage script expects. It has no mask bit. The list
now has 370 rows, 369 distinct MD5s.
