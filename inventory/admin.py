from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html

from inventory.models import (
    InventoryRecord,
    InventoryUpload,
    MasterRecord,
    MasterUpload,
)


def _records_link(upload, record_model, upload_field):
    """A link from an upload to its own records, in that model's paginated
    admin list. Replaces the TabularInline that rendered every record on
    the upload's page — 536,886 master records for one real store, a page
    that never finished loading."""
    if upload is None or upload._state.adding:
        return "-"
    url = reverse(
        f"admin:{record_model._meta.app_label}_{record_model._meta.model_name}"
        "_changelist"
    )
    return format_html(
        '<a href="{}?{}__id__exact={}">View records</a>', url, upload_field, upload.pk
    )


@admin.register(InventoryUpload)
class InventoryUploadAdmin(admin.ModelAdmin):
    list_display = ("task", "uploaded_by", "created_at")
    list_select_related = ("task", "uploaded_by")
    readonly_fields = ("records",)

    @admin.display(description="Records")
    def records(self, obj):
        return _records_link(obj, InventoryRecord, "inventory_upload")


@admin.register(InventoryRecord)
class InventoryRecordAdmin(admin.ModelAdmin):
    list_display = (
        "item_number",
        "material_description",
        "book_qty",
        "rack_no",
        "inventory_upload",
    )
    list_select_related = ("inventory_upload",)
    search_fields = ("item_number",)
    raw_id_fields = ("inventory_upload",)
    # skips a COUNT(*) over every upload's records on each filtered page
    show_full_result_count = False


@admin.register(MasterUpload)
class MasterUploadAdmin(admin.ModelAdmin):
    list_display = ("task", "uploaded_by", "created_at")
    list_select_related = ("task", "uploaded_by")
    readonly_fields = ("records",)

    @admin.display(description="Records")
    def records(self, obj):
        return _records_link(obj, MasterRecord, "master_upload")


@admin.register(MasterRecord)
class MasterRecordAdmin(admin.ModelAdmin):
    list_display = (
        "barcode",
        "product_name",
        "selling_price",
        "rack_no",
        "master_upload",
    )
    list_select_related = ("master_upload",)
    search_fields = ("barcode",)
    raw_id_fields = ("master_upload",)
    show_full_result_count = False
