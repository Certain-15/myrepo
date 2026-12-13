from rest_framework import serializers

from base.base_serializers import UploadFileField


class BulkUploadFileSerializer(serializers.Serializer):
    file = UploadFileField()


class StoreBulkUploadFileSerializer(BulkUploadFileSerializer):
    """Upload payload for stores belonging to one company."""

    company_id = serializers.UUIDField()


class RackBulkUploadFileSerializer(BulkUploadFileSerializer):
    """Upload payload for racks belonging to one store."""

    store_id = serializers.UUIDField()


# ---- Company ----


class BaseCompanySerializer(serializers.Serializer):
    name = serializers.CharField(max_length=255)
    address = serializers.CharField(max_length=255, required=False, allow_blank=True)
    code = serializers.CharField(max_length=50, required=False, allow_blank=True)


class CompanySerializer(BaseCompanySerializer):
    id = serializers.UUIDField(read_only=True)
    created_at = serializers.DateTimeField(read_only=True)
    modified_at = serializers.DateTimeField(read_only=True)


class CompanyCreateSerializer(BaseCompanySerializer):
    pass


class CompanyUpdateSerializer(BaseCompanySerializer):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["name"].required = False


# ---- Store ----


class BaseStoreSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=255)
    company_id = serializers.UUIDField()
    address = serializers.CharField(max_length=255, required=False, allow_blank=True)
    code = serializers.CharField(max_length=50, required=False, allow_blank=True)


class StoreSerializer(BaseStoreSerializer):
    id = serializers.UUIDField(read_only=True)
    company_name = serializers.CharField(source="company.name", read_only=True)
    created_at = serializers.DateTimeField(read_only=True)
    modified_at = serializers.DateTimeField(read_only=True)


class StoreCreateSerializer(BaseStoreSerializer):
    pass


class StoreUpdateSerializer(BaseStoreSerializer):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["name"].required = False
        self.fields["company_id"].required = False


# ---- Rack ----


class BaseRackSerializer(serializers.Serializer):
    rack_no = serializers.CharField(max_length=100)
    area = serializers.CharField(max_length=255, required=False, allow_blank=True)
    store_id = serializers.UUIDField()


class RackSerializer(BaseRackSerializer):
    id = serializers.UUIDField(read_only=True)
    store_name = serializers.CharField(source="store.name", read_only=True)
    is_undefined = serializers.BooleanField(read_only=True)
    created_at = serializers.DateTimeField(read_only=True)
    modified_at = serializers.DateTimeField(read_only=True)


class RackCreateSerializer(BaseRackSerializer):
    pass


class RackUpdateSerializer(BaseRackSerializer):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["rack_no"].required = False
        self.fields["store_id"].required = False


# ---- Query & Bulk Response ----


class BaseListQuerySerializer(serializers.Serializer):
    search = serializers.CharField(required=False, allow_blank=True)
    is_deleted = serializers.BooleanField(required=False, default=False)
    page = serializers.IntegerField(required=False, min_value=1)


class CompanyListQuerySerializer(BaseListQuerySerializer):
    pass


class StoreListQuerySerializer(BaseListQuerySerializer):
    company = serializers.UUIDField(required=False)


class RackListQuerySerializer(BaseListQuerySerializer):
    store = serializers.UUIDField(required=False)


class RackDownloadQuerySerializer(serializers.Serializer):
    store = serializers.UUIDField(required=False)
    search = serializers.CharField(required=False, allow_blank=True)
    is_deleted = serializers.BooleanField(required=False, default=False)


class BulkCountResponseSerializer(serializers.Serializer):
    count = serializers.IntegerField(read_only=True)
