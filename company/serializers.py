from rest_framework import serializers
from base.serializers import UploadFileField


class BaseSerializer(serializers.Serializer):
    """Base serializer used for common fields."""

    address = serializers.CharField(max_length=255, required=False, allow_blank=True)
    code = serializers.CharField(max_length=50, required=False, allow_blank=True)


class CompanySerializer(BaseSerializer):
    """Serializer for company fields."""

    id = serializers.UUIDField(read_only=True)
    name = serializers.CharField(max_length=255)
    created_at = serializers.DateTimeField(read_only=True)
    modified_at = serializers.DateTimeField(read_only=True)


class CompanyCreateSerializer(BaseSerializer):
    """Serializer for create company."""

    name = serializers.CharField(max_length=255)


class CompanyUpdateSerializer(serializers.Serializer):
    """Serializer for update company."""

    name = serializers.CharField(max_length=255, required=False)
    address = serializers.CharField(max_length=255, required=False, allow_blank=True)
    code = serializers.CharField(max_length=50, required=False, allow_blank=True)


class CompanyListQuerySerializer(serializers.Serializer):
    """Serializer for list company."""

    search = serializers.CharField(required=False, allow_blank=True)
    is_deleted = serializers.BooleanField(required=False, default=False)
    page = serializers.IntegerField(required=False, min_value=1)


class BulkUploadFileSerializer(serializers.Serializer):
    """Serializer for bulk file upload."""

    file = UploadFileField()


# stores serializer


class StoreSerializer(CompanySerializer):
    """Serializer for store."""

    company_id = serializers.UUIDField()
    company_name = serializers.CharField(source="company.name", read_only=True)


class StoreCreateSerializer(BaseSerializer):
    """Serializer for create store."""

    company_id = serializers.UUIDField()
    name = serializers.CharField(max_length=255)


class StoreListQuerySerializer(CompanyListQuerySerializer):
    """Serializer for list stores."""

    company = serializers.UUIDField(required=False)


class StoreUpdateSerializer(BaseSerializer):
    """Serializer for update store."""

    company_id = serializers.UUIDField(required=False)
    name = serializers.CharField(max_length=255, required=False)


# racks serializer


class BaseRackSerializer(serializers.Serializer):
    """Base Serializer for rack."""

    area = serializers.CharField(max_length=255, required=False, allow_blank=True)


class RackSerializer(BaseRackSerializer):
    """Serializer used for rack."""

    id = serializers.UUIDField(read_only=True)
    store_id = serializers.UUIDField()
    store_name = serializers.CharField(source="store.id", read_only=True)
    rack_no = serializers.CharField(max_length=100)
    is_undefined = serializers.BooleanField(read_only=True)
    created_at = serializers.DateTimeField(read_only=True)
    modified_at = serializers.DateTimeField(read_only=True)


class RackCreateSerializer(BaseRackSerializer):
    """Serializer used to validate field to create new rack."""

    store_id = serializers.UUIDField()
    rack_no = serializers.CharField(max_length=100)


class RackListQuerySerializer(CompanyListQuerySerializer):
    """Serializer used to list racks."""

    store = serializers.UUIDField(required=False)


class RackUpdateSerializer(BaseRackSerializer):
    """Serializer used to validate field to update rack."""

    store_id = serializers.UUIDField(required=False)
    rack_no = serializers.CharField(max_length=100, required=False)


class RackDownloadQuerySerializer(serializers.Serializer):
    """Serializer for rack query parameters."""

    store = serializers.UUIDField(required=False)
    search = serializers.CharField(required=False, allow_blank=True)
    is_deleted = serializers.BooleanField(required=False, default=False)
