"""Suggest where a new line goes from a short description and a date, without any outside service.

The section comes from words in the description ("course", "article", "talk"…) matched to the
section titles, then from the words it shares with each section's lines. The place comes from
the date: the section's own order (newest first, or oldest first) is read from the dates in its
lines, and the new line goes where its date falls. The line is written in its neighbour's pattern:
"text | date" when the neighbour has the date in a column on the right, "date | text" when on the
left, "text (date)" when it has no columns. Everything here is a suggestion the user confirms.
"""

from __future__ import annotations

import re
from pathlib import Path

from cvtool.add import _load, _section, sections, shown

# what a description says -> what a section title says
KINDS = [
    (r"\b(teach\w*|taught|course|class|seminar|tutorial|thesis|advis\w*|supervis\w*|section leader|teaching fellow)\b",
     r"teach"),
    (r"\b(article|book|chapter|review|journal|essay|publish\w*|edited|volume|forthcoming|translation)\b", r"publication"),
    (r"\b(talk|lecture|conference|panel|presented|presentation|keynote|workshop|colloquium|symposium|paper at)\b",
     r"presentation|talk|lecture"),
    (r"\b(grant|fellowship|fellow|award\w*|prize|scholarship|honou?r)\b", r"grant|fellowship|award|honou?r"),
    (r"\b(committee|referee|reviewer|organi[sz]ed|organi[sz]er|convener|service|editorial board)\b", r"service"),
    (r"\b(member|membership|association|society)\b", r"organi[sz]ation|membership"),
    (r"\b(lecturer|professor|postdoc\w*|appointed|appointment|position|director)\b", r"appointment|employment|position"),
    (r"\b(degree|ph\.?d|m\.?a\.?|b\.?a\.?|diploma|summer school|studied)\b", r"education"),
]
TERMS = {"winter": 1, "spring": 4, "summer": 7, "fall": 10, "autumn": 10}
MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
STOP = set("a an and at by for from in into of on or the to with my i will be is was new".split())


def _sub(text: str, end: int) -> int:
    """The term or month just before position `end` (0 when none)."""
    m = re.search(r"([A-Za-z]+)\.?[\s,]*$", text[:end])
    w = m.group(1).lower() if m else ""
    return TERMS.get(w) or MONTHS.get(w[:3], 0) if w else 0


def dates(text: str) -> list[tuple[int, int]]:
    """Every date in `text` as (year, month or term); "Present" and "Forthcoming" count as the future."""
    found, last = [], None
    for m in re.finditer(r"\b((?:19|20)\d\d)(?:\s*[-–/]\s*(\d\d)(?!\d))?\b", text):
        sub = _sub(text, m.start())
        if not sub and last and re.fullmatch(r"\s*,\s*", text[last[0]:m.start()]):
            sub = last[1]  # Fall 2024, 2025: the term carries over
        found.append((int(m.group(1)), sub))
        if m.group(2):  # 2025-26
            found.append((int(m.group(1)) // 100 * 100 + int(m.group(2)), sub))
        last = (m.end(), sub)
    if re.search(r"\b(present|forthcoming|ongoing|current)\b", text, re.I):
        found.append((9999, 0))
    return found


def when(text: str) -> tuple[int, int] | None:
    """The latest date in `text`."""
    d = dates(text)
    return max(d) if d else None


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]{3,}", text.lower()) if w not in STOP}


def word_lines(cv_yml: Path) -> dict[str, list[str]]:
    """The Word CV's data as {section title: its lines as the form shows them}."""
    _, data = _load(cv_yml)
    return {t: [shown(e["text"]) for e in _section(data, t)["entries"]] for t in sections(cv_yml)}


def rank(secs: dict[str, list[str]], description: str) -> list[str]:
    """Section titles, the likeliest home for `description` first."""
    said = _words(description)

    def score(title: str) -> float:
        s = 0.0
        for says, titled in KINDS:
            if re.search(says, description, re.I) and re.search(titled, title, re.I):
                s += 10
        lines = " ".join(secs[title])
        s += len(said & _words(lines)) / (1 + len(_words(lines)) ** 0.25)
        return s

    return sorted(secs, key=lambda t: -score(t))


def rank_sections(cv_yml: Path, description: str) -> list[str]:
    return rank(word_lines(cv_yml), description)


def place(lines: list[str], new: tuple[int, int]) -> int:
    """How many lines the new one follows, so that it sits where its date falls."""
    dated = [(i, when(t)) for i, t in enumerate(lines) if when(t)]
    if not dated:
        return len(lines)
    steps = [(a[1] > b[1]) - (a[1] < b[1]) for a, b in zip(dated, dated[1:])]
    newest_first = sum(steps) >= 0
    if newest_first:
        older = next((i for i, d in dated if d <= new), None)
        return older if older is not None else dated[-1][0] + 1
    later = next((i for i, d in dated if d > new), None)
    return later if later is not None else dated[-1][0] + 1


def compose(neighbour: str, what: str, date: str) -> str:
    """The new line in the pattern of `neighbour` (as shown: tabs as ' | ')."""
    parts = neighbour.split(" | ") if neighbour else [""]
    if len(parts) >= 2:
        if when(parts[0]) and not when(parts[-1]):
            return f"{date} | {what}"
        return f"{what} | {date}"
    m = re.match(r"((?:19|20)\d\d)(\.|:|,)?\s", parts[0])
    if m:  # 2026. “Title”
        return f"{date}{m.group(2) or ''} {what}"
    return f"{what} ({date})"


def suggest(cv_yml: Path, what: str, date: str, section: str | None = None) -> dict:
    return suggest_in(word_lines(cv_yml), what, date, section)


def suggest_in(secs: dict[str, list[str]], what: str, date: str, section: str | None = None) -> dict:
    """The suggestion for sections given as {title: lines} (Word data or the Typst cv.yml)."""
    said = what.strip()  # the whole description chooses the section; a "Course:" label is not part of the line
    what = re.sub(r"^\s*(course|class|article|book|chapter|talk|lecture|grant|award|fellowship)\s*:\s*", "", said, flags=re.I)
    if not what:
        raise SystemExit("Say what it is")
    if not date.strip() or date.strip().lower() == "other":
        return in_progress_in(secs, what)
    new = when(date)
    if new is None:
        raise SystemExit(f"No year in {date!r}; write it like Summer 2027, March 2027 or 2027, or choose Other")
    ranked = rank(secs, said)
    section = section or ranked[0]
    lines = secs[section]
    after = place(lines, new)
    headings = lambda t: re.fullmatch(r"\*{1,3}[^*|]+\*{1,3}\s*", t or "")
    neighbour = ""
    for i in range(after - 1, -1, -1):  # above, within the same group: a sub-heading ends the group
        if headings(lines[i]):
            break
        if lines[i]:
            neighbour = lines[i]
            break
    if not neighbour:
        neighbour = next((t for t in lines[after:] if t and not headings(t)), "")
    return {"section": section, "after": after, "after_line": lines[after - 1] if after else "",
            "text": compose(neighbour, what.strip(), date.strip()), "others": [t for t in ranked if t != section]}


WIP = re.compile(r"works?\s+in\s+progress|in\s+preparation|current\s+projects", re.I)


def in_progress(cv_yml: Path, what: str) -> dict:
    return in_progress_in(word_lines(cv_yml), what)


def in_progress_in(secs: dict[str, list[str]], what: str) -> dict:
    """An undated line ("Other"): at the end of the Works in progress group, as a plain title."""
    for title, lines in secs.items():
        head = next((i for i, t in enumerate(lines) if WIP.search(t) and len(t) < 60), None)
        if head is None:
            continue
        end = next((i for i in range(head + 1, len(lines)) if re.fullmatch(r"\*{1,3}[^*|]+\*{1,3}\s*", lines[i])), len(lines))
        while end > head + 1 and not lines[end - 1].strip():
            end -= 1
        return {"section": title, "after": end, "after_line": lines[end - 1], "text": what.strip(), "others": []}
    raise SystemExit("The CV has no Works in progress heading; give a date, or use Step by step")
