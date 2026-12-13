from rest_framework import serializers
from task.services import TaskService, TASK_STATUS_CHOICES


class TaskAssignmentSerializer(serializers.Serializer):
    """Serializer used for user task assignment."""

    id = serializers.UUIDField(read_only=True)
    user_id = serializers.UUIDField(source="user.id", read_only=True)
    user_email = serializers.EmailField(source="user.email", read_only=True)
    role = serializers.CharField(read_only=True)


class BaseTaskSerializer(serializers.Serializer):
    """Common Serializer for task"""

    name = serializers.CharField(max_length=255)
    scheduled_at = serializers.DateTimeField()
    start_date_time = serializers.DateTimeField(required=False, allow_null=True)
    end_date_time = serializers.DateTimeField(required=False, allow_null=True)
    store_id = serializers.UUIDField()


class TaskSerializer(BaseTaskSerializer):
    """Serializer for task with rack progress and assignments."""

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
    """Serializer used for task create."""

    pass


class TaskListQuerySerializer(serializers.Serializer):
    """Serializer for list company."""

    search = serializers.CharField(required=False, allow_blank=True)
    store = serializers.UUIDField(required=False)
    status = serializers.ListField(
        child=serializers.ChoiceField(choices=TASK_STATUS_CHOICES, required=False)
    )
    is_deleted = serializers.BooleanField(required=False, default=False)
    page = serializers.IntegerField(required=False, min_value=1)


class TaskUpdateSerializer(serializers.Serializer):
    """Serializer used to update the task."""

    store_id = serializers.UUIDField(required=False)
    name = serializers.CharField(max_length=255, required=False)
    scheduled_at = serializers.DateTimeField(required=False)
    start_date_time = serializers.DateTimeField(required=False, allow_null=True)
    end_date_time = serializers.DateTimeField(required=False, allow_null=True)


class TaskAssignRequestSerializer(serializers.Serializer):
    """Serializer used request the task assign to manager and supervisor."""

    manager_ids = serializers.ListField(
        child=serializers.UUIDField(), required=False, default=list
    )
    supervisor_ids = serializers.ListField(
        child=serializers.UUIDField(), required=False, default=list
    )

    def validate(self, attrs):
        if not attrs.get("manager_ids") and not attrs.get("supervisor_ids"):
            raise serializers.ValidationError(
                "Provide at least one manager_ids or supervisor_ids."
            )
        return attrs
