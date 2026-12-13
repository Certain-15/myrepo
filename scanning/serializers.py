from rest_framework import serializers

from base.choices import RackStatus
from base.serializers import UploadFileField
from scanning.choices import ScanUploadMode


class ScanUploadRequestSerializer(serializers.Serializer):
    """Request payload for uploading a scan .csv/.xlsx file."""

    file = UploadFileField()
    mode = serializers.ChoiceField(
        choices=ScanUploadMode.get_choices(),
        required=False,
        help_text='Defaults to "replace" if omitted.',
    )


class ScanUploadSerializer(serializers.Serializer):
    """Response representation for a created/merged ScanUpload."""

    upload_id = serializers.UUIDField(source="id", read_only=True)
    rack_no = serializers.CharField(source="rack.rack_no", read_only=True)
    is_undefined = serializers.BooleanField(source="rack.is_undefined", read_only=True)
    file = serializers.FileField(source="upload_file", read_only=True)
    mode = serializers.CharField(read_only=True)
    uploaded_by_email = serializers.EmailField(
        source="uploaded_by.email", read_only=True, allow_null=True
    )
    created_at = serializers.DateTimeField(read_only=True)
    validation_status = serializers.CharField(read_only=True)


class ScanUploadSummarySerializer(serializers.Serializer):
    """Response representation for a ScanUpload entry inside GET /scan-data/."""

    upload_id = serializers.UUIDField(source="id", read_only=True)
    mode = serializers.CharField(read_only=True)
    uploaded_by_email = serializers.EmailField(
        source="uploaded_by.email", read_only=True, allow_null=True
    )
    created_at = serializers.DateTimeField(read_only=True)
    total_records = serializers.IntegerField(read_only=True)
    validation_status = serializers.CharField(read_only=True)
    invalid_barcode_count = serializers.IntegerField(read_only=True, allow_null=True)


class ScanUploadMergeSerializer(serializers.Serializer):
    """Request payload for merging duplicate ScanUploads into one."""

    merge_into_id = serializers.UUIDField()
    merge_from_ids = serializers.ListField(
        child=serializers.UUIDField(), allow_empty=False
    )


class ScanUploadDiscardSerializer(serializers.Serializer):
    """Request payload for discarding ScanUploads."""

    upload_ids = serializers.ListField(child=serializers.UUIDField(), allow_empty=False)


class RackStatusSerializer(serializers.Serializer):
    """Response representation for a rack's scan status on a task."""

    id = serializers.UUIDField(read_only=True)
    rack_no = serializers.CharField(read_only=True)
    is_undefined = serializers.BooleanField(read_only=True)
    status = serializers.CharField(read_only=True)
    total_records = serializers.IntegerField(read_only=True)
    submitted_by_email = serializers.EmailField(read_only=True, allow_null=True)
    last_uploaded_at = serializers.DateTimeField(read_only=True, allow_null=True)
    created_at = serializers.DateTimeField(read_only=True)


class RackStatusQuerySerializer(serializers.Serializer):
    """Query parameters for filtering rack statuses."""

    status = serializers.ChoiceField(
        choices=RackStatus.get_choices(), required=False, allow_blank=True
    )


class ScanDataQuerySerializer(serializers.Serializer):
    """Query parameters for paginating scan-data rack listings."""

    page = serializers.IntegerField(required=False, min_value=1)
    page_size = serializers.IntegerField(required=False, min_value=1, max_value=500)
