from drf_yasg.utils import swagger_auto_schema, no_body
from base.views import ScopedAPIView, CustomAPIView
from rest_framework.parsers import MultiPartParser, FormParser
from base.utils import success_response, paginated_response, bulk_upload_response
from company.permissions import (
    CompanyViewPermissions,
    CompanyWritePermissions,
    StoreViewPermissions,
    StoreWritePermissions,
    RackViewPermissions,
    RackWritePermissions,
)
from io import BytesIO
from company.serializers import (
    CompanySerializer,
    CompanyCreateSerializer,
    CompanyUpdateSerializer,
    CompanyListQuerySerializer,
    BulkUploadFileSerializer,
    StoreCreateSerializer,
    StoreListQuerySerializer,
    StoreSerializer,
    StoreUpdateSerializer,
    RackSerializer,
    RackListQuerySerializer,
    RackCreateSerializer,
    RackUpdateSerializer,
    RackDownloadQuerySerializer,
)

from base.serializers import UUIDListSerializer, BulkCountResponseSerializer
from company.services import CompanyService
from base.file_downloads import file_download_response
from base.strings import CREATE_SUCCESS, DELETE_SUCCESS, UPDATE_SUCCESS, RESTORE_SUCCESS
from rest_framework import status
from base.file_downloads import FILE_FORMAT_PARAMETER, RACK_DOWNLOAD_STORE_PARAMETER


class CompanyListCreateView(ScopedAPIView):
    """Handle Company list and create views."""

    view_permissions = CompanyViewPermissions
    write_permissions = CompanyWritePermissions

    @swagger_auto_schema(
        query_serializer=CompanyListQuerySerializer,
        responses={200: CompanySerializer(many=True)},
    )
    def get(self, request):
        "Get the list of available companies."
        query = CompanyListQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)

        companies = CompanyService.list_companies(request.user, query.validated_data)
        return paginated_response(
            companies,
            request,
            CompanySerializer,
            view=self,
            message="Company data fetched successfully.",
        )

    @swagger_auto_schema(
        request_body=CompanyCreateSerializer, responses={201: CompanySerializer}
    )
    def post(self, request):
        """Create a new company record."""
        serializer = CompanyCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        company = CompanyService.create_company(serializer.validated_data)
        return success_response(
            data=CompanySerializer(company).data,
            message=CREATE_SUCCESS,
            http_status=status.HTTP_201_CREATED,
        )


class CompanyDetailView(ScopedAPIView):
    """Handle Company get, patch and soft-delete views."""

    view_permissions = CompanyViewPermissions
    write_permissions = CompanyWritePermissions

    @swagger_auto_schema(responses={200: CompanySerializer})
    def get(self, request, pk):
        """Used to get the company by id."""
        company = CompanyService.get_company(request.user, pk)
        return success_response(
            data=CompanySerializer(company).data, message="Company data fetch."
        )

    @swagger_auto_schema(
        request_body=CompanyUpdateSerializer, responses={200: CompanySerializer}
    )
    def patch(self, request, pk):
        """Used to update the company by id."""
        serializer = CompanyUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        company = CompanyService.update_company(pk, serializer.validated_data)
        return success_response(
            data=CompanySerializer(company).data, message=UPDATE_SUCCESS
        )

    @swagger_auto_schema(request_body=no_body, responses={200: DELETE_SUCCESS})
    def delete(self, request, pk):
        """Used for soft-delete the company by id."""
        CompanyService.delete_company(pk)
        return success_response(message=DELETE_SUCCESS)


class CompanyRestoreView(CustomAPIView):
    """Handle Company restore operation by uuid."""

    permission_classes = CompanyWritePermissions

    @swagger_auto_schema(
        request_body=no_body,
        responses={200: CompanySerializer},
    )
    def post(self, request, pk):
        company = CompanyService.restore_company(pk)
        return success_response(
            data=CompanySerializer(company).data, message=RESTORE_SUCCESS
        )


class CompanyBulkRestoreView(CustomAPIView):
    """Handle Company bulk restore operation."""

    permission_classes = CompanyWritePermissions

    @swagger_auto_schema(
        request_body=UUIDListSerializer, responses={200: BulkCountResponseSerializer}
    )
    def post(self, request):
        serializer = UUIDListSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        count = CompanyService.bulk_restore_companies(serializer.validated_data["ids"])
        return success_response(data={"count": count}, message=RESTORE_SUCCESS)


class CompanyBulkDeleteView(CustomAPIView):
    """Handle Company bulk soft-delete operation."""

    permission_classes = CompanyWritePermissions

    @swagger_auto_schema(
        request_body=UUIDListSerializer, responses={200: BulkCountResponseSerializer}
    )
    def post(self, request):
        serializer = UUIDListSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        count = CompanyService.bulk_delete_companies(serializer.validated_data["ids"])
        return success_response(data={"count": count}, message=DELETE_SUCCESS)


class CompanyBulkUploadView(CustomAPIView):
    """Handle Company bulk upload operation."""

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
        return bulk_upload_response(created, skipped, CompanySerializer)


class StoreListCreateView(ScopedAPIView):
    """Handle Store list and create views."""

    view_permissions = StoreViewPermissions
    write_permissions = StoreWritePermissions

    @swagger_auto_schema(
        query_serializer=StoreListQuerySerializer,
        responses={200: StoreSerializer(many=True)},
    )
    def get(self, request):
        """Get available store list."""
        query = StoreListQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)

        stores = CompanyService.list_stores(request.user, query.validated_data)
        return paginated_response(
            stores,
            request,
            StoreSerializer,
            view=self,
            message="Stores data fetched successfully.",
        )

    @swagger_auto_schema(
        request_body=StoreCreateSerializer, responses={201: StoreSerializer}
    )
    def post(self, request):
        "Create a new store."
        serializer = StoreCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        store = CompanyService.create_store(serializer.validated_data)
        return success_response(
            data=StoreSerializer(store).data,
            message=CREATE_SUCCESS,
            http_status=status.HTTP_201_CREATED,
        )


class StoreDetailView(ScopedAPIView):
    """Handle Store get, patch and soft-delete views."""

    view_permissions = CompanyViewPermissions
    write_permissions = CompanyWritePermissions

    @swagger_auto_schema(responses={200: StoreSerializer})
    def get(self, request, pk):
        """Used to get the store by id."""
        store = CompanyService.get_store(request.user, pk)
        return success_response(
            data=StoreSerializer(store).data, message="Company data fetch."
        )

    @swagger_auto_schema(
        request_body=StoreUpdateSerializer, responses={200: StoreSerializer}
    )
    def patch(self, request, pk):
        """Used to update the store by id."""

        serializer = StoreUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        store = CompanyService.update_store(pk, serializer.validated_data)
        return success_response(
            data=StoreSerializer(store).data, message=UPDATE_SUCCESS
        )

    @swagger_auto_schema(request_body=no_body, responses={200: DELETE_SUCCESS})
    def delete(self, request, pk):
        """Used to soft-delete the store by id."""
        CompanyService.delete_store(pk)
        return success_response(message=DELETE_SUCCESS)


class RackListCreateView(ScopedAPIView):
    """Handle Rack list and create views."""

    view_permissions = RackViewPermissions
    write_permissions = RackWritePermissions

    @swagger_auto_schema(
        query_serializer=RackListQuerySerializer,
        responses={200: RackSerializer(many=True)},
    )
    def get(self, request):
        """Get the list of racks available."""
        query = RackListQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)

        racks = CompanyService.list_racks(request.user, query.validated_data)
        return paginated_response(
            racks,
            request,
            RackSerializer,
            view=self,
            message="Racks data fetched successfully.",
        )

    @swagger_auto_schema(
        request_body=RackCreateSerializer, responses={201: RackSerializer}
    )
    def post(self, request):
        """Create a new rack."""
        serializer = RackCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        rack = CompanyService.create_rack(serializer.validated_data)
        return success_response(
            data=RackSerializer(rack).data,
            message=CREATE_SUCCESS,
            http_status=status.HTTP_201_CREATED,
        )


class RackDetailView(ScopedAPIView):
    """Handle Rack get, patch and soft-delete views."""

    view_permissions = RackViewPermissions
    write_permissions = RackWritePermissions

    @swagger_auto_schema(responses={200: RackSerializer})
    def get(self, request, pk):
        """Used to get the rack by id."""
        rack = CompanyService.get_rack(request.user, pk)
        return success_response(
            data=RackSerializer(rack).data, message="Rack data fetch."
        )

    @swagger_auto_schema(
        request_body=RackUpdateSerializer, responses={200: RackSerializer}
    )
    def patch(self, request, pk):
        """Used to update the rack by id."""
        serializer = RackUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        rack = CompanyService.update_rack(pk, serializer.validated_data)
        return success_response(data=RackSerializer(rack).data, message=UPDATE_SUCCESS)

    @swagger_auto_schema(request_body=no_body, responses={200: DELETE_SUCCESS})
    def delete(self, request, pk):
        """Used to soft-delete the rack by id."""
        CompanyService.delete_rack(pk)
        return success_response(message=DELETE_SUCCESS)


class RackDownloadView(CustomAPIView):
    """Download the rack records."""

    permission_classes = RackViewPermissions

    @swagger_auto_schema(
        manual_parameters=[RACK_DOWNLOAD_STORE_PARAMETER, FILE_FORMAT_PARAMETER],
        responses={
            200: "The store's racks as .csv/.pdf/.xlsx.",
            404: "Store not found or not visible to you.",
        },
    )
    def get(self, request):
        query = RackDownloadQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)

        store, rows = CompanyService.get_racks_download(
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
