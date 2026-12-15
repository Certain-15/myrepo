import itertools
import os
import re
import unicodedata
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from rest_framework.pagination import PageNumberPagination
from rest_framework import status
from rest_framework.response import Response
from base.strings import RACKS_RESTORED, RACKS_UPLOADED
from user.services import UserService
from rest_framework.exceptions import NotFound

# Most file systems cap a whole file name at 255 *bytes*, not characters, so
# each free-text half of a download name gets its own byte budget (a task
# name written in Devanagari is ~3 bytes a character).
MAX_FILENAME_PART_BYTES = 100

# # Rows per INSERT for a file import. Unbatched, Django sends a 570k-row Book
# # Stock as ONE statement of ~8M parameters, built as one SQL string in the
# # worker; 2000 rows x the widest import model (ScanRecord, 17 columns) stays
# # well under Postgres's 65,535 bind-parameter cap.
BULK_CREATE_BATCH_SIZE = 2000


def get_record_or_404(qs, pk, message):
    """Used to get the record or 404."""

    if message is None:
        message = "The requested resource was not found."

    if not UserService.valid_uuid(pk):
        raise NotFound(message)
    querymodel = qs.all() if hasattr(qs, "all") else qs

    try:
        return querymodel.get(pk=pk)
    except querymodel.model.DoesNotExist:
        raise NotFound(message)


def bulk_upload_response(created, skipped, serializer_class, restored=None):
    """`restored` (racks only): how many of `created` were deleted racks
    the file brought back — reported as `restored_count` and in the
    message, while still counted and listed as created: after the upload
    they exist exactly like the new ones."""
    data = {
        "created_count": len(created),
        "skipped_count": len(skipped),
        "created": serializer_class(created, many=True).data,
        "skipped": skipped,
    }
    message = RACKS_UPLOADED.format(created=len(created), skipped=len(skipped))
    if restored is not None:
        data["restored_count"] = restored
        if restored:
            message = f"{message} {RACKS_RESTORED.format(restored=restored)}"
    return success_response(data=data, message=message)


def success_response(
    data=None, message=None, http_status=status.HTTP_200_OK, extra_data=None
):
    result = {"status": {"code": http_status, "message": message}, "data": data}
    if extra_data:
        result.update(extra_data)
    return Response(result, status=http_status)


def error_response(data=None, message=None, code=status.HTTP_400_BAD_REQUEST):
    """The standard shape for a handled, expected failure raised directly
    from a view (as opposed to an exception — see CustomException and
    python_cac_stock_management.handle_exceptions for the exception path)."""
    return Response(
        {"status": {"code": code, "message": message}, "data": data}, status=code
    )


def paginated_response(
    queryset,
    request,
    serializer_class,
    view=None,
    message=None,
    http_status=status.HTTP_200_OK,
):
    """Paginated result with PageNumberPagination inside the standard envelope."""
    paginator = PageNumberPagination()
    page = paginator.paginate_queryset(queryset, request, view=view)
    return success_response(
        data={
            "count": paginator.page.paginator.count,
            "next": paginator.get_next_link(),
            "previous": paginator.get_previous_link(),
            "results": serializer_class(page, many=True).data,
        },
        message=message,
        http_status=http_status,
    )


class ScanDataPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 500


def paginated_rack_uploads(
    task,
    racks_qs,
    uploads_qs,
    request,
    serializer_class,
    view=None,
):
    """Paginate `racks_qs` with ScanDataPagination and attach grouped uploads
    inside the standard success_response envelope."""
    paginator = ScanDataPagination()
    page_racks = paginator.paginate_queryset(racks_qs, request, view=view)

    uploads_by_rack = defaultdict(list)
    for upload in uploads_qs.filter(rack_id__in=[rack.id for rack in page_racks]):
        uploads_by_rack[upload.rack_id].append(upload)

    return success_response(
        data={
            "task": {
                "id": str(task.id),
                "name": task.name,
                "store": {
                    "id": str(task.store.id),
                    "name": task.store.name,
                    "company": {
                        "id": str(task.store.company.id),
                        "name": task.store.company.name,
                    },
                },
            },
            "count": paginator.page.paginator.count,
            "next": paginator.get_next_link(),
            "previous": paginator.get_previous_link(),
            "racks": [
                {
                    "rack_no": rack.rack_no,
                    "area": rack.area,
                    "is_undefined": rack.is_undefined,
                    "uploads": serializer_class(
                        uploads_by_rack[rack.id], many=True
                    ).data,
                }
                for rack in page_racks
            ],
        }
    )


class CustomException(Exception):
    """Raise this for a business-logic failure inside a service/view — the
    project-wide EXCEPTION_HANDLER (python_cac_stock_management.handle_exceptions)
    catches it and renders the same {"status": {code, message}, "data"}
    envelope as everything else, so callers never need to catch it
    themselves."""

    def __init__(
        self, message=None, detail=None, status_code=status.HTTP_400_BAD_REQUEST
    ):
        self.message = message
        self.detail = detail
        self.status_code = status_code
        super().__init__(message)

    def __str__(self):
        return self.message or ""


def to_decimal(value, default=None):
    """Best-effort coercion for numeric cells coming out of an uploaded
    csv/xlsx row — these arrive as str, float, int, or None depending on the
    source format, and a bad cell shouldn't blow up the whole import."""
    if value in (None, ""):
        return default
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return default


def safe_filename_part(text, max_bytes=MAX_FILENAME_PART_BYTES):
    """Free text (a task name, a rack number) made safe to use inside a
    download's file name. Letters, digits and combining marks of any
    script are kept, as are `-`, `_` and `.`; everything else — spaces,
    slashes, quotes, other symbols — becomes a hyphen, runs of hyphens
    collapse into one, and leading/trailing separators are dropped, so
    "FKW - 4707 Zirakpur" reads "FKW-4707-Zirakpur" and nothing in it can
    break a file system path or a Content-Disposition header. A number
    written with thousands separators keeps its digits together
    ("12,345" -> "12345", not "12-345")."""
    text = unicodedata.normalize("NFC", str(text or ""))
    text = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", text)
    text = "".join(
        char if char in "-_." or unicodedata.category(char)[0] in "LMN" else "-"
        for char in text
    )
    text = re.sub(r"-{2,}", "-", text).strip("-_.")
    encoded = text.encode()
    if len(encoded) > max_bytes:
        # errors="ignore" drops a multi-byte character cut in half
        text = encoded[:max_bytes].decode(errors="ignore").strip("-_.")
    return text


def download_filename(task_name, report_type, source_name):
    """The name every report/file download carries: `<task name>_<report
    type>.<ext>`, e.g. `FKW-4707-Zirakpur_variance-report.xlsx`.

    `source_name` is the file's own stored/generated name — only its
    extension is used, so a .csv stays a .csv. The rest of that name is
    deliberately dropped: on disk files get a random, collision-proof name
    (see base.base_upload_handlers), which is a storage detail and not
    something to hand to the person downloading the file."""
    parts = (safe_filename_part(task_name), safe_filename_part(report_type))
    stem = "_".join(part for part in parts if part) or "download"
    extension = re.sub(r"[^a-z0-9]", "", os.path.splitext(source_name)[1].lower())
    return f"{stem}.{extension}" if extension else stem


def bulk_create_in_batches(model, objs, batch_size=BULK_CREATE_BATCH_SIZE):
    """bulk_create for a file import of any size. `objs` may be any iterable
    — pass a generator and only one batch of model instances exists in
    memory at a time, instead of the whole file's worth. Returns how many
    rows were created. Wrap the call in transaction.atomic() when a partial
    import must not survive a failure part-way through."""
    objs = iter(objs)
    created = 0
    while chunk := list(itertools.islice(objs, batch_size)):
        model.objects.bulk_create(chunk)
        created += len(chunk)
    return created


def clean_str(value, max_length=None):
    """A free-text cell as a stripped string. With `max_length` (the model
    field's own), a longer value is cut to fit instead of failing the whole
    import with a database error."""
    text = str(value).strip() if value is not None else ""
    return text[:max_length] if max_length is not None else text


def clean_code(value):
    """Normalize an identifier cell (item number, barcode) coming out of an
    uploaded xlsx. openpyxl reads whole-number cells as float (e.g. barcode
    5045554946294 comes back as 5045554946294.0) — left alone, that ".0"
    would never match the plain-string barcode values in a scan file, so
    every whole-number float collapses back to its int form first."""
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def clean_code_list(value):
    """An identifier cell that may list several codes ("8901, 8902;8903") as
    a list of clean codes — split on commas, semicolons, pipes and
    whitespace, blanks dropped, each code kept once in file order. Goes
    through clean_code first, so a single numeric xlsx cell has no ".0"."""
    codes = re.split(r"[,;|\s]+", clean_code(value))
    return list(dict.fromkeys(code for code in codes if code))
