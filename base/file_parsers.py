import csv
import io
import itertools
import re
import zipfile
from contextlib import contextmanager

import openpyxl
from openpyxl.utils.exceptions import InvalidFileException

from base.utils import CustomException
from base.strings import (
    CSV_NOT_UTF8,
    MISSING_REQUIRED_COLUMNS,
    UNSUPPORTED_FILE_TYPE,
    XLSX_UNREADABLE,
)

# How many rows a title block above a table's header may take (a report's:
# company, report, store, task — see reporting.services.report_title_lines)
MAX_TITLE_ROWS = 10


def _filled_cells(row):
    return sum(1 for value in row if value is not None and str(value).strip())


def split_title_rows(rows):
    """(title lines, header row, the rows after it) of a table that may
    have a title block above its header — every report the app writes has
    one. The header is the first row with two or more filled cells, and
    the rows above it (one filled cell each, or blank) are the title: a
    title line is its one filled cell, as text. A table with no such row
    within its first MAX_TITLE_ROWS + 1 rows (a one-column file, say) has
    no title: its first row is the header. `rows` is any iterable of
    sequences of cell values; it is read lazily, past the header never
    more than one row at a time. The header is None for no rows at all."""
    rows = iter(rows)
    leading = []
    for row in rows:
        if _filled_cells(row) >= 2:
            title = [
                str(next(v for v in line if v is not None and str(v).strip())).strip()
                for line in leading
                if _filled_cells(line)
            ]
            return title, row, rows
        leading.append(row)
        if len(leading) > MAX_TITLE_ROWS:
            break
    if not leading:
        return [], None, iter(())
    return [], leading[0], itertools.chain(leading[1:], rows)


class _PositionedReader(io.RawIOBase):
    """Reads a file from an offset of its own, seeking back to it before
    every read. A view may save the uploaded file to its FileField (which
    reads it to the end) while rows are still being pulled from the CSV;
    without this the row stream would carry on from wherever the save left
    the file and silently stop early. It also never closes the file."""

    def __init__(self, fileobj):
        self._file = fileobj
        self._position = 0

    def readable(self):
        return True

    def readinto(self, buffer):
        self._file.seek(self._position)
        data = self._file.read(len(buffer))
        buffer[: len(data)] = data
        self._position += len(data)
        return len(data)


def _csv_records(text):
    """csv.reader over `text`, with an undecodable byte turned into the
    upload's 400. Only the read is guarded, never the caller's work between
    rows. Like csv.DictReader, a line with nothing on it at all is no row."""
    reader = csv.reader(text)
    while True:
        try:
            row = next(reader)
        except StopIteration:
            return
        except UnicodeDecodeError as error:
            # Excel's plain "CSV" is the PC's legacy code page; left
            # alone this surfaced as the codec's own message ("'utf-8'
            # codec can't decode byte 0xe9..."). Raised wherever the bad
            # byte is reached — inside an upload's transaction that
            # rolls back whatever this file already inserted.
            raise CustomException(CSV_NOT_UTF8) from error
        if row:
            yield row


def _iter_csv_rows(uploaded_file, skip_title=False):
    # wrapped through _PositionedReader rather than handing uploaded_file to
    # TextIOWrapper directly — TextIOWrapper closes its underlying buffer
    # when garbage-collected, which would leave uploaded_file's stream
    # closed and break the model save() that still needs to read it
    text = io.TextIOWrapper(
        io.BufferedReader(_PositionedReader(uploaded_file)),
        encoding="utf-8-sig",
        newline="",
    )
    try:
        records = _csv_records(text)
        if skip_title:
            _title, header, records = split_title_rows(records)
        else:
            header = next(records, None)
        headers = [h.strip() for h in header or ()]
        # keyed as csv.DictReader keyed them: a cell past the header's last
        # column is dropped, a missing one reads None
        for row in records:
            yield {
                h: (row[i] if i < len(row) else None)
                for i, h in enumerate(headers)
                if h
            }
    finally:
        text.close()
        uploaded_file.seek(0)


@contextmanager
def _read_only_workbook(uploaded_file):
    """An uploaded .xlsx opened for streaming (read-only mode: one row in
    memory at a time). However the reading ends — every row read, the caller
    stopping early, an error — the workbook is closed (read-only mode keeps
    the zip archive open until told otherwise) and the file is back at
    position 0, ready to be saved to a FileField."""
    workbook = None
    try:
        try:
            workbook = openpyxl.load_workbook(
                uploaded_file, data_only=True, read_only=True
            )
        except (zipfile.BadZipFile, InvalidFileException, KeyError) as error:
            # a renamed .xls/.csv, a damaged file or a password-protected
            # workbook (an encrypted container, not a zip) — the user's file,
            # not a server fault, so a 400 that says what to do
            raise CustomException(XLSX_UNREADABLE) from error
        yield workbook
    finally:
        if workbook is not None:
            workbook.close()
        uploaded_file.seek(0)


def _iter_sheet_rows(sheet, skip_title=False):
    """One worksheet's rows as dicts keyed by the sheet's own header row
    (its first row — or, with `skip_title`, the first row below a title
    block, see split_title_rows), headers stripped; a column with a blank
    header is dropped and a fully blank row skipped. A sheet with only a
    header yields nothing. The one per-sheet reader behind both
    iter_tabular_rows (one sheet) and iter_workbook_rows (every sheet), so
    a sheet reads the same whichever way it's uploaded."""
    rows = sheet.iter_rows(values_only=True)
    if skip_title:
        _title, header, rows = split_title_rows(rows)
    else:
        header = next(rows, None)
    header = header or ()
    headers = [str(h).strip() if h is not None else "" for h in header]
    for row in rows:
        if any(v is not None for v in row):
            yield {h: value for h, value in zip(headers, row) if h}


def _iter_xlsx_rows(uploaded_file, sheet_name, skip_title=False):
    with _read_only_workbook(uploaded_file) as workbook:
        sheet = workbook[sheet_name] if sheet_name else workbook.active
        yield from _iter_sheet_rows(sheet, skip_title)


def iter_tabular_rows(uploaded_file, sheet_name=None, skip_title=False):
    """Stream a Manager/Supervisor-uploaded .csv or .xlsx as row dicts,
    keyed by the file's own header row exactly as written.

    Shared by inventory (Book/Inventory + Valid Barcode Records), scanning
    (per-rack scan files), reporting (reconcile files) and company imports —
    all flat, single-sheet tables, so one parser covers all of them. Rows
    are read one at a time, never the whole file into one string or list,
    so a 30 MB upload costs one row's memory here. The extension is checked
    right away; the file is only read once rows are pulled. A .csv must be
    UTF-8 (with or without Excel's BOM): any other encoding is a 400
    (CSV_NOT_UTF8), raised when the first undecodable byte is reached.
    Afterwards (or if the caller stops early) the file is back at position
    0, ready to be saved to a FileField. `skip_title` reads the header
    below a report's title block (see split_title_rows) — for a file that
    may be one of the app's own reports sent back."""
    filename = uploaded_file.name.lower()
    if filename.endswith(".csv"):
        return _iter_csv_rows(uploaded_file, skip_title)
    if filename.endswith(".xlsx"):
        return _iter_xlsx_rows(uploaded_file, sheet_name, skip_title)
    raise CustomException(UNSUPPORTED_FILE_TYPE)


def parse_tabular_file(uploaded_file, sheet_name=None):
    """iter_tabular_rows as a plain list — for the small company/store/rack
    imports that need every row up front."""
    return list(iter_tabular_rows(uploaded_file, sheet_name))


def iter_workbook_rows(uploaded_file, skip_title=False):
    """Stream EVERY sheet of an uploaded .xlsx as (sheet title, row dict)
    pairs, sheet by sheet in tab order — for a file whose rows may be
    spread over several sheets (the category-wise report, one sheet per
    category, uploaded back as a reconcile file), where iter_tabular_rows
    reads just one.

    Each sheet is read by the same per-sheet reader as iter_tabular_rows'
    one sheet (_iter_sheet_rows): keyed by its own header row, streamed one
    row at a time, fully blank rows skipped. A sheet with only a header
    yields nothing. Only an .xlsx has sheets — anything else is the usual
    unsupported-file error, raised once rows are pulled. Afterwards (or if
    the caller stops early) the workbook is closed and the file is back at
    position 0, ready to be saved to a FileField. `skip_title` as for
    iter_tabular_rows, sheet by sheet."""
    if not uploaded_file.name.lower().endswith(".xlsx"):
        raise CustomException(UNSUPPORTED_FILE_TYPE)
    with _read_only_workbook(uploaded_file) as workbook:
        for sheet in workbook.worksheets:
            for row in _iter_sheet_rows(sheet, skip_title):
                yield sheet.title, row


def normalize_header(header):
    """A header reduced to lowercase letters and digits, so the same column
    is recognised however a file spells it: "Bin/ Location/Rack code",
    "BIN/LOCATION/RACK CODE" and "bin_location_rack_code" are one column."""
    return re.sub(r"[^0-9a-z]", "", str(header or "").casefold())


def quoted_columns(names, conjunction="or"):
    """Column names as a message lists them: "'Reco'", "'Item Number' or
    'Reco'", "'A', 'B' and 'C'"."""
    quoted = [f"'{name}'" for name in names]
    if len(quoted) < 2:
        return "".join(quoted)
    return f"{', '.join(quoted[:-1])} {conjunction} {quoted[-1]}"


class MissingColumnsError(CustomException):
    """A file (or one sheet of it) without a column it can't do without —
    see resolve_columns' `required`. A CustomException, so left uncaught it
    is the upload's 400 (raised inside the upload's transaction, it rolls
    back whatever was written); a caller to whom only some tables need the
    columns (the reconcile upload, sheet by sheet) catches it instead.
    `missing` holds each missing field's first alias, the team's own
    spelling, which the message names."""

    def __init__(self, missing):
        self.missing = missing
        super().__init__(
            MISSING_REQUIRED_COLUMNS.format(columns=quoted_columns(missing)),
            detail={"missing_columns": missing},
        )


def resolve_columns(rows, columns, required=()):
    """Match each field to the column a file actually uses for it.

    `columns` is {field_name: (alias, alias, ...)}, aliases in priority
    order; a field maps to the file's header for the first alias that
    matches (see normalize_header), else None — and row.get(None) is None,
    so a missing optional column reads as blank. Headers are taken from the
    first row (every row of one file has the same keys), and that row is
    peeked, not lost: returns (column_map, rows_iter), where rows_iter still
    yields every row.

    A field in `required` must be matched: a file whose header has no
    column for one raises MissingColumnsError naming it. Without that, a
    Book Stock with its Item Number column misnamed (or the wrong file
    altogether) read every row as blank, skipped them all and "uploaded
    successfully" with 0 records. A file with no rows at all passes — its
    header never reaches here, so there's nothing to judge it by."""
    rows = iter(rows)
    first = next(rows, None)
    if first is None:
        return {field: None for field in columns}, iter(())

    headers = {}
    for header in first:
        # the first column spelled that way wins, as it would by eye
        headers.setdefault(normalize_header(header), header)
    headers.pop("", None)
    column_map = {
        field: next(
            (
                headers[normalize_header(alias)]
                for alias in aliases
                if normalize_header(alias) in headers
            ),
            None,
        )
        for field, aliases in columns.items()
    }
    missing = [columns[field][0] for field in required if column_map[field] is None]
    if missing:
        raise MissingColumnsError(missing)
    return column_map, itertools.chain([first], rows)
