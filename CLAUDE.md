# CLAUDE.md — CV

Ben's CV and the tool that edits it. Read `README.md` (layout, commands) and
`HANDOFF.md` (where the work stands) first. Run everything from this folder
with `operations/run.sh <command>`; tests: `operations/05-test.sh`. No `uv`:
the tool's Python is `.venv/`, code is `tool/cvtool/`.

## Rules

- **The CV in `inputs/` is never edited in place.** Only `add --approve` /
  `remove --approve` (asked for by Ben) put a new CV there, under a new
  name, after moving the one it replaces and its data file to
  `inputs/.earlier/`. Outside approval, never write to `inputs/`.
- Nothing is deleted. Previews, renders, PDFs and reports go to `outputs/`.
- Geometry from the source: page size, margins, fonts, indents and tab
  stops are read from Ben's document, never from library defaults. A new
  entry clones a sibling entry's paragraph XML (`w:p` with its `w:pPr`
  and run properties) and replaces only the run text.
- A new entry goes where the data places it, after the entry above it.
  It is never sorted by date. Nothing is removed except an entry marked
  `remove: true`, and then blank lines go in below so every page keeps
  its place.
- After `render`, every unit that was not edited must match the source as
  canonical XML; keep that check, and fail the run when it fails.
- Never shrink to fit. If a change grows the page count, `check` reports
  it and stops. Ben decides what to cut.
- Existing entries stay byte-identical unless the data changed their
  text; sections, headers, footers and page geometry are never touched.
- No model is involved. The app must keep working without Claude or the
  internet.
- Test fixtures are synthetic (`inputs/fixtures/synth-*`).
- Line counts come from the font's real widths and line height
  (`tool/cvtool/fonts/<Family>.json`, read from a PDF Word saved by
  `operations/07-font-metrics.sh`), laid out with each paragraph's indents
  and tab stops (`columns.measured_lines`). Keep them matching Word: after a
  change to the layout code, compare with Word's PDF line by line. Without
  metrics the old average-width estimate is used.
- Every add/remove (preview and approve) measures the new CV and refuses it
  if a section name would no longer sit beside its section
  (`add._check_layout`, `columns.alignment`). Keep that check.
- LibreOffice (`soffice`) is optional; Garamond is not installed as a system
  font, so LibreOffice's pages differ from Word's. Word's own PDF is the
  reference. Word cannot be driven by AppleScript here (error -1743): Ben
  saves PDFs from Word himself.
- After moving this folder, rebuild the app: `operations/04-make-app.sh`.

## The Typst CV (the app's CV since 15 Dec 2026)

- `typst/cv.yml` is the CV as text, `typst/cv.typ` its layout (the Word CV's
  measurements), `tool/cvtool/typ.py` the app's commands for it
  (`cvtool typst …`). `outputs/typst/cv.pdf` is made from it.
- `cv.yml` is changed only by `typst add/remove --approve` (asked for by Ben)
  or by Ben. Approve copies the earlier one to `typst/.earlier/` first,
  never over another copy.
- Edits are made in the file's text, only at the lines of the entry, and
  the result must read back as exactly the intended change; keep that check.
- `cv.yml` and `typst/.earlier/` are Ben's CV: never committed. Tests use
  `typst/example.yml` (made up).
- Keep the PDF matching Word's: no kerning, Word's line spacing, and a
  section that starts a page has no rule above it.

