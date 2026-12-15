from django.db import models
from django.utils.translation import gettext as _

from base.base_models import BaseModel
from base.base_upload_handlers import handle_barcode_upload, handle_book_upload
from task.models import Task


class InventoryUpload(BaseModel):
    """One upload event for a Task's inventory (Book Stock) file. Re-uploading
    replaces the previous upload's line items (confirmed) — this row itself
    is kept as an audit trail entry (who uploaded, when)."""

    task = models.ForeignKey(
        Task,
        on_delete=models.CASCADE,
        related_name="inventory_uploads",
        verbose_name=_("Task"),
        help_text=_("The task this inventory file was uploaded for."),
    )
    uploaded_by = models.ForeignKey(
        "user.CustomUser",
        on_delete=models.SET_NULL,
        null=True,
        verbose_name=_("Uploaded By"),
        help_text=_("The manager (or admin) who uploaded this file."),
    )
    file = models.FileField(
        upload_to=handle_book_upload,
        verbose_name=_("File"),
        help_text=_("The uploaded .csv or .xlsx inventory (Book Stock) file."),
    )
    item_columns = models.JSONField(
        default=list,
        blank=True,
        verbose_name=_("Item Columns"),
        help_text=_(
            "The file's own descriptive columns, in file order, as "
            '[{"header": <the file\'s header>, "field": <InventoryRecord '
            "field it was read into, or null>}] — what every item-level report "
            "shows next to the Item Number, under the file's own headers (a "
            "client's DIVISION/SECTION/DEPARTMENT/STYLE CODE/... as much as the "
            "team's Material Description/Cat/Cat Desc). A null field means the "
            "value is in InventoryRecord.attributes. Empty for an upload made "
            "before this existed: the reports then show Material Description, "
            "Cat and Cat Desc."
        ),
    )

    def __str__(self):
        return f"Inventory upload {self.id} for task {self.task_id}"

    class Meta:
        verbose_name = _("Inventory Upload")
        verbose_name_plural = _("Inventory Uploads")
        ordering = ("-created_at",)


class InventoryRecord(BaseModel):
    """One row of the confirmed Book Stock sheet columns — nothing more."""

    inventory_upload = models.ForeignKey(
        InventoryUpload,
        on_delete=models.CASCADE,
        related_name="items",
        verbose_name=_("Inventory Upload"),
        help_text=_("The upload event this line item came from."),
    )
    item_number = models.CharField(
        max_length=100,
        db_index=True,
        verbose_name=_("Item Number"),
        help_text=_(
            "The item/article code, as given in the Book Stock file's 'Item Number' column."
        ),
    )
    rate = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        verbose_name=_("Rate"),
        help_text=_("Unit price, from the file's 'Rate' column."),
    )
    material_description = models.CharField(
        max_length=255,
        blank=True,
        verbose_name=_("Material Description"),
        help_text=_(
            "Item name/description, from the file's 'Material Description' column."
        ),
    )
    cat = models.CharField(
        max_length=50,
        blank=True,
        verbose_name=_("Category Code"),
        help_text=_(
            "Category code, from the file's 'Cat' column. Kept as text, not "
            "a number, even though the team's codes happen to look numeric "
            "(10, 20, 42...) — like item_number/barcode, it's an identifier "
            "you look up and match, never add or compare as a quantity, and "
            "a numeric field would silently drop a leading zero (e.g. '05') "
            "if the team ever used one."
        ),
    )
    cat_desc = models.CharField(
        max_length=255,
        blank=True,
        verbose_name=_("Category Description"),
        help_text=_("Category description, from the file's 'Cat Desc' column."),
    )
    div_desc = models.CharField(
        max_length=255,
        blank=True,
        verbose_name=_("Div Desc"),
        help_text=_(
            "Division description, from the file's 'Div Desc' column (the "
            "team's real Book Stock export column is 'DIV_DESC') — a "
            "broader business grouping than Cat/Cat Desc (e.g. Fashion, "
            "FMCG: Food; several categories can belong to one division). "
            "No separate division code column is confirmed, unlike "
            "Cat/Cat Desc — this is description-only. Optional; left "
            "blank if the file doesn't include it."
        ),
    )
    book_qty = models.DecimalField(
        max_digits=14,
        decimal_places=3,
        default=0,
        verbose_name=_("Book Quantity"),
        help_text=_(
            "Expected quantity for this store, from the file's 'BookS Qty' column — "
            "kept as 'book' (not 'inventory') qty since that's the term the "
            "confirmed report itself uses, alongside 'Physical Qty'."
        ),
    )
    rack_no = models.CharField(
        max_length=100,
        blank=True,
        default="",
        verbose_name=_("Bin/Location/Rack Code"),
        help_text=_(
            "Where the item is booked, from the file's 'Bin/ Location/Rack "
            "code' column — the same code as company.Rack.rack_no, but plain "
            "text, not a ForeignKey: a book row naming a rack the store "
            "doesn't define must still be kept (dropping it would under-count "
            "Book Qty). Informational only — it never changes Book Qty. "
            "Optional; blank if the file doesn't include it."
        ),
    )
    item_barcode = models.TextField(
        blank=True,
        default="",
        verbose_name=_("Item Barcode"),
        help_text=_(
            "The item's barcode(s), from the file's 'Item barcode' column. "
            "One cell may list several (separated by , ; | or spaces); they "
            "are stored cleaned and joined with ';'. A TextField because a "
            "long list must never fail the import. Optional; blank if the "
            "file doesn't include it."
        ),
    )
    attributes = models.JSONField(
        default=dict,
        blank=True,
        verbose_name=_("Attributes"),
        help_text=_(
            "This row's values for the file's other descriptive columns — "
            "those no field above reads (a client's DEPARTMENT, STYLE CODE, "
            "COLOUR, SIZE, SEASON, HSN code, ...) — as {<the file's header>: "
            "<text>}. Shown in the reports under that header (see "
            "InventoryUpload.item_columns); never used for matching or totals."
        ),
    )

    def __str__(self):
        return f"{self.item_number} (book qty {self.book_qty})"

    class Meta:
        verbose_name = _("Inventory Record")
        verbose_name_plural = _("Inventory Records")
        ordering = ("-created_at",)
        indexes = [models.Index(fields=["inventory_upload", "item_number"])]


class MasterRecordUpload(BaseModel):
    """One upload event for a Task's master record (Valid Barcode Records) file."""

    task = models.ForeignKey(
        Task,
        on_delete=models.CASCADE,
        related_name="master_record_uploads",
        verbose_name=_("Task"),
        help_text=_("The task this master record file was uploaded for."),
    )
    uploaded_by = models.ForeignKey(
        "user.CustomUser",
        on_delete=models.SET_NULL,
        null=True,
        verbose_name=_("Uploaded By"),
        help_text=_("The manager (or admin) who uploaded this file."),
    )
    file = models.FileField(
        upload_to=handle_barcode_upload,
        verbose_name=_("File"),
        help_text=_(
            "The uploaded .csv or .xlsx master record (Valid Barcode Records) file."
        ),
    )

    def __str__(self):
        return f"Master record upload {self.id} for task {self.task_id}"

    class Meta:
        verbose_name = _("Master Record Upload")
        verbose_name_plural = _("Master Record Uploads")
        ordering = ("-created_at",)


class MasterRecord(BaseModel):
    """One row of the confirmed barcode_records.xlsx columns — the master
    reference list the device checks scans against live during scanning."""

    master_record_upload = models.ForeignKey(
        MasterRecordUpload,
        on_delete=models.CASCADE,
        related_name="records",
        verbose_name=_("Master Record Upload"),
        help_text=_("The upload event this record came from."),
    )
    barcode = models.CharField(
        max_length=100,
        db_index=True,
        verbose_name=_("Barcode"),
        help_text=_("The valid barcode value, from the file's 'Barcode' column."),
    )
    product_name = models.CharField(
        max_length=255,
        blank=True,
        verbose_name=_("Product Name"),
        help_text=_("Item description, from the file's 'ProductName' column."),
    )
    uom = models.CharField(
        max_length=20,
        blank=True,
        verbose_name=_("Unit of Measure"),
        help_text=_("Unit of measure (e.g. 'PCS'), from the file's 'UoM' column."),
    )
    selling_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        verbose_name=_("Selling Price"),
        help_text=_("Price, from the file's 'Sellingprice' column."),
    )
    rack_no = models.CharField(
        max_length=100,
        blank=True,
        default="",
        verbose_name=_("Bin/Location/Rack Code"),
        help_text=_(
            "Where this barcode is kept, from the file's 'Bin/ Location/Rack "
            "code' column — the same code as company.Rack.rack_no, stored as "
            "plain text like InventoryRecord.rack_no. Informational only — "
            "scan validation still checks the barcode alone. Optional; blank "
            "if the file doesn't include it."
        ),
    )

    def __str__(self):
        return self.barcode

    class Meta:
        verbose_name = _("Master Record")
        verbose_name_plural = _("Master Records")
        ordering = ("-created_at",)
        indexes = [models.Index(fields=["master_record_upload", "barcode"])]
