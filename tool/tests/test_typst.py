"""The Typst CV commands on the made-up typst/example.yml: an edit changes only its entry's lines."""

import shutil
from pathlib import Path

import pytest
import yaml

from cvtool import typ
from cvtool.runs import ROOT
from cvtool.suggest import suggest_in

QUIET = lambda *a, **k: None
EXAMPLE = ROOT / "typst" / "example.yml"
needs_typst = pytest.mark.skipif(not (shutil.which("typst") or Path("/opt/homebrew/bin/typst").exists()),
                                 reason="Typst is not installed")


@pytest.fixture
def cv(tmp_path):
    p = tmp_path / "cv.yml"
    shutil.copy(EXAMPLE, p)
    return p


def _lines_changed(before: str, after: str) -> list[str]:
    import difflib
    return [d for d in difflib.unified_diff(before.splitlines(), after.splitlines(), n=0, lineterm="")
            if d[:1] in "+-" and not d.startswith(("+++", "---"))]


def test_sections_and_entries(cv):
    assert typ.sections(cv) == ["Academic Appointments", "Education", "Publications", "Teaching Experience"]
    assert typ.entries(cv, "Teaching Experience") == [
        "**Example University**", "Introduction to Examples | Fall 2024, 2025", "*Teaching Fellow*",
        "Examples in Theory, Prof. B. Sample | Spring 2019"]
    assert typ.entries(cv, "Academic Appointments")[2] == "Postdoctoral Fellow | 2021 – 2024  — Mentor: Prof. B. Sample"


def test_parse_the_apps_line():
    assert typ.parse("A course | Fall 2026") == {"text": "A course", "date": "Fall 2026"}
    assert typ.parse("Just text") == {"text": "Just text"}
    assert typ.parse("**Group**") == {"group": "Group"}
    assert typ.parse("*Heading*") == {"heading": "Heading"}
    assert typ.parse("| A venue") == {"note": "A venue"}
    assert typ.parse("*Book*, a press | 2027") == {"text": "*Book*, a press", "date": "2027"}


def test_add_changes_only_the_new_lines_and_keeps_comments(cv):
    before = cv.read_text()
    after, index = typ.added(cv, "Teaching Experience", 2, "Theory of Things | Spring 2026")
    assert index == 2
    assert _lines_changed(before, after) == ["+  - text: Theory of Things", "+    date: Spring 2026"]
    assert after.startswith(before.splitlines(keepends=True)[0])  # the header comment is kept
    items = yaml.safe_load(after)["sections"][5]["items"]
    assert items[2] == {"text": "Theory of Things", "date": "Spring 2026"}


def test_add_at_the_top_and_at_the_end(cv):
    top, _ = typ.added(cv, "Education", 0, "**New University**")
    assert yaml.safe_load(top)["sections"][3]["items"][0] == {"group": "New University"}
    n = len(typ.entries(cv, "Teaching Experience"))
    end, _ = typ.added(cv, "Teaching Experience", n, "Last | 2010")
    assert yaml.safe_load(end)["sections"][5]["items"][-1] == {"text": "Last", "date": "2010"}
    assert _lines_changed(cv.read_text(), end) == ["+  - text: Last", "+    date: '2010'"]


def test_a_note_goes_under_the_line_above(cv):
    after, index = typ.added(cv, "Teaching Experience", 2, "| Co-taught with C. Instance")
    assert index == 1
    item = yaml.safe_load(after)["sections"][5]["items"][1]
    assert item["notes"] == ["Co-taught with C. Instance"]
    with pytest.raises(SystemExit):
        typ.added(cv, "Teaching Experience", 1, "| under a group name")


def test_remove_takes_the_entry_with_its_notes_and_nothing_else(cv):
    before = cv.read_text()
    after = typ.removed(cv, "Academic Appointments", 3)
    assert _lines_changed(before, after) == ["-  - text: Postdoctoral Fellow", "-    date: 2021 – 2024",
                                             "-    notes:", "-    - 'Mentor: Prof. B. Sample'"]


def test_remove_then_add_back_is_the_same_file(cv):
    before = cv.read_text()
    cv.write_text(typ.removed(cv, "Teaching Experience", 1))
    assert cv.read_text() != before
    cv.write_text(typ.added(cv, "Teaching Experience", 0, "**Example University**")[0])
    assert cv.read_text() == before


def test_out_of_range_and_non_list_sections_are_refused(cv):
    with pytest.raises(SystemExit):
        typ.added(cv, "Education", 99, "x | 2020")
    with pytest.raises(SystemExit):
        typ.removed(cv, "Education", 0)
    with pytest.raises(SystemExit):
        typ.added(cv, "Research Interests", 0, "x")


def test_suggest_places_by_date(cv):
    r = suggest_in(typ.all_lines(cv), "Course: Theory of Things", "Spring 2026")
    assert (r["section"], r["after"], r["text"]) == ("Teaching Experience", 1, "Theory of Things | Spring 2026")


@needs_typst
def test_approve_keeps_every_earlier_copy_and_makes_the_pdf(cv):
    for k in range(3):  # within the same second: each earlier copy keeps its own name
        typ.add(cv, "Teaching Experience", 0, f"Course {k} | 2030", preview=False, approve=True, echo=QUIET)
    assert len(list((cv.parent / ".earlier").glob("*.yml"))) == 3
    assert cv.with_suffix(".pdf").exists()
    assert typ.entries(cv, "Teaching Experience")[:3] == ["Course 2 | 2030", "Course 1 | 2030", "Course 0 | 2030"]


@needs_typst
def test_preview_writes_nothing_to_the_cv_and_reports_the_page(cv):
    before = cv.read_text()
    said = []
    typ.add(cv, "Teaching Experience", 1, "Theory | 2026", preview=True, approve=False, echo=said.append)
    assert cv.read_text() == before
    assert "page: 1" in said and any(s.startswith("wrote ") for s in said)
