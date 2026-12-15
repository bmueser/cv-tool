# CV line tool

Adding one line to a carefully laid-out Word CV often pushes everything
below it onto the wrong page. This tool adds or removes a single entry in
a `.docx` CV and leaves the rest of the document unchanged:

- **The new entry copies a neighbour's formatting.** It clones the XML of
  a sibling entry (paragraph style, indents, tab stops, fonts) and swaps
  in only the text, so it looks like the lines around it.
- **Everything else stays byte-identical.** After every change, each
  untouched paragraph is checked against the original as canonical XML.
  Sections, headers, footers and page geometry are never edited.
- **Pages stay in place.** Line counts are measured with the font's real
  character widths, taken from a PDF that Word saved. A change that would
  add a page, or move a section heading away from its section, is refused
  rather than squeezed to fit.
- **Nothing is overwritten.** Previews go to `outputs/`. An approved
  change is saved as a new file, and the previous version is kept.

It runs offline on macOS, using Python 3.12 and a small AppleScript app.
It was built around one CV, the author's two-column CV set in Garamond,
and font metrics are included only for Garamond. Using it on another CV
means extracting that CV's data first and, for another font, measuring
it with `operations/07-font-metrics.sh`.

The author's own CV is not in this repository. The tests use made-up CVs
in `inputs/fixtures/` (rebuild them with `operations/00-make-fixtures.sh`).
To try it:

    python3.12 -m venv .venv
    .venv/bin/pip install typer pydantic lxml pyyaml pypdf pillow pytest
    operations/05-test.sh

### Or: the CV as text, typeset with Typst

`typst/` holds a second way to make the same CV: the CV as a plain YAML file
(`typst/cv.yml`; a made-up one is `typst/example.yml`) and a layout,
`typst/cv.typ`, with the Word CV's measurements. [Typst](https://typst.app)
lays the pages out each time, so adding a line means typing it into the
file and rebuilding. Nothing needs measuring or checking.

    brew install typst
    operations/08-typst-pdf.sh typst/example.yml     # -> outputs/typst/cv.pdf
    .venv/bin/python typst/import_word_data.py       # once: inputs/cv-data.yml -> typst/cv.yml

It uses Word's own Garamond (from inside Microsoft Word) when Word is
installed.

The rest of this README is the author's own notes.

---

My CV, and the complete tool that adds and removes its lines without
moving anything else: the **Add CV Line** app (in the Dock).

```
inputs/       Mueser_CV_<date>.docx: the current CV
              cv-data.yml: the tool's reading of it (remade on every Approve)
              .earlier/ (hidden): every version an Approve replaced, with its data
              fixtures/: made-up CVs the tests use
outputs/      .preview/: the copy "See the page in Word" opens (never my CV)
              renders, PDFs and run reports
operations/   run.sh and the numbered steps; add-line/ is the app's source
tool/         cvtool/ (the Python code) and tests/
.venv/        the tool's own Python (3.12) and libraries
```

In Finder, ⌘⇧. shows hidden folders.

## The app

Since 15 December 2026 the app works on the **Typst CV**, `typst/cv.yml`.
The Word CV in `inputs/` is left as it was.

Add a line: what it is, when (or **Other** for undated work, which goes
under Works in progress), the suggested place, a preview (**See the PDF**),
**Approve**. Remove a line: **More… → Remove a line** (a line goes with the
indented lines under it). Every step has **Back**. In the line, ` | `
separates the text from the date, and a line starting with `|` is indented
under the line above. Approve saves the change in `typst/cv.yml`, keeps the
earlier `cv.yml` in `typst/.earlier/`, and remakes `outputs/typst/cv.pdf`.
Nothing is deleted.

The app needs nothing online (no Claude, no internet): this folder, macOS
and Typst (`brew install typst`). The same commands by hand:
`operations/run.sh typst sections|entries|suggest|add|remove`.

The Word commands below (`operations/run.sh add`, `remove`, …) still work
on the Word CV.

## By hand

    operations/run.sh sections                 # the sections it reads
    operations/run.sh suggest "Talk at X" --date "March 2027"
    operations/05-test.sh                      # the tests
    operations/04-make-app.sh                  # rebuild the app (after moving this folder)
    operations/06-pdf-pages.sh <file.pdf>      # a PDF (e.g. saved from Word) as page images
    operations/07-font-metrics.sh <file.pdf>   # Garamond's real widths from a Word PDF (see below)

If `.venv` is lost: `python3.12 -m venv .venv && .venv/bin/pip install
typer pydantic lxml pyyaml pypdf pillow pytest`.

## How it keeps the pages in line

The CV is one long two-column flow, so every page depends on exact line
counts. The tool counts them with Garamond's real character widths and
line height, which it took from a PDF that Word saved
(`tool/cvtool/fonts/Garamond.json`). On the December CV every line lands
where Word puts it. Before a preview or an Approve is kept, the tool
measures the new CV and refuses it if a section name would no longer sit
beside its section. If the CV ever gets characters or a font it hasn't
measured, save a PDF from Word and run `07-font-metrics.sh` on it.

## History

The tool was built in `Projects/mueser-prototypes` (branch
`style/cv-two-column-reflow`, through `f4393e5`) and copied here on
14 December 2026; the repo's copy is left as it was until this one is
proven. `cv-tool-handoff.md` is the 8 December handoff; `HANDOFF.md` is
the current one.
