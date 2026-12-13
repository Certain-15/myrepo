from django.urls import path

from scanning.views import (
    RackListView,
    ScanUploadDiscardView,
    ScanUploadDownloadView,
    ScanUploadDuplicatesView,
    ScanUploadMergeView,
    ScanUploadView,
)

urlpatterns = [
    path("<str:task_id>/rack-status/", RackListView.as_view(), name="scanning-rack-status"),
    path("<str:task_id>/scan-data/", ScanUploadView.as_view(), name="scanning-scan-data"),
    path(
        "<str:task_id>/scan-data/duplicates/",
        ScanUploadDuplicatesView.as_view(),
        name="scanning-scan-data-duplicates",
    ),
    path(
        "<str:task_id>/scan-data/merge/",
        ScanUploadMergeView.as_view(),
        name="scanning-scan-data-merge",
    ),
    path(
        "<str:task_id>/scan-data/discard/",
        ScanUploadDiscardView.as_view(),
        name="scanning-scan-data-discard",
    ),
    path(
        "<str:task_id>/scan-data/<str:upload_id>/download/",
        ScanUploadDownloadView.as_view(),
        name="scanning-scan-data-download",
    ),
]
