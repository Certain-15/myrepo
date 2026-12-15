from rest_framework import serializers

from base.serializers import UploadFileField


class FileUploadSerializer(serializers.Serializer):
    """Request payload for uploading an inventory or master record file."""

    file = UploadFileField()


class BaseUploadSummarySerializer(serializers.Serializer):
    """Shared response fields for inventory and master record uploads."""

    id = serializers.UUIDField(read_only=True)
    task_id = serializers.UUIDField(source="task.id", read_only=True)
    file = serializers.FileField(source="upload_file", read_only=True)
    uploaded_by_email = serializers.EmailField(
        source="uploaded_by.email", read_only=True, allow_null=True
    )
    total_records = serializers.IntegerField(read_only=True)
    created_at = serializers.DateTimeField(read_only=True)


class InventoryUploadSerializer(BaseUploadSummarySerializer):
    """Response representation for an InventoryUpload."""


class MasterRecordUploadSerializer(BaseUploadSummarySerializer):
    """Response representation for a MasterUpload."""
