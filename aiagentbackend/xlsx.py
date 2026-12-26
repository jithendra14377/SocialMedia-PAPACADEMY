"""A tiny Excel (.xlsx) writer, so the daily report needs no extra package.

    data = workbook([("Admins", ["ID", "Name"], [[1001, "Suresh"]]), ...])   # bytes of a .xlsx file

Every sheet gets a coloured header that stays in view, a filter, lines, wrapped text and columns of a fitting width. Words such as Published and Failed
are green and red. A fourth value {"title": ..., "note": ...} puts two lines above the table. Numbers stay numbers. Printing: landscape, one page wide.
"""
import io
import re
import zipfile
from datetime import date, datetime
from xml.sax.saxutils import escape

_BAD = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def _col(n: int) -> str:
    s = ""
    n += 1
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


# cell styles, in the order of <cellXfs> below
HEAD, TITLE, NOTE, PLAIN, BAND, GOOD, BAD, WAIT = 1, 2, 3, 4, 5, 6, 7, 8
_GOOD = re.compile(r"(?:Yes|Published|Posted|Active|Approved)(?: \(test mode\))?$")
_BAD_WORD = re.compile(r"(?:Failed|Not made|Rejected.*|No, deleted|Deleted|Suspended|Frozen|Making failed)$")
_WAIT = re.compile(r"(?:Partly.*|No, scheduled|Scheduled|Waiting.*|Pending|No|Not published)$")
_STATUS = re.compile(r"posted\?|status|approval|result|content tab", re.I)          # only these columns get a colour


def _tone(v) -> int:
    t = str(v or "")
    return GOOD if _GOOD.match(t) else BAD if _BAD_WORD.match(t) else WAIT if _WAIT.match(t) else 0


def _cell(ref: str, v, style: int = 0) -> str:
    st = f' s="{style}"' if style else ""
    if v is None or v == "":
        return f'<c r="{ref}"{st}/>'
    if isinstance(v, bool):
        v = "Yes" if v else "No"
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return f'<c r="{ref}"{st}><v>{v}</v></c>'
    if isinstance(v, datetime):
        v = v.strftime("%d-%m-%Y %H:%M:%S")
    elif isinstance(v, date):
        v = v.strftime("%d-%m-%Y")
    elif isinstance(v, (list, tuple)):
        v = ", ".join(str(x) for x in v)
    text = escape(_BAD.sub("", str(v)))[:32000]
    return f'<c r="{ref}" t="inlineStr"{st}><is><t xml:space="preserve">{text}</t></is></c>'


def _sheet(header: list, rows: list, extra: dict) -> str:
    """extra: title and note = two lines above the table."""
    top = 3 if extra.get("title") else 1                             # the row of the header
    widths = [max(8, min(46, len(str(h)) + 5)) for h in header]      # room for the filter button
    for r in rows[:300]:
        for i, v in enumerate(r[:len(widths)]):
            longest = max((len(line) for line in str(v if v is not None else "").split("\n")), default=0)
            widths[i] = max(widths[i], min(46, longest + 2))
    cols = "".join(f'<col min="{i + 1}" max="{i + 1}" width="{w}" customWidth="1"/>' for i, w in enumerate(widths))
    out = []
    if top == 3:
        out += [f'<row r="1" ht="28" customHeight="1">{_cell("A1", extra["title"], TITLE)}</row>', f'<row r="2" ht="20" customHeight="1">{_cell("A2", extra.get("note", ""), NOTE)}</row>']
    out.append(f'<row r="{top}" ht="32" customHeight="1">' + "".join(_cell(f"{_col(i)}{top}", h, HEAD) for i, h in enumerate(header)) + "</row>")
    status = [bool(_STATUS.search(str(h))) for h in header]
    for n, r in enumerate(rows, top + 1):
        base = BAND if (n - top) % 2 == 0 else PLAIN                 # every second line is a little darker, so the eye stays in its line
        cells = [_cell(f"{_col(i)}{n}", v, (_tone(v) if i < len(status) and status[i] else 0) or base) for i, v in enumerate(r)]
        lines = max([1] + [sum(-(-max(1, len(x)) // max(1, int(widths[i]) - 1)) for x in str(v).split("\n")) for i, v in enumerate(r[:len(widths)]) if v not in (None, "")])
        out.append(f'<row r="{n}" ht="{min(300, 6 + 15 * lines)}" customHeight="1">' + "".join(cells) + "</row>")
    last = f"{_col(max(0, len(header) - 1))}{max(top, len(rows) + top)}"
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetPr><pageSetUpPr fitToPage="1"/></sheetPr>'
            f'<sheetViews><sheetView showGridLines="0" workbookViewId="0"><pane ySplit="{top}" topLeftCell="A{top + 1}" activePane="bottomLeft" state="frozen"/>'
            f'</sheetView></sheetViews><cols>{cols}</cols><sheetData>{"".join(out)}</sheetData>'
            f'<autoFilter ref="A{top}:{last}"/><pageMargins left="0.4" right="0.4" top="0.5" bottom="0.5" header="0.3" footer="0.3"/>'
            '<pageSetup paperSize="9" orientation="landscape" fitToWidth="1" fitToHeight="0"/></worksheet>')


def workbook(sheets: list[tuple]) -> bytes:
    names, used = [], set()
    for title, *_ in sheets:
        t = re.sub(r"[\[\]:*?/\\]", " ", title)[:31] or "Sheet"
        base, k = t, 2
        while t.lower() in used:
            t = f"{base[:28]} {k}"
            k += 1
        used.add(t.lower())
        names.append(t)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                   '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
                   + "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" '
                             'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                             for i in range(1, len(sheets) + 1)) + "</Types>")
        z.writestr("_rels/.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
                   'Target="xl/workbook.xml"/></Relationships>')
        z.writestr("xl/workbook.xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
                   + "".join(f'<sheet name="{escape(n, {chr(34): "&quot;"})}" sheetId="{i}" r:id="rId{i}"/>'
                             for i, n in enumerate(names, 1))
                   + "</sheets>"
                   + "</workbook>")
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   + "".join(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                             f'relationships/worksheet" Target="worksheets/sheet{i}.xml"/>' for i in range(1, len(sheets) + 1))
                   + f'<Relationship Id="rId{len(sheets) + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                     'relationships/styles" Target="styles.xml"/></Relationships>')
        z.writestr("xl/styles.xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                   '<fonts count="7"><font><sz val="11"/><name val="Calibri"/></font>'
                   '<font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>'
                   '<font><b/><sz val="16"/><color rgb="FF16294B"/><name val="Calibri"/></font>'
                   '<font><sz val="11"/><color rgb="FF55627A"/><name val="Calibri"/></font>'
                   + "".join(f'<font><b/><sz val="11"/><color rgb="{c}"/><name val="Calibri"/></font>' for c in ("FF14643A", "FFA31B1B", "FF7A5200")) + '</fonts>'
                   '<fills count="7"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
                   + "".join(f'<fill><patternFill patternType="solid"><fgColor rgb="{c}"/><bgColor indexed="64"/></patternFill></fill>'
                             for c in ("FF16294B", "FFF3F6FA", "FFDDF3E4", "FFFBDADA", "FFFFF0CC")) + '</fills>'
                   '<borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border><border>'
                   + "".join(f'<{side} style="thin"><color rgb="FFCBD3DF"/></{side}>' for side in ("left", "right", "top", "bottom")) + '<diagonal/></border></borders>'
                   '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
                   '<cellXfs count="9"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
                   + "".join(f'<xf numFmtId="0" fontId="{font}" fillId="{fill}" borderId="{line}" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">'
                             f'<alignment horizontal="{side}" vertical="{up}"{wrap}/></xf>' for font, fill, line, side, up, wrap in (
                                 (1, 2, 1, "center", "center", ' wrapText="1"'), (2, 0, 0, "left", "center", ""), (3, 0, 0, "left", "center", ""),
                                 (0, 0, 1, "left", "top", ' wrapText="1"'), (0, 3, 1, "left", "top", ' wrapText="1"'), (4, 4, 1, "center", "top", ' wrapText="1"'),
                                 (5, 5, 1, "center", "top", ' wrapText="1"'), (6, 6, 1, "center", "top", ' wrapText="1"'))) + '</cellXfs>'
                   '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
                   '</styleSheet>')
        for i, (_, header, rows, *extra) in enumerate(sheets, 1):
            z.writestr(f"xl/worksheets/sheet{i}.xml", _sheet(header, rows, extra[0] if extra else {}))
    return buf.getvalue()
