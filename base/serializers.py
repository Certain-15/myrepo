from rest_framework import serializers
from base.upload_handlers import handle_upload_file_type, handle_upload_size_limit


class UUIDListSerializer(serializers.Serializer):
    """Request serializer for bulk actions."""

    ids = serializers.ListField(child=serializers.UUIDField(), allow_empty=False)


class BulkCountResponseSerializer(serializers.Serializer):
    """Response serializer for bulk actions."""

    count = serializers.IntegerField(read_only=True)


class UploadFileField(serializers.FileField):
    """The `file` field of every .csv/.xlsx upload. A file over
    MAX_UPLOAD_SIZE_BYTES or of another type is a normal 400 the moment the
    serializer is validated — before a parser has read a byte of it —
    rather than a failure deep inside the import (or nginx's HTML 413)."""

    default_validators = [handle_upload_size_limit, handle_upload_file_type]
