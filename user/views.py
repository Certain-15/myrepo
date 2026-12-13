from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema, no_body
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from base.utils import error_response, success_response, paginated_response
from base.strings import (
    INVALID_CREDENTIALS,
    LOGIN_SUCCESS,
    LOGOUT_SUCCESS,
    CREATE_SUCCESS,
    DELETE_SUCCESS,
    UPDATE_SUCCESS,
    RESTORE_SUCCESS,
)

from user.permissions import LoginPermissions, UserViewPermissions, UserWritePermissions
from user.serializers import (
    LoginSerializer,
    UserCreateSerializer,
    UserSerializer,
    UserUpdateSerializer,
    UserListQuerySerializer,
    PaginatedUserResponseSerializer,
)
from base.serializers import UUIDListSerializer, BulkCountResponseSerializer

from base.views import ScopedAPIView, CustomAPIView
from user.services import UserService


class LoginView(CustomAPIView):
    """Authenticate user and return access/refresh token."""

    permission_classes = LoginPermissions

    @swagger_auto_schema(
        request_body=LoginSerializer,
        responses={
            200: openapi.Response("Access + refresh token, and the user's role")
        },
    )
    def post(self, request):
        """Return the response when user is successfully login."""
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        payload, error_msg = UserService.login(serializer.validated_data)
        if error_msg:
            return error_response(
                message=INVALID_CREDENTIALS, code=status.HTTP_401_UNAUTHORIZED
            )
        return success_response(
            data={
                "access": payload["access"],
                "refresh": payload["refresh"],
                "user": UserSerializer(payload["user"]).data,
            },
            message=LOGIN_SUCCESS,
        )


class LogoutView(CustomAPIView):
    """Handle the User logout functionality."""

    permission_classes = (IsAuthenticated,)

    @swagger_auto_schema(
        request_body=no_body,
        responses={200: LOGOUT_SUCCESS},
    )
    def post(self, request):
        """Return response on successfully user logout."""
        UserService.logout(request.headers.get("Authorization", ""))
        return success_response(message=LOGOUT_SUCCESS)


class UserListCreateView(ScopedAPIView):
    """Handle the user create functionlity."""

    view_permissions = UserViewPermissions
    write_permissions = UserWritePermissions

    @swagger_auto_schema(
        query_serializer=UserListQuerySerializer,
        responses={200: PaginatedUserResponseSerializer},
    )
    def get(self, request):
        """Returrn the lists of users."""
        query_serializer = UserListQuerySerializer(data=request.query_params)
        query_serializer.is_valid(raise_exception=True)

        users = UserService.list_users(
            request.user,
            search=query_serializer.validated_data.get("search"),
            role=query_serializer.validated_data.get("role"),
        )
        return paginated_response(
            users,
            request,
            UserSerializer,
            view=self,
            message="User fetched successfully.",
        )

    @swagger_auto_schema(
        request_body=UserCreateSerializer,
        responses={201: UserSerializer},
    )
    def post(self, request):
        """Return success reponse when user account is created."""

        serializer = UserCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = UserService.create_user(serializer.validated_data)
        return success_response(
            data=UserSerializer(user).data,
            message=CREATE_SUCCESS,
            http_status=status.HTTP_201_CREATED,
        )


class UserDetailView(ScopedAPIView):
    """Handle the user delete, patch and update operations."""

    view_permissions = UserViewPermissions
    write_permissions = UserWritePermissions

    @swagger_auto_schema(request_body=no_body, responses={200: UserSerializer})
    def get(self, request, pk):
        """Return the user by pk"""
        user = UserService.get_user(request.user, pk)
        return success_response(data=UserSerializer(user).data)

    @swagger_auto_schema(
        request_body=UserUpdateSerializer, responses={200: UserSerializer}
    )
    def patch(self, request, pk):
        """Update the user by pk."""
        serializer = UserUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = UserService.update_user(pk, serializer.validated_data)

        return success_response(data=UserSerializer(user).data, message=UPDATE_SUCCESS)

    @swagger_auto_schema(request_body=no_body, responses={200: DELETE_SUCCESS})
    def delete(self, request, pk):
        """Soft delete the user by pk."""
        UserService.delete_user(pk)
        return success_response(message=DELETE_SUCCESS)


class UserRestoreView(CustomAPIView):
    """Used to restore user."""

    permission_classes = UserWritePermissions

    @swagger_auto_schema(request_body=no_body, responses={200: UserSerializer})
    def post(self, request, pk):
        user = UserService.restore_user(pk)
        return success_response(data=UserSerializer(user).data, message=RESTORE_SUCCESS)


class UserBulkDeleteView(CustomAPIView):
    """Handle the bulk soft delete users by provided ids."""

    permission_classes = UserWritePermissions

    @swagger_auto_schema(
        request_body=UUIDListSerializer, responses={200: BulkCountResponseSerializer}
    )
    def post(self, request):
        serializer = UUIDListSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        count = UserService.bulk_delete(serializer.validated_data["ids"])
        return success_response(data={"count": count}, message=DELETE_SUCCESS)


class UserBulkRestoreView(CustomAPIView):
    """Handle the bulk restore users by provided ids."""

    permission_classes = UserWritePermissions

    @swagger_auto_schema(
        request_body=UUIDListSerializer, responses={200: BulkCountResponseSerializer}
    )
    def post(self, request):
        serializer = UUIDListSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        count = UserService.bulk_restore(serializer.validated_data["ids"])
        return success_response(data={"count": count}, message=RESTORE_SUCCESS)
