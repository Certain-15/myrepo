from django.urls import path

from inventory.views import (
    InventoryUploadDownloadView,
    InventoryUploadView,
    MasterRecordUploadDownloadView,
    MasterRecordUploadView,
)

urlpatterns = [
    path("<str:task_id>/upload/", InventoryUploadView.as_view(), name="inventory-upload"),
    path(
        "<str:task_id>/upload/download/",
        InventoryUploadDownloadView.as_view(),
        name="inventory-upload-download",
    ),
    path(
        "<str:task_id>/master-records/",
        MasterRecordUploadView.as_view(),
        name="inventory-master-records",
    ),
    path(
        "<str:task_id>/master-records/download/",
        MasterRecordUploadDownloadView.as_view(),
        name="inventory-master-records-download",
    ),
]
