"""Command line for the CV tool: ``python -m cvtool <command>``, run from the CV folder with
``PYTHONPATH=tool`` (operations/ and the app do this). Paths default to this folder's inputs/ and outputs/."""

from __future__ import annotations

from pathlib import Path

import typer

from .runs import ROOT

cv = typer.Typer(add_completion=False, help="Add entries to a CV without disturbing its layout.")

INPUTS = ROOT / "inputs"
DATA = INPUTS / "cv-data.yml"
OUTPUTS = ROOT / "outputs"
RUN_ID = typer.Option(None, "--run-id", help="reuse an id only to redo that run after a fix")


def _cv_source(cv_yml: Path) -> Path:
    """The CV the data was read from: next to the data file, else in the case's inputs/."""
    import yaml
    name = yaml.safe_load(cv_yml.read_text(encoding="utf-8"))["source"]["file"]
    beside = cv_yml.parent / name
    return beside if beside.exists() else INPUTS / name


@cv.command("extract")
def cv_extract(source: Path = typer.Argument(..., help="the CV as .docx"),
               out: Path = typer.Option(DATA, "--out")):
    """Write the CV as data (sections, entries, format fingerprints) and report its page geometry."""
    from .extract import extract
    extract(source, out, echo=typer.echo)


@cv.command("render")
def cv_render(cv_yml: Path = typer.Option(DATA, "--cv"), source: Path = typer.Option(..., "--source"),
              out: Path = typer.Option(OUTPUTS, "--out"), run_id: str | None = RUN_ID,
              name: str | None = typer.Option(None, "--name", help="file name of the new CV, without .docx; default: the "
                                              "source's name with the current month and year, e.g. Name_CV_December 2026"),
              use_gaps: bool = typer.Option(False, "--use-gaps", help="two-column CVs: where a page has too few blank lines at "
                                            "its foot, take one blank line from double blank lines between sections on that page"),
              reflow: bool = typer.Option(False, "--reflow", help="two-column CVs: carry what no longer fits on a page onto the "
                                          "next, and move each label with its entries (instead of refusing; --use-gaps is then not used)")):
    """Write a copy of the CV with the entries added or reworded in cv.yml."""
    from .render import render
    render(cv_yml, source, out, rid=run_id, echo=typer.echo, use_gaps=use_gaps, reflow=reflow, name=name)


@cv.command("sections")
def cv_sections(cv_yml: Path = typer.Option(DATA, "--cv")):
    """List the sections of the data file, one per line (for the form)."""
    from .add import sections
    typer.echo("\n".join(sections(cv_yml)))


@cv.command("entries")
def cv_entries(section: str = typer.Argument(...), cv_yml: Path = typer.Option(DATA, "--cv")):
    """List a section's entries, one per line, tabs shown as ' | ' (for the form)."""
    from .add import entries
    typer.echo("\n".join(entries(cv_yml, section)))


@cv.command("suggest")
def cv_suggest(what: str = typer.Argument(..., help="what it is, in a few words"),
               date: str = typer.Option(..., "--date", help="e.g. Summer 2027, March 2027, 2027"),
               cv_yml: Path = typer.Option(DATA, "--cv"), section: str = typer.Option(None, "--section")):
    """Suggest a section, a place by date and the line's wording; prints the suggestion, writes nothing."""
    from .suggest import suggest
    r = suggest(cv_yml, what, date, section=section)
    typer.echo(f"section: {r['section']}\nafter: {r['after']}\n"
               f"after-line: {r['after_line'] or '(top of the section)'}\ntext: {r['text']}")


@cv.command("add")
def cv_add(cv_yml: Path = typer.Option(DATA, "--cv"), section: str = typer.Option(..., "--section"),
           after: int = typer.Option(..., "--after", help="the entry number the line follows; 0 puts it at the top"),
           text: str = typer.Option(..., "--text", help="' | ' between columns, *italic*, **bold**"),
           source: Path = typer.Option(None, "--source", help="default: the file named in the data, next to it (else in inputs/)"),
           out: Path = typer.Option(OUTPUTS, "--out"),
           replace: bool = typer.Option(False, "--replace", help="move this month's earlier copy to the Trash first"),
           preview: bool = typer.Option(False, "--preview", help="write only outputs/.preview/Preview – <name>.docx; "
                                        "save nothing, move nothing"),
           approve: bool = typer.Option(False, "--approve", help="make the result the CV in inputs/, named for today; "
                                        "the earlier CV and data go to inputs/.earlier/")):
    """Add one line to the data file and write the CV with every line added so far (with --reflow)."""
    import yaml
    from .add import add
    if source is None:
        source = _cv_source(cv_yml)
    from .add import context
    for line in context(cv_yml, section, after, text):
        typer.echo(f"ctx: {line}")
    add(cv_yml, section, after, text, source, out, replace=replace, preview=preview, approve=approve, echo=typer.echo)


@cv.command("remove")
def cv_remove(cv_yml: Path = typer.Option(DATA, "--cv"), section: str = typer.Option(..., "--section"),
              line: int = typer.Option(..., "--line", help="the line's number in the section, from 1 (as `cv entries` lists them)"),
              count: int = typer.Option(None, "--count", help="how many lines from there; default: the whole entry "
                                        "(a dated line and the plain lines under it)"),
              source: Path = typer.Option(None, "--source", help="default: the file named in the data, next to it (else in inputs/)"),
              out: Path = typer.Option(OUTPUTS, "--out"),
              replace: bool = typer.Option(False, "--replace", help="move this month's earlier copy to the Trash first"),
              preview: bool = typer.Option(False, "--preview", help="write only outputs/.preview/; save nothing"),
              approve: bool = typer.Option(False, "--approve", help="make the result the CV in inputs/, named for today")):
    """Take one line out of the CV, keeping every page where it was (blank lines go in below)."""
    import yaml
    from .add import context_removed, remove, span
    if source is None:
        source = _cv_source(cv_yml)
    count = count or span(cv_yml, section, line)
    typer.echo(f"lines: {count}")
    for row in context_removed(cv_yml, section, line, count):
        typer.echo(f"ctx: {row}")
    remove(cv_yml, section, line, source, out, count=count, replace=replace, preview=preview, approve=approve, echo=typer.echo)


@cv.command("check")
def cv_check(before: Path = typer.Option(..., "--before"), after: Path = typer.Option(..., "--after")):
    """Page count before and after, and the first page that differs. Exits with status 2 if the CV grew."""
    from .check import check
    raise typer.Exit(check(before, after, echo=typer.echo))


# ---- the Typst CV (typst/cv.yml): the same commands, as the app uses them -----------------------

ty = typer.Typer(add_completion=False, help="The same commands for the Typst CV, typst/cv.yml.")
cv.add_typer(ty, name="typst")
TY_DATA = ROOT / "typst" / "cv.yml"


@ty.command("sections")
def ty_sections(cv_yml: Path = typer.Option(TY_DATA, "--cv")):
    """Sections that are lists of lines, one per line."""
    from .typ import sections
    typer.echo("\n".join(sections(cv_yml)))


@ty.command("entries")
def ty_entries(section: str = typer.Argument(...), cv_yml: Path = typer.Option(TY_DATA, "--cv")):
    """A section's entries, one per line: text | date, with its first note after a dash."""
    from .typ import entries
    typer.echo("\n".join(entries(cv_yml, section)))


@ty.command("suggest")
def ty_suggest(what: str = typer.Argument(...), date: str = typer.Option(..., "--date"),
               cv_yml: Path = typer.Option(TY_DATA, "--cv"), section: str = typer.Option(None, "--section")):
    """Suggest a section, a place by date and the line's wording; writes nothing."""
    from .suggest import suggest_in
    from .typ import all_lines
    r = suggest_in(all_lines(cv_yml), what, date, section=section)
    typer.echo(f"section: {r['section']}\nafter: {r['after']}\n"
               f"after-line: {r['after_line'] or '(top of the section)'}\ntext: {r['text']}")


@ty.command("add")
def ty_add(cv_yml: Path = typer.Option(TY_DATA, "--cv"), section: str = typer.Option(..., "--section"),
           after: int = typer.Option(..., "--after", help="the entry number the line follows; 0 puts it at the top"),
           text: str = typer.Option(..., "--text", help="text | date; | note adds a note to the line above; "
                                    "**group**, *heading*"),
           out: Path = typer.Option(None, "--out", help="ignored: the Typst CV's files go to outputs/typst/"),
           preview: bool = typer.Option(False, "--preview", help="write outputs/typst/.preview/ only"),
           approve: bool = typer.Option(False, "--approve", help="change cv.yml (the earlier one goes to "
                                        "typst/.earlier/) and remake outputs/typst/cv.pdf")):
    """Add one entry to the Typst CV."""
    from .typ import add
    add(cv_yml, section, after, text, preview=preview, approve=approve, echo=typer.echo)


@ty.command("remove")
def ty_remove(cv_yml: Path = typer.Option(TY_DATA, "--cv"), section: str = typer.Option(..., "--section"),
              line: int = typer.Option(..., "--line", help="the entry's number in the section, from 1"),
              count: int = typer.Option(None, "--count", help="ignored: an entry goes with its notes"),
              out: Path = typer.Option(None, "--out", help="ignored"),
              preview: bool = typer.Option(False, "--preview"), approve: bool = typer.Option(False, "--approve")):
    """Take one entry (with the notes under it) out of the Typst CV."""
    from .typ import remove
    remove(cv_yml, section, line, preview=preview, approve=approve, echo=typer.echo)


if __name__ == "__main__":
    cv()
