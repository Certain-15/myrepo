import logging
import uuid

from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password as django_validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import AuthenticationFailed, NotFound, ValidationError
from rest_framework_simplejwt.tokens import RefreshToken

from base.strings import (
    EMAIL_ALREADY_EXISTS,
    EMAIL_BELONGS_TO_DELETED_USER,
    INVALID_CREDENTIALS,
    USER_NOT_FOUND,
)
from user.choices import RoleType
from user.models import CustomUser, Token

logger = logging.getLogger(__name__)


class UserService:
    """Business logic layer for user authentication, CRUD, and lifecycle operations."""

    @staticmethod
    def normalize_email(email):
        """Normalize an email address using CustomUser's manager rules."""
        return CustomUser.objects.normalize_email(email)

    @staticmethod
    def _is_valid_uuid(value):
        try:
            uuid.UUID(str(value))
            return True
        except (ValueError, TypeError):
            return False

    @staticmethod
    def email_clash_message(email, exclude_pk=None):
        """Return an error message if normalized `email` collides with another user, else None."""
        clashes = CustomUser.global_objects.filter(email__iexact=email)
        if exclude_pk is not None and UserService._is_valid_uuid(exclude_pk):
            clashes = clashes.exclude(pk=exclude_pk)
        clash = clashes.only("is_deleted").first()
        if clash is None:
            return None
        return (
            EMAIL_BELONGS_TO_DELETED_USER if clash.is_deleted else EMAIL_ALREADY_EXISTS
        )

    @staticmethod
    def validate_email_available(email, exclude_pk=None):
        """Normalize `email` and raise DRF ValidationError if it collides with another user."""
        normalized = UserService.normalize_email(email)
        message = UserService.email_clash_message(normalized, exclude_pk=exclude_pk)
        if message:
            raise ValidationError({"email": [message]})
        return normalized

    @staticmethod
    def validate_password(password, user=None):
        """Run Django's AUTH_PASSWORD_VALIDATORS and raise DRF ValidationError on failure."""
        try:
            django_validate_password(password, user=user)
        except DjangoValidationError as exc:
            raise ValidationError({"password": list(exc.messages)})
        return password

    @staticmethod
    def _issue_tokens(user):
        """Create and persist a JWT access/refresh token pair for `user`."""
        refresh = RefreshToken.for_user(user)
        access = str(refresh.access_token)
        Token.objects.create(user=user, token=access)
        return {"access": access, "refresh": str(refresh)}

    @staticmethod
    def login(email, password):
        """Authenticate credentials and return tokens + user, or raise AuthenticationFailed."""
        normalized_email = UserService.normalize_email(email)
        user = authenticate(email=normalized_email, password=password)
        if not user:
            logger.warning(
                "Login failed — invalid credentials",
                extra={"email": normalized_email},
            )
            raise AuthenticationFailed(INVALID_CREDENTIALS)

        tokens = UserService._issue_tokens(user)
        logger.info(
            "Login succeeded",
            extra={"user_id": str(user.id), "role": user.role},
        )
        return {**tokens, "user": user}

    @staticmethod
    def logout(user, auth_header=""):
        """Revoke the caller's current access token."""
        raw_token = auth_header.split(" ")[-1] if auth_header else None
        if raw_token:
            Token.objects.filter(token=raw_token).delete()
        logger.info("Logout", extra={"user_id": str(user.id)})

    @staticmethod
    def is_admin(user):
        """Return True if `user` is an authenticated Admin."""
        return bool(
            user and user.is_authenticated and user.role == RoleType.admin.value[0]
        )

    @staticmethod
    def _scoped_queryset(request_user, queryset=None):
        """Restrict non-admin users to themselves and colleagues sharing a Task."""
        qs = queryset if queryset is not None else CustomUser.objects.all()
        if not request_user.is_authenticated or UserService.is_admin(request_user):
            return qs
        return qs.filter(
            Q(id=request_user.id)
            | Q(task_assignments__task__assignments__user=request_user)
        ).distinct()

    @staticmethod
    def _get_user_or_404(pk, manager=None, request_user=None):
        """Fetch a single user by primary key or raise DRF NotFound."""
        if not UserService._is_valid_uuid(pk):
            raise NotFound(USER_NOT_FOUND)

        qs = (manager or CustomUser.objects).all()
        if request_user is not None:
            qs = UserService._scoped_queryset(request_user, qs)
        try:
            return qs.get(pk=pk)
        except CustomUser.DoesNotExist:
            raise NotFound(USER_NOT_FOUND)

    @staticmethod
    def list_users(request_user, search=None, role=None):
        """Return scoped users filtered by optional search term and role."""
        qs = UserService._scoped_queryset(request_user)
        if role:
            qs = qs.filter(role=role)
        if search:
            qs = qs.filter(
                Q(email__icontains=search)
                | Q(first_name__icontains=search)
                | Q(last_name__icontains=search)
            )
        return qs

    @staticmethod
    def get_user(request_user, pk):
        """Return a single scoped user or raise NotFound."""
        return UserService._get_user_or_404(pk, request_user=request_user)

    @staticmethod
    def create_user(validated_data):
        """Validate email/password and persist a new CustomUser."""
        data = dict(validated_data)
        email = UserService.validate_email_available(data.pop("email"))
        password = data.pop("password")
        candidate = CustomUser(email=email, **data)
        UserService.validate_password(password, user=candidate)
        return CustomUser.objects.create_user(email=email, password=password, **data)

    @staticmethod
    def update_user(pk, validated_data):
        """Partially update an existing active user, or raise NotFound."""
        user = UserService._get_user_or_404(pk)
        data = dict(validated_data)
        password = data.pop("password", None)
        if "email" in data:
            data["email"] = UserService.validate_email_available(
                data["email"], exclude_pk=pk
            )

        for attr, value in data.items():
            setattr(user, attr, value)
        if password:
            UserService.validate_password(password, user=user)
            user.set_password(password)
        user.save()
        return user

    @staticmethod
    @transaction.atomic
    def delete_user(pk):
        """Soft-delete an active user and revoke their tokens, or raise NotFound."""
        user = UserService._get_user_or_404(pk)
        Token.objects.filter(user=user).delete()
        user.soft_delete()

    @staticmethod
    def restore_user(pk):
        """Restore a soft-deleted user, or raise NotFound."""
        user = UserService._get_user_or_404(pk, manager=CustomUser.deleted_objects)
        user.restore()
        return user

    @staticmethod
    def _bulk_update(ids, manager, **fields):
        """Validate all `ids` exist in `manager`, then bulk-update `fields` in one query."""
        unique_ids = set(ids)
        queryset = manager.filter(pk__in=unique_ids)
        if queryset.count() != len(unique_ids):
            raise NotFound("Some IDs are invalid or don't exist.")
        return queryset.update(modified_at=timezone.now(), **fields)

    @staticmethod
    @transaction.atomic
    def bulk_delete_users(ids):
        """Soft-delete multiple active users and revoke their tokens."""
        count = UserService._bulk_update(
            ids,
            CustomUser.objects,
            is_deleted=True,
            deleted_at=timezone.now(),
            restored_at=None,
        )
        Token.objects.filter(user_id__in=ids).delete()
        return count

    @staticmethod
    @transaction.atomic
    def bulk_restore_users(ids):
        """Restore multiple soft-deleted users."""
        return UserService._bulk_update(
            ids,
            CustomUser.deleted_objects,
            is_deleted=False,
            deleted_at=None,
            restored_at=timezone.now(),
        )


# Backward-compatible module-level alias for admin forms.
email_clash_message = UserService.email_clash_message
