from drf_yasg.utils import swagger_auto_schema
from rest_framework.pagination import PageNumberPagination
from rest_framework.parsers import FormParser, MultiPartParser

from base.file_downloads import FILE_FORMAT_PARAMETER, file_download_response
from base.utils import success_response
from base.views import CustomAPIView
from scanning.permissions import (
    RackViewPermissions,
    ScanUploadViewPermissions,
    ScanUploadWritePermissions,
)
from scanning.serializers import (
    RackStatusQuerySerializer,
    RackStatusSerializer,
    ScanDataQuerySerializer,
    ScanUploadDiscardSerializer,
    ScanUploadMergeSerializer,
    ScanUploadRequestSerializer,
    ScanUploadSerializer,
    ScanUploadSummarySerializer,
)
from scanning.services import ScanningService


class ScanDataPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 500


def _paginated_rack_uploads(request, view, task_id, duplicates_only=False):
    task, racks_qs = ScanningService.get_task_and_upload_racks(
        request.user, task_id, duplicates_only=duplicates_only
    )
    paginator = ScanDataPagination()
    page_racks = paginator.paginate_queryset(racks_qs, request, view=view)
    uploads_by_rack = ScanningService.get_uploads_for_racks(
        task, [rack.id for rack in page_racks]
    )

    return {
        "task": {
            "id": str(task.id),
            "name": task.name,
            "store": {
                "id": str(task.store.id),
                "name": task.store.name,
                "company": {
                    "id": str(task.store.company.id),
                    "name": task.store.company.name,
                },
            },
        },
        "count": paginator.page.paginator.count,
        "next": paginator.get_next_link(),
        "previous": paginator.get_previous_link(),
        "racks": [
            {
                "rack_no": rack.rack_no,
                "area": rack.area,
                "is_undefined": rack.is_undefined,
                "uploads": ScanUploadSummarySerializer(
                    uploads_by_rack[rack.id], many=True
                ).data,
            }
            for rack in page_racks
        ],
    }


class ScanUploadView(CustomAPIView):
    """List scan uploads grouped by rack or upload a new scan file."""

    parser_classes = (MultiPartParser, FormParser)
    permission_classes = ScanUploadViewPermissions

    @swagger_auto_schema(
        query_serializer=ScanDataQuerySerializer,
        responses={200: ScanUploadSummarySerializer(many=True)},
    )
    def get(self, request, task_id):
        query = ScanDataQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)

        return success_response(
            data=_paginated_rack_uploads(request, self, task_id)
        )

    @swagger_auto_schema(
        request_body=ScanUploadRequestSerializer,
        responses={200: ScanUploadSerializer(many=True)},
    )
    def post(self, request, task_id):
        serializer = ScanUploadRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        result = ScanningService.upload_scan_file(
            request.user, task_id, serializer.validated_data
        )
        created = result["created"]
        skipped = result["skipped"]
        return success_response(
            data={
                "created": ScanUploadSerializer(created, many=True).data,
                "skipped": skipped,
                "duplicate_uploads": result["duplicate_uploads"],
            },
            message=f"{len(created)} rack(s) uploaded, {len(skipped)} rack(s) skipped.",
        )


class ScanUploadMergeView(CustomAPIView):
    """Merge duplicate ScanUploads for the same rack into one."""

    permission_classes = ScanUploadWritePermissions

    @swagger_auto_schema(
        request_body=ScanUploadMergeSerializer,
        responses={200: ScanUploadSerializer},
    )
    def post(self, request, task_id):
        serializer = ScanUploadMergeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        merged, merged_count = ScanningService.merge_uploads(
            request.user, task_id, serializer.validated_data
        )
        return success_response(
            data=ScanUploadSerializer(merged).data,
            message=(
                f"Merged: records from {merged_count} upload(s) "
                f"moved into upload '{merged.id}'."
            ),
        )


class ScanUploadDiscardView(CustomAPIView):
    """Discard N ScanUploads and their ScanRecords."""

    permission_classes = ScanUploadWritePermissions

    @swagger_auto_schema(
        request_body=ScanUploadDiscardSerializer,
        responses={200: "Discarded"},
    )
    def post(self, request, task_id):
        serializer = ScanUploadDiscardSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        uploads = ScanningService.discard_uploads(
            request.user, task_id, serializer.validated_data
        )
        upload_ids = ", ".join(f"'{u.id}'" for u in uploads)
        return success_response(
            data=None,
            message=f"{len(uploads)} upload(s) discarded: {upload_ids}.",
        )


class ScanUploadDownloadView(CustomAPIView):
    """Download the stored file for a ScanUpload."""

    permission_classes = ScanUploadViewPermissions

    @swagger_auto_schema(
        manual_parameters=[FILE_FORMAT_PARAMETER],
        responses={200: "The uploaded .csv/.xlsx file (or PDF) as a raw download."},
    )
    def get(self, request, task_id, upload_id):
        task, upload = ScanningService.get_upload_for_download(
            request.user, task_id, upload_id
        )
        return file_download_response(
            request,
            lambda: upload.upload_file.open("rb"),
            upload.upload_file.name,
            task_name=task.name,
            report_type=f"scan-file-rack-{upload.rack.rack_no}",
            title=f"Scan file — rack {upload.rack.rack_no}",
        )


class RackListView(CustomAPIView):
    """List rack scan statuses for a task."""

    permission_classes = RackViewPermissions

    @swagger_auto_schema(
        query_serializer=RackStatusQuerySerializer,
        responses={200: RackStatusSerializer(many=True)},
    )
    def get(self, request, task_id):
        query = RackStatusQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)

        racks = ScanningService.list_rack_statuses(
            request.user, task_id, query.validated_data.get("status", "")
        )
        return success_response(data=RackStatusSerializer(racks, many=True).data)


class ScanUploadDuplicatesView(CustomAPIView):
    """List racks with more than one validated ScanUpload for a task."""

    permission_classes = ScanUploadViewPermissions

    @swagger_auto_schema(
        query_serializer=ScanDataQuerySerializer,
        responses={200: ScanUploadSummarySerializer(many=True)},
    )
    def get(self, request, task_id):
        query = ScanDataQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)

        return success_response(
            data=_paginated_rack_uploads(
                request, self, task_id, duplicates_only=True
            )
        )
