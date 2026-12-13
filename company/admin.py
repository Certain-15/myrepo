from django.contrib import admin

from company.models import Company, Rack, Store


@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "created_at")
    search_fields = ("name", "code")


@admin.register(Store)
class StoreAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "company", "created_at")
    list_select_related = ("company",)
    list_filter = ("company",)
    search_fields = ("name", "code")


@admin.register(Rack)
class RackAdmin(admin.ModelAdmin):
    list_display = ("rack_no", "store", "created_at")
    list_select_related = ("store",)
    list_filter = ("store",)
    search_fields = ("rack_no",)
