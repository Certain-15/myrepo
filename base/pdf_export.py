"""Turns the tables this app already serves as .xlsx/.csv into a PDF — the
engine behind ?file_format=pdf on every (non-sample) file download.

Rows are single-line on purpose: a cell that doesn't fit its column is
clipped with an ellipsis rather than wrapped, which keeps every row the same
height, so page counts are known up front ("Page 3 of 41") and large files
render in seconds instead of minutes.
"""

import csv
import datetime
import io
import math
import re
from dataclasses import dataclass
from decimal import Decimal

import openpyxl
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

from base.file_parsers import split_title_rows
from base.utils import CustomException

PAGE_WIDTH, PAGE_HEIGHT = landscape(A4)
MARGIN_X = 28
MARGIN_TOP = 30
MARGIN_BOTTOM = 32
TITLE_BLOCK_HEIGHT = 34
TITLE_LINE_HEIGHT = 10.5
CELL_PAD = 2.5

FONT = "Helvetica"
FONT_BOLD = "Helvetica-Bold"
# tried largest-first; the first size whose columns fit the page width wins
FONT_SIZES = (8, 7.5, 7, 6.5, 6, 5.5)
# one text-heavy column may take at most this share of the page width
MAX_COLUMN_SHARE = 0.34
# a narrow table is stretched to fill the page, but never more than this
MAX_WIDEN = 1.6
MAX_HEADER_LINES = 3
WIDTH_SAMPLE_ROWS = 200
ELLIPSIS = "…"

# A PDF is built inside the download request itself, so it has to stay well
# under a typical proxy timeout; this is the row count where that stops being
# true. Past it the caller is told to use the Excel/CSV download instead.
MAX_PDF_ROWS = 50_000

CREATOR = "CAC Stock Count Reporting Platform"
_NUMBER = re.compile(r"^-?\d+(\.\d+)?$")


@dataclass
class Section:
    title: str
    headers: list
    rows: list
    numeric: list
    # a report's own title block (see reporting.services.report_title_lines),
    # drawn at the top of each page in place of title + subtitle
    title_lines: list = None


class _RowBudget:
    def __init__(self, limit):
        self.limit = limit
        self.used = 0

    def take(self):
        self.used += 1
        if self.used > self.limit:
            raise CustomException(
                f"This file has more than {self.limit:,} rows, which is too "
                "many to export as a PDF. Download the Excel/CSV version "
                "instead."
            )


# ---------------------------------------------------------------- reading


def _clean(text):
    # Helvetica only has the Windows-1252 character set — anything else is
    # swapped for "?" here so the result is predictable, not garbage glyphs.
    text = " ".join(str(text).split())
    return text.encode("cp1252", "replace").decode("cp1252")


def _format_cell(value, typed):
    """-> (text, is_number). `typed` is True for xlsx (real cell types) and
    False for csv (everything is text, numbers are recognised by shape)."""
    if value is None:
        return "", False
    if isinstance(value, bool):
        return ("Yes" if value else "No"), False
    if isinstance(value, int):
        return str(value), True
    if isinstance(value, (float, Decimal)):
        number = float(value)
        if number.is_integer():
            return str(int(number)), True
        return f"{number:.3f}".rstrip("0").rstrip("."), True
    if isinstance(value, datetime.datetime):
        if value.hour or value.minute or value.second:
            return value.strftime("%Y-%m-%d %H:%M:%S"), False
        return value.strftime("%Y-%m-%d"), False
    if isinstance(value, datetime.date):
        return value.strftime("%Y-%m-%d"), False
    if isinstance(value, datetime.time):
        return value.strftime("%H:%M:%S"), False
    text = _clean(value)
    return text, (not typed and bool(_NUMBER.match(text)))


def _build_section(title, header_cells, row_iter, budget, typed, title_lines=None):
    headers = [_clean(h) if h is not None else "" for h in header_cells]
    while headers and not headers[-1]:
        headers.pop()
    column_count = len(headers)

    rows = []
    numeric = [True] * column_count
    has_value = [False] * column_count
    for raw in row_iter:
        if not any(v is not None and v != "" for v in raw):
            continue
        budget.take()
        row = []
        for i in range(column_count):
            text, is_number = _format_cell(raw[i] if i < len(raw) else None, typed)
            if text:
                has_value[i] = True
                if not is_number:
                    numeric[i] = False
            row.append(text)
        rows.append(row)

    return Section(
        title=_clean(title),
        headers=headers,
        rows=rows,
        numeric=[n and h for n, h in zip(numeric, has_value)],
        title_lines=[_clean(line) for line in title_lines or ()],
    )


def _read_csv(fileobj, title, budget):
    text = fileobj.read().decode("utf-8-sig", errors="replace")
    # a report saved as CSV (and uploaded back) starts with its title block
    title_lines, header, rows = split_title_rows(csv.reader(io.StringIO(text)))
    return [
        _build_section(
            title, header or [], rows, budget, typed=False, title_lines=title_lines
        )
    ]


def _read_xlsx(fileobj, title, budget):
    workbook = openpyxl.load_workbook(fileobj, read_only=True, data_only=True)
    try:
        sheets = workbook.worksheets
        sections = []
        for sheet in sheets:
            # a report sheet's title block (company, report, store, task)
            # becomes the page heading, its header row the table's
            title_lines, header, rows = split_title_rows(
                sheet.iter_rows(values_only=True)
            )
            if title and len(sheets) > 1:
                name = f"{title} — {sheet.title}"
            else:
                name = title or sheet.title
            sections.append(
                _build_section(
                    name,
                    header or (),
                    rows,
                    budget,
                    typed=True,
                    title_lines=title_lines,
                )
            )
        return sections
    finally:
        workbook.close()


# ---------------------------------------------------------------- layout


@dataclass
class _Plan:
    font_size: float
    widths: list
    header_lines: list
    header_height: float
    row_height: float
    rows_per_page: int
    pages: int


def _fit(text, font, size, width):
    if stringWidth(text, font, size) <= width:
        return text
    low, high = 0, len(text)
    while low < high:
        mid = (low + high + 1) // 2
        if stringWidth(text[:mid] + ELLIPSIS, font, size) <= width:
            low = mid
        else:
            high = mid - 1
    return text[:low] + ELLIPSIS if low else ""


def _wrap_header(text, width, size):
    lines, current = [], ""
    for word in text.split():
        trial = f"{current} {word}".strip()
        if not current or stringWidth(trial, FONT_BOLD, size) <= width:
            current = trial
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    if len(lines) > MAX_HEADER_LINES:
        lines = lines[:MAX_HEADER_LINES]
        lines[-1] += ELLIPSIS
    return [_fit(line, FONT_BOLD, size, width) for line in lines] or [""]


def _ideal_widths(section, size, available):
    cap = available * MAX_COLUMN_SHARE
    widths = []
    for i, header in enumerate(section.headers):
        longest_word = max(
            (stringWidth(word, FONT_BOLD, size) for word in header.split()), default=0
        )
        column = [row[i] for row in section.rows]
        candidates = column[:WIDTH_SAMPLE_ROWS]
        if column:
            candidates.append(max(column, key=len))
        content = max((stringWidth(text, FONT, size) for text in candidates), default=0)
        widths.append(max(longest_word, min(content, cap)) + 2 * CELL_PAD)
    return widths


def _title_block_height(section):
    """The page heading's height: the default title + subtitle, or a
    report's own title lines (TITLE_LINE_HEIGHT each, the first larger)."""
    if not section.title_lines:
        return TITLE_BLOCK_HEIGHT
    return 16 + TITLE_LINE_HEIGHT * len(section.title_lines)


def _plan(section):
    if not section.headers:
        return _Plan(FONT_SIZES[0], [], [], 0, 0, 1, 1)

    available = PAGE_WIDTH - 2 * MARGIN_X
    for size in FONT_SIZES:
        widths = _ideal_widths(section, size, available)
        if sum(widths) <= available:
            break
    total = sum(widths)
    scale = (
        available / total if total > available else min(available / total, MAX_WIDEN)
    )
    widths = [w * scale for w in widths]

    header_lines = [
        _wrap_header(header, width - 2 * CELL_PAD, size)
        for header, width in zip(section.headers, widths)
    ]
    header_height = (
        max(len(lines) for lines in header_lines) * size * 1.15 + 2 * CELL_PAD
    )
    row_height = size * 1.6
    table_top = PAGE_HEIGHT - MARGIN_TOP - _title_block_height(section)
    rows_per_page = max(
        1, int((table_top - header_height - MARGIN_BOTTOM) // row_height)
    )
    return _Plan(
        font_size=size,
        widths=widths,
        header_lines=header_lines,
        header_height=header_height,
        row_height=row_height,
        rows_per_page=rows_per_page,
        pages=max(1, math.ceil(len(section.rows) / rows_per_page)),
    )


# ---------------------------------------------------------------- drawing


def _draw_page(canvas, section, plan, subtitle, first_row, page_no, page_count):
    top = PAGE_HEIGHT - MARGIN_TOP
    right = PAGE_WIDTH - MARGIN_X
    size = plan.font_size
    block_height = _title_block_height(section)

    canvas.setFillGray(0.1)
    if section.title_lines:
        # the report's own title block: company, report, store, task, ...
        for n, line in enumerate(section.title_lines):
            font, font_size = (FONT_BOLD, 11) if n < 2 else (FONT, 8)
            canvas.setFont(font, font_size)
            canvas.setFillGray(0.1 if n < 2 else 0.3)
            width = (right - MARGIN_X) * (0.75 if n == 0 else 1)
            canvas.drawString(
                MARGIN_X,
                top - 11 - n * TITLE_LINE_HEIGHT - (2 if n else 0),
                _fit(line, font, font_size, width),
            )
    else:
        canvas.setFont(FONT_BOLD, 11)
        canvas.drawString(
            MARGIN_X,
            top - 11,
            _fit(section.title, FONT_BOLD, 11, (right - MARGIN_X) * 0.75),
        )
    canvas.setFont(FONT, 8)
    canvas.setFillGray(0.4)
    canvas.drawRightString(right, top - 11, f"{len(section.rows):,} rows")
    if subtitle and not section.title_lines:
        canvas.drawString(MARGIN_X, top - 23, _fit(subtitle, FONT, 8, right - MARGIN_X))
    canvas.setFont(FONT, 7.5)
    canvas.drawRightString(right, 14, f"Page {page_no} of {page_count}")

    if not section.headers:
        canvas.setFont(FONT, 9)
        canvas.drawString(MARGIN_X, top - block_height - 12, "This sheet is empty.")
        return

    xs = [MARGIN_X]
    for width in plan.widths:
        xs.append(xs[-1] + width)
    table_right = xs[-1]
    table_top = top - block_height
    header_bottom = table_top - plan.header_height
    page_rows = section.rows[first_row : first_row + plan.rows_per_page]

    canvas.setFillGray(0.88)
    canvas.rect(
        MARGIN_X,
        header_bottom,
        table_right - MARGIN_X,
        plan.header_height,
        stroke=0,
        fill=1,
    )
    canvas.setFillGray(0.12)
    canvas.setFont(FONT_BOLD, size)
    for i, lines in enumerate(plan.header_lines):
        for n, line in enumerate(lines):
            baseline = table_top - CELL_PAD - size * 0.85 - n * size * 1.15
            if section.numeric[i]:
                canvas.drawRightString(xs[i + 1] - CELL_PAD, baseline, line)
            else:
                canvas.drawString(xs[i] + CELL_PAD, baseline, line)

    canvas.setFillGray(0.96)
    for n in range(len(page_rows)):
        if (first_row + n) % 2:
            canvas.rect(
                MARGIN_X,
                header_bottom - (n + 1) * plan.row_height,
                table_right - MARGIN_X,
                plan.row_height,
                stroke=0,
                fill=1,
            )

    table_bottom = header_bottom - len(page_rows) * plan.row_height
    canvas.setStrokeGray(0.8)
    canvas.setLineWidth(0.3)
    canvas.lines(
        [(x, table_top, x, table_bottom) for x in xs]
        + [
            (
                MARGIN_X,
                header_bottom - n * plan.row_height,
                table_right,
                header_bottom - n * plan.row_height,
            )
            for n in range(len(page_rows) + 1)
        ]
    )

    canvas.setFillGray(0.1)
    canvas.setFont(FONT, size)
    column_room = [width - 2 * CELL_PAD for width in plan.widths]
    for n, row in enumerate(page_rows):
        baseline = (
            header_bottom
            - (n + 1) * plan.row_height
            + (plan.row_height - size) / 2
            + size * 0.18
        )
        for i, text in enumerate(row):
            if not text:
                continue
            # 1.02 em is wider than any Helvetica glyph, so this only skips
            # measuring text that certainly fits
            if len(text) * size * 1.02 > column_room[i]:
                text = _fit(text, FONT, size, column_room[i])
                if not text:
                    continue
            if section.numeric[i]:
                canvas.drawRightString(xs[i + 1] - CELL_PAD, baseline, text)
            else:
                canvas.drawString(xs[i] + CELL_PAD, baseline, text)

    if not page_rows:
        canvas.setFillGray(0.4)
        canvas.setFont(FONT, 9)
        canvas.drawString(MARGIN_X + 4, header_bottom - 14, "No rows.")


def render_pdf(sections, *, title, subtitle=None):
    """sections: list of Section — each starts on a new page. Returns bytes."""
    if not sections:
        sections = [Section(title=_clean(title), headers=[], rows=[], numeric=[])]
    plans = [_plan(section) for section in sections]
    page_count = sum(plan.pages for plan in plans)

    buffer = io.BytesIO()
    canvas = Canvas(buffer, pagesize=(PAGE_WIDTH, PAGE_HEIGHT), pageCompression=1)
    canvas.setTitle(_clean(title))
    canvas.setCreator(CREATOR)
    canvas.setProducer(CREATOR)

    page_no = 0
    for section, plan in zip(sections, plans):
        for page in range(plan.pages):
            page_no += 1
            _draw_page(
                canvas,
                section,
                plan,
                _clean(subtitle) if subtitle else None,
                page * plan.rows_per_page,
                page_no,
                page_count,
            )
            canvas.showPage()
    canvas.save()
    return buffer.getvalue()


def pdf_from_file(fileobj, filename, *, title=None, subtitle=None):
    """Render an uploaded/generated .csv or .xlsx (opened for reading bytes)
    as a PDF. An .xlsx contributes one section per sheet; `title` names the
    document (a multi-sheet workbook shows it as "<title> — <sheet>")."""
    lowered = filename.lower()
    budget = _RowBudget(MAX_PDF_ROWS)
    if lowered.endswith(".xlsx"):
        sections = _read_xlsx(fileobj, title, budget)
    elif lowered.endswith(".csv"):
        sections = _read_csv(fileobj, title or filename, budget)
    else:
        raise CustomException("PDF export only supports .csv and .xlsx files.")
    document_title = title or (sections[0].title if sections else filename)
    return render_pdf(sections, title=document_title, subtitle=subtitle)
