"""cv render: a copy of the CV with the new entries from cv.yml, each a clone of a neighbouring entry.

Nothing but the new and the reworded entries changes. After writing, every other paragraph and table
row is compared with the source as canonical XML, and the run fails if one differs.

In a two-column CV (labels in a narrow column, entries in a wide one, the text running from the wide
column of one page into the narrow column of the next) a line added on a page pushes a line of that
page into the next page's label column, and every page after it shifts. So for each page that gains or
loses lines, render takes that many blank lines from the foot of the page's entry column, or adds blank
lines there, so that the next page starts where it did. With ``use_gaps`` it may also take one blank
line from a double blank line between sections on that page. If a page has not enough room, nothing is
written and the report says how many lines to cut there. Line counts are estimates (see `columns`).
"""

from __future__ import annotations

import copy
import re
import time
from collections import defaultdict
from pathlib import Path

import yaml

from cvtool.runs import sha256_file
from cvtool.runs import RunManifest, rel, run_id
from cvtool.docx import Docx, c14n, has_link_or_field, parse_markup, q, set_runs

from . import cells, columns, fingerprint, unit_markup, unit_text, units

W14 = "http://schemas.microsoft.com/office/word/2010/wordml"


def _is_spacer(el) -> bool:
    return el is not None and el.tag == q("p") and not unit_text({"kind": "paragraph", "el": el}).strip() \
        and el.find(".//" + q("drawing")) is None and el.find(".//" + q("sectPr")) is None \
        and not any(b.get(q("type")) in ("column", "page") for b in el.iter(q("br")))


def _fill(el, kind: str, markup: str) -> None:
    if kind == "paragraph":
        set_runs(el, markup)
        return
    tcs, parts = cells(el), markup.split("\t")
    if len(parts) != len(tcs):
        raise ValueError(f"this row has {len(tcs)} cells; the text has {len(parts)} tab-separated parts")
    for tc, part in zip(tcs, parts):
        ps = tc.findall(q("p"))
        for extra in ps[1:]:
            tc.remove(extra)
        set_runs(ps[0], part)


def _clean_clone(el) -> None:
    """A copy carries no note of where Word last broke the page, and no paragraph ids of its original."""
    for mark in list(el.iter(q("lastRenderedPageBreak"))):
        mark.getparent().remove(mark)
    for p in el.iter(q("p")):
        for name in ("paraId", "textId"):
            p.attrib.pop(f"{{{W14}}}{name}", None)


def _without_page_notes(el) -> bytes:
    """The paragraph as canonical XML without Word's notes of where a page began (and runs left empty)."""
    el = copy.deepcopy(el)
    for mark in list(el.iter(q("lastRenderedPageBreak"))):
        run = mark.getparent()
        run.remove(mark)
        if run.tag == q("r") and not len(run):
            run.getparent().remove(run)
    return c14n(el)


def _plain(markup: str) -> str:
    return "".join(t for t, _, _ in parse_markup(markup))


def _ppr(el) -> str:
    """Paragraph properties and the bold/italic pattern of the runs: what tells a group heading from an entry."""
    return fingerprint({"kind": "paragraph", "el": el})


def _uses_spacers(a, index_of: dict, section_of: dict) -> bool:
    """Entries like `a` are separated by a blank paragraph: a blank paragraph next to `a` has, on its other
    side, an entry of the same section set with the same paragraph properties. (A blank line between two
    groups of a section, say between institutions, has a group heading on its other side, which does not count.)"""
    title = section_of.get(index_of.get(a))
    for step in ("getnext", "getprevious"):
        gap = getattr(a, step)()
        if _is_spacer(gap):
            other = getattr(gap, step)()
            if other is not None and index_of.get(other) is not None and section_of.get(index_of[other]) == title \
                    and _ppr(other) == _ppr(a):
                return True
    return False


def _aligned_starts(layout: columns.Layout) -> dict[int, list[int]]:
    """For each page, the entries that a label of that page sits beside (the first entry of each section
    whose label is on the page). A change on the page must not move these."""
    out: dict[int, list[int]] = defaultdict(list)
    for label in layout.labels:
        first = next((i for i, t in sorted(layout.section_of.items())
                      if t == label["text"] and layout.where[i].page == label["page"]), None)
        if first is not None:
            out[label["page"]].append(first)
    return {p: sorted(v) for p, v in out.items()}


def _gap_lines(layout: columns.Layout, us, page: int, need: int, exclude: set[int],
               after: int = -1, before: int | None = None) -> list[int]:
    """Blank lines that can go from runs of two or more blank paragraphs in the page's entry column, between
    units `after` and `before`, leaving at least one blank line in each run; the longest runs give first."""
    col = layout.entries_column(page)
    runs, run = [], []
    for p in col.placed + [None]:
        if p is not None and after < p.index and (before is None or p.index < before) \
                and _is_spacer(us[p.index]["el"]) and p.index not in exclude:
            run.append(p.index)
            continue
        if len(run) >= 2:
            runs.append(run)
        run = []
    take = []
    while len(take) < need:
        runs.sort(key=len, reverse=True)
        if not runs or len(runs[0]) < 2:
            break
        take.append(runs[0].pop())
    return take


MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
          "October", "November", "December"]


def output_name(source: Path, when: time.struct_time | None = None, day: bool = False) -> str:
    """`<base>_<Month> <Year>`, where base is the source's name without a trailing ` copy`
    and without a last `_` part that holds a year: `Name_CV_Sept 2026 copy` gives `Name_CV`.
    With `day`, the day comes first: `Name_CV_14 December 2026`."""
    when = when or time.localtime()
    base = re.sub(r"\s+copy(\s*\d+)?$", "", source.stem, flags=re.I)
    head, sep, tail = base.rpartition("_")
    if sep and head and re.search(r"\b(19|20)\d\d\b", tail):
        base = head
    return f"{base}_{f'{when.tm_mday} ' if day else ''}{MONTHS[when.tm_mon - 1]} {when.tm_year}"


def _free(path: Path) -> Path:
    """`path`, or `name (2).docx`, `name (3).docx`… so an earlier copy is never overwritten."""
    found, n = path, 2
    while found.exists():
        found, n = path.with_name(f"{path.stem} ({n}){path.suffix}"), n + 1
    return found


def render(cv_yml: Path, source: Path, out_root: Path, rid: str | None = None, echo=print,
           use_gaps: bool = False, reflow: bool = False, name: str | None = None) -> Path:
    t0 = time.time()
    data = yaml.safe_load(cv_yml.read_text(encoding="utf-8"))
    sha = sha256_file(source)
    if data["source"]["sha256"] != sha:
        raise SystemExit(f"{cv_yml.name} was extracted from a different file than {source.name} "
                         f"(sha256 {data['source']['sha256'][:12]} vs {sha[:12]}). Run `cv extract` on this file.")
    doc = Docx(source)
    us = units(doc)
    layout = columns.detect(doc, us)
    index_of = {u["el"]: u["index"] for u in us}
    section_of = {e["source_index"]: s["title"] for s in data["sections"] for e in (s.get("entries") or [])
                  if e.get("source_index") is not None}
    # decided on the document as it was: once entries go in, the neighbours of an entry are new paragraphs
    spaced_of = {u["index"]: _uses_spacers(u["el"], index_of, section_of) for u in us if u["kind"] == "paragraph"}
    before = {u["index"]: c14n(u["el"]) for u in us}
    originals = {u["index"]: copy.deepcopy(u["el"]) for u in us} if layout and reflow else {}
    remarked: set[int] = set()
    listed: set[int] = set()
    added, changed, refused = [], [], []
    deleted, deleted_idx = [], set()  # entries marked `remove: true`, and the units taken out with them
    # two columns: lines gained (estimated) in each stretch of a page's entry column that runs from a change
    # down to the next entry a label sits beside, or to the foot of the page (end None)
    growth: dict[tuple[int, int | None], float] = defaultdict(float)
    lowest: dict[tuple[int, int | None], int] = {}  # the first change in the stretch: room is taken below it
    aligned = _aligned_starts(layout) if layout else {}
    tail: dict[int, object] = {}  # anchor unit -> the element after which the next new entry goes
    by_id = {e["id"]: e for s in data["sections"] for e in (s.get("entries") or []) if e.get("id")}

    def page_of(u) -> int | None:
        return layout.where[u["index"]].page if layout and u["index"] in layout.where else None

    def grow(u, n: float) -> None:
        page = page_of(u)
        if not page:
            return
        end = next((i for i in aligned.get(page, []) if i > u["index"]), None)
        growth[(page, end)] += n
        lowest[(page, end)] = min(lowest.get((page, end), u["index"]), u["index"])

    for section in data["sections"]:
        entries = section.get("entries") or []
        prev = None
        for pos, e in enumerate(entries):
            if e.get("source_index") is not None:
                u = us[e["source_index"]]
                listed.add(u["index"])
                if e.get("remove"):  # take the entry out (and its blank line, where entries are spaced)
                    page = page_of(u)
                    if layout and page and u["index"] in aligned.get(page, []):
                        refused.append({"section": section["title"], "text": e["text"],
                                        "reason": "it is the first line of its section, which the section's name in the left "
                                                  "column is lined up with; remove it in Word"})
                        prev = u
                        continue
                    el, gap = u["el"], None
                    last_of_group = not (pos + 1 < len(entries) and entries[pos + 1].get("remove"))
                    if u["kind"] == "paragraph" and spaced_of.get(u["index"]) and last_of_group:  # one blank line per entry taken out
                        nxt, prv = el.getnext(), el.getprevious()
                        follow = nxt.getnext() if nxt is not None else None
                        if _is_spacer(nxt) and follow is not None and section_of.get(index_of.get(follow)) == section["title"]:
                            gap = nxt
                        elif _is_spacer(prv):
                            gap = prv
                    if page:
                        grow(u, -(layout.where[u["index"]].lines + (1 if gap is not None else 0)))
                    for x in (el, gap):
                        if x is not None:
                            if x in index_of:
                                deleted_idx.add(index_of[x])
                            x.getparent().remove(x)
                    deleted.append({"section": section["title"], "text": e["text"], "page": page})
                    continue
                if e["text"] != unit_markup(u):
                    if any(has_link_or_field(p) for p in ([u["el"]] if u["kind"] == "paragraph" else u["el"].iter(q("p")))):
                        refused.append({"section": section["title"], "text": e["text"],
                                        "reason": f"{e['id']} holds a link or a field, which rewording here would remove; change it in Word"})
                    else:
                        try:
                            _fill(u["el"], u["kind"], e["text"])
                            changed.append({"id": e["id"], "section": section["title"], "text": e["text"]})
                            if page_of(u):
                                grow(u, columns.para_lines(layout, u["el"]) - layout.where[u["index"]].lines)
                        except ValueError as err:
                            refused.append({"section": section["title"], "text": e["text"], "reason": str(err)})
                prev = u
                continue
            following = next((us[x["source_index"]] for x in entries[pos + 1:] if x.get("source_index") is not None), None)
            anchor = prev or following
            if anchor is None:
                refused.append({"section": section["title"], "text": e["text"],
                                "reason": "the section has no existing entry to copy the format from"})
                continue
            if e.get("like") and e["like"] not in by_id:
                refused.append({"section": section["title"], "text": e["text"], "reason": f"no entry with id {e['like']}"})
                continue
            like = us[by_id[e["like"]]["source_index"]] if e.get("like") else anchor
            if like["kind"] != anchor["kind"]:
                refused.append({"section": section["title"], "text": e["text"],
                                "reason": f"`like: {e['like']}` is a {like['kind']} but the neighbouring entry is a {anchor['kind']}"})
                continue
            new = copy.deepcopy(like["el"])
            _clean_clone(new)
            try:
                _fill(new, like["kind"], e["text"])
            except ValueError as err:
                refused.append({"section": section["title"], "text": e["text"], "reason": str(err)})
                continue
            a = anchor["el"]
            spaced = anchor["kind"] == "paragraph" and spaced_of[anchor["index"]]
            if prev is not None:  # goes after the entry above; where its section puts a blank paragraph between entries, so does this one
                spacer = a.getnext() if spaced and _is_spacer(a.getnext()) else None
                after = tail.get(anchor["index"], spacer if spacer is not None else a)
                after.addnext(new)
                if spacer is not None:
                    gap = copy.deepcopy(spacer)
                    _clean_clone(gap)
                    new.addnext(gap)
                    tail[anchor["index"]] = gap
                else:
                    tail[anchor["index"]] = new
            else:  # first in its section: goes before the entry below
                a.addprevious(new)
                spacer = a.getnext() if spaced and _is_spacer(a.getnext()) else None
                if spacer is not None:
                    gap = copy.deepcopy(spacer)
                    _clean_clone(gap)
                    new.addnext(gap)
            if page_of(anchor):
                grow(anchor, columns.para_lines(layout, new) + (1 if spacer is not None else 0))
            added.append({"section": section["title"], "text": e["text"], "copied_from": f"u{like['index']:03d}",
                          "placed": ("after" if prev is not None else "before") + f" u{anchor['index']:03d}",
                          "page": page_of(anchor)})

    # two columns: keep every page starting where it did
    balance, removed, problems = [], [], []
    if layout and reflow:  # carry what does not fit onto the next page, and move the labels with their entries
        from .reflow import reflow as carry_over
        deltas = {k: (columns.ceil_lines(v) if v > 0 else -columns.ceil_lines(-v)) for k, v in growth.items()}
        for i in carry_over(layout, us, deltas, aligned, index_of, removed, balance, problems):
            # a paragraph whose note of where the page began was moved: compared without such notes
            before[i] = _without_page_notes(originals[i])
            remarked.add(i)
    elif layout:
        spare = columns.spare_lines(layout, us)
        for (page, end), grown in sorted(growth.items(), key=lambda kv: (kv[0][0], kv[0][1] or 10**9)):
            delta = columns.ceil_lines(grown) if grown > 0 else -columns.ceil_lines(-grown)
            if delta == 0:
                continue
            col = layout.entries_column(page)
            where_to = (f"the entry beside the label “{layout.section_of[end]}”" if end is not None else "the foot of the page")
            if page == layout.last_page and end is None:
                room = int(columns.page_slack(layout, page))
                balance.append(f"page {page} (the last): {delta:+d} line(s); about {room} spare line(s) at its foot")
                if delta > room:
                    balance.append("  the CV may run to another page; `cv check` will tell")
                continue
            if delta > 0:
                foot = spare.get(page, []) if end is None else []
                take = foot[-delta:] if delta <= len(foot) else list(foot)
                gaps = (_gap_lines(layout, us, page, delta - len(take), set(take), after=lowest[(page, end)], before=end)
                        if use_gaps and len(take) < delta else [])
                if len(take) + len(gaps) < delta:
                    avail = len(_gap_lines(layout, us, page, 999, set(foot), after=lowest[(page, end)], before=end))
                    shifts = ("every page after it" if end is None
                              else f"{where_to} and what follows it on the page, away from their labels")
                    problems.append(
                        f"page {page}: the entries added or reworded there take about {delta} more line(s) before "
                        f"{where_to}, which has {len(foot)} blank line(s) to give. The extra lines would move {shifts}. "
                        f"Cut {delta - len(foot)} line(s) there"
                        + (f", rerun with --use-gaps to take them from double blank lines in that stretch "
                           f"({avail} available)," if not use_gaps and avail else ",")
                        + " or rerun with --reflow to carry what no longer fits onto the next page and move the "
                          "labels with their entries.")
                    continue
                for i in take + gaps:
                    el = us[i]["el"]
                    el.getparent().remove(el)
                    removed.append(i)
                what = (f"{len(take)} blank line(s) at the foot of the page" if take else "") \
                    + (" and " if take and gaps else "") + (f"{len(gaps)} from double blank lines above {where_to}" if gaps else "")
                balance.append(f"page {page}: {delta:+d} line(s) before {where_to}; took {what} "
                               f"({', '.join(f'u{i:03d}' for i in take + gaps)})")
            else:
                stop = us[end]["el"] if end is not None else us[layout.columns[layout.columns.index(col) + 1].placed[0].index]["el"]
                if stop.getparent() is None:
                    problems.append(f"page {page}: the line that the blank lines go above was itself removed; remove one line at a time")
                    continue
                blank = next((us[p.index]["el"] for p in reversed(col.placed) if _is_spacer(us[p.index]["el"])), None)
                for _ in range(-delta):
                    gap = copy.deepcopy(blank) if blank is not None else copy.deepcopy(us[col.placed[-1].index]["el"])
                    if blank is None:
                        set_runs(gap, "")
                    _clean_clone(gap)
                    stop.addprevious(gap)
                balance.append(f"page {page}: {delta:+d} line(s) before {where_to}; added {-delta} blank line(s) just above it")
    if problems:
        raise SystemExit("Nothing written:\n" + "\n".join(problems))

    changed_idx = {int(c["id"][1:]) for c in changed}
    gone = set(removed)  # blank lines taken out to keep the pages; listed in the report
    now = lambda i: _without_page_notes(us[i]["el"]) if i in remarked else c14n(us[i]["el"])
    altered = [i for i, x in before.items() if i not in changed_idx and i not in gone and i not in deleted_idx and now(i) != x]
    if altered:
        raise SystemExit(f"internal check failed: units {altered} differ from the source but were not edited. Nothing written.")
    labels = {i for l in layout.labels for i in l["indices"]} if layout else set()
    unlisted = [f"u{u['index']:03d}" for u in us if unit_text(u).strip() and u["index"] not in listed and u["index"] not in labels
                and not any(s.get("source_index") == u["index"] for s in data["sections"])]

    asked, rid = rid, rid or run_id("cv-")
    folder = out_root / ".runs" / rid  # report and run.json, out of sight; the CV itself goes in out_root
    n = 2
    while folder.exists() and not asked:  # two runs in one second
        folder, n = out_root / ".runs" / f"{rid}-{n}", n + 1
    rid = folder.name
    if folder.exists():
        raise SystemExit(f"{folder} exists; a run folder is never overwritten")
    folder.mkdir(parents=True)
    doc.touch()
    target = doc.save(_free(out_root / f"{name or output_name(source)}.docx"))
    lines = [f"source    {source.name}  sha256 {sha}", f"output    {target.name}  sha256 {sha256_file(target)}",
             f"added     {len(added)}", f"reworded  {len(changed)}", f"removed   {len(deleted)}", f"refused   {len(refused)}",
             f"unchanged {len(before) - len(changed) - len(removed) - len(deleted_idx)} paragraphs and rows, compared with the source as canonical XML: identical", ""]
    lines += [f"+ [{a['section']}] {a['text']!r}\n    format copied from {a['copied_from']}, placed {a['placed']}"
              + (f", page {a['page']}" if a["page"] else "") for a in added]
    lines += [f"- [{d['section']}] {d['text']!r}\n    removed" + (f", page {d['page']}" if d["page"] else "") for d in deleted]
    lines += [f"~ [{c['section']}] {c['id']} now reads {c['text']!r}" for c in changed]
    lines += [f"! REFUSED [{r['section']}] {r['text']!r}: {r['reason']}" for r in refused]
    if layout:
        how = (f"line counts measured with {layout.metrics.family}'s real widths, as Word lays the text out" if layout.metrics
               else "line counts are estimates, check the result in Word")
        lines += ["", f"pages (two columns; {how}):"]
        lines += [f"  {b}" for b in balance] or ["  no page gained or lost a line"]
    if unlisted:
        lines.append(f"note: {', '.join(unlisted)} are in the document but no longer in cv.yml; they were left in place (nothing is ever deleted)")
    (folder / "report.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    RunManifest(run_id=rid, step="style.cv.render", params={"added": len(added), "reworded": len(changed), "refused": len(refused),
                                                             "blank_lines_removed": len(removed), "use_gaps": use_gaps, "reflow": reflow,
                                                             "source_sha256": sha, "cv_yml_sha256": sha256_file(cv_yml)},
                inputs=[rel(source), rel(cv_yml)], outputs=[rel(target), rel(folder / "report.txt")],
                seconds=round(time.time() - t0, 2), notes=[r["reason"] for r in refused] + balance).write(folder)
    echo("\n".join(lines))
    echo(f"wrote {target}\nreport {folder / 'report.txt'}")
    return target
