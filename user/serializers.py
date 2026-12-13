from rest_framework import serializers
from user.choices import RoleType
from user.models import CustomUser
from user.services import UserService


class UserSerializer(serializers.Serializer):
    """Used for the user account detail."""

    id = serializers.UUIDField(read_only=True)
    email = serializers.EmailField(read_only=True)
    first_name = serializers.CharField(read_only=True)
    last_name = serializers.CharField(read_only=True)
    role = serializers.CharField(read_only=True)
    is_active = serializers.BooleanField(read_only=True)
    date_joined = serializers.DateTimeField(read_only=True)


class LoginSerializer(serializers.Serializer):
    """Used to validate user's login request."""

    email = serializers.EmailField()
    password = serializers.CharField(
        write_only=True,
        style={"input_type": "password"},
    )


class BaseUserSerializer(serializers.Serializer):
    """Used as a base user serializer."""

    first_name = serializers.CharField(max_length=50, required=False, allow_blank=True)
    last_name = serializers.CharField(max_length=50, required=False, allow_blank=True)

    def validate_email(self, value):
        email = CustomUser.objects.normalize_email(value)
        message = UserService.email_clash_message(
            email, exclude_pk=getattr(self.instance, "pk", None)
        )
        if message:
            raise serializers.ValidationError(message)
        return email


class UserCreateSerializer(BaseUserSerializer):
    """Used to validate the fields for user creation."""

    email = serializers.EmailField(max_length=254, required=True)
    password = serializers.CharField(write_only=True, required=True)
    role = serializers.ChoiceField(choices=RoleType.get_choices())


class UserUpdateSerializer(BaseUserSerializer):
    """Used to validate the user update fields."""

    email = serializers.EmailField(max_length=254, required=False)
    password = serializers.CharField(write_only=True, required=False)
    role = serializers.ChoiceField(choices=RoleType.get_choices(), required=False)
    is_active = serializers.BooleanField(required=False)


class UserListQuerySerializer(serializers.Serializer):
    """Used for filtering and paginated the user list."""

    search = serializers.CharField(required=False, allow_blank=True)
    role = serializers.ChoiceField(
        choices=RoleType.get_choices(), required=False, allow_blank=True
    )
    page = serializers.IntegerField(required=False, min_value=1)


class PaginatedUserResponseSerializer(serializers.Serializer):
    """Paginated response for user list."""

    count = serializers.IntegerField(read_only=True)
    next = serializers.URLField(read_only=True, allow_blank=True)
    previous = serializers.URLField(read_only=True, allow_blank=True)
    results = UserSerializer(many=True, read_only=True)
