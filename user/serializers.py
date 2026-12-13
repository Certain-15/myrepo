from rest_framework import serializers

from user.choices import RoleType


class LoginSerializer(serializers.Serializer):
    """Request payload for user login."""

    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, style={"input_type": "password"})


class BaseUserSerializer(serializers.Serializer):
    """Shared user fields reused across response, create, and update serializers."""

    email = serializers.EmailField(
        max_length=254,
        help_text="The user's email address — used to log in. Not case-sensitive; stored lowercase.",
    )
    first_name = serializers.CharField(
        max_length=50, required=False, allow_blank=True, allow_null=True
    )
    last_name = serializers.CharField(
        max_length=50, required=False, allow_blank=True, allow_null=True
    )
    role = serializers.ChoiceField(choices=RoleType.get_choices())


class UserSerializer(BaseUserSerializer):
    """Response representation for a user account."""

    id = serializers.UUIDField(read_only=True)
    is_active = serializers.BooleanField(read_only=True)
    date_joined = serializers.DateTimeField(read_only=True)


class LoginResponseSerializer(serializers.Serializer):
    """Response payload for a successful login."""

    access = serializers.CharField(read_only=True)
    refresh = serializers.CharField(read_only=True)
    user = UserSerializer(read_only=True)


class UserCreateSerializer(BaseUserSerializer):
    """Request payload for creating a new user."""

    password = serializers.CharField(write_only=True, style={"input_type": "password"})


class UserUpdateSerializer(BaseUserSerializer):
    """Request payload for partially updating an existing user."""

    is_active = serializers.BooleanField(required=False)
    password = serializers.CharField(
        write_only=True, required=False, style={"input_type": "password"}
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["email"].required = False
        self.fields["role"].required = False


class UserBulkIdsSerializer(serializers.Serializer):
    """Request payload for bulk user delete/restore actions."""

    ids = serializers.ListField(child=serializers.UUIDField(), allow_empty=False)


class UserBulkCountResponseSerializer(serializers.Serializer):
    """Response payload for bulk user actions."""

    count = serializers.IntegerField(read_only=True)


class UserListQuerySerializer(serializers.Serializer):
    """Query parameters for filtering and paginating the user list."""

    search = serializers.CharField(required=False, allow_blank=True)
    role = serializers.ChoiceField(
        choices=RoleType.get_choices(), required=False, allow_blank=True
    )
    page = serializers.IntegerField(required=False, min_value=1)


class PaginatedUserListResponseSerializer(serializers.Serializer):
    """Paginated response payload for the user list."""

    count = serializers.IntegerField(read_only=True)
    next = serializers.URLField(read_only=True, allow_null=True)
    previous = serializers.URLField(read_only=True, allow_null=True)
    results = UserSerializer(many=True, read_only=True)
