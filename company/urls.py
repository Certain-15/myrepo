from django.urls import path

from company.views import (
    CompanyBulkDeleteView,
    CompanyBulkRestoreView,
    CompanyBulkUploadView,
    CompanyDetailView,
    CompanyListCreateView,
    CompanyRestoreView,
    RackBulkDeleteView,
    RackBulkRestoreView,
    RackBulkUploadView,
    RackDetailView,
    RackDownloadView,
    RackListCreateView,
    RackRestoreView,
    StoreBulkDeleteView,
    StoreBulkRestoreView,
    StoreBulkUploadView,
    StoreDetailView,
    StoreListCreateView,
    StoreRestoreView,
)

urlpatterns = [
    path("stores/", StoreListCreateView.as_view(), name="store-list-create"),
    # path(
    #     "stores/bulk-restore/",
    #     StoreBulkRestoreView.as_view(),
    #     name="store-bulk-restore",
    # ),
    # path(
    #     "stores/bulk-delete/",
    #     StoreBulkDeleteView.as_view(),
    #     name="store-bulk-delete",
    # ),
    # path(
    #     "stores/bulk-upload/",
    #     StoreBulkUploadView.as_view(),
    #     name="store-bulk-upload",
    # ),
    path("stores/<str:pk>/", StoreDetailView.as_view(), name="store-detail"),
    # path(
    #     "stores/<str:pk>/restore/",
    #     StoreRestoreView.as_view(),
    #     name="store-restore",
    # ),
    path("racks/", RackListCreateView.as_view(), name="rack-list-create"),
    # path(
    #     "racks/bulk-restore/",
    #     RackBulkRestoreView.as_view(),
    #     name="rack-bulk-restore",
    # ),
    # path(
    #     "racks/bulk-delete/",
    #     RackBulkDeleteView.as_view(),
    #     name="rack-bulk-delete",
    # ),
    # path(
    #     "racks/bulk-upload/",
    #     RackBulkUploadView.as_view(),
    #     name="rack-bulk-upload",
    # ),
    path("racks/download/", RackDownloadView.as_view(), name="rack-download"),
    path("racks/<str:pk>/", RackDetailView.as_view(), name="rack-detail"),
    # path(
    #     "racks/<str:pk>/restore/",
    #     RackRestoreView.as_view(),
    #     name="rack-restore",
    # ),


    
    path("bulk-restore/", CompanyBulkRestoreView.as_view(), name="company-bulk-restore"),
    path("bulk-delete/", CompanyBulkDeleteView.as_view(), name="company-bulk-delete"),
    path("bulk-upload/", CompanyBulkUploadView.as_view(), name="company-bulk-upload"),
    path("", CompanyListCreateView.as_view(), name="company-list-create"),
    path("<str:pk>/", CompanyDetailView.as_view(), name="company-detail"),
    path("<str:pk>/restore/", CompanyRestoreView.as_view(), name="company-restore"),
]
