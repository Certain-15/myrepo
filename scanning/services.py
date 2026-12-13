from collections import defaultdict, namedtuple

from django.db import transaction
from django.db.models import Case, CharField, Count, OuterRef, Q, Subquery, Value, When
from django.utils import timezone
from rest_framework import status

from base.choices import RackStatus
from base.file_parsers import iter_tabular_rows, resolve_columns
from base.strings import NO_BARCODE_ROWS, SCAN_RACK_NOT_DEFINED, SCAN_UPLOAD_NOT_FOUND
from base.upload_checks import RowProblems
from base.upload_handlers import atomic_upload
from base.utils import (
    CustomException,
    bulk_create_in_batches,
    clean_code,
    clean_str,
    get_record_or_404,
    to_decimal,
)
from company.models import UNDEFINED_RACK_NO, Rack
from company.services import CompanyService
from scanning.choices import ScanUploadMode, ScanUploadValidationStatus
from scanning.models import ScanRecord, ScanUpload
from scanning.utils import parse_scan_datetime
from task.models import Task
from task.services import TaskService

_ScanRow = namedtuple(
    "_ScanRow",
    "barcode audit_code qty scanned_at status device_id pid warehouse_location",
)

SCAN_COLUMNS = {
    "barcode": ("Barcode",),
    "rack_no": ("Rack_No",),
    "audit_code": ("Audit_Code",),
    "qty": ("Qty",),
    "date": ("Date",),
    "time": ("Time",),
    "status": ("Status",),
    "device_id": ("DeviceId",),
    "pid": ("pid",),
    "warehouse_location": ("XYZ Location",),
}
SCAN_IDENTIFIER_FIELDS = ("barcode", "pid")
SCAN_FREE_TEXT_MAX_LENGTHS = {
    name: ScanRecord._meta.get_field(name).max_length
    for name in ("audit_code", "status", "device_id", "warehouse_location")
}


class ScanningService:
    """Business logic layer for scan uploads, rack status, merging, and discarding."""

    @staticmethod
    def _parse_scan_rows(uploaded_file):
        columns, rows = resolve_columns(
            iter_tabular_rows(uploaded_file), SCAN_COLUMNS, required=("barcode",)
        )
        problems = RowProblems(ScanRecord, SCAN_IDENTIFIER_FIELDS)
        max_length = SCAN_FREE_TEXT_MAX_LENGTHS
        rows_by_rack_no = defaultdict(list)

        for row_number, row in enumerate(rows, start=2):
            cell = {field: row.get(column) for field, column in columns.items()}
            barcode = clean_code(cell["barcode"])
            if not barcode:
                continue
            scan_row = _ScanRow(
                barcode=barcode,
                audit_code=clean_str(cell["audit_code"], max_length["audit_code"]),
                qty=to_decimal(cell["qty"], default=1),
                scanned_at=parse_scan_datetime(cell["date"], cell["time"]),
                status=clean_str(cell["status"], max_length["status"]),
                device_id=clean_str(cell["device_id"], max_length["device_id"]),
                pid=clean_code(cell["pid"]),
                warehouse_location=clean_str(
                    cell["warehouse_location"], max_length["warehouse_location"]
                ),
            )
            if problems.check(scan_row, row_number, columns):
                rows_by_rack_no[
                    CompanyService.location_or_undefined(cell["rack_no"])
                ].append(scan_row)

        problems.raise_if_any()
        return rows_by_rack_no

    @staticmethod
    def _queue_barcode_validation(upload_ids):
        try:
            from scanning.tasks import validate_scan_uploads_task
        except ImportError:
            return
        transaction.on_commit(lambda: validate_scan_uploads_task.delay(upload_ids))

    @staticmethod
    def get_task_and_upload_racks(request_user, task_id, duplicates_only=False):
        TaskService.get_assigned_task_or_403(request_user, task_id)
        task = Task.objects.select_related("store", "store__company").get(id=task_id)

        uploads_qs = ScanUpload.objects.filter(task=task).exclude(
            validation_status=ScanUploadValidationStatus.pending.value[0]
        )
        if duplicates_only:
            rack_ids = (
                uploads_qs.values("rack_id")
                .annotate(upload_count=Count("id"))
                .filter(upload_count__gt=1)
                .values_list("rack_id", flat=True)
            )
        else:
            rack_ids = uploads_qs.values_list("rack_id", flat=True).distinct()

        return task, Rack.objects.filter(id__in=rack_ids).order_by("rack_no")

    @staticmethod
    def get_uploads_for_racks(task, rack_ids):
        uploads = (
            ScanUpload.objects.filter(task=task, rack_id__in=rack_ids)
            .exclude(validation_status=ScanUploadValidationStatus.pending.value[0])
            .select_related("uploaded_by")
            .annotate(total_records=Count("records"))
            .order_by("created_at")
        )
        uploads_by_rack = defaultdict(list)
        for upload in uploads:
            uploads_by_rack[upload.rack_id].append(upload)
        return uploads_by_rack

    @staticmethod
    def upload_scan_file(request_user, task_id, validated_data):
        task = TaskService.get_assigned_task_or_403(request_user, task_id)
        uploaded_file = validated_data["file"]
        mode = validated_data.get("mode") or ScanUploadMode.replace.value[0]

        rows_by_rack_no = ScanningService._parse_scan_rows(uploaded_file)
        if not rows_by_rack_no:
            raise CustomException(NO_BARCODE_ROWS)

        racks_by_no = {
            r.rack_no: r
            for r in Rack.objects.filter(
                store_id=task.store_id, rack_no__in=rows_by_rack_no.keys()
            )
        }
        missing = sorted(
            set(rows_by_rack_no) - set(racks_by_no) - {UNDEFINED_RACK_NO}
        )
        skipped = [
            {
                "rack_no": rack_no,
                "row_count": len(rows_by_rack_no[rack_no]),
                "reason": SCAN_RACK_NOT_DEFINED.format(
                    rack_no=rack_no, undefined_rack_no=UNDEFINED_RACK_NO
                ),
            }
            for rack_no in missing
        ]
        valid_rows_by_rack_no = {
            rack_no: rows
            for rack_no, rows in rows_by_rack_no.items()
            if rack_no in racks_by_no or rack_no == UNDEFINED_RACK_NO
        }

        scan_uploads = []
        uploads_by_rack_id = {}
        replaced_rack_ids = set()
        previous_uploads = []

        if valid_rows_by_rack_no:
            with atomic_upload() as stored_files:
                if (
                    UNDEFINED_RACK_NO not in racks_by_no
                    and UNDEFINED_RACK_NO in valid_rows_by_rack_no
                ):
                    racks_by_no[UNDEFINED_RACK_NO] = (
                        CompanyService.get_or_create_undefined_rack(task.store_id)
                    )

                uploads_by_rack_no = {
                    rack_no: ScanUpload(
                        rack=racks_by_no[rack_no],
                        task=task,
                        uploaded_by=request_user,
                        mode=(
                            ScanUploadMode.append.value[0]
                            if rack_no == UNDEFINED_RACK_NO
                            else mode
                        ),
                    )
                    for rack_no in valid_rows_by_rack_no
                }
                scan_uploads = list(uploads_by_rack_no.values())
                uploads_by_rack_id = {u.rack_id: u for u in scan_uploads}
                replaced_rack_ids = {
                    u.rack_id
                    for u in scan_uploads
                    if u.mode == ScanUploadMode.replace.value[0]
                }

                first_upload = scan_uploads[0]
                stored_files.save(first_upload.upload_file, uploaded_file)
                for upload in scan_uploads[1:]:
                    upload.upload_file.name = first_upload.upload_file.name
                ScanUpload.objects.bulk_create(scan_uploads)

                previous_uploads = list(
                    ScanUpload.objects.filter(
                        task=task, rack_id__in=list(uploads_by_rack_id)
                    ).exclude(id__in=[u.id for u in scan_uploads])
                )
                superseded = [
                    pu for pu in previous_uploads if pu.rack_id in replaced_rack_ids
                ]
                if superseded:
                    ScanningService.discard_scan_uploads(superseded)

                bulk_create_in_batches(
                    ScanRecord,
                    (
                        ScanRecord(
                            rack=upload.rack,
                            task=task,
                            scan_upload=upload,
                            **row._asdict(),
                        )
                        for rack_no, upload in uploads_by_rack_no.items()
                        for row in valid_rows_by_rack_no[rack_no]
                    ),
                )

                ScanningService._queue_barcode_validation(
                    [str(u.id) for u in scan_uploads]
                )

        dup_by_rack_id = defaultdict(list)
        for pu in previous_uploads:
            if pu.rack_id not in replaced_rack_ids:
                dup_by_rack_id[pu.rack_id].append(str(pu.id))
        duplicate_uploads = [
            {
                "rack_no": uploads_by_rack_id[rack_id].rack.rack_no,
                "new_upload_id": str(uploads_by_rack_id[rack_id].id),
                "previous_upload_ids": prev_ids,
            }
            for rack_id, prev_ids in dup_by_rack_id.items()
        ]

        return {
            "created": scan_uploads,
            "skipped": skipped,
            "duplicate_uploads": duplicate_uploads,
        }

    @staticmethod
    def _resolve_uploads_for_task(task, upload_ids):
        requested = set(upload_ids)
        uploads_by_id = {u.id: u for u in ScanUpload.objects.filter(id__in=requested)}
        missing = requested - set(uploads_by_id)
        if missing:
            raise CustomException(
                f"Unknown upload id(s): {sorted(str(m) for m in missing)}"
            )
        uploads = list(uploads_by_id.values())
        if any(u.task_id != task.id for u in uploads):
            raise CustomException("Every upload must belong to this task.")
        return uploads

    @staticmethod
    def merge_uploads(request_user, task_id, validated_data):
        task = TaskService.get_assigned_task_or_403(request_user, task_id)
        into_upload = get_record_or_404(
            ScanUpload.objects,
            validated_data["merge_into_id"],
            message=SCAN_UPLOAD_NOT_FOUND,
        )
        if into_upload.task_id != task.id:
            raise CustomException("Every upload must belong to this task.")

        from_uploads = ScanningService._resolve_uploads_for_task(
            task, validated_data["merge_from_ids"]
        )
        ScanningService.merge_scan_uploads(into_upload, from_uploads)
        merged = ScanUpload.global_objects.select_related("rack", "uploaded_by").get(
            id=into_upload.id
        )
        return merged, len(from_uploads)

    @staticmethod
    def discard_uploads(request_user, task_id, validated_data):
        task = TaskService.get_assigned_task_or_403(request_user, task_id)
        uploads = ScanningService._resolve_uploads_for_task(
            task, validated_data["upload_ids"]
        )
        ScanningService.discard_scan_uploads(uploads)
        return uploads

    @staticmethod
    def get_upload_for_download(request_user, task_id, upload_id):
        task = TaskService.get_assigned_task_or_403(request_user, task_id)
        upload = get_record_or_404(
            ScanUpload.objects.select_related("rack").filter(task_id=task_id),
            upload_id,
            message=SCAN_UPLOAD_NOT_FOUND,
        )
        if not upload.upload_file:
            raise CustomException(
                "No file is stored for this upload.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return task, upload

    @staticmethod
    def list_rack_statuses(request_user, task_id, wanted_status=""):
        task = TaskService.get_assigned_task_or_403(request_user, task_id)

        wanted_status = (wanted_status or "").strip().lower()
        valid_statuses = {member.value[0] for member in RackStatus}
        if wanted_status and wanted_status not in valid_statuses:
            raise CustomException(
                "status must be one of: " + ", ".join(sorted(valid_statuses)) + "."
            )

        latest_upload = ScanUpload.objects.filter(
            rack=OuterRef("pk"), task_id=task_id
        ).order_by("-created_at")

        racks = (
            Rack.objects.filter(store_id=task.store_id)
            .annotate(
                total_records=Count(
                    "scan_records",
                    filter=Q(scan_records__task_id=task_id),
                    distinct=True,
                ),
                submitted_by_email=Subquery(
                    latest_upload.values("uploaded_by__email")[:1]
                ),
                last_uploaded_at=Subquery(latest_upload.values("created_at")[:1]),
            )
            .annotate(
                status=Case(
                    When(total_records__gt=0, then=Value(RackStatus.done.value[0])),
                    default=Value(RackStatus.pending.value[0]),
                    output_field=CharField(),
                )
            )
            .exclude(rack_no=UNDEFINED_RACK_NO, total_records=0)
            .order_by("rack_no")
        )
        if wanted_status == RackStatus.pending.value[0]:
            racks = racks.filter(total_records=0)
        elif wanted_status == RackStatus.done.value[0]:
            racks = racks.filter(total_records__gt=0)
        return racks

    @staticmethod
    @transaction.atomic
    def merge_scan_uploads(into_upload, from_uploads):
        from_uploads = list(dict.fromkeys(from_uploads))
        if not from_uploads:
            raise CustomException("At least one merge_from upload is required.")

        for from_upload in from_uploads:
            if into_upload.rack_id != from_upload.rack_id:
                raise CustomException("Cannot merge uploads for different racks.")
            if into_upload.id == from_upload.id:
                raise CustomException("Cannot merge an upload into itself.")

        into_records = {
            r.barcode: r for r in ScanRecord.objects.filter(scan_upload=into_upload)
        }
        records_by_upload_id = defaultdict(list)
        for record in ScanRecord.objects.filter(scan_upload__in=from_uploads):
            records_by_upload_id[record.scan_upload_id].append(record)

        to_update = []
        updated_ids = set()
        to_delete = []
        to_move = []

        for from_upload in from_uploads:
            for record in records_by_upload_id[from_upload.id]:
                if record.barcode in into_records:
                    into_rec = into_records[record.barcode]
                    into_rec.qty += record.qty
                    if into_rec.id not in updated_ids:
                        to_update.append(into_rec)
                        updated_ids.add(into_rec.id)
                    to_delete.append(record.id)
                else:
                    record.scan_upload = into_upload
                    into_records[record.barcode] = record
                    to_move.append(record)

        if to_update:
            ScanRecord.objects.bulk_update(to_update, ["qty"])
        if to_delete:
            ScanRecord.objects.filter(id__in=to_delete).delete()
        if to_move:
            ScanRecord.objects.bulk_update(to_move, ["scan_upload"])

        now = timezone.now()
        ScanUpload.objects.filter(id__in=[u.id for u in from_uploads]).update(
            is_deleted=True, deleted_at=now, restored_at=None, modified_at=now
        )

    @staticmethod
    @transaction.atomic
    def discard_scan_uploads(uploads):
        ScanRecord.objects.filter(scan_upload__in=uploads).delete()
        now = timezone.now()
        ScanUpload.objects.filter(id__in=[u.id for u in uploads]).update(
            is_deleted=True, deleted_at=now, restored_at=None, modified_at=now
        )


# Backward-compatible module-level aliases.
merge_scan_uploads = ScanningService.merge_scan_uploads
discard_scan_uploads = ScanningService.discard_scan_uploads
