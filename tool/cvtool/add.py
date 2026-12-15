"""Add one line to the CV from a form (``cv sections``, ``cv entries``, ``cv add``).

The data file keeps every line added so far. Each ``cv add`` puts one more line in it, writes a
new copy of the CV from the unchanged source with all of them, and saves the data file only when
that copy was written. ``|`` in the form's text stands for a tab (the next column or table cell).
"""

from __future__ import annotations

import re
import shutil
import tempfile
import time
from pathlib import Path

import yaml

from cvtool.render import output_name, render

TAB = " | "


def _load(cv_yml: Path) -> tuple[str, dict]:
    """The data, and the comment block at the top of the file (kept when the file is saved)."""
    text = cv_yml.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    n = next((i for i, l in enumerate(lines) if not l.startswith("#")), len(lines))
    return "".join(lines[:n]) + ("\n" if n else ""), yaml.safe_load(text)


def _save(cv_yml: Path, header: str, data: dict) -> None:
    cv_yml.write_text(header + yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=200), encoding="utf-8")


def _section(data: dict, title: str) -> dict:
    for s in data["sections"]:
        if s["title"] == title:
            return s
    raise SystemExit(f"no section called {title!r}")


def shown(text: str) -> str:
    """An entry as the form shows it: tabs as ' | ', no line breaks."""
    return re.sub(r"\s*\t\s*", TAB, text.strip("\t ")).replace("\n", " ").strip() if text.strip() else ""


def sections(cv_yml: Path) -> list[str]:
    return [s["title"] for s in _load(cv_yml)[1]["sections"] if s.get("entries") and s["title"] != "(front matter)"]


def entries(cv_yml: Path, title: str) -> list[str]:
    return [shown(e["text"]) or "(blank)" for e in _section(_load(cv_yml)[1], title)["entries"]]


def _runs(e: dict) -> str:
    m = re.search(r"runs=(\S+)", e.get("fingerprint", ""))
    return m.group(1) if m else ""


def _model(entries: list[dict], pos: int, text: str) -> str | None:
    """The id whose format a new line at `pos` copies: the nearest existing entry above (then below)
    with as many tabs as the line, passing over sub-headings set wholly in bold or italic."""
    tabs = text.count("\t")
    heading = lambda e: _runs(e) in ("bold", "italic", "bold|italic") and "\t" not in e["text"]
    near = sorted(((i, e) for i, e in enumerate(entries) if e.get("id")), key=lambda p: (p[0] >= pos, abs(p[0] + 0.5 - pos)))
    for ok in (lambda e: e["text"].count("\t") == tabs and not heading(e), lambda e: not heading(e)):
        found = next((e for _, e in near if ok(e)), None)
        if found:
            return found["id"]
    return None


def _trash(path: Path) -> Path:
    bin_ = Path.home() / ".Trash"
    dest = bin_ / path.name
    if dest.exists():
        dest = bin_ / f"{path.stem} {time.strftime('%H.%M.%S')}{path.suffix}"
    shutil.move(str(path), dest)
    return dest


def add(cv_yml: Path, title: str, after: int, text: str, source: Path, out_root: Path,
        replace: bool = False, preview: bool = False, approve: bool = False, echo=print) -> Path:
    """Put `text` in section `title` after its `after`-th entry (0: at the top), then write the CV.
    With `replace`, this month's earlier copy goes to the Trash first, as every copy holds all lines.
    With `preview`, the copy goes to out_root/.preview/ (emptied first) as "Preview – <name>.docx",
    and nothing else changes: the data file is not saved and nothing goes to the Trash.
    With `approve`, the copy becomes the CV in the source's folder, named for today
    (`Name_CV_14 December 2026.docx`); the source and the data file as they were go to `.earlier/`
    in that folder, and the data file is read afresh from the new CV. Nothing goes to out_root."""
    text = re.sub(r"\s*\|\s*", "\t", text.strip())
    if not text.replace("\t", "").strip():
        raise SystemExit("the line is empty")
    header, data = _load(cv_yml)
    items = _section(data, title)["entries"]
    if not 0 <= after <= len(items):
        raise SystemExit(f"{title!r} has {len(items)} entries; cannot put a line after number {after}")
    entry = {"text": text}
    like = _model(items, after, text)
    if like:
        entry["like"] = like
    items.insert(after, entry)
    return _make(cv_yml, header, data, source, out_root, re.escape(f"{text!r}"), replace, preview, approve, echo)


HEADING = re.compile(r"\*{1,3}[^*|]+\*{1,3}\s*")


def span(cv_yml: Path, title: str, number: int) -> int:
    """How many lines the entry at line `number` holds: a line with a date column, and the plain lines
    under it (a talk's venue, a grant's participants) up to the next dated line, heading or blank."""
    lines = entries(cv_yml, title)
    i, n = number - 1, 1
    if TAB not in lines[i]:
        return 1
    while i + n < len(lines) and lines[i + n] != "(blank)" and TAB not in lines[i + n] and not HEADING.fullmatch(lines[i + n]):
        n += 1
    return n


def remove(cv_yml: Path, title: str, number: int, source: Path, out_root: Path, count: int = 1,
           replace: bool = False, preview: bool = False, approve: bool = False, echo=print) -> Path:
    """Take `count` lines from the `number`-th (from 1) out of section `title`, then write the CV as
    `add` does. The pages keep their places: blank lines go in below, as for an entry that got shorter."""
    header, data = _load(cv_yml)
    items = _section(data, title)["entries"]
    if not (1 <= number and number + count - 1 <= len(items) and count >= 1):
        raise SystemExit(f"{title!r} has {len(items)} lines; there are no lines {number} to {number + count - 1}")
    first = items[number - 1]
    for k in reversed(range(number - 1, number - 1 + count)):
        if items[k].get("id"):
            items[k]["remove"] = True
        else:
            items.pop(k)  # a line added but never approved: it only leaves the data
    return _make(cv_yml, header, data, source, out_root, r"- \[.*?\] " + re.escape(f"{first['text']!r}"),
                 replace, preview, approve, echo)


def _make(cv_yml: Path, header: str, data: dict, source: Path, out_root: Path, marker: str,
          replace: bool, preview: bool, approve: bool, echo) -> Path:
    """Write the CV from `data` (see `add`); `marker` finds the changed line in the report for its page."""
    tmp = Path(tempfile.mkdtemp())
    try:
        trial = tmp / cv_yml.name
        _save(trial, header, data)
        name = output_name(source)
        if approve:  # made aside, then moved in beside the CV it replaces
            out_root, preview, replace, name = tmp / "made", False, False, output_name(source, day=True)
        if preview:
            out_root, name, replace = out_root / ".preview", f"Preview – {name}", False
            shutil.rmtree(out_root, ignore_errors=True)
        previous = out_root / f"{name}.docx"
        moved = _trash(previous) if replace and previous.exists() else None
        try:
            target = render(trial, source, out_root, echo=echo, reflow=True, name=name)
        except SystemExit:
            if moved:
                shutil.move(str(moved), previous)
            raise
        report = max((out_root / ".runs").glob("*/report.txt"), key=lambda p: p.stat().st_mtime).read_text(encoding="utf-8")
        if not re.search(r"^refused\s+0$", report, re.M):
            target.unlink()
            if moved:
                shutil.move(str(moved), previous)
            reasons = [l.split(": ", 1)[-1] for l in report.splitlines() if l.startswith("! REFUSED")]
            raise SystemExit("Nothing was changed: " + ("; ".join(reasons) or "an entry was refused"))
        m = re.search(marker + r"\n.*?, page (\d+)", report)
        if m:
            echo(f"page: {m.group(1)}")
        _check_layout(source, target, echo)
        if preview:
            return target
        if approve:
            return _approve(target, source, cv_yml, echo)
        _save(cv_yml, header, data)
        if moved:
            echo(f"earlier copy moved to the Trash: {moved.name}")
        return target
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _check_layout(source: Path, target: Path, echo) -> None:
    """Measure the new CV as Word lays it out (real font widths, see columns.measured_lines) and refuse it,
    removing it, if a section name no longer sits beside its section, or a section name went missing or
    appeared, where the CV it was made from had them right."""
    from cvtool.columns import alignment
    before_pages, before_names, before_bad = alignment(source)
    pages, names, bad = alignment(target)
    if not pages:
        return
    echo(f"pages: {before_pages} -> {pages}" if pages != before_pages else f"pages: {pages}")
    new_bad = [b for b in bad if b not in before_bad]
    if names != before_names:
        lost = [n for n in before_names if n not in names]
        new_bad.append("the section names would read differently: " + (", ".join(lost) + " lost" if lost else ", ".join(names)))
    if new_bad:
        target.unlink(missing_ok=True)
        raise SystemExit("Nothing was changed: in Word the pages would no longer line up: " + "; ".join(new_bad))


def context(cv_yml: Path, title: str, after: int, text: str, around: int = 2) -> list[str]:
    """The new line among its neighbours, as the form shows them: the new one marked with ▶."""
    lines = entries(cv_yml, title)
    above = [f"    {t}" for t in lines[max(0, after - around):after]]
    below = [f"    {t}" for t in lines[after:after + around]]
    return above + [f"▶  {' '.join(text.split())}"] + below


def _keep(path: Path, folder: Path) -> Path:
    """Move `path` into `folder` without overwriting anything there."""
    folder.mkdir(exist_ok=True)
    dest = folder / path.name
    if dest.exists():
        dest = folder / f"{path.stem} (kept {time.strftime('%Y-%m-%d %H.%M.%S')}){path.suffix}"
    shutil.move(str(path), dest)
    return dest


def _approve(made: Path, source: Path, cv_yml: Path, echo) -> Path:
    from cvtool.extract import extract
    inputs = source.parent
    new = inputs / made.name
    earlier = inputs / ".earlier"
    kept = _keep(source, earlier)
    if new.exists():  # an earlier update today
        _keep(new, earlier)
    shutil.move(str(made), new)
    old_data = earlier / f"{cv_yml.stem} before {new.stem}{cv_yml.suffix}"
    old_data = old_data if not old_data.exists() else old_data.with_stem(f"{old_data.stem} {time.strftime('%H.%M.%S')}")
    shutil.move(str(cv_yml), old_data)
    try:
        extract(new, cv_yml, echo=lambda *a, **k: None)
    except BaseException:
        shutil.copy2(old_data, cv_yml)  # the data as it was, so nothing is left half-done
        raise
    echo(f"approved {new}")
    echo(f"earlier version kept as {kept}")
    return new


def context_removed(cv_yml: Path, title: str, number: int, count: int = 1, around: int = 2) -> list[str]:
    """The lines to remove among their neighbours: those going marked with ✕."""
    lines = entries(cv_yml, title)
    i, j = number - 1, number - 1 + count
    return ([f"    {t}" for t in lines[max(0, i - around):i]] + [f"✕  {t}" for t in lines[i:j]]
            + [f"    {t}" for t in lines[j:j + around]])
