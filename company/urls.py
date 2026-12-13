from django.urls import path
from company.views import (
    CompanyListCreateView,
    CompanyDetailView,
    CompanyRestoreView,
    CompanyBulkDeleteView,
    CompanyBulkRestoreView,
    CompanyBulkUploadView,
    StoreListCreateView,
    StoreDetailView,
    RackListCreateView,
    RackDetailView,
    RackDownloadView,
)

urlpatterns = [
    path("stores/", StoreListCreateView.as_view(), name="store-list-create"),
    path("stores/<str:pk>/", StoreDetailView.as_view(), name="store-detail"),
    path("racks/", RackListCreateView.as_view(), name="rack-list-create"),
    path("racks/download/", RackDownloadView.as_view(), name="rack-download"),
    path("racks/<str:pk>/", RackDetailView.as_view(), name="rack-detail"),
    path(
        "bulk-restore/", CompanyBulkRestoreView.as_view(), name="company-bulk-restore"
    ),
    path("bulk-delete/", CompanyBulkDeleteView.as_view(), name="company-bulk-delte"),
    path("bulk-upload/", CompanyBulkUploadView.as_view(), name="company-bulk-upload"),
    path("", CompanyListCreateView.as_view(), name="company-list-create"),
    path("<str:pk>/", CompanyDetailView.as_view(), name="company-detail"),
    path("<str:pk>/restore/", CompanyRestoreView.as_view(), name="company-restore"),
]
