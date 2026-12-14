# Changelog fragments

A pull request does not edit `CHANGELOG.md`. It adds its entry here as one file, `changelog.d/<build>.md`, named after
the build it makes (`B320_example.md`; a provisional number or a working name is fine, the number is fixed at merge).
At a merge or a release `python -I tools/changelog_assemble.py` puts the fragments above the newest entry of
`CHANGELOG.md` and deletes them; `--check` only shows what it would do.

Format: exactly what the entry would be at the top of `CHANGELOG.md` today, a `## ` heading and the table:

```markdown
## B320_example - Dec 2026 (data; number provisional; offline)

| Build | Change | Status |
|---|---|---|
| B320_example | B319_camdtp + `tools/example_fix.py`: what changed, which files, which rule | how it was checked: offline / played, with the numbers |
```

- The first line is the `## ` heading; no `# ` heading (that is the title of `CHANGELOG.md`).
- Order in `CHANGELOG.md`: the highest B number of the file name first; a fragment without a B number (for example
  `RC2.md` for a release candidate) goes above the numbered ones.
- A data step also adds `docs/data/chain/<build>.json` (see `tools/build_chain.py`); an exe stage says "after #n".
