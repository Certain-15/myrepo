from base.choices import ChoiceEnum


class ScanUploadMode(ChoiceEnum):
    """How a scan upload behaves when a rack already has scan data.

    "None" from the requirement text is not a stored mode — it's mapped to
    replace at the API layer (confirmed).
    """

    append = ("append", "Append")
    replace = ("replace", "Replace")


class ScanUploadValidationStatus(ChoiceEnum):
    """Whether a ScanUpload's barcodes have been checked against the task's
    master records yet — set by a background Celery task, not inline in
    the upload request. GET /scan-data/ excludes `pending` uploads."""

    pending = ("pending", "Pending")
    completed = ("completed", "Completed")
    failed = ("failed", "Failed")
