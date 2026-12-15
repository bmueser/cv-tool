"""The Typst CV: typst/cv.yml (the CV as text) and typst/cv.typ (its layout).

The app's commands, for this CV: list sections and entries, suggest a place, and add or remove
one entry with a preview and an Approve. An entry is one item of a section's `items:` list (a bold
group name, an italic heading, or a line with its date and the notes under it). cv.yml is edited
as text, only at the lines of that entry, so the rest of the file stays as it was written; the
result is read back and must equal the intended change. Approve keeps the earlier cv.yml in
typst/.earlier/ and remakes outputs/typst/cv.pdf. Nothing is deleted.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

import yaml

from .runs import ROOT

TYPST_DIR = ROOT / "typst"
DATA = TYPST_DIR / "cv.yml"
LAYOUT = TYPST_DIR / "cv.typ"
OUT = ROOT / "outputs" / "typst"
WORD_FONTS = Path("/Applications/Microsoft Word.app/Contents/Resources/DFonts")
SEP = " | "


# ---- reading ---------------------------------------------------------------------------------

def load(cv_yml: Path) -> dict:
    return yaml.safe_load(cv_yml.read_text(encoding="utf-8"))


def _section(data: dict, title: str) -> dict:
    for s in data["sections"]:
        if s["title"] == title:
            if "items" not in s:
                raise SystemExit(f"{title} is not a list of lines; change it in cv.yml by hand")
            return s
    raise SystemExit(f"No section called {title!r}")


def sections(cv_yml: Path) -> list[str]:
    """Sections that are lists of lines (the ones the app can add to)."""
    return [s["title"] for s in load(cv_yml)["sections"] if "items" in s]


def line(it: dict) -> str:
    """An entry as the app shows it: **group**, *heading*, or text | date."""
    if "group" in it:
        return f"**{it['group']}**"
    if "heading" in it:
        return f"*{it['heading']}*"
    return f"{it['text']}{SEP}{it['date']}" if it.get("date") not in (None, "") else str(it["text"])


def entries(cv_yml: Path, title: str, notes: bool = True) -> list[str]:
    out = []
    for it in _section(load(cv_yml), title)["items"]:
        n = [x["text"] if isinstance(x, dict) else x for x in it.get("notes", [])]
        out.append(line(it) + (f"  — {n[0]}" + (" …" if len(n) > 1 else "") if notes and n else ""))
    return out


def all_lines(cv_yml: Path) -> dict[str, list[str]]:
    """{section: its entries}, for the suggestion."""
    data = load(cv_yml)
    return {s["title"]: [line(it) for it in s["items"]] for s in data["sections"] if "items" in s}


def parse(text: str) -> dict:
    """The app's line as an entry: **group**, *heading*, text | date, or | note (a note to the entry above)."""
    t = " ".join(text.split())
    if not t:
        raise SystemExit("The line is empty")
    if re.fullmatch(r"\*\*[^*]+\*\*", t):
        return {"group": t[2:-2].strip()}
    if re.fullmatch(r"\*[^*]+\*", t):
        return {"heading": t[1:-1].strip()}
    if "|" in t:
        left, _, right = t.rpartition("|")
        left, right = left.strip(), right.strip()
        if not left:
            return {"note": right}
        return {"text": left, "date": right} if right else {"text": left}
    return {"text": t}


# ---- editing cv.yml as text --------------------------------------------------------------------

def _items_node(root, title: str):
    secs = next(v for k, v in root.value if k.value == "sections")
    for s in secs.value:
        d = {k.value: v for k, v in s.value}
        if d.get("title") is not None and d["title"].value == title:
            return d["items"]
    raise SystemExit(f"No section called {title!r}")


def _span(node, lines: list[str]) -> tuple[int, int]:
    """The lines [start, end) an item occupies. yaml ends a block item where the next token starts
    (the next "- ", or the end of the file): that line is not the item's unless the item's own text
    is on it before that point."""
    e = node.end_mark
    before = lines[e.line][:e.column] if e.line < len(lines) else ""
    return node.start_mark.line, e.line + (1 if before.strip() else 0)


def _block(it: dict, column: int) -> list[str]:
    text = yaml.safe_dump([it], allow_unicode=True, sort_keys=False, width=1000)
    pad = " " * max(column - 2, 0)
    return [pad + ln + "\n" for ln in text.splitlines()]


def edit(cv_yml: Path, title: str, start: int, stop: int, new: list[dict]) -> str:
    """cv.yml's text with items [start, stop) of `title` replaced by `new` (an insert when start == stop)."""
    text = cv_yml.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    nodes = _items_node(yaml.compose(text), title).value
    if not nodes:
        raise SystemExit(f"{title} has no lines yet; add the first in cv.yml by hand")
    column = nodes[0].start_mark.column
    if start < len(nodes):
        at = _span(nodes[start], lines)[0]
    else:
        at = _span(nodes[-1], lines)[1]
    upto = _span(nodes[stop - 1], lines)[1] if stop > start else at
    block = [ln for it in new for ln in _block(it, column)]
    out = "".join(lines[:at] + block + lines[upto:])

    want = load(cv_yml)
    items = _section(want, title)["items"]
    items[start:stop] = new
    if yaml.safe_load(out) != want:  # the text edit must be exactly the intended change
        raise SystemExit("cv.yml could not be changed safely (its layout is unusual here); change it by hand")
    return out


def added(cv_yml: Path, title: str, after: int, text: str) -> tuple[str, int]:
    """cv.yml with the line added after `after` entries, and the new entry's index."""
    items = _section(load(cv_yml), title)["items"]
    if not 0 <= after <= len(items):
        raise SystemExit(f"{title} has {len(items)} lines; --after must be 0 to {len(items)}")
    it = parse(text)
    if "note" in it:  # | note: an indented line under the entry above
        if after == 0 or "text" not in items[after - 1]:
            raise SystemExit("A line starting with | is a note under the line above it; put it after a dated line")
        above = dict(items[after - 1])
        above["notes"] = list(above.get("notes", [])) + [it["note"]]
        return edit(cv_yml, title, after - 1, after, [above]), after - 1
    return edit(cv_yml, title, after, after, [it]), after


def removed(cv_yml: Path, title: str, number: int) -> str:
    items = _section(load(cv_yml), title)["items"]
    if not 1 <= number <= len(items):
        raise SystemExit(f"{title} has {len(items)} lines; --line must be 1 to {len(items)}")
    return edit(cv_yml, title, number - 1, number, [])


# ---- the PDF ------------------------------------------------------------------------------------

def typst() -> str:
    found = shutil.which("typst") or next((p for p in ("/opt/homebrew/bin/typst", "/usr/local/bin/typst")
                                           if Path(p).exists()), None)
    if not found:
        raise SystemExit("Typst is not installed: run  brew install typst")
    return found


def _args(data: Path) -> list[str]:
    fonts = ["--font-path", str(WORD_FONTS)] if WORD_FONTS.exists() else []
    return ["--root", "/", *fonts, "--input", f"data={data.resolve()}", str(LAYOUT)]


def pdf(data: Path, out: Path) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run([typst(), "compile", *_args(data), str(out)], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"Typst could not make the PDF:\n{r.stderr.strip()}")
    return out


def page_of(data: dict, title: str, index: int, scratch: Path) -> int | None:
    """The page an entry falls on (the layout reports a marked entry's page)."""
    marked = json.loads(json.dumps(data))
    _section(marked, title)["items"][index]["mark"] = True
    scratch.parent.mkdir(parents=True, exist_ok=True)
    scratch.write_text(yaml.safe_dump(marked, allow_unicode=True, sort_keys=False), encoding="utf-8")
    r = subprocess.run([typst(), "query", *_args(scratch), "<mark>", "--field", "value", "--one"],
                       capture_output=True, text=True)
    return int(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip().isdigit() else None


# ---- the app's two actions ----------------------------------------------------------------------

def _around(lines: list[str], i: int, j: int, marked: list[str], around: int = 2) -> list[str]:
    return [f"    {t}" for t in lines[max(0, i - around):i]] + marked + [f"    {t}" for t in lines[j:j + around]]


def _finish(cv_yml: Path, title: str, new_text: str, index: int | None, preview: bool, approve: bool, echo) -> None:
    pre = OUT / ".preview"
    if index is not None:
        p = page_of(yaml.safe_load(new_text), title, index, pre / "page.yml")
        if p:
            echo(f"page: {p}")
    if preview or not approve:
        (pre / "cv.yml").write_text(new_text, encoding="utf-8")
        echo(f"wrote {pdf(pre / 'cv.yml', pre / 'Preview – cv.pdf')}")
        return
    earlier = cv_yml.parent / ".earlier"
    earlier.mkdir(exist_ok=True)
    stem = f"cv before {datetime.now():%d %b %Y %H.%M.%S}"
    kept, n = earlier / f"{stem}.yml", 2
    while kept.exists():  # never write over an earlier copy
        kept, n = earlier / f"{stem} ({n}).yml", n + 1
    shutil.copy2(cv_yml, kept)
    cv_yml.write_text(new_text, encoding="utf-8")
    made = pdf(cv_yml, OUT / "cv.pdf" if cv_yml.resolve() == DATA.resolve() else cv_yml.with_suffix(".pdf"))
    echo(f"kept {kept}")
    echo(f"approved {made}")


def add(cv_yml: Path, title: str, after: int, text: str, preview: bool, approve: bool, echo) -> None:
    lines = entries(cv_yml, title, notes=False)
    for row in _around(lines, after, after, [f"▶  {' '.join(text.split())}"]):
        echo(f"ctx: {row}")
    new_text, index = added(cv_yml, title, after, text)
    _finish(cv_yml, title, new_text, index, preview, approve, echo)


def remove(cv_yml: Path, title: str, number: int, preview: bool, approve: bool, echo) -> None:
    lines = entries(cv_yml, title)
    echo("lines: 1")
    for row in _around(lines, number - 1, number, [f"✕  {lines[number - 1]}"] if 0 < number <= len(lines) else []):
        echo(f"ctx: {row}")
    new_text = removed(cv_yml, title, number)
    p = page_of(load(cv_yml), title, number - 1, OUT / ".preview" / "page.yml")
    if p:
        echo(f"page: {p}")
    _finish(cv_yml, title, new_text, None, preview, approve, echo)
