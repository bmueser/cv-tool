// The CV's layout. The text is in a YAML file (cv.yml by default):
//   typst compile --font-path <fonts> --input data=cv.yml typst/cv.typ out.pdf
// operations/08-typst-pdf.sh does this. Measurements are the Word CV's.

#let data = yaml(sys.inputs.at("data", default: "cv.yml"))

// Word CV geometry: A4, 12.5 mm side margins, a 22.8 mm column for section names,
// 12.6 mm between the columns, entries 140 mm wide (to the right-aligned tab stop).
#let label-w = 22.8mm
#let gap-w = 12.6mm
#let body-w = 140mm
#let lh = 1.125em         // one line: Garamond's single line spacing in Word
#let indent = 10mm        // one tab stop in from the left (567 twips)

#set page(
  paper: "a4",
  margin: (top: 25.4mm, bottom: 25.4mm, left: 12.5mm, right: 210mm - 12.5mm - label-w - gap-w - body-w),
  footer: context align(right, counter(page).display()),
  footer-descent: 40%,
)
// No kerning: Word sets this CV without it (Garamond's f-space pair would widen "of P").
#set text(font: "Garamond", size: 10pt, top-edge: 0.82em, bottom-edge: -0.305em, hyphenate: false, kerning: false)
#set par(leading: 0pt, spacing: 0pt, justify: false)
#show link: set text(fill: rgb("#1a5fb4"))
#show link: underline

#let blank(n: 1) = v(n * lh, weak: false)

// *italic*, **bold**, ***both***, [text](url); anything else is printed as written.
#let md = regex("\\[([^\\]]+)\\]\\(([^)\\s]+)\\)|\\*\\*\\*(.+?)\\*\\*\\*|\\*\\*(.+?)\\*\\*|\\*(.+?)\\*")
#let fmt(s) = {
  if s == none { return [] }
  let s = str(s)
  let out = []
  let pos = 0
  for m in s.matches(md) {
    out += s.slice(pos, m.start)
    let c = m.captures
    out += if c.at(0) != none { link(c.at(1), fmt(c.at(0))) }
      else if c.at(2) != none { strong(emph(fmt(c.at(2)))) }
      else if c.at(3) != none { strong(fmt(c.at(3))) }
      else { emph(fmt(c.at(4))) }
    pos = m.end
  }
  out + s.slice(pos)
}

// One item: text on the left, date flush right on its first line, notes indented below.
#let item(it, m) = block(breakable: false, {
  m
  let date = it.at("date", default: none)
  if date == none { fmt(it.text) } else {
    grid(columns: (1fr, auto), column-gutter: 1.2em, fmt(it.text), fmt(date))
  }
  for n in it.at("notes", default: ()) {
    let (t, k) = if type(n) == dictionary { (n.text, n.at("indent", default: 1)) } else { (n, 1) }
    pad(left: k * indent, fmt(t))
  }
})

#let items(list, spaced) = {
  for (i, it) in list.enumerate() {
    let head = "group" in it or "heading" in it
    if i > 0 and (spaced or head) { blank() }
    // The app marks an entry to learn which page it falls on (typst query "<mark>").
    let m = if it.at("mark", default: false) { context [#metadata(here().page()) <mark>] }
    if "group" in it { block(sticky: true, { m; strong(fmt(it.group)) }) }
    else if "heading" in it { block(sticky: true, { m; emph(fmt(it.heading)) }) }
    else { item(it, m) }
  }
}

#let contact(c) = grid(
  columns: (1fr, auto),
  c.address.map(fmt).join(linebreak()),
  align(right, c.details.map(d => [#emph(d.label + ":") #fmt(d.text)]).join(linebreak())),
)

#let people(ps) = grid(
  columns: (82.5mm, 1fr),   // second column at the Word tab stop (4680 twips)
  row-gutter: lh,
  ..ps.map(p => p.map(fmt).join(linebreak())),
)

#let section(s, first) = {
  if not first {
    if s.at("rule", default: true) {
      // Weak spacing disappears at the top of a page, and so does the rule: a section that starts
      // a page starts at the top margin, as in Word.
      v(2 * lh, weak: true)
      block(sticky: true, context {
        if here().position().y > 25.4mm + 1pt {
          grid(columns: (label-w + gap-w, body-w), [], line(length: 100%, stroke: 0.6pt))
          v(1.6 * lh)
        }
      })
    } else { blank() }
  }
  let body = if "contact" in s { contact(s.contact) }
    else if "people" in s { people(s.people) }
    else if "text" in s { fmt(s.text) }
    else { items(s.items, s.at("spaced", default: false)) }
  grid(columns: (label-w, body-w), column-gutter: gap-w, fmt(s.title), body)
}

// The name sits higher on the first page, as in the Word CV (its first section has a 12.7 mm top margin).
#v(-12.7mm, weak: false)
#align(center, text(size: 18pt, weight: "bold", data.name))
#v(0.6em)
#line(length: 100%, stroke: 0.6pt)
#v(1.2em)

#for (i, s) in data.sections.enumerate() { section(s, i == 0) }
