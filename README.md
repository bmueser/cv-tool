# CV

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

Add a line: what it is, when (or **Other** for undated work, which goes
under Works in progress), the suggested place, a preview, **Approve**.
Remove a line: **More… → Remove a line**. Every step has **Back**.
Approve puts the new CV in `inputs/`, named for the day, and moves the one
it replaces to `inputs/.earlier/`. Nothing is deleted.

The app needs nothing outside this folder (no Claude, no internet): just
this folder and macOS. LibreOffice is optional (page counts).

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
