
from django.core.management.utils import get_random_string
from django.utils import timezone




def get_extension(filename):
    return f".{filename.split('.')[-1]}"


def get_random_name(filename):
    return f"{get_random_string(12)}-{int(timezone.now().timestamp() * 1000)}{get_extension(filename)}"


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
