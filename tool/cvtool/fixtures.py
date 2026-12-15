"""Synthetic documents for tests and demonstrations. Every person, title and journal in them is invented.

Results on these files show that the commands do what they say. They say nothing about how any real CV,
draft or journal will fare.
"""

from __future__ import annotations

from pathlib import Path

from .mkdocx import TAB, para, sect_xml, table, write_docx

ENTRY = {"left": 720, "hanging": 720, "tabs": ((720, "left"), (9000, "right")), "font": "Garamond", "size": 22}


def synth_cv(path: Path) -> Path:
    def pub(year, title, journal, rest):
        return para([year, TAB, f"“{title},” ", (journal, "i"), rest], **ENTRY)

    def talk(year, text):
        return para([year, TAB, text], **ENTRY)

    def edu(year, degree, place):
        return [para(year, font="Garamond", size=22), para([degree + ", ", (place, "i")], font="Garamond", size=22)]

    blocks = [
        para([("Ada Synthetic", "b")], font="Garamond", size=32),
        para("Department of Examples · Example University · ada@example.org", font="Garamond", size=22),
        para("Education", style="Heading1"),
        table([edu("2015", "PhD, Political Theory", "University of Examples"),
               edu("2009", "MPhil, Intellectual History", "Example College"),
               edu("2007", "BA, History", "Sample University")], widths=(1440, 7920)),
        para("Publications", style="Heading1"),
        pub("2023", "A Synthetic Article", "Journal of Examples", " 12 (2023): 1–20."),
        pub("2021", "Another Invented Piece", "Review of Samples", " 8 (2021): 45–67."),
        pub("2019", "The First Fabricated Essay", "Journal of Examples", " 5 (2019): 101–130."),
        para("TALKS", font="Garamond", size=22),
        talk("2024", "“Talk One,” Example University"),
        para(),
        talk("2022", "“Talk Two,” Sample Institute"),
        para(),
        talk("2020", "“Talk Three,” Workshop on Placeholders"),
        para(),
    ]
    return write_docx(path, blocks)


def synth_cv_two_column(path: Path) -> Path:
    """A CV laid out in two columns: labels in a narrow column, lined up with the entries of a wide one by
    blank lines, the text running from the wide column of page 1 into the narrow column of page 2.

    10-point Garamond, 20 lines to a column (18 on page 1 below the name, as Word measures it; the first
    line of page 1's wide column is the column break's paragraph mark, so each entry sits beside its label). Page 1: Education (two
    degrees, then a double blank line), Publications (seven, one line each, a blank line between them, the
    third a link), full to its last line. Page 2: one more publication, a double blank line, Talks (three),
    and room to spare.
    """
    f = {"font": "Garamond", "size": 20}
    wide = {"tabs": ((7000, "right"),), **f}
    blank = para(**f)
    page, margins = (12240, 7480), (1440, 1440, 1440, 1440)
    pub = lambda n, title: para([f"20{n:02d}. “{title},” ", ("Journal of Examples", "i"), f" {n}: 1–20."], **wide)
    linked = ('<w:p><w:pPr><w:tabs><w:tab w:val="right" w:pos="7000"/></w:tabs></w:pPr>'
              '<w:r><w:rPr><w:rFonts w:ascii="Garamond" w:hAnsi="Garamond"/><w:sz w:val="20"/></w:rPr><w:t xml:space="preserve">2019. </w:t></w:r>'
              '<w:hyperlink r:id="rId9"><w:r><w:rPr><w:rStyle w:val="Hyperlink"/><w:rFonts w:ascii="Garamond" w:hAnsi="Garamond"/>'
              '<w:sz w:val="20"/></w:rPr><w:t>“A Linked Article with a Title Longer than the Rest of the Entry”</w:t></w:r></w:hyperlink>'
              '<w:r><w:rPr><w:rFonts w:ascii="Garamond" w:hAnsi="Garamond"/><w:sz w:val="20"/></w:rPr><w:t xml:space="preserve">, </w:t></w:r>'
              '<w:r><w:rPr><w:rFonts w:ascii="Garamond" w:hAnsi="Garamond"/><w:i/><w:sz w:val="20"/></w:rPr><w:t>Review</w:t></w:r>'
              '<w:r><w:rPr><w:rFonts w:ascii="Garamond" w:hAnsi="Garamond"/><w:sz w:val="20"/></w:rPr><w:t xml:space="preserve"> 3: 4–5.</w:t></w:r></w:p>')
    column_break = '<w:p><w:r><w:rPr><w:rFonts w:ascii="Garamond" w:hAnsi="Garamond"/><w:sz w:val="20"/></w:rPr><w:br w:type="column"/></w:r></w:p>'
    first_section = f'<w:p><w:pPr>{sect_xml(page, margins)}</w:pPr></w:p>'

    blocks = [para([("Ada Synthetic", "b")], font="Garamond", size=32), first_section]
    # page 1, narrow column: 17 lines, the labels beside the first entry of their section
    blocks += [blank, para("Education", **f), blank, blank, para("Publications", **f)] + [blank] * 11 + [column_break]
    # page 1, wide column: 17 lines
    blocks += [para(["2015", TAB, "PhD, Political Theory, ", ("University of Examples", "i")], **wide),
               para(["2009", TAB, "MA, Intellectual History, ", ("Example College", "i")], **wide), blank, blank]
    blocks += [pub(23, "A Synthetic Article"), blank, pub(22, "Another Invented Piece"), blank, linked, blank,
               pub(18, "A Fourth Fabrication"), blank, pub(17, "A Fifth Fiction"), blank, pub(16, "A Sixth Sample"), blank,
               pub(15, "The Seventh and Earliest on This Page")]
    # page 2, narrow column: 20 lines, Talks beside the first talk
    blocks += [blank] * 3 + [para("Talks", **f)] + [blank] * 16
    # page 2, wide column
    blocks += [pub(14, "The Eighth, Carried Over"), blank, blank,
               para(["“Talk One,” Example University", TAB, "2024"], **wide),
               para(["“Talk Two,” Sample Institute", TAB, "2022"], **wide),
               para(["“Talk Three,” Workshop on Placeholders", TAB, "2020"], **wide)]
    cols = ('<w:type w:val="continuous"/><w:cols w:num="2" w:space="400" w:equalWidth="0">'
            '<w:col w:w="1800" w:space="400"/><w:col w:w="7000"/></w:cols>')
    link = ('<Relationship Id="rId9" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" '
            'Target="https://example.org/article" TargetMode="External"/>')
    return write_docx(path, blocks, page=page, margins=margins, sect_extra=cols, rels_extra=link)



