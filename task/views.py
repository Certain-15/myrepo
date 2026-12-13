from drf_yasg.utils import swagger_auto_schema, no_body
from base.strings import CREATE_SUCCESS, UPDATE_SUCCESS, DELETE_SUCCESS, RESTORE_SUCCESS
from base.utils import success_response, paginated_response
from task.permissions import (
    TaskAssignPermissions,
    TaskViewPermissions,
    TaskWritePermissions,
)
from task.serializers import (
    TaskCreateSerializer,
    TaskSerializer,
    TaskListQuerySerializer,
    TaskUpdateSerializer,
    TaskAssignmentSerializer,
    TaskAssignRequestSerializer,
)
from task.services import TaskService
from base.views import ScopedAPIView, CustomAPIView
from rest_framework import status


class TaskListCreateView(ScopedAPIView):
    """Handle Task list and create views."""

    view_permissions = TaskViewPermissions
    write_permissions = TaskWritePermissions

    @swagger_auto_schema(
        query_serializer=TaskListQuerySerializer,
        responses={200: TaskSerializer(many=True)},
    )
    def get(self, request):
        """Get the list of tasks available."""
        query = TaskListQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)

        tasks = TaskService.list_tasks(request.user, query.validated_data)
        return paginated_response(
            tasks,
            request,
            TaskSerializer,
            view=self,
            message="Tasks data fetched successfully.",
        )

    @swagger_auto_schema(
        request_body=TaskCreateSerializer, responses={201: TaskSerializer}
    )
    def post(self, request):
        """Create a new task."""
        serializer = TaskCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        task = TaskService.create_task(serializer.validated_data)
        return success_response(
            data=TaskSerializer(task).data,
            message=CREATE_SUCCESS,
            http_status=status.HTTP_201_CREATED,
        )


class TaskDetailView(ScopedAPIView):
    """Handle Task get, patch and soft-delete views."""

    view_permissions = TaskViewPermissions
    write_permissions = TaskWritePermissions

    @swagger_auto_schema(responses={200: TaskSerializer})
    def get(self, request, pk):
        """Used to get the task by id."""
        task = TaskService.get_task(request.user, pk)
        return success_response(
            data=TaskSerializer(task).data, message="Task data fetch."
        )

    @swagger_auto_schema(
        request_body=TaskUpdateSerializer, responses={200: TaskSerializer}
    )
    def patch(self, request, pk):
        """Used to update the task by id."""
        serializer = TaskUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        task = TaskService.update_task(pk, serializer.validated_data)
        return success_response(data=TaskSerializer(task).data, message=UPDATE_SUCCESS)

    @swagger_auto_schema(request_body=no_body, responses={200: DELETE_SUCCESS})
    def delete(self, request, pk):
        """Used for soft-delete the task by id."""
        TaskService.delete_task(pk)
        return success_response(message=DELETE_SUCCESS)


class TaskRestoreView(CustomAPIView):
    """Handle task restore operation by uuid."""

    permission_classes = TaskWritePermissions

    @swagger_auto_schema(
        request_body=no_body,
        responses={200: TaskSerializer},
    )
    def post(self, request, pk):
        task = TaskService.restore_task(pk)
        return success_response(data=TaskSerializer(task).data, message=RESTORE_SUCCESS)


class TaskAssignView(CustomAPIView):
    """Assign manager and supervisor to a task."""

    permission_classes = TaskAssignPermissions

    @swagger_auto_schema(
        request_body=TaskAssignRequestSerializer,
        responses={200: TaskAssignmentSerializer(many=True)},
    )
    def post(self, request, pk):
        serializer = TaskAssignRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        assignments = TaskService.assign_task(pk, serializer.validated_data)
        return success_response(
            data=TaskAssignmentSerializer(assignments).data,
            message="Assigned Successfully.",
        )
