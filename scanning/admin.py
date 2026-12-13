from django.contrib import admin

from scanning.models import ScanRecord, ScanUpload

# Rack is registered in company/admin.py — it now lives in company.models.


@admin.register(ScanUpload)
class ScanUploadAdmin(admin.ModelAdmin):
    list_display = ("rack", "mode", "uploaded_by", "created_at")
    list_select_related = ("rack", "uploaded_by")
    list_filter = ("mode",)


@admin.register(ScanRecord)
class ScanRecordAdmin(admin.ModelAdmin):
    list_display = ("barcode", "rack", "qty", "scanned_at")
    list_select_related = ("rack",)
    search_fields = ("barcode",)
