from io import BytesIO

from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser

from base.base_serializers import UUIDListSerializer
from base.base_views import CustomAPIView
from base.file_downloads import FILE_FORMAT_PARAMETER, file_download_response
from base.strings import (
    CREATE_SUCCESS,
    DELETE_SUCCESS,
    RACKS_RESTORED,
    RACKS_UPLOADED,
    RESTORE_SUCCESS,
    UPDATE_SUCCESS,
)
from base.utils import paginated_response, success_response
from company.permissions import (
    CompanyViewPermissions,
    CompanyWritePermissions,
    RackViewPermissions,
    RackWritePermissions,
    StoreViewPermissions,
    StoreWritePermissions,
)
from company.serializers import (
    BulkCountResponseSerializer,
    BulkUploadFileSerializer,
    CompanyCreateSerializer,
    CompanyListQuerySerializer,
    CompanySerializer,
    CompanyUpdateSerializer,
    RackBulkUploadFileSerializer,
    RackCreateSerializer,
    RackDownloadQuerySerializer,
    RackListQuerySerializer,
    RackSerializer,
    RackUpdateSerializer,
    StoreBulkUploadFileSerializer,
    StoreCreateSerializer,
    StoreListQuerySerializer,
    StoreSerializer,
    StoreUpdateSerializer,
)
from company.services import CompanyService

RACK_DOWNLOAD_STORE_PARAMETER = openapi.Parameter(
    "store",
    openapi.IN_QUERY,
    type=openapi.TYPE_STRING,
    format=openapi.FORMAT_UUID,
    required=True,
    description="The store whose racks to download — the same ?store= as GET /company/racks/.",
)


class _RoleScopedAPIView(CustomAPIView):
    """Apply read permissions on GET and write permissions on mutating methods."""

    view_permissions = ()
    write_permissions = ()

    def get_permissions(self):
        perms = (
            self.view_permissions
            if self.request.method == "GET"
            else self.write_permissions
        )
        return [p() for p in perms]


def _bulk_upload_response(created, skipped, serializer_class, restored=None):
    data = {
        "created_count": len(created),
        "skipped_count": len(skipped),
        "created": serializer_class(created, many=True).data,
        "skipped": skipped,
    }
    message = RACKS_UPLOADED.format(created=len(created), skipped=len(skipped))
    if restored is not None:
        data["restored_count"] = restored
        if restored:
            message = f"{message} {RACKS_RESTORED.format(restored=restored)}"
    return success_response(data=data, message=message)


# ---- Company ----


class CompanyListCreateView(_RoleScopedAPIView):
    view_permissions = CompanyViewPermissions
    write_permissions = CompanyWritePermissions

    @swagger_auto_schema(
        query_serializer=CompanyListQuerySerializer,
        responses={200: CompanySerializer(many=True)},
    )
    def get(self, request):
        query = CompanyListQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)

        companies = CompanyService.list_companies(request.user, query.validated_data)
        return paginated_response(companies, request, CompanySerializer, view=self)

    @swagger_auto_schema(
        request_body=CompanyCreateSerializer,
        responses={201: CompanySerializer},
    )
    def post(self, request):
        serializer = CompanyCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        company = CompanyService.create_company(serializer.validated_data)
        return success_response(
            data=CompanySerializer(company).data,
            message=CREATE_SUCCESS,
            http_status=status.HTTP_201_CREATED,
        )


class CompanyDetailView(_RoleScopedAPIView):
    view_permissions = CompanyViewPermissions
    write_permissions = CompanyWritePermissions

    @swagger_auto_schema(responses={200: CompanySerializer})
    def get(self, request, pk):
        company = CompanyService.get_company(request.user, pk)
        return success_response(data=CompanySerializer(company).data)

    @swagger_auto_schema(
        request_body=CompanyUpdateSerializer,
        responses={200: CompanySerializer},
    )
    def patch(self, request, pk):
        serializer = CompanyUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        company = CompanyService.update_company(pk, serializer.validated_data)
        return success_response(
            data=CompanySerializer(company).data, message=UPDATE_SUCCESS
        )

    @swagger_auto_schema(responses={200: "Deleted"})
    def delete(self, request, pk):
        CompanyService.delete_company(pk)
        return success_response(message=DELETE_SUCCESS)


class CompanyRestoreView(CustomAPIView):
    permission_classes = CompanyWritePermissions

    @swagger_auto_schema(
        request_body=openapi.Schema(type=openapi.TYPE_OBJECT, properties={}),
        responses={200: CompanySerializer},
    )
    def post(self, request, pk):
        company = CompanyService.restore_company(pk)
        return success_response(
            data=CompanySerializer(company).data, message=RESTORE_SUCCESS
        )


class CompanyBulkDeleteView(CustomAPIView):
    permission_classes = CompanyWritePermissions

    @swagger_auto_schema(
        request_body=UUIDListSerializer,
        responses={200: BulkCountResponseSerializer},
    )
    def post(self, request):
        serializer = UUIDListSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        count = CompanyService.bulk_delete_companies(serializer.validated_data["ids"])
        return success_response(data={"count": count}, message=DELETE_SUCCESS)


class CompanyBulkRestoreView(CustomAPIView):
    permission_classes = CompanyWritePermissions

    @swagger_auto_schema(
        request_body=UUIDListSerializer,
        responses={200: BulkCountResponseSerializer},
    )
    def post(self, request):
        serializer = UUIDListSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        count = CompanyService.bulk_restore_companies(serializer.validated_data["ids"])
        return success_response(data={"count": count}, message=RESTORE_SUCCESS)


class CompanyBulkUploadView(CustomAPIView):
    permission_classes = CompanyWritePermissions
    parser_classes = (MultiPartParser, FormParser)

    @swagger_auto_schema(
        request_body=BulkUploadFileSerializer,
        responses={200: CompanySerializer(many=True)},
    )
    def post(self, request):
        serializer = BulkUploadFileSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        created, skipped = CompanyService.bulk_upload_companies(
            serializer.validated_data["file"]
        )
        return _bulk_upload_response(created, skipped, CompanySerializer)


# ---- Store ----


class StoreListCreateView(_RoleScopedAPIView):
    view_permissions = StoreViewPermissions
    write_permissions = StoreWritePermissions

    @swagger_auto_schema(
        query_serializer=StoreListQuerySerializer,
        responses={200: StoreSerializer(many=True)},
    )
    def get(self, request):
        query = StoreListQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)

        stores = CompanyService.list_stores(request.user, query.validated_data)
        return paginated_response(stores, request, StoreSerializer, view=self)

    @swagger_auto_schema(
        request_body=StoreCreateSerializer,
        responses={201: StoreSerializer},
    )
    def post(self, request):
        serializer = StoreCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        store = CompanyService.create_store(serializer.validated_data)
        return success_response(
            data=StoreSerializer(store).data,
            message=CREATE_SUCCESS,
            http_status=status.HTTP_201_CREATED,
        )


class StoreDetailView(_RoleScopedAPIView):
    view_permissions = StoreViewPermissions
    write_permissions = StoreWritePermissions

    @swagger_auto_schema(responses={200: StoreSerializer})
    def get(self, request, pk):
        store = CompanyService.get_store(request.user, pk)
        return success_response(data=StoreSerializer(store).data)

    @swagger_auto_schema(
        request_body=StoreUpdateSerializer,
        responses={200: StoreSerializer},
    )
    def patch(self, request, pk):
        serializer = StoreUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        store = CompanyService.update_store(pk, serializer.validated_data)
        return success_response(
            data=StoreSerializer(store).data, message=UPDATE_SUCCESS
        )

    @swagger_auto_schema(responses={200: "Deleted"})
    def delete(self, request, pk):
        CompanyService.delete_store(pk)
        return success_response(message=DELETE_SUCCESS)


class StoreRestoreView(CustomAPIView):
    permission_classes = StoreWritePermissions

    @swagger_auto_schema(
        request_body=openapi.Schema(type=openapi.TYPE_OBJECT, properties={}),
        responses={200: StoreSerializer},
    )
    def post(self, request, pk):
        store = CompanyService.restore_store(pk)
        return success_response(
            data=StoreSerializer(store).data, message=RESTORE_SUCCESS
        )


class StoreBulkDeleteView(CustomAPIView):
    permission_classes = StoreWritePermissions

    @swagger_auto_schema(
        request_body=UUIDListSerializer,
        responses={200: BulkCountResponseSerializer},
    )
    def post(self, request):
        serializer = UUIDListSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        count = CompanyService.bulk_delete_stores(serializer.validated_data["ids"])
        return success_response(data={"count": count}, message=DELETE_SUCCESS)


class StoreBulkRestoreView(CustomAPIView):
    permission_classes = StoreWritePermissions

    @swagger_auto_schema(
        request_body=UUIDListSerializer,
        responses={200: BulkCountResponseSerializer},
    )
    def post(self, request):
        serializer = UUIDListSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        count = CompanyService.bulk_restore_stores(serializer.validated_data["ids"])
        return success_response(data={"count": count}, message=RESTORE_SUCCESS)


class StoreBulkUploadView(CustomAPIView):
    permission_classes = StoreWritePermissions
    parser_classes = (MultiPartParser, FormParser)

    @swagger_auto_schema(
        request_body=StoreBulkUploadFileSerializer,
        responses={200: StoreSerializer(many=True)},
    )
    def post(self, request):
        serializer = StoreBulkUploadFileSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        created, skipped = CompanyService.bulk_upload_stores(
            serializer.validated_data["file"],
            serializer.validated_data["company_id"],
        )
        return _bulk_upload_response(created, skipped, StoreSerializer)


# ---- Rack ----


class RackListCreateView(_RoleScopedAPIView):
    view_permissions = RackViewPermissions
    write_permissions = RackWritePermissions

    @swagger_auto_schema(
        query_serializer=RackListQuerySerializer,
        responses={200: RackSerializer(many=True)},
    )
    def get(self, request):
        query = RackListQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)

        racks = CompanyService.list_racks(request.user, query.validated_data)
        return paginated_response(racks, request, RackSerializer, view=self)

    @swagger_auto_schema(
        request_body=RackCreateSerializer,
        responses={201: RackSerializer},
    )
    def post(self, request):
        serializer = RackCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        rack = CompanyService.create_rack(serializer.validated_data)
        return success_response(
            data=RackSerializer(rack).data,
            message=CREATE_SUCCESS,
            http_status=status.HTTP_201_CREATED,
        )


class RackDetailView(_RoleScopedAPIView):
    view_permissions = RackViewPermissions
    write_permissions = RackWritePermissions

    @swagger_auto_schema(responses={200: RackSerializer})
    def get(self, request, pk):
        rack = CompanyService.get_rack(request.user, pk)
        return success_response(data=RackSerializer(rack).data)

    @swagger_auto_schema(
        request_body=RackUpdateSerializer,
        responses={200: RackSerializer},
    )
    def patch(self, request, pk):
        serializer = RackUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        rack = CompanyService.update_rack(pk, serializer.validated_data)
        return success_response(
            data=RackSerializer(rack).data, message=UPDATE_SUCCESS
        )

    @swagger_auto_schema(responses={200: "Deleted"})
    def delete(self, request, pk):
        CompanyService.delete_rack(pk)
        return success_response(message=DELETE_SUCCESS)


class RackRestoreView(CustomAPIView):
    permission_classes = RackWritePermissions

    @swagger_auto_schema(
        request_body=openapi.Schema(type=openapi.TYPE_OBJECT, properties={}),
        responses={200: RackSerializer},
    )
    def post(self, request, pk):
        rack = CompanyService.restore_rack(pk)
        return success_response(
            data=RackSerializer(rack).data, message=RESTORE_SUCCESS
        )


class RackBulkDeleteView(CustomAPIView):
    permission_classes = RackWritePermissions

    @swagger_auto_schema(
        request_body=UUIDListSerializer,
        responses={200: BulkCountResponseSerializer},
    )
    def post(self, request):
        serializer = UUIDListSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        count = CompanyService.bulk_delete_racks(serializer.validated_data["ids"])
        return success_response(data={"count": count}, message=DELETE_SUCCESS)


class RackBulkRestoreView(CustomAPIView):
    permission_classes = RackWritePermissions

    @swagger_auto_schema(
        request_body=UUIDListSerializer,
        responses={200: BulkCountResponseSerializer},
    )
    def post(self, request):
        serializer = UUIDListSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        count = CompanyService.bulk_restore_racks(serializer.validated_data["ids"])
        return success_response(data={"count": count}, message=RESTORE_SUCCESS)


class RackBulkUploadView(CustomAPIView):
    permission_classes = RackWritePermissions
    parser_classes = (MultiPartParser, FormParser)

    @swagger_auto_schema(
        request_body=RackBulkUploadFileSerializer,
        responses={200: RackSerializer(many=True)},
    )
    def post(self, request):
        serializer = RackBulkUploadFileSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        created, skipped, restored = CompanyService.bulk_upload_racks(
            serializer.validated_data["file"],
            serializer.validated_data["store_id"],
        )
        return _bulk_upload_response(created, skipped, RackSerializer, restored)


class RackDownloadView(CustomAPIView):
    permission_classes = RackViewPermissions

    @swagger_auto_schema(
        manual_parameters=[RACK_DOWNLOAD_STORE_PARAMETER, FILE_FORMAT_PARAMETER],
        responses={
            200: "The store's racks as .csv/.xlsx/.pdf.",
            404: "Store not found or not visible to you.",
        },
    )
    def get(self, request):
        query = RackDownloadQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)

        store, rows = CompanyService.get_racks_download_data(
            request.user, query.validated_data
        )
        return file_download_response(
            request,
            lambda: BytesIO(CompanyService.build_racks_csv(rows)),
            "racks.csv",
            task_name=f"{store.company.name} {store.name}",
            report_type="racks",
            title="Racks / Bins",
        )
