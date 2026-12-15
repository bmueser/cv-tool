"""Real font measurements, taken from a PDF that Word saved, so line breaks can be counted as Word makes them.

A PDF from Word embeds each font it used (a subset: only the characters in the document), with the width
of every character and the font's ascent and descent. Those are the numbers Word lays lines out by. This
module reads them and keeps them in ``fonts/<Family>.json`` beside it:

    {"family": "Garamond", "line_em": 1.125,
     "styles": {"regular": {"a": 0.406, ...}, "italic": {...}, "bold": {...}, "bolditalic": {...}}}

Widths are in ems. A character the PDF did not hold is given its style's average width (`width`). One
PDF covers the characters the CV uses; a new PDF adds what it holds and keeps what was there.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

FONTS = Path(__file__).resolve().parent / "fonts"


def _style(base: str) -> tuple[str, str]:
    """('Garamond', 'bolditalic') from a base font name such as 'AAAAAC+Garamond-BoldItalic'."""
    name = base.lstrip("/").split("+", 1)[-1]
    family, _, rest = name.partition("-")
    rest = rest.lower().replace("oblique", "italic")
    bold, italic = "bold" in rest, "italic" in rest
    return family.replace(",", ""), ("bold" if bold else "") + ("italic" if italic else "") or "regular"


def _to_unicode(font) -> dict[int, str]:
    """Character codes to text, from the font's ToUnicode map (bfchar and bfrange entries)."""
    cmap = font.get("/ToUnicode")
    if cmap is None:
        return {}
    data = cmap.get_object().get_data().decode("latin-1")
    out: dict[int, str] = {}

    def text(hexstr: str) -> str:
        b = bytes.fromhex(hexstr)
        return b.decode("utf-16-be", errors="ignore")

    for block in re.findall(r"beginbfchar(.*?)endbfchar", data, re.S):
        for src, dst in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", block):
            out[int(src, 16)] = text(dst)
    for block in re.findall(r"beginbfrange(.*?)endbfrange", data, re.S):
        for lo, hi, dst in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", block):
            start = int(dst, 16)
            for k, code in enumerate(range(int(lo, 16), int(hi, 16) + 1)):
                out[code] = chr(start + k)
    return out


def from_pdf(pdf: Path) -> dict[str, dict]:
    """{family: {"line_em": .., "styles": {style: {char: width_em}}}} for every simple font in the PDF."""
    from pypdf import PdfReader
    found: dict[str, dict] = {}
    for page in PdfReader(str(pdf)).pages:
        fonts = page.get("/Resources", {}).get("/Font", {})
        for ref in fonts.values():
            font = ref.get_object()
            widths, first = font.get("/Widths"), font.get("/FirstChar")
            if widths is None or first is None:
                continue  # a composite font: not read
            family, style = _style(str(font.get("/BaseFont", "")))
            fam = found.setdefault(family, {"line_em": None, "styles": {}})
            desc = font.get("/FontDescriptor")
            if desc is not None and fam["line_em"] is None:
                d = desc.get_object()
                if d.get("/Ascent") is not None and d.get("/Descent") is not None:
                    fam["line_em"] = round((float(d["/Ascent"]) - float(d["/Descent"])) / 1000, 4)
            table = fam["styles"].setdefault(style, {})
            codes = _to_unicode(font)
            for k, w in enumerate(widths):
                ch = codes.get(int(first) + k)
                if ch and len(ch) == 1 and float(w) > 0:
                    table[ch] = round(float(w) / 1000, 4)
    return found


def save(pdf: Path, folder: Path = FONTS) -> list[Path]:
    """Read the PDF's fonts into folder/<Family>.json, adding to what an earlier PDF gave."""
    folder.mkdir(parents=True, exist_ok=True)
    written = []
    for family, new in from_pdf(pdf).items():
        path = folder / f"{family}.json"
        old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"family": family, "styles": {}}
        old["line_em"] = new["line_em"] or old.get("line_em")
        for style, table in new["styles"].items():
            old["styles"].setdefault(style, {}).update(table)
        path.write_text(json.dumps(old, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
        written.append(path)
    return written


class Metrics:
    """One family's measurements: `width(text, style)` in ems, and the line height in ems."""

    def __init__(self, data: dict):
        self.family = data["family"]
        self.line_em = float(data["line_em"])
        self.styles = data["styles"]
        regular = self.styles.get("regular") or next(iter(self.styles.values()))
        self.average = {s: sum(t.values()) / len(t) for s, t in self.styles.items() if t}
        self.space = regular.get(" ", 0.25)

    def width(self, text: str, style: str = "regular") -> float:
        table = self.styles.get(style) or self.styles.get("regular", {})
        avg = self.average.get(style) or self.average.get("regular", 0.45)
        return sum(self.space if c == " " else table.get(c, avg) for c in text)


def load(family: str | None, folder: Path = FONTS) -> Metrics | None:
    """The measurements for a family, if a Word PDF has given them; else None."""
    if not family:
        return None
    path = folder / f"{family}.json"
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    return Metrics(data) if data.get("line_em") and data.get("styles") else None
