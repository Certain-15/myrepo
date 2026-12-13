from contextlib import contextmanager

from django.core.exceptions import ValidationError
from django.core.management.utils import get_random_string
from django.db import transaction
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


class _StoredFiles:
    """Tracks files saved during an atomic_upload block so they can be removed on rollback."""

    def __init__(self):
        self._saved = []

    def save(self, field_file, uploaded_file):
        field_file.save(uploaded_file.name, uploaded_file, save=False)
        self._saved.append(field_file)

    def cleanup(self):
        for field_file in self._saved:
            if field_file.name:
                field_file.storage.delete(field_file.name)


@contextmanager
def atomic_upload():
    """Run DB writes atomically and delete any stored files if the transaction rolls back."""
    stored = _StoredFiles()
    try:
        with transaction.atomic():
            yield stored
    except Exception:
        stored.cleanup()
        raise
