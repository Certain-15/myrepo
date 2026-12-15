from drf_yasg.utils import swagger_auto_schema
from rest_framework.parsers import FormParser, MultiPartParser

from base.file_downloads import FILE_FORMAT_PARAMETER, file_download_response
from base.utils import success_response
from base.views import CustomAPIView, ScopedAPIView
from inventory.permissions import InventoryViewPermissions, InventoryWritePermissions
from inventory.serializers import (
    FileUploadSerializer,
    InventoryUploadSerializer,
    MasterRecordUploadSerializer,
)
from inventory.services import InventoryService


class InventoryUploadView(ScopedAPIView):
    """Get the latest Book Stock upload or upload a new Book Stock file for a task."""

    parser_classes = (MultiPartParser, FormParser)
    view_permissions = InventoryViewPermissions
    write_permissions = InventoryWritePermissions

    @swagger_auto_schema(responses={200: InventoryUploadSerializer})
    def get(self, request, task_id):
        upload = InventoryService.get_latest_inventory_upload(request.user, task_id)
        if not upload:
            return success_response(message="No file uploaded yet for this task.")
        return success_response(data=InventoryUploadSerializer(upload).data)

    @swagger_auto_schema(
        request_body=FileUploadSerializer,
        responses={200: InventoryUploadSerializer},
    )
    def post(self, request, task_id):
        serializer = FileUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        upload, message = InventoryService.upload_inventory_file(
            request.user, task_id, serializer.validated_data["file"]
        )
        return success_response(
            data=InventoryUploadSerializer(upload).data,
            message=message,
        )


class InventoryUploadDownloadView(CustomAPIView):
    """Download the latest Book Stock file uploaded for a task."""

    permission_classes = InventoryViewPermissions

    @swagger_auto_schema(
        manual_parameters=[FILE_FORMAT_PARAMETER],
        responses={
            200: "The uploaded Book Stock file (or a PDF), as a raw file download."
        },
    )
    def get(self, request, task_id):
        task, upload = InventoryService.download_inventory_file(request.user, task_id)
        return file_download_response(
            request,
            lambda: upload.upload_file.open("rb"),
            upload.upload_file.name,
            task_name=task.name,
            report_type="book-stock",
            title="Book Stock",
        )


class MasterRecordUploadView(ScopedAPIView):
    """Get the latest Valid Barcode Records upload or upload a new file for a task."""

    parser_classes = (MultiPartParser, FormParser)
    view_permissions = InventoryViewPermissions
    write_permissions = InventoryWritePermissions

    @swagger_auto_schema(responses={200: MasterRecordUploadSerializer})
    def get(self, request, task_id):
        upload = InventoryService.get_latest_master_upload(request.user, task_id)
        if not upload:
            return success_response(message="No file uploaded yet for this task.")
        return success_response(data=MasterRecordUploadSerializer(upload).data)

    @swagger_auto_schema(
        request_body=FileUploadSerializer,
        responses={200: MasterRecordUploadSerializer},
    )
    def post(self, request, task_id):
        serializer = FileUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        upload, message = InventoryService.upload_master_file(
            request.user, task_id, serializer.validated_data["file"]
        )
        return success_response(
            data=MasterRecordUploadSerializer(upload).data,
            message=message,
        )


class MasterRecordUploadDownloadView(CustomAPIView):
    """Download the latest Valid Barcode Records file uploaded for a task."""

    permission_classes = InventoryViewPermissions

    @swagger_auto_schema(
        manual_parameters=[FILE_FORMAT_PARAMETER],
        responses={
            200: "The uploaded Valid Barcode Records file (or a PDF), as a raw file download."
        },
    )
    def get(self, request, task_id):
        task, upload = InventoryService.download_master_file(request.user, task_id)
        return file_download_response(
            request,
            lambda: upload.upload_file.open("rb"),
            upload.upload_file.name,
            task_name=task.name,
            report_type="master-records",
            title="Master Records",
        )
