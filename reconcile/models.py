from django.db import models
from django.utils.translation import gettext as _
from base.models import BaseModel
from base.upload_handlers import handle_reconcile_upload
from task.models import Task


class ReconcileUpload(BaseModel):
    """One reconcile-and-regenerate upload for a Task — the corrected
    article-wise + location-wise file the client sends back after
    reviewing a generated report (same column shape as the "Location Wise
    Diff" report sheet). Unlike InventoryUpload/MasterRecordUpload,
    re-uploading is not whole-file "latest wins" — see ReconcileRecord for
    why: what "wins" is decided per (code, location), not per upload."""

    task = models.ForeignKey(
        Task,
        on_delete=models.CASCADE,
        related_name="reconcile_uploads",
        verbose_name=_("Task"),
        help_text=_("The task this reconcile file was uploaded for."),
    )
    uploaded_by = models.ForeignKey(
        "user.CustomUser",
        on_delete=models.SET_NULL,
        null=True,
        verbose_name=_("Uploaded By"),
        help_text=_("The admin or manager who uploaded this file."),
    )
    upload_file = models.FileField(
        upload_to=handle_reconcile_upload,
        verbose_name=_("File"),
        help_text=_("The uploaded .csv or .xlsx reconcile file."),
    )

    def __str__(self):
        return f"Reconcile upload {self.id} for task {self.task_id}"

    class Meta:
        verbose_name = _("Reconcile Upload")
        verbose_name_plural = _("Reconcile Uploads")
        ordering = ("-created_at",)


class ReconcileRecord(BaseModel):
    """One corrected row from a ReconcileUpload — one (item, location) pair
    with a human-reviewed Reco Qty. Only rows with a real (non-blank) Reco
    value are stored; a blank Reco means "no correction here," nothing
    worth keeping.

    (code, location) is this row's identity across uploads, not just
    within one: compute_variance() looks at every ReconcileRecord for the
    task (every upload's, not just the latest), keeps only the most
    recent upload's row(s) per (code, location) — several rows for the
    same (code, location) within that one upload add up — then sums those
    into each code's Final Qty. So re-uploading a correction for one location
    overrides just that location — a code's other, not-resubmitted
    locations keep whatever they were reconciled to before, instead of
    being silently dropped by a whole-file "latest wins.\" """

    reconcile_upload = models.ForeignKey(
        ReconcileUpload,
        on_delete=models.CASCADE,
        related_name="records",
        verbose_name=_("Reconcile Upload"),
        help_text=_("The upload event this correction came from."),
    )
    code = models.CharField(
        max_length=100,
        db_index=True,
        verbose_name=_("Item/Barcode"),
        help_text=_("The item/barcode code, from the file's 'Item Number' column."),
    )
    location = models.CharField(
        max_length=100,
        blank=True,
        verbose_name=_("Location"),
        help_text=_(
            "Rack/location label, from the file's 'Location' column — part "
            "of this row's identity: a later reconcile upload's row for the "
            "same (code, location) overrides this one; a different "
            "location for the same code is untouched (confirmed: "
            '"can be overridden if the same category and location value '
            'is uploaded").'
        ),
    )
    warehouse_location = models.CharField(
        max_length=100,
        blank=True,
        verbose_name=_("Warehouse Location"),
        help_text=_(
            "The warehouse-level location, from the file's 'XYZ Location' "
            "column — informational only, same as ScanRecord's field of "
            "the same name; not part of the (code, location) override key."
        ),
    )
    reco_qty = models.DecimalField(
        max_digits=14,
        decimal_places=3,
        verbose_name=_("Reco Qty"),
        help_text=_(
            "The corrected quantity for this row, from the file's 'Reco' column."
        ),
    )
    remarks = models.CharField(
        max_length=255,
        blank=True,
        verbose_name=_("Remarks"),
        help_text=_("Free-text note, from the file's 'Remarks' column."),
    )

    def __str__(self):
        return f"{self.code}: reco {self.reco_qty}"

    class Meta:
        verbose_name = _("Reconcile Record")
        verbose_name_plural = _("Reconcile Records")
        ordering = ("-created_at",)
        indexes = [models.Index(fields=["reconcile_upload", "code"])]
