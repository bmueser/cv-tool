"""Two-column CVs: a narrow column of section labels beside a wide column of entries.

In such a layout the labels are lined up with the entries by blank paragraphs, and the text flows
from the wide column of one page into the narrow column of the next. Word keeps no record of where a
column ends, so this module estimates it: it counts the lines each paragraph takes (a word-wrap
estimate from the column's width and the font size) against the lines a column holds. Where Word left
a ``lastRenderedPageBreak`` (its note of where a page began when the file was last saved), the walk
starts a page there, so an estimate that drifts is put right at each such page.

What this gives the CV commands:
- which paragraphs are labels (narrow column) and which are entries (wide column), and on which page;
- the section each entry falls under, by the label it sits beside;
- for each page, how many lines the wide column has to spare at its foot (blank paragraphs that end
  the column), so that `render` can keep every later page where it was.

Line breaks are counted with the font's real character widths and line height when a PDF that Word
saved has given them (`fontmetrics`, kept in fonts/<Family>.json): text is laid out word by word across
the column, with its indents and tab stops, as Word does. Without them, an average character width is
used, and a long entry can wrap one line more or less than estimated. Either way, Word's own PDF is the
reference for the real pages.
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field
from itertools import pairwise

from cvtool import fontmetrics
from cvtool.docx import attr, para_text, q, run_flags, run_of, segments

AVG_CHAR_EM = 0.37   # average character width of a book serif such as Garamond, in ems
LINE_EM = 1.15       # single line spacing, in ems
TAB_CHARS = 4        # a tab is counted as this many characters
TOLERANCE = 1.5      # lines: a label may sit this far below the entry it names


@dataclass
class Placed:
    index: int            # unit index
    page: int             # 1-based
    side: str             # "labels" (narrow column) or "entries" (wide column)
    line: float           # first line within its column, from 0
    lines: float          # lines it takes


@dataclass
class Column:
    page: int
    side: str
    capacity: float
    placed: list[Placed] = field(default_factory=list)

    @property
    def used(self) -> float:
        return sum(p.lines for p in self.placed)


@dataclass
class Layout:
    first: int                          # index of the first unit in the two-column section
    capacity: float                     # lines a full column holds
    chars: dict[str, float]             # characters per line, by side
    line_pt: float
    calibrated: bool                    # capacity taken from Word's page marks, not from the page size
    columns: list[Column]
    where: dict[int, Placed]            # unit index -> placement
    labels: list[dict]                  # {page, line, text, indices}
    section_of: dict[int, str]          # entry unit index -> its label
    widths_pt: dict[str, float] = field(default_factory=dict)  # column widths, by side
    size: float = 12.0                  # body text size, in points
    metrics: fontmetrics.Metrics | None = None  # the font's real widths, when known

    def entries_column(self, page: int) -> Column | None:
        return next((c for c in self.columns if c.page == page and c.side == "entries"), None)

    @property
    def last_page(self) -> int:
        return max(c.page for c in self.columns)


def _twips(el, name, default=0) -> int:
    v = attr(el, name)
    return int(v) if v not in (None, "") else default


def _size_pt(units_: list[dict]) -> float:
    """The body text size: the most common run size in the section, in points."""
    sizes: Counter[int] = Counter()
    for u in units_:
        for r in u["el"].iter(q("r")):
            sz = r.find(f"{q('rPr')}/{q('sz')}")
            n = sum(len(t.text or "") for t in r.iter(q("t")))
            if sz is not None and n:
                sizes[int(attr(sz, "val"))] += n
    return sizes.most_common(1)[0][0] / 2 if sizes else 12.0


def wrapped_lines(text: str, chars: float) -> int:
    """Lines a paragraph of text takes at `chars` characters per line, wrapping at spaces."""
    if not text.strip():
        return 1
    lines = 0
    for part in text.split("\n"):
        width, n = 0.0, 1
        for word in part.replace("\t", " " * TAB_CHARS).split(" "):
            w = len(word)
            if width and width + 1 + w > chars:
                n += 1 + int(w // chars)
                width = w % chars
            else:
                width += (1 if width else 0) + w
        lines += n
    return lines


def _family(units_: list[dict]) -> str | None:
    """The body font: the most common rFonts/ascii in the section, by characters."""
    fams: Counter[str] = Counter()
    for u in units_:
        for r in u["el"].iter(q("r")):
            f = r.find(f"{q('rPr')}/{q('rFonts')}")
            n = sum(len(t.text or "") for t in r.iter(q("t")))
            if f is not None and n and attr(f, "ascii"):
                fams[attr(f, "ascii")] += n
    return fams.most_common(1)[0][0] if fams else None


def _run_size(run, default: float) -> float:
    sz = None if run is None else run.find(f"{q('rPr')}/{q('sz')}")
    return int(attr(sz, "val")) / 2 if sz is not None and attr(sz, "val") else default


def measured_lines(p, width_pt: float, size: float, m: fontmetrics.Metrics, default_tab: float = 36.0) -> int:
    """Lines paragraph `p` takes in a column `width_pt` wide, laid out word by word with the font's real
    widths, the paragraph's indents and its tab stops (Word's way: a right tab stop may lie past the
    column's edge, and the text that follows it ends there)."""
    ppr = p.find(q("pPr"))
    ind = None if ppr is None else ppr.find(q("ind"))
    tw = lambda name: (_twips(ind, name) if ind is not None else 0) / 20
    left = tw("left") or tw("start")
    first = left + tw("firstLine") - tw("hanging")
    edge = width_pt - (tw("right") or tw("end"))
    stops = []
    tabs = None if ppr is None else ppr.find(q("tabs"))
    for tab in ([] if tabs is None else tabs.findall(q("tab"))):
        if attr(tab, "val") != "clear":
            stops.append((_twips(tab, "pos") / 20, attr(tab, "val")))
    if tw("hanging"):
        stops.append((left, "left"))
    stops.sort()

    # tokens: words (pieces joined across runs), spaces, tabs and line breaks
    tokens: list[tuple[str, float]] = []   # ("w", width) / ("s", width) / ("t", 0) / ("b", 0)
    word = 0.0
    for node, kind, text in segments(p):
        run = run_of(node)
        bold, italic = run_flags(run)
        style = ("bold" if bold else "") + ("italic" if italic else "") or "regular"
        sz = _run_size(run, size)
        if kind != "t":
            if word:
                tokens.append(("w", word))
                word = 0.0
            tokens.append(("t" if kind == "tab" else "b", 0.0))
            continue
        for k, piece in enumerate(text.split(" ")):
            if k:
                if word:
                    tokens.append(("w", word))
                    word = 0.0
                tokens.append(("s", m.width(" ", style) * sz))
            word += m.width(piece, style) * sz
    if word:
        tokens.append(("w", word))
    if not any(kind == "w" for kind, _ in tokens):
        return 1 + sum(1 for kind, _ in tokens if kind == "b")

    def ahead(i: int) -> float:
        """Width of what follows a tab, up to the next tab or line break."""
        w = 0.0
        for kind, width in tokens[i + 1:]:
            if kind in ("t", "b"):
                break
            w += width
        return w

    lines, x, start, limit = 1, first, first, edge
    for i, (kind, width) in enumerate(tokens):
        if kind == "b":
            lines, x, start, limit = lines + 1, left, left, edge
        elif kind == "t":
            stop = next(((pos, val) for pos, val in stops if pos > x + 0.01), None)
            if stop is None:
                pos = (math.floor(x / default_tab) + 1) * default_tab
                stop = (pos, "left") if pos < edge else None
            if stop is None:
                lines, x, start, limit = lines + 1, left, left, edge
                continue
            pos, val = stop
            follow = ahead(i)
            if val == "right":
                x, limit = max(x, pos - follow), max(edge, pos)
            elif val == "center":
                x, limit = max(x, pos - follow / 2), max(edge, pos + follow / 2)
            else:
                x = pos
        elif kind == "s":
            x += width
        else:
            if x + width > limit + 0.01 and x > start + 0.01:
                lines, x, start, limit = lines + 1, left, left, edge
                while x + width > edge + 0.01 and edge - left > 1:  # a word wider than the column
                    width -= edge - left
                    lines += 1
            x += width
    return lines


def para_lines(layout: "Layout", p, side: str = "entries") -> int:
    """Lines a paragraph takes in a column of the layout: measured when the font is known, else estimated."""
    if layout.metrics is not None and layout.widths_pt:
        return measured_lines(p, layout.widths_pt[side], layout.size, layout.metrics)
    return wrapped_lines(para_text(p), layout.chars[side])


def _spacing_lines(p, line_pt: float) -> float:
    ppr = p.find(q("pPr"))
    sp = None if ppr is None else ppr.find(q("spacing"))
    if sp is None:
        return 0.0
    return (_twips(sp, "before") + _twips(sp, "after")) / 20 / line_pt


def _breaks(p) -> tuple[bool, bool]:
    """(has a column break, Word marked a new page in this paragraph)."""
    col = any(attr(br, "type") == "column" for br in p.iter(q("br")))
    page = p.find(f".//{q('lastRenderedPageBreak')}") is not None
    return col, page


def detect(doc, us: list[dict]) -> Layout | None:
    """The layout of a CV whose last section has two columns, the first narrower. None for any other CV."""
    sect = doc.body.find(q("sectPr"))
    cols = None if sect is None else sect.find(q("cols"))
    if cols is None or _twips(cols, "num", 1) != 2:
        return None
    widths = [_twips(c, "w") for c in cols.findall(q("col"))]
    if len(widths) != 2 or not widths[0] or widths[0] >= widths[1]:
        return None
    # the section starts after the last paragraph that ends an earlier section
    first = 0
    for u in us:
        if u["kind"] == "paragraph" and u["el"].find(f"{q('pPr')}/{q('sectPr')}") is not None:
            first = u["index"] + 1
    body = us[first:]
    if not body or any(u["kind"] != "paragraph" for u in body):
        return None  # a table inside the columns: not modelled

    size = _size_pt(body)
    metrics = fontmetrics.load(_family(body))
    line_pt = size * (metrics.line_em if metrics else LINE_EM)
    pg, mar = sect.find(q("pgSz")), sect.find(q("pgMar"))
    usable = (_twips(pg, "h") - _twips(mar, "top") - _twips(mar, "bottom")) / 20
    chars = {"labels": widths[0] / 20 / (AVG_CHAR_EM * size), "entries": widths[1] / 20 / (AVG_CHAR_EM * size)}
    full_chars = (_twips(pg, "w") - _twips(mar, "left") - _twips(mar, "right")) / 20 / (AVG_CHAR_EM * size)
    widths_pt = {"labels": widths[0] / 20, "entries": widths[1] / 20}
    full_pt = (_twips(pg, "w") - _twips(mar, "left") - _twips(mar, "right")) / 20

    def count(el, width_pt, chars_):
        return measured_lines(el, width_pt, size, metrics) if metrics else wrapped_lines(para_text(el), chars_)

    def lines(u, side) -> float:
        return count(u["el"], widths_pt[side], chars[side]) + _spacing_lines(u["el"], line_pt)

    # capacity: from Word's page marks when two or more pages carry one, else from the page size
    # a column holds the lines whose foot fits above the bottom margin
    capacity, calibrated = (math.floor(usable / line_pt + 1e-6) if metrics else usable / line_pt), False
    marks = [u["index"] for u in body if _breaks(u["el"])[1]]
    if len(marks) >= 2 and not metrics:
        # a page between two marks is one full narrow column and one full wide column
        per_page = [_page_lines(us, a, b, lines) for a, b in pairwise(marks)]
        capacity, calibrated = sum(per_page) / len(per_page), True

    # the first page: it loses the lines of what comes before the columns (a name set across the page),
    # and gains what a smaller top margin in that first section gives it
    head = sum(count(u["el"], full_pt, full_chars) * _size_of(u["el"], size) / size
               + _spacing_lines(u["el"], line_pt) for u in us[:first] if u["kind"] == "paragraph")
    first_sect = next((u["el"].find(f"{q('pPr')}/{q('sectPr')}") for u in reversed(us[:first])), None)
    first_mar = None if first_sect is None else first_sect.find(q("pgMar"))
    gain = 0.0 if first_mar is None else (_twips(mar, "top") - _twips(first_mar, "top", _twips(mar, "top"))) / 20 / line_pt
    page_one = capacity - head + gain
    if metrics:
        page_one = _page_one_measured(us[:first], pg, mar, first_mar, full_pt, size, metrics, line_pt)

    columns = [Column(1, "labels", page_one)]
    where: dict[int, Placed] = {}

    def advance():
        c = columns[-1]
        if c.side == "labels":
            columns.append(Column(c.page, "entries", page_one if c.page == 1 else capacity))
        else:
            columns.append(Column(c.page + 1, "labels", capacity))

    # lines from each paragraph to the next explicit column break: a column that a break ends holds
    # everything up to the break, even where the estimate says it is a little over
    to_break: dict[int, float | None] = {}
    pending: float | None = None
    for u in reversed(body):
        if _breaks(u["el"])[0]:
            pending = 0.0
        if pending is not None:
            pending += lines(u, "labels")
        to_break[u["index"]] = pending
    # and lines from each paragraph to the next note of a new page: an entry column that such a note ends
    # holds everything up to it, for the same reason
    to_mark: dict[int, float | None] = {}
    pending = None
    for u in reversed(body):
        if _breaks(u["el"])[1]:
            pending = 0.0
        elif pending is not None:
            pending += lines(u, "entries")
        to_mark[u["index"]] = pending

    for u in body:
        col_break, page_mark = _breaks(u["el"])
        if page_mark and not (columns[-1].side == "labels" and not columns[-1].placed and columns[-1].page > 1):
            while columns[-1].side != "entries":
                advance()
            advance()  # the mark opens the next page's narrow column
        c = columns[-1]
        n = lines(u, c.side)
        rest = to_break.get(u["index"])
        held = rest is not None and c.used + rest <= c.capacity + 3
        until_page = to_mark.get(u["index"])
        held = held or (c.side == "entries" and until_page is not None and not page_mark
                        and c.used + until_page <= c.capacity + 3)
        if c.placed and c.used + n > c.capacity + 0.5 and not page_mark and not held:
            advance()
            c = columns[-1]
            n = lines(u, c.side)
        p = Placed(u["index"], c.page, c.side, c.used, n)
        c.placed.append(p)
        where[u["index"]] = p
        if col_break:
            advance()
            # what follows the break in its paragraph, its end mark at least, opens the next column (Word's way)
            c = columns[-1]
            c.placed.append(Placed(u["index"], c.page, c.side, c.used, 1.0))

    labels = _labels(columns, us)
    section_of = _sections(columns, labels, us)
    return Layout(first, capacity, chars, line_pt, calibrated, columns, where, labels, section_of,
                  widths_pt=widths_pt, size=size, metrics=metrics)


def _border_pt(p) -> tuple[bytes, float]:
    """A paragraph's bottom border, as (its settings, the height it adds: space + line width), or (b"", 0)."""
    from lxml import etree
    b = p.find(f"{q('pPr')}/{q('pBdr')}/{q('bottom')}")
    if b is None or attr(b, "val") in (None, "nil", "none"):
        return b"", 0.0
    return etree.tostring(b), _twips(b, "space") + _twips(b, "sz") / 8


def _page_one_measured(head_units, pg, mar, first_mar, full_pt, size, metrics, line_pt) -> int:
    """Lines a column holds on page 1, below what is set across the page above the columns (Word's way:
    each paragraph's lines at its own size, a run of paragraphs with the same bottom border drawn once,
    and an empty paragraph that only carries the section break taking no height)."""
    top = _twips(first_mar if first_mar is not None else mar, "top") / 20
    paras = [u["el"] for u in head_units if u["kind"] == "paragraph"]
    used = 0.0
    for k, p in enumerate(paras):
        breaks_only = p.find(f"{q('pPr')}/{q('sectPr')}") is not None and not para_text(p).strip()
        if breaks_only:
            continue
        sz = _size_of(p, size)
        used += measured_lines(p, full_pt, sz, metrics) * sz * metrics.line_em + _spacing_lines(p, line_pt) * line_pt
        border, extra = _border_pt(p)
        nxt = paras[k + 1] if k + 1 < len(paras) else None
        if extra and (nxt is None or _border_pt(nxt)[0] != border):
            used += extra
    room = _twips(pg, "h") / 20 - top - used - _twips(mar, "bottom") / 20
    return math.floor(room / line_pt + 1e-6)


def _size_of(p, default: float) -> float:
    sizes = [int(attr(sz, "val")) / 2 for sz in p.iter(q("sz")) if attr(sz, "val")]
    return max(sizes) if sizes else default


def _page_lines(us, a: int, b: int, lines) -> float:
    """Lines in one column, from a page that runs from unit a to unit b (exclusive). Both its columns are
    full; the split k makes the narrow column (a..k) and the wide one (k..b) as equal as can be. The narrow
    column's count is the one returned: its short labels and blank lines wrap as estimated, long entries
    may not."""
    narrow = [lines(us[i], "labels") for i in range(a, b)]
    wide = [lines(us[i], "entries") for i in range(a, b)]
    best = min(range(a, b + 1), key=lambda k: abs(sum(narrow[: k - a]) - sum(wide[k - a:])))
    return sum(narrow[: best - a])


def _labels(columns: list[Column], us) -> list[dict]:
    """Runs of non-blank paragraphs in the narrow columns, each joined into one label."""
    out = []
    for c in columns:
        if c.side != "labels":
            continue
        run: list[Placed] = []
        for p in c.placed + [None]:
            if p is not None and para_text(us[p.index]["el"]).strip():
                run.append(p)
                continue
            if run:
                text = " ".join(para_text(us[x.index]["el"]).strip() for x in run)
                out.append({"page": c.page, "line": run[0].line, "text": " ".join(text.split()),
                            "indices": [x.index for x in run]})
                run = []
    return out


def _sections(columns: list[Column], labels: list[dict], us) -> dict[int, str]:
    """Each entry's label. A label sits beside the first entry of its section: of the entries within
    TOLERANCE lines of it, the one that starts a block (after a blank line, or at the top of the first page),
    else the nearest (the upper one of two as near). The top of a later page is not taken as a start: it
    usually goes on with what the page before ended with. Entries from there to the next such entry are its
    section; entries at the top of a page before any are still in the section of the page before."""
    out: dict[int, str] = {}
    current = None
    for c in columns:
        if c.side != "entries":
            continue
        filled = [(k, p) for k, p in enumerate(c.placed) if para_text(us[p.index]["el"]).strip()]
        starts: dict[int, str] = {}
        for l in (l for l in labels if l["page"] == c.page):
            near = [(k, p) for k, p in filled if abs(p.line - l["line"]) <= TOLERANCE and p.index not in starts]
            if not near:
                continue
            opens = [(k, p) for k, p in near if (c.page == 1 if k == 0 else not para_text(us[c.placed[k - 1].index]["el"]).strip())]
            _, p = min(opens or near, key=lambda kp: (abs(kp[1].line - l["line"]), kp[1].line))
            starts[p.index] = l["text"]
        for _, p in filled:
            current = starts.get(p.index, current)
            out[p.index] = current
    return out


def spare_lines(layout: Layout, us) -> dict[int, list[int]]:
    """For each page but the last, the blank paragraphs that end its wide column: room that can be given
    to a new line without moving anything that shows."""
    out = {}
    for c in layout.columns:
        if c.side != "entries" or c.page == layout.last_page:
            continue
        tail = []
        for p in reversed(c.placed):
            if para_text(us[p.index]["el"]).strip():
                break
            tail.append(p.index)
        out[c.page] = list(reversed(tail))
    return out


def page_slack(layout: Layout, page: int) -> float:
    c = layout.entries_column(page)
    return 0.0 if c is None else c.capacity - c.used


def lines_of(layout: Layout, text: str) -> int:
    """Lines plain text takes in the wide column, by the average-width estimate (see `para_lines`)."""
    return wrapped_lines(text, layout.chars["entries"])


def ceil_lines(x: float) -> int:
    return math.ceil(x - 1e-9)


def alignment(path) -> tuple[int, list[str], list[str]]:
    """Measure a two-column CV as written: (pages, section names in order, problems). A problem is a
    section name that does not sit on the same line as an entry beside it, which in Word shows as a
    name out of line with its section. Empty for a CV without the two-column layout."""
    from cvtool import units
    from cvtool.docx import Docx
    doc = Docx(path)
    us = units(doc)
    layout = detect(doc, us)
    if layout is None:
        return 0, [], []
    problems = []
    for l in layout.labels:
        col = layout.entries_column(l["page"])
        beside = [] if col is None else [p for p in col.placed if abs(p.line - l["line"]) < 0.5
                                         and para_text(us[p.index]["el"]).strip()]
        if not beside:
            problems.append(f"{l['text']} (page {l['page']}) is not beside a line of its section")
    return layout.last_page, [l["text"] for l in layout.labels], problems
