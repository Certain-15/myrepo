"""Converts between the table formats file downloads are offered in — the
engine behind ?file_format= on every (non-sample) file download
(base.file_downloads), so the frontend can offer the same CSV / Excel / PDF
choice everywhere:
  - a stored .csv into an .xlsx (xlsx_from_csv),
  - an .xlsx into a .csv (csv_from_xlsx — a report workbook, mostly),
  - an .xlsx without some of its columns (xlsx_without_columns — a report
    without its Final columns).

The CSV is streamed row by row into a write-only workbook, so a 20-30 MB
scan file is never held in memory as one string or one list of rows.
"""

import csv
import datetime
import io
import itertools
import re
import zipfile
from decimal import Decimal

import openpyxl
from openpyxl.cell import WriteOnlyCell
from openpyxl.cell.cell import ERROR_CODES, ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from base.file_parsers import split_title_rows
from base.utils import CustomException
from base.strings import MULTI_TABLE_NOT_CSV

# Excel's own sheet size. Past it Excel opens the workbook truncated, so the
# conversion is refused up front and the caller is pointed at the CSV.
EXCEL_MAX_ROWS = 1_048_576

MAX_SHEET_TITLE_LENGTH = 31
DEFAULT_SHEET_TITLE = "Sheet1"
_SHEET_TITLE_FORBIDDEN = re.compile(r"[\\/?*\[\]:]")

# Only numbers Excel shows exactly as the CSV wrote them become real numbers
# (so Qty/Rate/Value columns sum): no leading zero, at most 11 integer digits.
# Barcodes (12-13 digits) and zero-padded codes stay text — Excel's General
# format would show them in scientific notation or drop the zeros.
_SAFE_NUMBER = re.compile(r"^-?(0|[1-9]\d{0,10})(\.\d+)?$")


def _sheet_title(text):
    # rack numbers and task names are user data, and openpyxl raises
    # ValueError on any of \ / ? * [ ] : in a sheet title
    title = _SHEET_TITLE_FORBIDDEN.sub("-", str(text or ""))
    return title[:MAX_SHEET_TITLE_LENGTH].strip() or DEFAULT_SHEET_TITLE


def _excel_cell(sheet, text):
    if text == "":
        return None
    if _SAFE_NUMBER.match(text):
        return Decimal(text) if "." in text else int(text)
    # control characters (a scanner's GS separator, say) can't be stored in
    # the file at all — openpyxl would raise and fail the whole download
    text = ILLEGAL_CHARACTERS_RE.sub("", text)
    if text.startswith("=") or text in ERROR_CODES:
        # openpyxl writes "=..." as a live formula and "#N/A" etc. as an
        # error value; a CSV cell is data, so it is forced to stay text
        # (otherwise an uploaded "=HYPERLINK(...)" would run in Excel)
        cell = WriteOnlyCell(sheet, value=text)
        cell.data_type = "s"
        return cell
    return text


def xlsx_from_csv(fileobj, *, sheet_title):
    """Convert a .csv (opened for reading bytes) into a one-sheet .xlsx
    named `sheet_title`. Returns bytes. `fileobj` is left open — closing it
    is the caller's job, as with base.pdf_export.pdf_from_file."""
    # utf-8-sig strips the BOM Excel puts on its own CSVs, the same way the
    # upload parser and the PDF export read them
    text = io.TextIOWrapper(fileobj, encoding="utf-8-sig", errors="replace", newline="")
    try:
        # counted before anything is written: a file over the limit gets its
        # 400 in about a second instead of after a minute of conversion
        if sum(1 for _ in csv.reader(text)) > EXCEL_MAX_ROWS:
            raise CustomException(
                f"This file has more rows than Excel can hold ({EXCEL_MAX_ROWS:,}). "
                "Download the original CSV instead."
            )
        text.seek(0)

        workbook = openpyxl.Workbook(write_only=True)
        sheet = workbook.create_sheet(title=_sheet_title(sheet_title))
        for row in csv.reader(text):
            sheet.append([_excel_cell(sheet, value) for value in row])
        buffer = io.BytesIO()
        workbook.save(buffer)
        return buffer.getvalue()
    finally:
        # without this the wrapper would close `fileobj` when it is
        # garbage-collected
        text.detach()


# ---------------------------------------------------------------- from .xlsx
# A report workbook (reporting.services) written back out — as one CSV, or
# without some of its columns. Every sheet is streamed: read-only in,
# write-only out, one row in memory at a time, so a 600k-row Physical
# Scanning Sheet costs no more memory than a 10-row summary.

TITLE_FONT = Font(bold=True, size=13)
BOLD_FONT = Font(bold=True)
# a report's header row: bold on a light grey band, ruled off from the rows
HEADER_FILL = PatternFill("solid", fgColor="E7EAEE")
HEADER_BORDER = Border(bottom=Side(style="medium", color="8A94A3"))
HEADER_ALIGNMENT = Alignment(vertical="center")


def style_header_cell(cell):
    cell.font = BOLD_FONT
    cell.fill = HEADER_FILL
    cell.border = HEADER_BORDER
    cell.alignment = HEADER_ALIGNMENT


# A report column is as wide as its header or its widest value among the
# first WIDTH_SAMPLE_ROWS rows (Excel can't size columns to their content on
# its own, and openpyxl writes no widths), within these bounds — so a rack
# code or a category isn't cut off and a long description doesn't take the
# whole screen.
WIDTH_SAMPLE_ROWS = 500
MIN_COLUMN_WIDTH = 8
MAX_COLUMN_WIDTH = 50


def _display_text(value):
    """`value` roughly as Excel shows it — for sizing its column."""
    if isinstance(value, bool) or value is None:
        return _csv_value(value)
    if isinstance(value, (int, float, Decimal)):
        return f"{float(value):.2f}".rstrip("0").rstrip(".")
    return _csv_value(value)


def column_widths(header, rows):
    """The width of each of `header`'s columns, from the header itself and
    the first WIDTH_SAMPLE_ROWS of `rows` (sequences of cell values)."""
    # a bold header is about a tenth wider than plain text
    widths = [len(str(h if h is not None else "")) * 1.1 for h in header]
    for row in itertools.islice(rows, WIDTH_SAMPLE_ROWS):
        for i, value in enumerate(row[: len(widths)]):
            widths[i] = max(widths[i], len(_display_text(value)))
    return [
        round(min(max(w + 3, MIN_COLUMN_WIDTH), MAX_COLUMN_WIDTH), 1) for w in widths
    ]


def title_merges(title_count, column_count):
    """The ranges that merge each of a sheet's `title_count` title lines
    across its table's `column_count` columns, so the title block lines up
    with the table under it, however wide that is."""
    if column_count < 2:
        return []
    last = get_column_letter(column_count)
    return [f"A{n}:{last}{n}" for n in range(1, title_count + 1)]


def _with_merges(content, merges_by_sheet):
    """`content` (an .xlsx written in write-only mode, which can't merge
    cells) with `merges_by_sheet` — one list of ranges per sheet, in sheet
    order — added: a <mergeCells> element right after each sheet's
    <sheetData>, where the file format puts it."""
    if not any(merges_by_sheet):
        return content
    source = zipfile.ZipFile(io.BytesIO(content))
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as target:
        for item in source.infolist():
            data = source.read(item.filename)
            match = re.fullmatch(r"xl/worksheets/sheet(\d+)\.xml", item.filename)
            merges = merges_by_sheet[int(match.group(1)) - 1] if match else None
            if merges:
                element = '<mergeCells count="{}">{}</mergeCells>'.format(
                    len(merges),
                    "".join(f'<mergeCell ref="{ref}"/>' for ref in merges),
                ).encode()
                if b"</sheetData>" in data:
                    data = data.replace(b"</sheetData>", b"</sheetData>" + element, 1)
                else:
                    data = data.replace(b"<sheetData/>", b"<sheetData/>" + element, 1)
            target.writestr(item, data)
    return buffer.getvalue()


def _open_workbook(fileobj):
    return openpyxl.load_workbook(fileobj, read_only=True, data_only=True)


def _csv_value(value):
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, (datetime.datetime, datetime.date, datetime.time)):
        return (
            value.isoformat(sep=" ")
            if isinstance(value, datetime.datetime)
            else value.isoformat()
        )
    return str(value)


def csv_from_xlsx(fileobj, title=None):
    """An .xlsx (opened for reading bytes) as one CSV, utf-8 with a BOM so
    Excel opens it right. Returns bytes.

    A CSV holds one table, so only a workbook whose sheets all have the
    same columns can be one: its first sheet as it is — title block,
    header and rows — followed by every later sheet's rows (their own
    title and header left out). The category-wise report (one sheet per
    category, one layout) is one CSV, its Cat column telling the sheets
    apart; a workbook of different tables (the bundled variance report) is
    a 400. Sheets are matched by header row, below any title block (see
    base.file_parsers.split_title_rows); an empty sheet is no table.

    `title` names what several merged sheets are together: a title line
    that differs from sheet to sheet ("Stock Audit Report: 10 - Electronics")
    gets it after its last ": " ("Stock Audit Report: Category Wise Diff
    All"), so the CSV isn't titled after its first sheet alone."""
    workbook = _open_workbook(fileobj)
    try:
        tables = []
        for sheet in workbook.worksheets:
            lines, header, _rows = split_title_rows(sheet.iter_rows(values_only=True))
            if _trimmed(header):
                tables.append((sheet, lines, _trimmed(header)))
        if len({tuple(header) for _, _, header in tables}) > 1:
            raise CustomException(MULTI_TABLE_NOT_CSV)

        buffer = io.StringIO()
        writer = csv.writer(buffer)
        for index, (sheet, lines, _header) in enumerate(tables):
            title_lines, header, rows = split_title_rows(
                sheet.iter_rows(values_only=True)
            )
            if not index:
                # the title block as the sheet has it — a line per title
                # line, one cell each — then a blank line
                for n, line in enumerate(title_lines):
                    differs = any(
                        n >= len(other) or other[n] != line for _, other, _ in tables
                    )
                    if title and differs and ": " in line:
                        line = f"{line.rsplit(': ', 1)[0]}: {title}"
                    writer.writerow([line])
                if title_lines:
                    writer.writerow([])
                if header is not None:
                    writer.writerow([_csv_value(v) for v in header])
            for row in rows:
                if any(v is not None and v != "" for v in row):
                    writer.writerow([_csv_value(v) for v in row])
        return buffer.getvalue().encode("utf-8-sig")
    finally:
        workbook.close()


def _trimmed(header):
    """A header row without its trailing blank cells (read-only sheets pad
    rows to the sheet's widest)."""
    header = list(header or ())
    while header and header[-1] in (None, ""):
        header.pop()
    return header


def xlsx_without_columns(fileobj, drop_headers):
    """An .xlsx (opened for reading bytes) rewritten without the columns
    headed by any of `drop_headers`, on every sheet that has them — the
    title block above a sheet's header (see split_title_rows) is kept as it
    is. Returns bytes — the file as it is when no sheet has any of them.
    The title's first two lines stay bold, the header styled and frozen,
    each title line merged across the (narrower) table and every column
    sized to its content, as reporting.services writes them."""
    drop = set(drop_headers)
    source = _open_workbook(fileobj)
    try:
        if not any(
            drop & set(_trimmed(split_title_rows(sheet.iter_rows(values_only=True))[1]))
            for sheet in source.worksheets
        ):
            # nothing to leave out (the Physical Scanning Sheet has no Final
            # columns): the file as it is, not a copy written row by row
            fileobj.seek(0)
            return fileobj.read()
        target = openpyxl.Workbook(write_only=True)
        merges_by_sheet = []
        for sheet in source.worksheets:
            out = target.create_sheet(title=sheet.title)
            title, header, rows = split_title_rows(sheet.iter_rows(values_only=True))
            header = _trimmed(header)
            keep = [i for i, h in enumerate(header) if h not in drop]
            # widths before any row is written (write-only mode): from the
            # header and a first look at the rows, read again below
            widths = column_widths(
                [header[i] for i in keep],
                ([row[i] if i < len(row) else None for i in keep] for row in rows),
            )
            for n, width in enumerate(widths, start=1):
                out.column_dimensions[get_column_letter(n)].width = width
            merges_by_sheet.append(title_merges(len(title), len(keep)))
            title, header, rows = split_title_rows(sheet.iter_rows(values_only=True))
            header = _trimmed(header)
            if title:
                out.freeze_panes = f"A{len(title) + 3}"
            for n, line in enumerate(title):
                cell = WriteOnlyCell(out, value=line)
                cell.font = TITLE_FONT if n == 0 else BOLD_FONT if n == 1 else Font()
                out.append([cell])
            if title:
                out.append([])
            if header:
                header_cells = []
                for i in keep:
                    cell = WriteOnlyCell(out, value=header[i])
                    style_header_cell(cell)
                    header_cells.append(cell)
                out.append(header_cells)
            for row in rows:
                out.append([row[i] if i < len(row) else None for i in keep])
        buffer = io.BytesIO()
        target.save(buffer)
        return _with_merges(buffer.getvalue(), merges_by_sheet)
    finally:
        source.close()
