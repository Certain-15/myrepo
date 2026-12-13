from rest_framework.views import APIView


class CustomAPIView(APIView):
    """Base APIView for all endpoints across the project."""
from django.db import transaction
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.generics import GenericAPIView
from rest_framework.mixins import (
    CreateModelMixin,
    DestroyModelMixin,
    ListModelMixin,
    RetrieveModelMixin,
    UpdateModelMixin,
)
from rest_framework.response import Response
from rest_framework.views import APIView

from base.base_serializers import UUIDListSerializer
from base.utils import CustomException
from strings import CREATE_SUCCESS, DELETE_SUCCESS, RESTORE_SUCCESS, UPDATE_SUCCESS

# KeyError handling (a missing required field read via request.data["x"])
# used to need a per-class handle_exception() override here — it's now
# handled once, project-wide, by python_cac_stock_management.handle_exceptions via
# settings.REST_FRAMEWORK["EXCEPTION_HANDLER"], so CustomAPIView/
# CustomGenericView/CustomViewSet below don't need to repeat it.


class CustomAPIView(APIView):
    """Base for one-off, non-CRUD endpoints (login, logout, assign, uploads,
    report generation) — these call base.utils.success_response /
    error_response directly rather than going through a ViewSet mixin."""


class CustomGenericView(GenericAPIView):
    pass


class CustomListModelMixin(ListModelMixin):
    def list(self, request, *args, **kwargs):
        response = super().list(request, *args, **kwargs)
        result = {"status": {"code": status.HTTP_200_OK, "message": None}}
        if "next" in response.data:  # paginated
            result.update(response.data)
        else:
            result["data"] = response.data
        return Response(result)


class CustomCreateModelMixin(CreateModelMixin):
    def create(self, request, *args, **kwargs):
        response = super().create(request, *args, **kwargs)
        return Response(
            {
                "status": {"code": status.HTTP_201_CREATED, "message": CREATE_SUCCESS},
                "data": response.data,
            },
            status=status.HTTP_201_CREATED,
        )


class CustomRetrieveModelMixin(RetrieveModelMixin):
    def retrieve(self, request, *args, **kwargs):
        response = super().retrieve(request, *args, **kwargs)
        return Response(
            {
                "status": {"code": status.HTTP_200_OK, "message": None},
                "data": response.data,
            }
        )


class CustomUpdateModelMixin(UpdateModelMixin):
    def update(self, request, *args, **kwargs):
        kwargs["partial"] = True
        response = super().update(request, *args, **kwargs)
        return Response(
            {
                "status": {"code": status.HTTP_200_OK, "message": UPDATE_SUCCESS},
                "data": response.data,
            }
        )


class CustomDestroyModelMixin(DestroyModelMixin):
    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        instance.soft_delete()
        return Response(
            {
                "status": {"code": status.HTTP_200_OK, "message": DELETE_SUCCESS},
                "data": None,
            }
        )


class CustomViewSet(
    viewsets.GenericViewSet,
    CustomListModelMixin,
    CustomRetrieveModelMixin,
    CustomCreateModelMixin,
    CustomUpdateModelMixin,
    CustomDestroyModelMixin,
):
    """Every ViewSet in this project extends this — list/retrieve/create/
    update/destroy all return the same {"status": {code, message}, "data"}
    envelope as CustomAPIView's success_response/error_response, delete is a
    soft-delete (is_deleted + deleted_at), restore/bulk_restore/bulk_delete
    come for free."""

    def raise_exception(self, message="Unexpected error"):
        raise CustomException(message)

    def get_queryset(self):
        if self.request.query_params.get(
            "is_deleted", ""
        ).lower() == "true" or self.action in ["restore", "bulk_restore"]:
            return self.queryset.model.deleted_objects.all()
        return super().get_queryset()

    def get_serializer_class(self):
        if getattr(self, "swagger_fake_view", False) and self.action in [
            "restore",
            "unlock",
        ]:
            # drf-yasg instantiates get_serializer_class()'s return value
            # while probing the view to build the schema — returning None
            # for these two actions (they take no body) is fine at request
            # time but crashes that probe, so hand it something callable
            # only in that fake-view context.
            return UUIDListSerializer
        if self.action in ["restore", "unlock"]:
            return None
        if self.action in ["bulk_delete", "bulk_restore"]:
            return UUIDListSerializer
        return super().get_serializer_class()

    @transaction.atomic
    @action(detail=True, methods=["post"], url_path="restore")
    def restore(self, request, pk):
        self.get_object().restore()
        return Response(
            {
                "status": {"code": status.HTTP_200_OK, "message": RESTORE_SUCCESS},
                "data": None,
            }
        )

    @transaction.atomic
    @action(detail=False, methods=["post"], url_path="bulk-restore")
    def bulk_restore(self, request):
        ids = request.data.get("ids", [])
        queryset = self.get_queryset().filter(id__in=ids)
        if queryset.count() != len(set(ids)):
            self.raise_exception("Some IDs are invalid or don't exist.")
        queryset.update(is_deleted=False, deleted_at=None, restored_at=timezone.now())
        return Response(
            {
                "status": {"code": status.HTTP_200_OK, "message": RESTORE_SUCCESS},
                "data": None,
            }
        )

    @transaction.atomic
    @action(detail=False, methods=["post"], url_path="bulk-delete")
    def bulk_delete(self, request):
        ids = request.data.get("ids", [])
        queryset = self.get_queryset().filter(id__in=ids)
        if queryset.count() != len(set(ids)):
            self.raise_exception("Some IDs are invalid or don't exist.")
        queryset.update(is_deleted=True, deleted_at=timezone.now(), restored_at=None)
        return Response(
            {
                "status": {"code": status.HTTP_200_OK, "message": DELETE_SUCCESS},
                "data": None,
            }
        )
