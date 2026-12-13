from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated

from base.base_views import CustomAPIView
from base.strings import (
    CREATE_SUCCESS,
    DELETE_SUCCESS,
    LOGIN_SUCCESS,
    LOGOUT_SUCCESS,
    RESTORE_SUCCESS,
    UPDATE_SUCCESS,
)
from base.utils import paginated_response, success_response
from user.permissions import (
    LoginPermissions,
    UserViewPermissions,
    UserWritePermissions,
)
from user.serializers import (
    LoginResponseSerializer,
    LoginSerializer,
    PaginatedUserListResponseSerializer,
    UserBulkCountResponseSerializer,
    UserBulkIdsSerializer,
    UserCreateSerializer,
    UserListQuerySerializer,
    UserSerializer,
    UserUpdateSerializer,
)
from user.services import UserService


class LoginView(CustomAPIView):
    """Authenticate a user and return access/refresh JWT tokens."""

    permission_classes = LoginPermissions
    authentication_classes = ()

    @swagger_auto_schema(
        request_body=LoginSerializer,
        responses={200: LoginResponseSerializer},
    )
    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        payload = UserService.login(**serializer.validated_data)
        return success_response(
            data=LoginResponseSerializer(payload).data,
            message=LOGIN_SUCCESS,
        )


class LogoutView(CustomAPIView):
    """Revoke the caller's current JWT access token."""

    permission_classes = (IsAuthenticated,)

    @swagger_auto_schema(
        request_body=openapi.Schema(type=openapi.TYPE_OBJECT, properties={}),
        responses={200: "Logged out"},
    )
    def post(self, request):
        UserService.logout(request.user, request.headers.get("Authorization", ""))
        return success_response(message=LOGOUT_SUCCESS)


class UserListCreateView(CustomAPIView):
    """List scoped users or create a new user account."""

    def get_permissions(self):
        perms = (
            UserViewPermissions
            if self.request.method == "GET"
            else UserWritePermissions
        )
        return [p() for p in perms]

    @swagger_auto_schema(
        query_serializer=UserListQuerySerializer,
        responses={200: PaginatedUserListResponseSerializer},
    )
    def get(self, request):
        query_serializer = UserListQuerySerializer(data=request.query_params)
        query_serializer.is_valid(raise_exception=True)

        users = UserService.list_users(
            request.user,
            search=query_serializer.validated_data.get("search"),
            role=query_serializer.validated_data.get("role"),
        )
        return paginated_response(users, request, UserSerializer, view=self)

    @swagger_auto_schema(
        request_body=UserCreateSerializer,
        responses={201: UserSerializer},
    )
    def post(self, request):
        serializer = UserCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = UserService.create_user(serializer.validated_data)
        return success_response(
            data=UserSerializer(user).data,
            message=CREATE_SUCCESS,
            http_status=status.HTTP_201_CREATED,
        )


class UserDetailView(CustomAPIView):
    """Retrieve, partially update, or soft-delete a single user."""

    def get_permissions(self):
        perms = (
            UserViewPermissions
            if self.request.method == "GET"
            else UserWritePermissions
        )
        return [p() for p in perms]

    @swagger_auto_schema(responses={200: UserSerializer})
    def get(self, request, pk):
        user = UserService.get_user(request.user, pk)
        return success_response(data=UserSerializer(user).data)

    @swagger_auto_schema(
        request_body=UserUpdateSerializer,
        responses={200: UserSerializer},
    )
    def patch(self, request, pk):
        serializer = UserUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = UserService.update_user(pk, serializer.validated_data)
        return success_response(
            data=UserSerializer(user).data,
            message=UPDATE_SUCCESS,
        )

    @swagger_auto_schema(responses={200: "Deleted"})
    def delete(self, request, pk):
        UserService.delete_user(pk)
        return success_response(message=DELETE_SUCCESS)


class UserRestoreView(CustomAPIView):
    """Restore a soft-deleted user account."""

    permission_classes = UserWritePermissions

    @swagger_auto_schema(
        request_body=openapi.Schema(type=openapi.TYPE_OBJECT, properties={}),
        responses={200: UserSerializer},
    )
    def post(self, request, pk):
        user = UserService.restore_user(pk)
        return success_response(
            data=UserSerializer(user).data,
            message=RESTORE_SUCCESS,
        )


class UserBulkDeleteView(CustomAPIView):
    """Soft-delete multiple users by ID."""

    permission_classes = UserWritePermissions

    @swagger_auto_schema(
        request_body=UserBulkIdsSerializer,
        responses={200: UserBulkCountResponseSerializer},
    )
    def post(self, request):
        serializer = UserBulkIdsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        count = UserService.bulk_delete_users(serializer.validated_data["ids"])
        return success_response(data={"count": count}, message=DELETE_SUCCESS)


class UserBulkRestoreView(CustomAPIView):
    """Restore multiple soft-deleted users by ID."""

    permission_classes = UserWritePermissions

    @swagger_auto_schema(
        request_body=UserBulkIdsSerializer,
        responses={200: UserBulkCountResponseSerializer},
    )
    def post(self, request):
        serializer = UserBulkIdsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        count = UserService.bulk_restore_users(serializer.validated_data["ids"])
        return success_response(data={"count": count}, message=RESTORE_SUCCESS)
