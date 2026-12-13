from rest_framework import serializers

from task.choices import TaskStatus


class TaskAssignmentSerializer(serializers.Serializer):
    """Response representation for a task user assignment."""

    id = serializers.UUIDField(read_only=True)
    user_id = serializers.UUIDField(source="user.id", read_only=True)
    user_email = serializers.EmailField(source="user.email", read_only=True)
    role = serializers.CharField(read_only=True)


class BaseTaskSerializer(serializers.Serializer):
    """Shared task fields reused across response, create, and update serializers."""

    name = serializers.CharField(max_length=255)
    scheduled_at = serializers.DateTimeField()
    start_date_time = serializers.DateTimeField(required=False, allow_null=True)
    end_date_time = serializers.DateTimeField(required=False, allow_null=True)
    store_id = serializers.UUIDField()


class TaskSerializer(BaseTaskSerializer):
    """Response representation for a task with rack progress and assignments."""

    id = serializers.UUIDField(read_only=True)
    store_name = serializers.CharField(source="store.name", read_only=True)
    company_name = serializers.CharField(source="store.company.name", read_only=True)
    status = serializers.CharField(read_only=True)
    racks_total = serializers.IntegerField(read_only=True)
    racks_done = serializers.IntegerField(read_only=True)
    racks_pending = serializers.IntegerField(read_only=True)
    assignments = TaskAssignmentSerializer(many=True, read_only=True)
    created_at = serializers.DateTimeField(read_only=True)
    modified_at = serializers.DateTimeField(read_only=True)


class TaskCreateSerializer(BaseTaskSerializer):
    """Request payload for creating a task."""


class TaskUpdateSerializer(BaseTaskSerializer):
    """Request payload for partially updating a task."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["name"].required = False
        self.fields["scheduled_at"].required = False
        self.fields["store_id"].required = False


class TaskAssignRequestSerializer(serializers.Serializer):
    """Request payload for assigning managers and supervisors to a task."""

    manager_ids = serializers.ListField(
        child=serializers.UUIDField(), required=False, default=list
    )
    supervisor_ids = serializers.ListField(
        child=serializers.UUIDField(), required=False, default=list
    )


class TaskListQuerySerializer(serializers.Serializer):
    """Query parameters for filtering and paginating the task list."""

    search = serializers.CharField(required=False, allow_blank=True)
    store = serializers.UUIDField(required=False)
    status = serializers.ListField(
        child=serializers.ChoiceField(choices=TaskStatus.get_choices()),
        required=False,
    )
    is_deleted = serializers.BooleanField(required=False, default=False)
    page = serializers.IntegerField(required=False, min_value=1)
