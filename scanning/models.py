from django.db import models
from django.utils.translation import gettext as _

from base.models import BaseModel
from base.upload_handlers import handle_scan_upload
from scanning.choices import ScanUploadMode, ScanUploadValidationStatus
from company.models import Rack

# Rack itself now lives in company/models.py (Admin-managed CRUD, same as
# Company/Store) — imported above, not redefined here.


class ScanUpload(BaseModel):
    """Audit trail entry for one scan-file upload event — always kept, even
    though a "replace" upload supersedes the ScanRecords of earlier ones."""

    rack = models.ForeignKey(
        Rack,
        on_delete=models.CASCADE,
        related_name="uploads",
        verbose_name=_("Rack"),
        help_text=_(
            "The rack this scan file was uploaded for. A rack belongs to a "
            "Store, not a Task, so it's reused across every task counting "
            "that store — `task` below is what actually scopes this upload."
        ),
    )
    task = models.ForeignKey(
        "task.Task",
        on_delete=models.CASCADE,
        related_name="scan_uploads",
        verbose_name=_("Task"),
        help_text=_("The stock-count task this scan upload belongs to."),
    )
    uploaded_by = models.ForeignKey(
        "user.CustomUser",
        on_delete=models.SET_NULL,
        null=True,
        verbose_name=_("Uploaded By"),
        help_text=_("The supervisor (or admin) who uploaded this scan file."),
    )
    upload_file = models.FileField(
        upload_to=handle_scan_upload,
        verbose_name=_("File"),
        help_text=_("The uploaded .csv or .xlsx scan file."),
    )
    mode = models.CharField(
        max_length=20,
        choices=ScanUploadMode.get_choices(),
        verbose_name=_("Mode"),
        help_text=_(
            "Append or Replace — how this upload combined with the rack's existing scan data."
        ),
    )
    validation_status = models.CharField(
        max_length=20,
        choices=ScanUploadValidationStatus.get_choices(),
        default=ScanUploadValidationStatus.pending.value[0],
        verbose_name=_("Validation Status"),
        help_text=_(
            "Pending while the background task checks this upload's barcodes "
            "against the task's master records, then Completed or Failed. "
            "GET /scan-data/ excludes Pending uploads."
        ),
    )
    invalid_barcode_count = models.PositiveIntegerField(
        null=True,
        blank=True,
        verbose_name=_("Invalid Barcode Count"),
        help_text=_(
            "Records in this upload whose barcode wasn't found in the "
            "task's (latest) master records, as of the last validation "
            "run. Null until validation completes."
        ),
    )
    validation_error = models.TextField(
        blank=True,
        verbose_name=_("Validation Error"),
        help_text=_("Set when validation_status is Failed."),
    )

    def __str__(self):
        return f"{self.mode} upload {self.id}"

    class Meta:
        verbose_name = _("Scan Upload")
        verbose_name_plural = _("Scan Uploads")
        ordering = ("-created_at",)


class ScanRecord(BaseModel):
    """One scanned unit. On a "replace" upload, the previous rack's records
    are deleted (single bulk delete) before these are inserted; on "append"
    they're added alongside the existing ones. GlobalCount is deliberately
    excluded — confirmed not meaningful."""

    rack = models.ForeignKey(
        Rack,
        on_delete=models.CASCADE,
        related_name="scan_records",
        verbose_name=_("Rack"),
        help_text=_("The rack this scan was recorded against."),
    )
    task = models.ForeignKey(
        "task.Task",
        on_delete=models.CASCADE,
        related_name="scan_records",
        verbose_name=_("Task"),
        help_text=_(
            "The stock-count task this scan was recorded for — duplicated "
            "from scan_upload.task (same pattern as `rack` above) so "
            "reporting's per-task queries stay a single-hop filter."
        ),
    )
    scan_upload = models.ForeignKey(
        ScanUpload,
        on_delete=models.CASCADE,
        related_name="records",
        verbose_name=_("Scan Upload"),
        help_text=_("The upload event this record came from."),
    )
    audit_code = models.CharField(
        max_length=255,
        blank=True,
        verbose_name=_("Scanned By"),
        help_text=_(
            "Name of the person doing the scanning, from the file's 'Audit_Code' column."
        ),
    )
    barcode = models.CharField(
        max_length=100,
        db_index=True,
        verbose_name=_("Barcode"),
        help_text=_("The scanned barcode value."),
    )
    qty = models.DecimalField(
        max_digits=14,
        decimal_places=3,
        default=1,
        verbose_name=_("Quantity"),
        help_text=_("Quantity for this scan row (usually 1 — one scan per unit)."),
    )
    scanned_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name=_("Scanned At"),
        help_text=_("Timestamp of the scan, parsed from the file's Date/Time columns."),
    )
    status = models.CharField(
        max_length=20,
        blank=True,
        verbose_name=_("Status"),
        help_text=_("Scan status as reported by the device, e.g. 'valid'."),
    )
    device_id = models.CharField(
        max_length=100,
        blank=True,
        verbose_name=_("Device ID"),
        help_text=_("Device/OS identifier that produced this scan, e.g. 'windowsOs'."),
    )
    pid = models.CharField(
        max_length=100,
        blank=True,
        verbose_name=_("PID"),
        help_text=_(
            "Per-scan identifier from the file's 'pid' column, as reported "
            "by the scanning device. GlobalCount/ModifiedCount/ModifiedUser "
            "from the same file are still not stored — confirmed not "
            "meaningful; pid alone was asked for."
        ),
    )
    warehouse_location = models.CharField(
        max_length=100,
        blank=True,
        verbose_name=_("Warehouse Location"),
        help_text=_(
            "The warehouse-level location, from the file's 'XYZ Location' "
            "column — separate from `rack` (which rack it was scanned at). "
            "Optional; left blank if the file doesn't include it."
        ),
    )

    def __str__(self):
        return f"{self.barcode} x{self.qty}"

    class Meta:
        verbose_name = _("Scan Record")
        verbose_name_plural = _("Scan Records")
        ordering = ("-created_at",)
        indexes = [models.Index(fields=["rack", "barcode"])]
