import itertools

from django.db.models import Count
from rest_framework import status

from base.file_parsers import (
    iter_tabular_rows,
    normalize_header,
    quoted_columns,
    resolve_columns,
)
from base.strings import NO_DATA_ROWS, UPLOAD_SUCCESS
from base.upload_handlers import atomic_upload
from base.utils import (
    CustomException,
    bulk_create_in_batches,
    clean_code,
    clean_code_list,
    clean_str,
    to_decimal,
)
from company.services import RACK_NO_COLUMN, CompanyService
from inventory.models import (
    InventoryRecord,
    InventoryUpload,
    MasterRecord,
    MasterUpload,
)
from inventory.utils import UploadRowChecks
from task.services import TaskService

RACK_NO_ALIASES = (
    "Bin/ Location/Rack code",
    RACK_NO_COLUMN,
    "Rack Code",
    "Bin Code",
    "Location Code",
)
BOOK_STOCK_COLUMNS = {
    "item_number": ("Item Number", "Item Code", "Barcode"),
    "rate": ("Rate", "MRP"),
    "material_description": (
        "Material Description",
        "Item Description",
        "Item Desc",
        "Description",
    ),
    "cat": ("Cat", "Section", "Category"),
    "cat_desc": ("Cat Desc", "Section", "Category"),
    "div_desc": ("Div Desc", "Division"),
    "book_qty": ("BookS Qty", "Book Qty", "Closing", "Closing Qty", "Closing Stock"),
    "rack_no": RACK_NO_ALIASES,
    "item_barcode": ("Item barcode", "Barcode"),
}
BOOK_STOCK_NON_DESCRIPTIVE_FIELDS = (
    "item_number",
    "item_barcode",
    "rate",
    "book_qty",
    "rack_no",
)
REPORT_COLUMN_HEADERS = frozenset(
    normalize_header(header)
    for header in (
        "Item Number",
        "Item/Barcode",
        "Item barcode",
        "Barcode",
        "Rack",
        "Location",
        "XYZ Location",
        "Rate",
        "Qty",
        "Value",
        "Book Qty",
        "BookS Qty",
        "Total Value",
        "Physical Qty",
        "Physical Value",
        "Difference Qty",
        "Difference Value",
        "Variance Qty",
        "Reco",
        "Remarks",
        "Group",
        "Final Qty",
        "Final Value",
        "Final Difference Qty",
        "Final Difference Value",
        "Scanned By",
        "Scanned At",
        "Status",
        "Device Id",
        "Pid",
    )
)
ATTRIBUTE_MAX_LENGTH = 255
CAT_MAX_LENGTH = InventoryRecord._meta.get_field("cat").max_length
MASTER_RECORD_COLUMNS = {
    "barcode": ("Barcode",),
    "product_name": ("ProductName",),
    "unit_of_measurement": ("UoM",),
    "selling_price": ("Sellingprice",),
    "rack_no": RACK_NO_ALIASES,
}


class InventoryService:
    """Business logic layer for Book Stock (Inventory) and Master Record uploads."""

    @staticmethod
    def _text(record_model, cell, field):
        max_length = record_model._meta.get_field(field).max_length
        return clean_str(cell[field], max_length=max_length)

    @staticmethod
    def _latest_queryset(upload_model, count_relation):
        return (
            upload_model.objects.select_related("uploaded_by")
            .annotate(total_records=Count(count_relation))
            .order_by("-created_at")
        )

    @staticmethod
    def _get_latest_upload(request_user, task_id, upload_model, count_relation):
        TaskService.get_assigned_task_or_403(request_user, task_id)
        return (
            InventoryService._latest_queryset(upload_model, count_relation)
            .filter(task_id=task_id)
            .first()
        )

    @staticmethod
    def _get_upload_for_download(request_user, task_id, upload_model):
        task = TaskService.get_assigned_task_or_403(request_user, task_id)
        upload = (
            upload_model.objects.filter(task_id=task_id)
            .order_by("-created_at")
            .first()
        )
        if not upload or not upload.upload_file:
            raise CustomException(
                "No file is stored for this task.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return task, upload

    @staticmethod
    def _describe_inventory_columns(upload, columns, headers):
        fields_by_header = {}
        for field, column in columns.items():
            if column is not None:
                fields_by_header.setdefault(column, []).append(field)

        cat_is_description = (
            columns["cat"] is not None and columns["cat"] == columns["cat_desc"]
        )
        item_columns, attribute_headers = [], []
        for header in headers:
            fields = fields_by_header.get(header)
            if fields:
                if not set(fields) & set(BOOK_STOCK_NON_DESCRIPTIVE_FIELDS):
                    item_columns.append({"header": header, "field": fields[0]})
                continue
            normalized = normalize_header(header)
            if (
                normalized in REPORT_COLUMN_HEADERS
                or normalized.endswith("value")
                or normalized.endswith("amount")
            ):
                continue
            item_columns.append({"header": header, "field": None})
            attribute_headers.append(header)

        upload.item_columns = item_columns
        return attribute_headers, cat_is_description

    @staticmethod
    def _build_inventory_rows(upload, cells, checks, cat_is_description):
        for row_number, cell in cells:
            item_number = clean_code(cell["item_number"])
            if not item_number:
                continue
            barcodes = clean_code_list(cell["item_barcode"])
            attributes = {}
            for header, value in cell["attributes"].items():
                text = clean_code(value)[:ATTRIBUTE_MAX_LENGTH]
                if text:
                    attributes[header] = text
            record = InventoryRecord(
                inventory_upload=upload,
                item_number=item_number,
                rate=to_decimal(cell["rate"]),
                material_description=InventoryService._text(
                    InventoryRecord, cell, "material_description"
                ),
                cat=(
                    clean_code(cell["cat"])[:CAT_MAX_LENGTH]
                    if cat_is_description
                    else clean_code(cell["cat"])
                ),
                cat_desc=InventoryService._text(InventoryRecord, cell, "cat_desc"),
                div_desc=InventoryService._text(InventoryRecord, cell, "div_desc"),
                book_qty=to_decimal(cell["book_qty"], default=0),
                rack_no=CompanyService.canonical_rack_no(cell["rack_no"]),
                item_barcode=";".join(barcodes),
                attributes=attributes,
            )
            if checks.keep(row_number, record):
                checks.note_rack(record.rack_no)
                checks.note_item_barcodes(item_number, barcodes)
                yield record

    @staticmethod
    def _build_master_rows(upload, cells, checks):
        for row_number, cell in cells:
            barcode = clean_code(cell["barcode"])
            if not barcode:
                continue
            record = MasterRecord(
                master_upload=upload,
                barcode=barcode,
                product_name=InventoryService._text(
                    MasterRecord, cell, "product_name"
                ),
                unit_of_measurement=clean_str(cell["unit_of_measurement"]),
                selling_price=to_decimal(cell["selling_price"]),
                rack_no=CompanyService.canonical_rack_no(cell["rack_no"]),
            )
            if checks.keep(row_number, record):
                checks.note_rack(record.rack_no)
                yield record

    @staticmethod
    def _upload_task_file(
        request_user,
        task_id,
        uploaded_file,
        *,
        upload_model,
        record_model,
        count_relation,
        columns,
        required_fields,
        identifier_fields,
        is_inventory=False,
    ):
        task = TaskService.get_assigned_task_or_403(request_user, task_id)
        resolved_columns, rows = resolve_columns(
            iter_tabular_rows(uploaded_file), columns, required_fields
        )
        first = next(rows, None)
        headers = list(first or ())
        if first is not None:
            rows = itertools.chain([first], rows)

        upload = upload_model(task=task, uploaded_by=request_user)
        if is_inventory:
            attribute_headers, cat_is_description = (
                InventoryService._describe_inventory_columns(
                    upload, resolved_columns, headers
                )
            )
        else:
            attribute_headers, cat_is_description = [], False

        cells = (
            (
                row_number,
                {
                    **{
                        field: row.get(column)
                        for field, column in resolved_columns.items()
                    },
                    "attributes": {h: row.get(h) for h in attribute_headers},
                },
            )
            for row_number, row in enumerate(rows, start=2)
        )
        checks = UploadRowChecks(record_model, resolved_columns, identifier_fields)

        with atomic_upload() as stored_files:
            stored_files.save(upload.upload_file, uploaded_file)
            upload.save()
            built_rows = (
                InventoryService._build_inventory_rows(
                    upload, cells, checks, cat_is_description
                )
                if is_inventory
                else InventoryService._build_master_rows(upload, cells, checks)
            )
            row_count = bulk_create_in_batches(record_model, built_rows)
            checks.problems.raise_if_any()
            if not row_count:
                raise CustomException(
                    NO_DATA_ROWS.format(
                        columns=quoted_columns(
                            [columns[f][0] for f in required_fields], "and"
                        )
                    )
                )

        saved_upload = (
            InventoryService._latest_queryset(upload_model, count_relation)
            .filter(id=upload.id)
            .first()
        )
        message = " ".join([UPLOAD_SUCCESS, *checks.warnings(task)])
        return saved_upload, message

    # ---- Inventory (Book Stock) ----

    @staticmethod
    def get_latest_inventory_upload(request_user, task_id):
        return InventoryService._get_latest_upload(
            request_user, task_id, InventoryUpload, "items"
        )

    @staticmethod
    def upload_inventory_file(request_user, task_id, uploaded_file):
        return InventoryService._upload_task_file(
            request_user,
            task_id,
            uploaded_file,
            upload_model=InventoryUpload,
            record_model=InventoryRecord,
            count_relation="items",
            columns=BOOK_STOCK_COLUMNS,
            required_fields=("item_number",),
            identifier_fields=("item_number", "cat", "rack_no"),
            is_inventory=True,
        )

    @staticmethod
    def download_inventory_file(request_user, task_id):
        return InventoryService._get_upload_for_download(
            request_user, task_id, InventoryUpload
        )

    # ---- Master Records ----

    @staticmethod
    def get_latest_master_upload(request_user, task_id):
        return InventoryService._get_latest_upload(
            request_user, task_id, MasterUpload, "records"
        )

    @staticmethod
    def upload_master_file(request_user, task_id, uploaded_file):
        return InventoryService._upload_task_file(
            request_user,
            task_id,
            uploaded_file,
            upload_model=MasterUpload,
            record_model=MasterRecord,
            count_relation="records",
            columns=MASTER_RECORD_COLUMNS,
            required_fields=("barcode",),
            identifier_fields=("barcode", "unit_of_measurement", "rack_no"),
            is_inventory=False,
        )

    @staticmethod
    def download_master_file(request_user, task_id):
        return InventoryService._get_upload_for_download(
            request_user, task_id, MasterUpload
        )
