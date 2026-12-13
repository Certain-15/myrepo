import errno
import io
import logging
import mimetypes
import os

from django.http import FileResponse, HttpResponse
from django.utils.http import content_disposition_header
from drf_yasg import openapi
from rest_framework import status

from base.pdf_export import pdf_from_file
from base.utils import CustomException, download_filename
from base.xlsx_export import csv_from_xlsx, xlsx_from_csv, xlsx_without_columns
from strings import STORED_FILE_MISSING

logger = logging.getLogger(__name__)

PDF_CONTENT_TYPE = "application/pdf"
XLSX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
CSV_CONTENT_TYPE = "text/csv"
CONVERTED_CONTENT_TYPES = {
    "pdf": PDF_CONTENT_TYPE,
    "xlsx": XLSX_CONTENT_TYPE,
    "csv": CSV_CONTENT_TYPE,
}
# What a stored file is sent as when mimetypes can't tell: it reads the OS's
# /etc/mime.types, which slim Docker images don't ship — there, without this,
# every .xlsx went out as application/octet-stream.
NATIVE_CONTENT_TYPES = {"csv": CSV_CONTENT_TYPE, "xlsx": XLSX_CONTENT_TYPE}

FILE_FORMAT_PARAMETER = openapi.Parameter(
    "file_format",
    openapi.IN_QUERY,
    type=openapi.TYPE_STRING,
    required=False,
    enum=["pdf", "xlsx", "csv"],
    description="Omit to get the file exactly as stored/generated (.csv/.xlsx). "
    "'xlsx' returns an Excel workbook: for a file stored as .xlsx that's the "
    "file itself, for a .csv it's converted. 'csv' is the reverse — for an "
    ".xlsx whose sheets all have the same columns (a 400 otherwise, e.g. the "
    "bundled variance report). 'pdf' returns the same table(s) as a PDF. Not "
    "named 'format' — that query key is reserved by DRF's content-negotiation "
    "suffix system and would 404 before reaching the view (same reason as GET "
    "/samples/download/).",
)


def _requested_format(request, native_extension):
    """-> None (send the stored file as it is), "pdf", "xlsx" or "csv"
    (convert it). Asking for the file's own format is the same as not
    asking. A .csv from an .xlsx is refused later, by csv_from_xlsx, when
    the workbook's sheets are different tables."""
    requested = (request.query_params.get("file_format") or "").strip().lower()
    if requested in ("", native_extension):
        return None
    if requested in CONVERTED_CONTENT_TYPES:
        return requested
    raise CustomException(
        f"Unsupported file_format '{requested}'. Use file_format=pdf, "
        "file_format=xlsx or file_format=csv, or omit it to get the original "
        f".{native_extension} file."
    )


def _open_source(open_file, source_name, report_type):
    """open_file(), except that a file gone from storage — its upload or
    report row still exists, the file under MEDIA_ROOT doesn't (e.g. a
    reset volume) — is a 404 telling the person what to do, where it used
    to escape as FileNotFoundError and answer a 500. Logged so ops can see
    which file went missing: its storage name and path only, nothing about
    who asked."""
    try:
        return open_file()
    except OSError as exc:
        if not isinstance(exc, FileNotFoundError) and exc.errno != errno.ENOENT:
            raise
        logger.error(
            "Stored file missing from storage",
            extra={
                "stored_file": source_name,
                "storage_path": exc.filename,
                "report_type": report_type,
            },
        )
        raise CustomException(
            STORED_FILE_MISSING, status_code=status.HTTP_404_NOT_FOUND
        ) from exc


def file_download_response(
    request,
    open_file,
    source_name,
    *,
    task_name,
    report_type,
    content_type=None,
    title=None,
    drop_headers=None,
):
    """The one place a file download is turned into an HTTP response, so
    every download endpoint offers ?file_format=pdf / ?file_format=xlsx —
    and names the file — the same way.

    `source_name` is the stored/generated file's own name; only its
    extension is used. What the person downloads is always
    `<task name>_<report type>.<ext>` (base.utils.download_filename), never
    the random name the file has on disk — `task_name` is also the line
    under the title in a PDF, and `title` (else `report_type`) names the
    sheet of a CSV converted to Excel.

    `open_file` is a callable returning the file opened for reading bytes —
    called only after ?file_format has been validated, so a bad request
    never leaves a file handle open. Without ?file_format the file is
    streamed untouched, exactly as before the PDF option existed. A stored
    file that has gone from storage is a 404 (STORED_FILE_MISSING) in every
    format, never a 500.

    `drop_headers` (an .xlsx source only — a report): the columns to leave
    out, on every sheet that has them, before the file is sent or
    converted (a report downloaded without its Final columns)."""
    filename = download_filename(task_name, report_type, source_name)
    native_extension = os.path.splitext(filename)[1].lstrip(".")
    requested = _requested_format(request, native_extension)

    if drop_headers and native_extension == "xlsx":
        source = _open_source(open_file, source_name, report_type)
        try:
            content = xlsx_without_columns(source, drop_headers)
        finally:
            source.close()
        open_file = lambda: io.BytesIO(content)  # noqa: E731

    if requested is None:
        content_type = (
            content_type
            or mimetypes.guess_type(filename)[0]
            or NATIVE_CONTENT_TYPES.get(native_extension)
            or "application/octet-stream"
        )
        response = FileResponse(
            _open_source(open_file, source_name, report_type),
            content_type=content_type,
        )
        response["Content-Disposition"] = content_disposition_header(True, filename)
        return response

    source = _open_source(open_file, source_name, report_type)
    try:
        if requested == "pdf":
            content = pdf_from_file(source, filename, title=title, subtitle=task_name)
        elif requested == "csv":
            content = csv_from_xlsx(source, title=title)
        else:
            content = xlsx_from_csv(source, sheet_title=title or report_type)
    finally:
        source.close()
    response = HttpResponse(content, content_type=CONVERTED_CONTENT_TYPES[requested])
    converted_name = f"{os.path.splitext(filename)[0]}.{requested}"
    response["Content-Disposition"] = content_disposition_header(True, converted_name)
    return response
