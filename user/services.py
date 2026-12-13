from base.strings import EMAIL_ALREADY_EXISTS, EMAIL_BELONGS_TO_DELETED_USER
from user.models import CustomUser
from rest_framework_simplejwt.tokens import RefreshToken
from django.contrib.auth import authenticate
from base.strings import INVALID_CREDENTIALS, USER_NOT_FOUND
from user.models import CustomUser, Token
from user.choices import RoleType
from django.db.models import Q
from rest_framework.exceptions import NotFound
import uuid
from django.db import transaction
from django.utils import timezone


class UserService:
    """Handle the business logic for the user module."""

    @staticmethod
    def normalize_email(email):
        """Normalize the email address."""
        return CustomUser.objects.normalize_email(email)

    @staticmethod
    def issue_token(user):
        """Create jwt access/refresh token for user."""
        refresh = RefreshToken.for_user(user)
        access = str(refresh.access_token)
        Token.objects.create(user=user, token=access)
        return {"access": access, "refresh": str(refresh)}

    @staticmethod
    def login(data):
        """Authenticate credentials and return token + user."""
        normalize_mail = UserService.normalize_email(data["email"])
        user = authenticate(email=normalize_mail, password=data["password"])

        if not user:
            return None, INVALID_CREDENTIALS

        tokens = UserService.issue_token(user)

        return {**tokens, "user": user}, None

    @staticmethod
    def logout(auth_header):
        """Revoke the current user access token."""
        raw_token = auth_header.split(" ")[-1] if auth_header else None
        if raw_token:
            Token.objects.filter(token=raw_token).delete()

    @staticmethod
    def create_user(data):
        """Used to create a new user."""
        data = dict(data)
        email = UserService.normalize_email(data.pop("email"))
        return CustomUser.objects.create_user(
            email=email, password=data.pop("password"), **data
        )

    @staticmethod
    def is_admin(user):
        """Check user is authenticated admin."""
        return bool(
            user and user.is_authenticated and user.role == RoleType.admin.value[0]
        )

    @staticmethod
    def scoped_query(user, queryset=None):
        """Used to get the requested user."""
        qs = queryset if queryset is not None else CustomUser.objects.all()

        if UserService.is_admin(user):
            return qs

        return qs.filter(
            Q(id=user.id) | Q(task_assignments__task__assignments__user=user)
        ).distinct()

    @staticmethod
    def valid_uuid(value):
        """Used to verify valid uuid."""
        try:
            uuid.UUID(str(value))
            return True
        except (ValueError, TypeError):
            return False

    @staticmethod
    def get_user_or_404(pk, request_user=None, delete_manager=None):
        """Used to get the user or return not found."""
        if not UserService.valid_uuid(pk):
            raise NotFound(USER_NOT_FOUND)

        active_manager = (
            delete_manager if delete_manager is not None else CustomUser.objects
        )
        query = active_manager.all()
        if request_user is not None:
            query = UserService.scoped_query(request_user, query)
        try:
            return query.get(pk=pk)
        except CustomUser.DoesNotExist:
            raise NotFound(USER_NOT_FOUND)

    @staticmethod
    def get_user(request_user, pk):
        """Used to get the user."""
        return UserService.get_user_or_404(pk, request_user=request_user)

    @staticmethod
    def delete_user(pk):
        """Used to soft delete the user."""
        user = UserService.get_user_or_404(pk)
        with transaction.atomic():
            Token.objects.filter(user=user).delete()
            user.soft_delete()

    @staticmethod
    def update_user(pk, validated_data):
        """Update the user and return updated user."""
        user = UserService.get_user_or_404(pk)
        data = dict(validated_data)
        password = data.pop("password", None)
        if "email" in data:
            data["email"] = UserService.normalize_email(data["email"])

        for attr, value in data.items():
            setattr(user, attr, value)

        if password:
            user.set_password(password)

        user.save()
        return user

    @staticmethod
    def list_users(request_user, search=None, role=None):
        """Lists all users and search by email, first name and last or filter the result by role."""
        qs = UserService.scoped_query(request_user)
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
    def restore_user(pk):
        """Restore the deleted user."""
        user = UserService.get_user_or_404(
            pk, delete_manager=CustomUser.deleted_objects
        )
        user.restore()
        return user

    @staticmethod
    def bulk_action(ids, manager, **fields):
        """Used to perform bulk operation."""
        unique_ids = set(ids)
        queryset = manager.filter(pk__in=unique_ids)
        if queryset.count() != len(unique_ids):
            raise NotFound("Some IDs are invalid or don't exist.")
        return queryset.update(modified_at=timezone.now(), **fields)

    @staticmethod
    @transaction.atomic
    def bulk_delete(ids):
        """Used for bulk soft delete users."""
        count = UserService.bulk_action(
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
    def bulk_restore(ids):
        """Used for bulk restore users."""
        return UserService.bulk_action(
            ids,
            CustomUser.deleted_objects,
            is_deleted=False,
            deleted_at=None,
            restored_at=timezone.now(),
        )

    @staticmethod
    def email_clash_message(email, exclude_pk=None):
        """None if `email` (already normalized) is free, else the error to show.
        The one case-insensitive collision check shared by the API serializers
        and the admin forms. Uses global_objects, not the default manager:
        soft-deleted users still hold their address in the unique index, so
        checking active users only (what DRF's auto UniqueValidator and Django's
        model validation do) lets the clash through to an IntegrityError."""
        clashes = CustomUser.global_objects.filter(email__iexact=email)
        if exclude_pk is not None:
            clashes = clashes.exclude(pk=exclude_pk)
        clash = clashes.only("is_deleted").first()
        if clash is None:
            return None
        return (
            EMAIL_BELONGS_TO_DELETED_USER if clash.is_deleted else EMAIL_ALREADY_EXISTS
        )
