"""One-time import: turn the Word CV's data (inputs/cv-data.yml) into typst/cv.yml.

cv.yml is then the CV: edit it by hand and run operations/08-typst-pdf.sh.
Hyperlinks are read from the .docx that cv-data.yml names. Nothing in inputs/ is written.

    .venv/bin/python typst/import_word_data.py [inputs/cv-data.yml] [typst/cv.yml]
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml
from lxml import etree

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tool"))
from cvtool import units  # noqa: E402
from cvtool.docx import Docx, q  # noqa: E402

R_ID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
SPACED = {"Publications"}  # sections with a blank line between every item, as in the Word CV
NO_RULE = {"Contact Information", "Research Interests"}  # no rule above these two


def links_by_unit(docx_path: Path) -> dict[int, list[tuple[str, str]]]:
    """{unit index: [(link text, url)]} for every hyperlink in the document."""
    doc = Docx(docx_path)
    rels = etree.fromstring(doc.parts["word/_rels/document.xml.rels"])
    target = {r.get("Id"): r.get("Target") for r in rels}
    out: dict[int, list[tuple[str, str]]] = {}
    for u in units(doc):
        for h in u["el"].iter(q("hyperlink")):
            url = target.get(h.get(R_ID))
            text = "".join(t.text or "" for t in h.iter(q("t")))
            if url and text.strip():
                out.setdefault(u["index"], []).append((text, url))
    return out


def add_links(text: str, links: list[tuple[str, str]], missed: list[str]) -> str:
    for anchor, url in links:
        a = anchor.strip()
        if text.count(a) == 1:
            text = text.replace(a, f"[{a}]({url})")
        else:  # the link text is split by italics or repeated: left for a hand edit
            missed.append(f"{a} -> {url}")
    return text


def contact(entries: list[str]) -> dict:
    address, details = [], []
    for t in entries:
        left, _, right = t.partition("\t")
        if left.strip():
            address.append(left.strip())
        m = re.fullmatch(r"\*(.+?):?\*:?\s*(.+)", right.strip())
        if m:
            details.append({"label": m.group(1).rstrip(":"), "text": m.group(2).strip()})
    return {"address": address, "details": details}


def people(entries: list[str]) -> list[list[str]]:
    """References: two columns of four-line blocks, read row by row."""
    left = [t.split("\t")[0].strip() for t in entries]
    right = [(t.split("\t") + [""])[1].strip() for t in entries]
    out = []
    for i in range(0, len(entries), 4):
        for col in (left, right):
            block = [x for x in col[i:i + 4] if x]
            if block:
                out.append(block)
    return out


def items(entries: list[dict]) -> list[dict]:
    out: list[dict] = []
    for e in entries:
        t = e["text"].rstrip(" \t")
        tabs = len(t) - len(t.lstrip("\t"))
        body = t.lstrip("\t").strip()
        if not body:
            continue
        if tabs or ("left=" in e.get("fingerprint", "") and "\t" not in t):
            note = body.replace("\t", " ")
            if out and "text" in out[-1]:
                out[-1].setdefault("notes", []).append(note if tabs <= 1 else {"text": note, "indent": tabs})
                continue
        if re.fullmatch(r"\*\*[^*]+\*\*", body):
            out.append({"group": body[2:-2].strip()})
        elif re.fullmatch(r"\*[^*]+\*", body):
            out.append({"heading": body[1:-1].strip()})
        elif "\t" in body:
            text, date = body.rsplit("\t", 1)
            out.append({"text": text.strip(), "date": date.strip()})
        else:
            out.append({"text": body})
    return out


def main(src: Path, dst: Path) -> None:
    data = yaml.safe_load(src.read_text())
    links = links_by_unit(src.parent / data["source"]["file"])
    missed: list[str] = []
    cv: dict = {"name": "", "sections": []}
    for s in data["sections"]:
        texts = [add_links(e["text"], links.get(e["source_index"], []), missed) for e in s["entries"]]
        entries = [{**e, "text": t} for e, t in zip(s["entries"], texts)]
        title = s["title"]
        if title == "(front matter)":
            cv["name"] = re.sub(r"\*", "", texts[0]).strip()
            continue
        sec: dict = {"title": title}
        if title in NO_RULE:
            sec["rule"] = False
        if title == "Contact Information":
            sec["contact"] = contact(texts)
        elif title == "References":
            sec["people"] = people(texts)
        elif len(entries) == 1 and "\t" not in texts[0]:
            sec["text"] = texts[0].strip()
        else:
            if title in SPACED:
                sec["spaced"] = True
            sec["items"] = items(entries)
        cv["sections"].append(sec)

    head = ("# The CV. Edit this file, then run operations/08-typst-pdf.sh to make the PDF.\n"
            "# *italic*, **bold**, [link text](https://...). An item is a line with an optional date on\n"
            "# the right; notes are the indented lines under it. group: is a bold heading inside a\n"
            "# section, heading: an italic one. Items appear in the order written here.\n"
            "# Put a line in single quotes if it contains \": \" or starts with a quote mark or *; write '' for a ' inside.\n\n")
    dst.write_text(head + yaml.safe_dump(cv, allow_unicode=True, sort_keys=False, width=1000))
    print(f"wrote {dst}")
    for m in missed:
        print(f"  link not placed (add by hand): {m}")


if __name__ == "__main__":
    a = sys.argv[1:]
    main(Path(a[0]) if a else ROOT / "inputs/cv-data.yml", Path(a[1]) if len(a) > 1 else ROOT / "typst/cv.yml")
