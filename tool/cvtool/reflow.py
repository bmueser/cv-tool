"""Two-column CVs: carry what no longer fits on a page onto the next, and keep every label beside its entries.

`render` calls this with ``--reflow`` after it has put in the new entries and reworded the old ones. It
then goes through the pages in order:

1. **Labels.** Every label on the page moves down by the lines added above its section (by changes on the
   page, and by entries carried in from the page before), so that it still sits beside the first entry of
   its section. It moves by blank lines put in above it; the same number of blank lines come out of the
   foot of the label column, so the column keeps its height.
2. **Entries.** If the entry column now holds more than it did, the blank lines at its foot go first. What
   still does not fit (whole entries, from the last one up) is carried to the top of the next page's entry
   column, and the page is filled up with blank lines to where it ended before. A line that starts with a
   tab (a venue, an advisor) goes with the line above it, and a group heading (a bold institution) goes
   with the entry below it.
3. The next page then starts with what was carried, and so on, until a page has room. If the last page
   overflows, a new page is made: a label column of blank lines, then the entries carried over.

It refuses, and nothing is written, when an entry that a label sits beside would have to be carried to the
next page without its label, or when a label column has not enough blank lines below its last label to
move the labels down. Every line count is an estimate (see `columns`); `cv check` compares the real pages.
"""

from __future__ import annotations

import copy

from lxml import etree

from cvtool.docx import para_text, q, set_runs

from . import columns, is_heading


def _spacer(el) -> bool:
    from .render import _is_spacer
    return _is_spacer(el)


def _clean(el) -> None:
    from .render import _clean_clone
    _clean_clone(el)


def _blank_like(template) -> object:
    gap = copy.deepcopy(template)
    if not _spacer(gap):
        set_runs(gap, "")
    _clean(gap)
    return gap


def _columns_after_edits(layout: columns.Layout, us) -> list[list]:
    """The paragraphs of each column as they stand after the edits, in order. A paragraph render added goes
    in the entry column of its neighbours."""
    col_of = {us[p.index]["el"]: k for k, c in enumerate(layout.columns) for p in c.placed}
    seq, el = [], us[layout.first]["el"]
    while el is not None:
        if el.tag == q("p"):
            seq.append(el)
        el = el.getnext()
    known = [col_of.get(e) for e in seq]
    out: list[list] = [[] for _ in layout.columns]
    for i, e in enumerate(seq):
        k = known[i]
        if k is None:
            before = next((known[j] for j in range(i - 1, -1, -1) if known[j] is not None), None)
            after = next((known[j] for j in range(i + 1, len(seq)) if known[j] is not None), None)
            k = before if before is not None and layout.columns[before].side == "entries" else after
        out[k].append(e)
    return out


def _trailing_spacers(col: list) -> list:
    """The blank paragraphs at the foot of a column (above a final column break, if there is one)."""
    end = len(col)
    if end and not _spacer(col[-1]) and not para_text(col[-1]).strip():
        end -= 1  # a paragraph that holds only the column break
    i = end
    while i > 0 and _spacer(col[i - 1]):
        i -= 1
    return col[i:end]


def _foot_anchor(col: list):
    """The paragraph after which blank lines go at the foot of a column: before a final column break."""
    if col and not _spacer(col[-1]) and not para_text(col[-1]).strip():
        return col[-1], "before"
    return col[-1], "after"


def _add_blanks(col: list, n: int, template) -> list:
    anchor, how = _foot_anchor(col)
    made = []
    for _ in range(n):
        gap = _blank_like(template)
        if how == "before":
            anchor.addprevious(gap)
            col.insert(col.index(anchor), gap)
        else:
            (made[-1] if made else anchor).addnext(gap)
            col.append(gap)
        made.append(gap)
    return made


def _remove(col: list, els: list, gone: list, index_of: dict) -> None:
    for el in els:
        el.getparent().remove(el)
        col.remove(el)
        if el in index_of:
            gone.append(index_of[el])


def _indent(el) -> int:
    ind = el.find(f"{q('pPr')}/{q('ind')}")
    return 0 if ind is None else int(ind.get(q("left")) or ind.get(q("start")) or 0)


def _continues(el, above) -> bool:
    """A line that belongs to the entry above it: it starts with a tab, or is indented further."""
    return para_text(el).startswith("\t") or (above is not None and not _spacer(above) and _indent(el) > _indent(above))


def _tail(col: list, need: int, lines, locked: set):
    """The last entries of a column that free at least `need` lines, as whole entries; None if an entry a
    label sits beside would have to go."""
    i = len(col)
    while i > 0:
        i -= 1
        el = col[i]
        if _spacer(el):
            continue
        if _continues(el, col[i - 1] if i > 0 else None):
            continue  # a continuation line goes with the line above it
        if i > 0 and is_heading({"kind": "paragraph", "el": col[i - 1]}):
            continue  # a group heading goes with what follows it
        if sum(lines(e) for e in col[i:]) >= need:
            tail = col[i:]
            return None if any(e in locked for e in tail) else tail
    return None


def reflow(layout: columns.Layout, us, deltas: dict[tuple[int, int | None], int], aligned: dict[int, list[int]],
           index_of: dict, removed: list, balance: list, problems: list) -> set[int]:
    """Returns the units whose note of a page break was moved (render's comparison allows for them)."""
    cols = _columns_after_edits(layout, us)
    _carry(layout, us, cols, deltas, aligned, index_of, removed, balance, problems)
    remarked: set[int] = set()
    if problems or not balance:
        return remarked
    # Word notes where each page began when it last saved (w:lastRenderedPageBreak, in the first run on the
    # page), and `cv extract` starts a page at each note. Labels moved down, so a note on a label is no
    # longer at the top of its page. Every page here still starts where it did, at the first paragraph of
    # its label column, so the notes are put there, one for each page after the first; Word writes its
    # own again the next time it saves.
    for col in cols:
        for el in col:
            for mark in list(el.iter(q("lastRenderedPageBreak"))):
                run = mark.getparent()
                run.remove(mark)
                if run.tag == q("r") and not len(run):  # a run that held only the note (as the ones put in below)
                    run.getparent().remove(run)
                if el in index_of:
                    remarked.add(index_of[el])
    for col in cols[2::2]:
        if col:
            first = col[0]
            run = etree.Element(q("r"))
            etree.SubElement(run, q("lastRenderedPageBreak"))
            ppr = first.find(q("pPr"))
            first.insert(0 if ppr is None else list(first).index(ppr) + 1, run)
            if first in index_of:
                remarked.add(index_of[first])
    return remarked


def _carry(layout, us, cols, deltas, aligned, index_of, removed, balance, problems) -> None:
    lines = lambda el: 1 if _spacer(el) else columns.para_lines(layout, el)
    start_of = {}  # label text and page -> the entry it sits beside
    for page, starts in aligned.items():
        for s in starts:
            start_of[(page, layout.section_of[s])] = s
    locked = {us[s]["el"] for starts in aligned.values() for s in starts}
    blank_entries = next((e for c in cols[1::2] for e in c if _spacer(e)), None)
    if blank_entries is None:
        blank_entries = us[layout.first]["el"]
    carry, page, last = 0, 1, layout.last_page
    while True:
        k_lab, k_ent = 2 * (page - 1), 2 * (page - 1) + 1
        labels_col, entries_col = cols[k_lab], cols[k_ent]
        here = {end: d for (p, end), d in deltas.items() if p == page}

        # 1. labels follow their entries down (or up)
        shifted = 0
        for label in sorted((l for l in layout.labels if l["page"] == page), key=lambda l: l["line"]):
            s = start_of.get((page, label["text"]))
            target = carry + sum(d for end, d in here.items() if end is not None and s is not None and end <= s)
            first = us[label["indices"][0]]["el"]
            need = target - shifted
            if need > 0:
                template = next((e for e in labels_col if _spacer(e)), blank_entries)
                for _ in range(need):
                    gap = _blank_like(template)
                    first.addprevious(gap)
                    labels_col.insert(labels_col.index(first), gap)
            elif need < 0:
                above = []
                j = labels_col.index(first) - 1
                while j >= 0 and _spacer(labels_col[j]) and len(above) < -need:
                    above.append(labels_col[j])
                    j -= 1
                if len(above) < -need:
                    problems.append(f"page {page}: the label “{label['text']}” would have to move up {-need} line(s), "
                                    f"and there are only {len(above)} blank line(s) above it")
                    return
                _remove(labels_col, above, removed, index_of)
            shifted = target
        if shifted > 0:
            foot = _trailing_spacers(labels_col)
            if len(foot) < shifted:
                problems.append(f"page {page}: the labels would move down {shifted} line(s), and the label column has "
                                f"only {len(foot)} blank line(s) below its last label")
                return
            _remove(labels_col, foot[len(foot) - shifted:], removed, index_of)
        elif shifted < 0:
            template = next((e for e in labels_col if _spacer(e)), blank_entries)
            _add_blanks(labels_col, -shifted, template)
        if shifted:
            balance.append(f"page {page}: labels moved {'down' if shifted > 0 else 'up'} {abs(shifted)} line(s) "
                           "to stay beside their entries")

        # 2. the entry column: use its foot, then carry the overflow to the next page
        grown = carry + sum(here.values())
        new_page = page > last
        if page >= last:
            room = int(columns.page_slack(layout, page)) if not new_page else columns.ceil_lines(layout.capacity) - carry
            if grown <= room:
                if grown:
                    balance.append(f"page {page} (the last): {grown:+d} line(s); about {room} spare line(s) at its foot")
                return
            overflow = grown - room
        else:
            foot = _trailing_spacers(entries_col)
            if grown <= len(foot):
                if grown > 0:
                    _remove(entries_col, foot[len(foot) - grown:], removed, index_of)
                    balance.append(f"page {page}: {grown:+d} line(s); took {grown} blank line(s) at the foot of the page")
                elif grown < 0:
                    _add_blanks(entries_col, -grown, blank_entries)
                    balance.append(f"page {page}: {grown:+d} line(s); added {-grown} blank line(s) at the foot of the page")
                carry, page = 0, page + 1
                continue
            _remove(entries_col, foot, removed, index_of)
            overflow = grown - len(foot)

        tail = _tail(entries_col, overflow, lines, locked)
        if tail is None:
            problems.append(f"page {page}: {overflow} line(s) would have to be carried to the next page, and the "
                            "entries that would go include one that a label of this page sits beside")
            return
        moved = sum(lines(e) for e in tail)
        for e in tail:
            entries_col.remove(e)
        if moved > overflow:
            _add_blanks(entries_col, moved - overflow, blank_entries)
        if page >= last and k_ent + 1 >= len(cols):
            # a new page: a label column of blank lines, then the entries carried over
            anchor = entries_col[-1]
            # one blank line too many only opens the new entry column with a blank line; one too few would put
            # an entry in the label column, so the count is rounded up
            filler = [_blank_like(blank_entries) for _ in range(columns.ceil_lines(layout.capacity))]
            for gap in filler:
                anchor.addnext(gap)
                anchor = gap
            for e in tail:
                anchor.addnext(e)
                anchor = e
            cols += [filler, list(tail)]
            balance.append(f"page {page}: {overflow} line(s) over; carried "
                           f"{len([e for e in tail if not _spacer(e)])} paragraph(s), {moved} line(s), to a new page {page + 1}")
        else:
            nxt = cols[k_ent + 2]
            for e in tail:
                nxt[0].addprevious(e)
            cols[k_ent + 2] = list(tail) + nxt
            balance.append(f"page {page}: {overflow} line(s) over; carried "
                           f"{len([e for e in tail if not _spacer(e)])} paragraph(s), {moved} line(s), to the top of page {page + 1}"
                           + (f", and filled the {moved - overflow} line(s) they leave with blank lines" if moved > overflow else ""))
        carry, page = moved, page + 1
