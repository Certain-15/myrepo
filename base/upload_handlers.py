from django.core.exceptions import ValidationError
from django.core.management.utils import get_random_string
from django.utils import timezone

from base.strings import FILE_UPLOAD_LIMIT, UNSUPPORTED_FILE_TYPE

# 50 MB: the team's real Book Stock / scan files run 17-30 MB, so this leaves
# headroom. nginx's client_max_body_size (setup.sh) sits a little above it as
# the backstop, so an oversized file normally gets this app's JSON 400 (via
# base.base_serializers.UploadFileField), not nginx's HTML 413.
MAX_UPLOAD_SIZE_BYTES = 52428800
ALLOWED_UPLOAD_EXTENSIONS = (".csv", ".xlsx")


def get_extension(filename):
    return f".{filename.split('.')[-1]}"


def get_random_name(filename):
    return f"{get_random_string(12)}-{int(timezone.now().timestamp() * 1000)}{get_extension(filename)}"


def handle_upload_size_limit(file):
    if file.size > MAX_UPLOAD_SIZE_BYTES:
        raise ValidationError(FILE_UPLOAD_LIMIT)


def handle_upload_file_type(file):
    if get_extension(file.name).lower() not in ALLOWED_UPLOAD_EXTENSIONS:
        raise ValidationError(UNSUPPORTED_FILE_TYPE)


def handle_book_upload(instance, filename):
    return f"book-uploads/{instance.id.hex}/{get_random_name(filename)}"


def handle_barcode_upload(instance, filename):
    return f"barcode-uploads/{instance.id.hex}/{get_random_name(filename)}"


def handle_scan_upload(instance, filename):
    return f"scan-uploads/{instance.id.hex}/{get_random_name(filename)}"


def handle_report_file(instance, filename):
    return f"variance-reports/{instance.id.hex}/{get_random_name(filename)}"


def handle_reconcile_upload(instance, filename):
    return f"reconcile-uploads/{instance.id.hex}/{get_random_name(filename)}"
