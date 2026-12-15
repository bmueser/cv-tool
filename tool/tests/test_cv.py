"""The CV commands on a synthetic CV: a new entry is its neighbour's XML with new text, and nothing else moves."""

import hashlib
from pathlib import Path

import pytest
import yaml

from cvtool import cells, unit_text, units
from cvtool.check import check
from cvtool.extract import extract
from cvtool.render import output_name, render
from cvtool.fixtures import synth_cv
from cvtool import pdf
from cvtool.docx import Docx, c14n, parse_markup, q, run_flags, run_of, segments, to_markup

QUIET = lambda *a, **k: None


def _report(out):
    """The report of the latest run that wrote `out` (kept in out/.runs/<run_id>/)."""
    return sorted((out.parent / ".runs").glob("*/report.txt"))[-1].read_text(encoding="utf-8")


def _setup(tmp_path):
    src = synth_cv(tmp_path / "cv.docx")
    yml = tmp_path / "cv.yml"
    extract(src, yml, echo=QUIET)
    return src, yml, yaml.safe_load(yml.read_text(encoding="utf-8"))


def _section(data, title):
    return next(s for s in data["sections"] if s["title"] == title)


def test_extract_reads_sections_rows_and_geometry(tmp_path):
    src, yml, data = _setup(tmp_path)
    assert [s["title"] for s in data["sections"]] == ["Ada Synthetic", "Education", "Publications", "TALKS"]
    assert [len(s["entries"]) for s in data["sections"]] == [1, 3, 3, 3]
    assert _section(data, "Education")["entries"][0]["kind"] == "row"
    assert _section(data, "Publications")["entries"][0]["text"] == "2023\t“A Synthetic Article,” *Journal of Examples* 12 (2023): 1–20."
    assert "left=720 hanging=720 tabs=720L,9000R" in _section(data, "Publications")["entries"][0]["fingerprint"]
    assert data["document"]["page_mm"] == {"width": 215.9, "height": 279.4}
    with pytest.raises(FileExistsError):  # a cv.yml may hold entries added by hand; never written over
        extract(src, yml, echo=QUIET)


def test_markup_round_trips():
    for s in ["2024\tplain *italic* **bold** ***both*** end", "a \\* star and a \\\\ slash", "line\nbreak"]:
        doc_runs = parse_markup(s)
        assert "".join(t for t, _, _ in doc_runs)  # parsed to something
    assert parse_markup("a *b* **c**") == [("a ", False, False), ("b", False, True), (" ", False, False), ("c", True, False)]


def test_render_clones_the_neighbour_and_leaves_the_rest_identical(tmp_path):
    src, yml, data = _setup(tmp_path)
    before_bytes = hashlib.sha256(src.read_bytes()).hexdigest()
    _section(data, "Education")["entries"].insert(0, {"text": "2026\tDLitt, Invented Studies, *Example Academy*"})
    pubs = _section(data, "Publications")["entries"]
    pubs.insert(1, {"text": "2022\t“An Added Article,” *Journal of Examples* 11 (2022): 5–9."})
    pubs[0]["text"] = pubs[0]["text"].replace("1–20", "1–22")  # reword an existing entry
    _section(data, "TALKS")["entries"].append({"text": "2019\t“Talk Zero,” *Example Society*"})
    _section(data, "Education")["entries"].append({"text": "too\tmany\tcells"})  # refused: the row has two cells
    data["sections"].append({"title": "Awards", "source_index": None, "entries": [{"text": "2025\tA prize"}]})  # refused: no sibling
    yml.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")

    out = render(yml, src, tmp_path / "out", echo=QUIET)
    assert hashlib.sha256(src.read_bytes()).hexdigest() == before_bytes  # the source is never written to
    source_units, new_units = units(Docx(src)), units(Docx(out))
    texts = [unit_text(u) for u in new_units]
    assert len(new_units) == len(source_units) + 4  # three entries and one copied blank paragraph

    # the table row went in first, with the neighbour's cell properties
    edu = texts.index("2026\tDLitt, Invented Studies, Example Academy")
    assert texts[edu + 1].startswith("2015\t")
    assert [c14n(tc.find(q("tcPr"))) for tc in cells(new_units[edu]["el"])] == [c14n(tc.find(q("tcPr"))) for tc in cells(new_units[edu + 1]["el"])]

    # the publication sits between 2023 and 2021 with the 2023 entry's paragraph properties, italics where marked
    pub = texts.index("2022\t“An Added Article,” Journal of Examples 11 (2022): 5–9.")
    assert texts[pub - 1].startswith("2023\t") and texts[pub - 1].endswith("1–22.") and texts[pub + 1].startswith("2021\t")
    assert c14n(new_units[pub]["el"].find(q("pPr"))) == c14n(source_units[7]["el"].find(q("pPr")))
    italic = [t for node, kind, t in segments(new_units[pub]["el"]) if kind == "t" and run_flags(run_of(node))[1]]
    assert italic == ["Journal of Examples"]
    fonts = {r.find(q("rPr")).find(q("rFonts")).get(q("ascii")) for r in new_units[pub]["el"].iter(q("r"))}
    assert fonts == {"Garamond"}

    # the talk follows the last talk's blank paragraph, and brings a blank paragraph of its own
    talk = texts.index("2019\t“Talk Zero,” Example Society")
    assert texts[talk - 2].startswith("2020\t") and texts[talk - 1] == "" and texts[talk + 1] == ""

    report = _report(out)
    assert "added     3" in report and "reworded  1" in report and "refused   2" in report
    assert "this row has 2 cells" in report and "no existing entry to copy the format from" in report
    # every unit that was not reworded reads exactly as before
    kept = [unit_text(u) for i, u in enumerate(source_units) if i != 7]
    assert [t for t in texts if t in kept or t == ""].count("") >= 3 and all(k in texts for k in kept)


def test_render_refuses_a_data_file_from_another_document(tmp_path):
    src, yml, _ = _setup(tmp_path)
    other = tmp_path / "other.docx"
    doc = Docx(src)
    next(doc.document.iter(q("t"))).text = "Someone Else"
    doc.touch()
    doc.save(other)
    with pytest.raises(SystemExit, match="different file"):
        render(yml, other, tmp_path / "out", echo=QUIET)


def test_to_markup_matches_what_extract_wrote(tmp_path):
    src, _, data = _setup(tmp_path)
    us = units(Docx(src))
    assert to_markup(us[7]["el"]) == _section(data, "Publications")["entries"][0]["text"]


def test_check_says_so_when_libreoffice_is_absent(tmp_path, monkeypatch):
    src, _, _ = _setup(tmp_path)
    monkeypatch.setattr(pdf, "soffice", lambda: None)
    said = []
    assert check(src, src, echo=said.append) == 0
    assert "LibreOffice is not installed" in said[0]


# -- a two-column CV: labels in a narrow column beside the entries of a wide one -------------------------

from cvtool import columns
from cvtool.fixtures import synth_cv_two_column
from cvtool.docx import has_link_or_field, para_text


def _two(tmp_path):
    src = synth_cv_two_column(tmp_path / "cv2.docx")
    yml = tmp_path / "cv2.yml"
    extract(src, yml, echo=QUIET)
    return src, yml, yaml.safe_load(yml.read_text(encoding="utf-8"))


def _render(tmp_path, src, yml, data, **kw):
    yml.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return render(yml, src, tmp_path / "out", echo=QUIET, **kw)


def _line_of(path, startswith):
    doc = Docx(path)
    us = units(doc)
    layout = columns.detect(doc, us)
    u = next(u for u in us if para_text(u["el"]).startswith(startswith))
    return layout.where[u["index"]].page, layout.where[u["index"]].line


def test_two_columns_sections_come_from_the_label_column(tmp_path):
    _, _, data = _two(tmp_path)
    assert [s["title"] for s in data["sections"]] == ["(front matter)", "Education", "Publications", "Talks"]
    assert [len(s["entries"]) for s in data["sections"]] == [1, 2, 8, 3]
    pubs = _section(data, "Publications")["entries"]
    assert [e["page"] for e in pubs] == [1] * 7 + [2]  # the eighth runs on to page 2 and stays in its section
    lay = data["document"]["layout"]
    assert lay["pages_estimated"] == 2 and lay["spare_lines_at_foot"] == {1: 0, 2: 14}


def test_two_columns_a_full_page_refuses_a_new_line_and_writes_nothing(tmp_path):
    src, yml, data = _two(tmp_path)
    pubs = _section(data, "Publications")["entries"]
    pubs.insert(1, {"text": "2022. “A New Article,” *Journal of Examples* 22: 2–3."})
    with pytest.raises(SystemExit, match="page 1: .*2 more line"):
        _render(tmp_path, src, yml, data)
    assert not (tmp_path / "out").exists() or not any((tmp_path / "out").iterdir())


def test_two_columns_room_comes_from_below_the_change_so_labels_stay_beside_their_entries(tmp_path):
    src, yml, data = _two(tmp_path)
    _section(data, "Education")["entries"].append({"text": "2007\tBA, History, *Sample University*"})
    with pytest.raises(SystemExit, match="--use-gaps"):  # the blank lines above Publications are not taken unasked
        _render(tmp_path, src, yml, data)
    out = _render(tmp_path, src, yml, data, use_gaps=True)
    assert _line_of(out, "2023. “A Synthetic") == _line_of(src, "2023. “A Synthetic")  # still beside “Publications”
    assert _line_of(out, "2014. “The Eighth") == _line_of(src, "2014. “The Eighth")    # page 2 starts where it did
    # line 0 of the wide column is the column break's paragraph mark (Word's way), so PhD, MA, BA are lines 1-3
    assert _line_of(out, "2007\tBA") == (1, 3.0)
    report = _report(out)
    assert "took 1 from double blank lines above the entry beside the label “Publications”" in report


def test_two_columns_the_last_page_takes_new_lines(tmp_path):
    src, yml, data = _two(tmp_path)
    _section(data, "Talks")["entries"].insert(0, {"text": "“Talk Zero,” Example Society\t2026"})
    out = _render(tmp_path, src, yml, data)
    assert _line_of(out, "“Talk Zero,") == _line_of(src, "“Talk One,")  # the new first talk is beside “Talks”
    assert "page 2 (the last): +1 line(s)" in _report(out)


def test_a_new_entry_beside_a_link_is_not_set_as_a_link_and_a_linked_entry_is_not_reworded(tmp_path):
    src, yml, data = _two(tmp_path)
    pubs = _section(data, "Talks")["entries"]
    pubs.append({"text": "“Talk Four,” Example Hall\t2018", "like": _section(data, "Publications")["entries"][2]["id"]})
    linked = _section(data, "Publications")["entries"][2]
    assert linked["text"].startswith("2019. “A Linked")
    linked["text"] = linked["text"].replace("Review", "Revue")
    out = _render(tmp_path, src, yml, data)
    new = next(u["el"] for u in units(Docx(out)) if para_text(u["el"]).startswith("“Talk Four,"))
    assert not has_link_or_field(new)
    assert not any(r.find(f"{q('rPr')}/{q('rStyle')}") is not None for r in new.iter(q("r")))  # not in the Hyperlink style
    assert all(r.find(f"{q('rPr')}/{q('rFonts')}").get(q("ascii")) == "Garamond" for r in new.iter(q("r")))
    report = _report(out)
    assert "refused   1" in report and "holds a link or a field" in report
    assert any(has_link_or_field(u["el"]) for u in units(Docx(out)))  # the link itself is still there


def _sections_of(path):
    """Entry text -> section, labels in order, and the number of pages, read back from a written CV."""
    doc = Docx(path)
    us = units(doc)
    layout = columns.detect(doc, us)
    return ({para_text(us[i]["el"]).strip(): s for i, s in layout.section_of.items()},
            [l["text"] for l in layout.labels], layout.last_page)


def test_several_new_entries_in_one_place_each_bring_their_blank_line(tmp_path):
    src, yml, data = _setup(tmp_path)
    talks = _section(data, "TALKS")["entries"]
    talks.insert(1, {"text": "2023\t“Talk A,” Example Hall"})
    talks.insert(2, {"text": "2023\t“Talk B,” Example Hall"})
    yml.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
    texts = [unit_text(u) for u in units(Docx(render(yml, src, tmp_path / "out", echo=QUIET)))]
    a, b = texts.index("2023\t“Talk A,” Example Hall"), texts.index("2023\t“Talk B,” Example Hall")
    assert texts[a - 1] == "" and texts[a + 1] == "" and b == a + 2 and texts[b + 1] == ""


def test_reflow_carries_the_overflow_to_the_next_page_and_moves_its_labels(tmp_path):
    src, yml, data = _two(tmp_path)
    pubs = _section(data, "Publications")["entries"]
    pubs.insert(1, {"text": "2022. “A New Article,” *Journal of Examples* 22: 2–3."})
    out = _render(tmp_path, src, yml, data, reflow=True)
    before, labels_before, pages_before = _sections_of(src)
    after, labels_after, pages_after = _sections_of(out)
    assert labels_after == labels_before and pages_after == pages_before
    assert all(after[t] == s for t, s in before.items())  # every entry is still in its section
    assert after["2022. “A New Article,” Journal of Examples 22: 2–3."] == "Publications"
    # page 1 is two lines over (the article and its blank line); whole entries go, so the last two
    # publications (three lines with the blank between them) open page 2, and a blank line fills page 1
    assert _line_of(out, "2016. “A Sixth") == (2, 0) and _line_of(out, "2015. “The Seventh") == (2, 2.0)
    label_line = next(l["line"] for l in columns.detect(Docx(out), units(Docx(out))).labels if l["text"] == "Talks")
    assert label_line == _line_of(out, "“Talk One,")[1] == 3 + 3  # “Talks” moved down with the first talk
    report = _report(out)
    assert "page 1: 2 line(s) over; carried 2 paragraph(s), 3 line(s), to the top of page 2" in report
    assert "page 2: labels moved down 3 line(s)" in report


def test_reflow_makes_a_new_page_when_the_last_one_is_full(tmp_path):
    src, yml, data = _two(tmp_path)
    talks = _section(data, "Talks")["entries"]
    for n in range(16):
        talks.append({"text": f"“Added Talk {n},” Example Hall\t2019"})
    out = _render(tmp_path, src, yml, data, reflow=True)
    after, labels, pages = _sections_of(out)
    assert pages == 3 and labels == ["Education", "Publications", "Talks"]
    assert all(after[f"“Added Talk {n},” Example Hall\t2019"] == "Talks" for n in range(16))
    assert "to a new page 3" in _report(out)


def test_without_reflow_a_full_page_says_reflow_is_there(tmp_path):
    src, yml, data = _two(tmp_path)
    _section(data, "Publications")["entries"].insert(1, {"text": "2022. “A New Article,” *Journal of Examples* 22: 2–3."})
    with pytest.raises(SystemExit, match="--reflow"):
        _render(tmp_path, src, yml, data)


def test_output_name_and_no_overwrite(tmp_path):
    import time
    dec = time.strptime("2026-12-08", "%Y-%m-%d")
    assert output_name(Path("Name_CV_Sept 2026 copy.docx"), dec) == "Name_CV_December 2026"
    assert output_name(Path("Name_CV_2025.docx"), dec) == "Name_CV_December 2026"
    assert output_name(Path("synth-cv.docx"), dec) == "synth-cv_December 2026"
    assert output_name(Path("Name_CV_final.docx"), dec) == "Name_CV_final_December 2026"

    src = synth_cv(tmp_path / "cv.docx")
    yml = tmp_path / "cv.yml"
    extract(src, yml, echo=QUIET)
    out = tmp_path / "out"
    first = render(yml, src, out, echo=QUIET, rid="a")
    second = render(yml, src, out, echo=QUIET, rid="b")
    named = render(yml, src, out, echo=QUIET, rid="c", name="Mine")
    assert first.parent == out and first.name == f"{output_name(src)}.docx"
    assert second.name == f"{output_name(src)} (2).docx" and first.exists()  # an earlier copy is never overwritten
    assert named.name == "Mine.docx"
    assert sorted(p.name for p in out.iterdir() if p.is_dir()) == [".runs"]
    assert (out / ".runs" / "a" / "report.txt").exists() and (out / ".runs" / "a" / "run.json").exists()


def test_add_saves_the_line_only_when_the_cv_was_written_and_trashes_only_this_months_copy(tmp_path, monkeypatch):
    from cvtool.add import add, entries
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
    (tmp_path / "home" / ".Trash").mkdir(parents=True)
    src = synth_cv(tmp_path / "cv.docx")
    yml = tmp_path / "cv.yml"
    extract(src, yml, echo=QUIET)
    out = tmp_path / "out"
    pubs = entries(yml, "Publications")

    first = add(yml, "Publications", 1, "2024 | “A Formed Article,” *Journal of Forms* 1 (2024): 1–2.", src, out, echo=QUIET)
    assert entries(yml, "Publications")[1] == "2024 | “A Formed Article,” *Journal of Forms* 1 (2024): 1–2."
    assert entries(yml, "Publications")[:1] + entries(yml, "Publications")[2:] == pubs
    assert yml.read_text(encoding="utf-8").startswith("#")  # the notes at the top of the data file are kept
    written = first.read_bytes()

    saved = yml.read_text(encoding="utf-8")
    with pytest.raises(SystemExit, match="Nothing was changed"):  # Education is a table of two cells
        add(yml, "Education", 1, "too | many | cells", src, out, replace=True, echo=QUIET)
    assert yml.read_text(encoding="utf-8") == saved and first.read_bytes() == written
    assert sorted(p.name for p in out.glob("*.docx")) == [first.name] and not any((tmp_path / "home" / ".Trash").iterdir())

    second = add(yml, "Publications", 0, "2025 | Another", src, out, replace=True, echo=QUIET)
    assert second == first and [p.name for p in (tmp_path / "home" / ".Trash").iterdir()] == [first.name]
    assert "2024 | “A Formed Article,”" in "\n".join(entries(yml, "Publications"))  # every copy holds every line added


def test_suggest_places_a_line_by_its_date_in_its_section_and_its_neighbours_pattern(tmp_path):
    from cvtool.suggest import compose, place, suggest, when
    assert when("Fall 2024, 2025") == (2025, 10) and when("Fall-Spring 2025-26")[0] == 2026
    assert when("2024 – Present") == (9999, 0) and when("Summer 2027") > when("Spring 2027") > when("Fall 2026")
    newest_first = ["**Harvard**", "A | Summer 2027", "B | Fall 2026", "C | Spring 2025", "*Fellow*", "D | 2018"]
    assert place(newest_first, when("Spring 2027")) == 2 and place(newest_first, when("2030")) == 1
    assert place(["A | 2018", "B | 2020", "C | 2024"], when("2021")) == 2  # oldest first
    assert place(["no dates", "here"], when("2021")) == 2
    assert compose("A | Fall 2026", "New", "Spring 2027") == "New | Spring 2027"
    assert compose("2019 | A talk", "New", "2027") == "2027 | New"
    assert compose("2026. “An Article”", "“New”", "2027") == "2027. “New”"

    yml = tmp_path / "cv.yml"
    yml.write_text(yaml.safe_dump({"source": {"file": "x.docx", "sha256": "0"}, "sections": [
        {"title": "Publications", "entries": [{"id": "u1", "text": "*Articles*"}, {"id": "u2", "text": "2026. “Old”"}]},
        {"title": "Teaching Experience", "entries": [{"id": "u3", "text": "**Harvard**"}, {"id": "u4", "text": "A Course\tFall 2026"},
                                                     {"id": "u5", "text": "B Course\tSpring 2025"}]},
        {"title": "Presentations", "entries": [{"id": "u6", "text": "“A Talk”\t2026"}]}]}), encoding="utf-8")
    r = suggest(yml, "Course: Political Theology", "Spring 2026")
    assert (r["section"], r["after"], r["text"]) == ("Teaching Experience", 2, "Political Theology | Spring 2026")
    r = suggest(yml, "“New,” *Journal* (article)", "2027")
    assert (r["section"], r["after"], r["text"]) == ("Publications", 1, "2027. “New,” *Journal* (article)")
    assert suggest(yml, "talk at Yale", "2027", section="Teaching Experience")["section"] == "Teaching Experience"
    with pytest.raises(SystemExit, match="No year"):
        suggest(yml, "a talk", "next spring")


def test_preview_saves_nothing_and_approve_makes_the_result_the_cv_in_inputs(tmp_path):
    import time
    from cvtool.add import add, entries
    from cvtool.render import output_name
    inputs, out = tmp_path / "inputs", tmp_path / "out"
    inputs.mkdir()
    src = synth_cv(inputs / "Name_CV_Sept 2026 copy.docx")
    yml = inputs / "cv-data.yml"
    extract(src, yml, echo=QUIET)
    before = yml.read_bytes()

    shown = add(yml, "Publications", 1, "2024 | “Previewed”", src, out, preview=True, echo=QUIET)
    assert shown.parent == out / ".preview" and shown.name.startswith("Preview – ")
    assert yml.read_bytes() == before and src.exists() and not list(out.glob("*.docx"))

    new = add(yml, "Publications", 1, "2024 | “Approved”", src, out, approve=True, echo=QUIET)
    assert new == inputs / f"{output_name(src, day=True)}.docx" and new.stem.endswith(time.strftime(" %Y"))
    assert not src.exists() and (inputs / ".earlier" / src.name).exists()  # the earlier CV is kept, not lost
    assert list((inputs / ".earlier").glob("cv-data before *.yml")) and not list(out.glob("*.docx"))
    data = yaml.safe_load(yml.read_text(encoding="utf-8"))
    assert data["source"]["file"] == new.name and "2024 | “Approved”" in entries(yml, "Publications")
    assert all(e.get("id") for s in data["sections"] for e in s["entries"])  # read afresh: the line is part of the CV now

    again = add(yml, "Publications", 0, "2025 | “Same day”", new, out, approve=True, echo=QUIET)
    assert again == new and len(list((inputs / ".earlier").glob("*.docx"))) == 2


def test_a_cv_made_with_reflow_can_take_another_line_with_reflow(tmp_path):
    """The page notes reflow puts in are taken out cleanly the next time, so a second pass passes its check."""
    from cvtool.add import add
    from cvtool.fixtures import synth_cv_two_column
    inputs, out = tmp_path / "inputs", tmp_path / "out"
    inputs.mkdir()
    src = synth_cv_two_column(inputs / "Name_CV_Sept 2026.docx")
    yml = inputs / "cv-data.yml"
    extract(src, yml, echo=QUIET)
    for n in range(3):
        data = yaml.safe_load(yml.read_text(encoding="utf-8"))
        title = next(s["title"] for s in data["sections"] if len(s["entries"]) > 2 and s.get("source_index") is not None)
        src = add(yml, title, 1, f"2026 | Added {n}", src, out, approve=True, echo=QUIET)
    assert sum("Added" in e["text"] for s in yaml.safe_load(yml.read_text(encoding="utf-8"))["sections"] for e in s["entries"]) == 3


def test_remove_takes_out_the_entry_and_its_blank_line_and_nothing_else(tmp_path):
    from cvtool.add import entries, remove, span
    src = synth_cv(tmp_path / "cv.docx")
    yml = tmp_path / "cv.yml"
    extract(src, yml, echo=QUIET)
    talks = entries(yml, "TALKS")
    assert span(yml, "TALKS", 1) == 1
    before_units = [unit_text(u) for u in units(Docx(src))]
    out = remove(yml, "TALKS", 1, src, tmp_path / "out", echo=QUIET)
    after_units = [unit_text(u) for u in units(Docx(out))]
    gone = talks[0].replace(" | ", "\t")
    assert gone not in "\n".join(after_units) and all(t.replace(" | ", "\t") in after_units for t in talks[1:])
    assert len(before_units) - len(after_units) == 2  # the talk and one blank line
    assert "removed   1" in _report(out)
    assert all(not e.get("remove") or e["text"].replace("\t", " | ") == talks[0]
               for s in yaml.safe_load(yml.read_text(encoding="utf-8"))["sections"] for e in s["entries"])


def test_remove_in_two_columns_keeps_the_labels_and_refuses_the_line_a_label_sits_beside(tmp_path):
    from cvtool.add import remove
    from cvtool.fixtures import synth_cv_two_column
    src = synth_cv_two_column(tmp_path / "cv.docx")
    yml = tmp_path / "cv.yml"
    extract(src, yml, echo=QUIET)
    data = yaml.safe_load(yml.read_text(encoding="utf-8"))
    section = next(s for s in data["sections"] if len(s["entries"]) > 2 and s.get("source_index") is not None)
    with pytest.raises(SystemExit, match="first line of its section"):
        remove(yml, section["title"], 1, src, tmp_path / "out", echo=QUIET)
    out = remove(yml, section["title"], 2, src, tmp_path / "out", echo=QUIET)
    assert "removed   1" in _report(out)
    layout_before = columns.detect(Docx(src), units(Docx(src)))
    layout_after = columns.detect(Docx(out), units(Docx(out)))
    assert [l["page"] for l in layout_after.labels] == [l["page"] for l in layout_before.labels]


def test_approve_works_when_the_cv_folder_is_also_the_output_folder(tmp_path):
    from cvtool.add import add, entries
    folder = tmp_path / "CV"
    folder.mkdir()
    src = synth_cv(folder / "Name_CV_December 2026.docx")
    yml = folder / "cv-data.yml"
    extract(src, yml, echo=QUIET)
    new = add(yml, "Publications", 1, "2024 | “Here”", src, folder, approve=True, echo=QUIET)
    assert new.parent == folder and new.exists() and (folder / ".earlier" / src.name).exists()
    assert "2024 | “Here”" in entries(yml, "Publications") and sorted(p.name for p in folder.glob("*.docx")) == [new.name]


# real font measurements (fontmetrics, columns.measured_lines) and the check before Approve

from lxml import etree as _et

from cvtool import fontmetrics
from cvtool.columns import measured_lines

_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def _p(body: str, ppr: str = "") -> "_et._Element":
    return _et.fromstring(f'<w:p xmlns:w="{_W}"><w:pPr>{ppr}</w:pPr>{body}</w:p>')


def _metrics() -> fontmetrics.Metrics:
    # every character half an em wide, a space a quarter, lines 1.125 em: easy to count by hand
    table = {c: 0.5 for c in "abcdefghijklmnopqrstuvwxyz0123456789"}
    table[" "] = 0.25
    return fontmetrics.Metrics({"family": "Test", "line_em": 1.125, "styles": {"regular": table}})


def test_measured_lines_wrap_by_real_widths():
    m = _metrics()
    # at 10 pt a letter is 5 pt: "aaaaaaaaaa" is 50 pt; three such words and two spaces are 155 pt
    p = _p('<w:r><w:t xml:space="preserve">aaaaaaaaaa aaaaaaaaaa aaaaaaaaaa</w:t></w:r>')
    assert measured_lines(p, 160, 10, m) == 1
    assert measured_lines(p, 150, 10, m) == 2
    assert measured_lines(_p(""), 150, 10, m) == 1


def test_measured_lines_a_right_tab_past_the_edge_does_not_wrap_the_date():
    m = _metrics()
    # 100 pt of text, then a date at a right tab stop 10 pt past the 120 pt column's edge (as in Ben's CV)
    tabs = '<w:tabs><w:tab w:val="right" w:pos="2600"/></w:tabs>'
    p = _p('<w:r><w:t>aaaaaaaaaaaaaaaaaaaa</w:t></w:r><w:r><w:tab/><w:t>2027</w:t></w:r>', tabs)
    assert measured_lines(p, 120, 10, m) == 1
    # but the text before the tab still wraps at the column's edge: 100 + 2.5 + 30 pt is past 120
    p = _p('<w:r><w:t xml:space="preserve">aaaaaaaaaaaaaaaaaaaa aaaaaa</w:t></w:r><w:r><w:tab/><w:t>2027</w:t></w:r>', tabs)
    assert measured_lines(p, 120, 10, m) == 2


def test_metrics_read_back_from_their_file(tmp_path):
    (tmp_path / "Test.json").write_text('{"family": "Test", "line_em": 1.125, "styles": {"regular": {"a": 0.5, " ": 0.25}}}')
    m = fontmetrics.load("Test", tmp_path)
    assert m.line_em == 1.125 and m.width("a a") == 1.25 and m.width("z") == 0.375  # unknown: the style's average
    assert fontmetrics.load("Missing", tmp_path) is None
    assert fontmetrics._style("AAAAAC+Garamond-BoldItalic") == ("Garamond", "bolditalic")


def test_a_change_that_would_put_a_label_out_of_line_is_refused_and_removed(tmp_path, monkeypatch):
    from cvtool import add, columns as cols
    src, made = tmp_path / "cv.docx", tmp_path / "new.docx"
    src.write_bytes(b"x")
    made.write_bytes(b"x")
    measured = {src: (4, ["A", "B"], []), made: (4, ["A", "B"], ["B (page 2) is not beside a line of its section"])}
    monkeypatch.setattr(cols, "alignment", lambda p: measured[p])
    with pytest.raises(SystemExit, match="no longer line up"):
        add._check_layout(src, made, echo=QUIET)
    assert not made.exists()
    measured[made] = (4, ["A", "B"], [])
    made.write_bytes(b"x")
    add._check_layout(src, made, echo=QUIET)  # in line: kept
    assert made.exists()
