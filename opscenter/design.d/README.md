# Design section fragments

A new section of the design chapter 12 is one file here, `<slug>.md`. The first line is `### <title>` with no
number; the rest is the section body. Never add a numbered `### 12.N` heading to `DESIGN.md` yourself: the fold
(`checks/fold-fragments.py`, run by `.github/workflows/fold.yml` after a merge) numbers the section 12.N, appends it
to the end of chapter 12 and deletes the fragment, so two pull requests never take the same number or edit the
same place. Refer to another new section by its title until the fold has numbered it. Editing the text of an
existing section is an ordinary edit of `DESIGN.md`.
