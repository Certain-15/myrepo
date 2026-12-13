"""What every file import that stores rows (Book Stock, Valid Barcode
Records, scan files, reconcile files) checks each row for before it is
inserted, so all of them refuse a bad file the same way — with one 400
naming the rows and columns to fix — instead of each keeping its own copy,
or the database failing the insert with a 500.

A value is refused when the database couldn't store it as it is:
  - an identifier (a code other files are matched on — Item Number,
    Barcode, Location, ...) longer than its column. Cut short, it would
    quietly match nothing, or the wrong item, so it is never truncated.
    Free text (descriptions, remarks) is the caller's to cut to fit
    instead (base.utils.clean_str), since it is only ever displayed.
  - a number too big for its DecimalField (Postgres: "numeric field
    overflow"), or not a finite number at all (Django refuses NaN and
    Infinity before the insert, with a message that names neither the row
    nor the column).
  - an identifier Excel has already rounded: a long code (a 13-digit
    barcode, say) in a column Excel showed as a number is saved to the CSV
    as Excel showed it — 8.90527E+12 — its real digits gone. Stored, it
    would match nothing.
"""

import re
from decimal import Decimal

from django.db import models

from base.utils import CustomException
from base.strings import (
    EXCEL_SHORTENED_CODE,
    LISTED_AND_MORE,
    NOT_A_FINITE_NUMBER,
    NUMBER_TOO_LARGE,
    ROW_PROBLEM,
    ROW_PROBLEM_SHEET,
    ROW_PROBLEMS,
    ROW_PROBLEMS_MORE,
    VALUE_TOO_LONG,
)

# How many offending values one message names; the rest are only counted.
MAX_LISTED = 20
# Excel's own scientific notation for a number too wide for its cell: one
# digit, a point, up to five more, "E+" and the exponent (8.90527E+12)
EXCEL_SHORTENED_NUMBER = re.compile(r"^-?\d\.\d{1,5}E\+\d{2,}$", re.IGNORECASE)


def excel_shortened(code):
    """Whether `code` is a long number Excel saved in scientific notation."""
    return bool(EXCEL_SHORTENED_NUMBER.match(code))


# How much of an offending value a message repeats back.
PREVIEW_LENGTH = 40


def listed(values):
    """Up to MAX_LISTED of `values` for a message, the rest only counted:
    "A, B, C and 5 more"."""
    values = [str(value) for value in values]
    shown = ", ".join(values[:MAX_LISTED])
    more = len(values) - MAX_LISTED
    return LISTED_AND_MORE.format(shown=shown, more=more) if more > 0 else shown


def preview(value, length=PREVIEW_LENGTH):
    text = str(value)
    return text if len(text) <= length else f"{text[:length]}…"


def decimal_problem(field, value):
    """Why `value` can't be stored in DecimalField `field`, or None if it
    can. Postgres rounds a value to the column's decimal places first
    (half away from zero) and only then checks the digits before the
    point, so 9999999999.995 doesn't fit a (12, 2) column — it would be
    10000000000.00 — while 9999999999.994 does. Compared exactly, so no
    decimal context or rounding is involved here."""
    if value is None:
        return None
    if not isinstance(value, Decimal):
        # a column's default (to_decimal(..., default=0)) is a plain int
        value = Decimal(str(value))
    if not value.is_finite():
        return NOT_A_FINITE_NUMBER
    integer_digits = field.max_digits - field.decimal_places
    smallest_too_large = Decimal(10) ** integer_digits - Decimal(5).scaleb(
        -(field.decimal_places + 1)
    )
    if value.copy_abs() >= smallest_too_large:
        return NUMBER_TOO_LARGE.format(digits=integer_digits)
    return None


class RowProblems:
    """Collects what can't be stored in an upload's rows as they stream past,
    then refuses the whole file at once (raise_if_any), so the person
    uploading it gets every row to fix from one attempt — the first
    MAX_LISTED of them named, the rest counted. Only the problems are kept
    here, never the rows, so checking a 570k-row file doesn't bring back
    the memory cost of reading it whole.

    `identifier_fields` are the model's CharFields checked for length (see
    the module docstring); every DecimalField of `model` is checked as a
    number. `with_sheet` adds the sheet each problem was found on, for an
    upload that reads every sheet of a workbook."""

    def __init__(self, model, identifier_fields=(), with_sheet=False):
        self.fields = [model._meta.get_field(name) for name in identifier_fields] + [
            field
            for field in model._meta.concrete_fields
            if isinstance(field, models.DecimalField)
        ]
        self.with_sheet = with_sheet
        self.listed = []
        self.count = 0

    def check(self, record, row, columns, sheet=None):
        """Notes every checked field of `record` (a model instance, or
        anything with the same attributes) that can't be stored. `row` is
        the row number as a spreadsheet shows it, `columns` maps each field
        to the column the file has it in (as resolve_columns returns it),
        `sheet` names the sheet when with_sheet is set.

        True while the upload has no problem at all. Once one turns up,
        nothing from this file will be kept, so the caller stops inserting:
        later rows are still checked — the 400 lists them all — but no
        longer worth building into a batch."""
        for field in self.fields:
            value = getattr(record, field.attname)
            if isinstance(field, models.DecimalField):
                problem, extra = decimal_problem(field, value), {}
            elif len(value) > field.max_length:
                problem = VALUE_TOO_LONG.format(max_length=field.max_length)
                extra = {"max_length": field.max_length}
            elif excel_shortened(value):
                problem, extra = EXCEL_SHORTENED_CODE, {}
            else:
                continue
            if problem:
                self._add(row, columns[field.name], problem, value, sheet, extra)
        return not self.count

    def _add(self, row, column, problem, value, sheet, extra):
        self.count += 1
        if len(self.listed) >= MAX_LISTED:
            return
        entry = {"sheet": sheet} if self.with_sheet else {}
        entry.update(
            row=row, column=column, problem=problem, **extra, value=preview(value)
        )
        self.listed.append(entry)

    def raise_if_any(self):
        """Raised inside the upload's transaction, so it rolls back the
        upload row, every batch already inserted and (see
        base.base_upload_handlers.atomic_upload) the file stored for it.
        `data` is the listed problems: row, column, problem, value — plus
        max_length for a value too long, and sheet when with_sheet."""
        if not self.count:
            return
        listed_problems = "; ".join(
            (
                ROW_PROBLEM_SHEET.format(sheet=entry["sheet"])
                if entry.get("sheet") is not None
                else ""
            )
            + ROW_PROBLEM.format(**entry)
            for entry in self.listed
        )
        more = self.count - len(self.listed)
        raise CustomException(
            ROW_PROBLEMS.format(count=self.count, listed=listed_problems)
            + (ROW_PROBLEMS_MORE.format(more=more) if more else "."),
            detail=self.listed,
        )
