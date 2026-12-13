from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from rest_framework import status

from base.base_views import CustomAPIView
from base.strings import (
    CREATE_SUCCESS,
    DELETE_SUCCESS,
    RESTORE_SUCCESS,
    UPDATE_SUCCESS,
)
from base.utils import paginated_response, success_response
from task.permissions import (
    TaskAssignPermissions,
    TaskViewPermissions,
    TaskWritePermissions,
)
from task.serializers import (
    TaskAssignRequestSerializer,
    TaskAssignmentSerializer,
    TaskCreateSerializer,
    TaskListQuerySerializer,
    TaskSerializer,
    TaskUpdateSerializer,
)
from task.services import TaskService


class _TaskRoleScopedAPIView(CustomAPIView):
    """Apply read permissions on GET and write permissions on mutating methods."""

    def get_permissions(self):
        perms = (
            TaskViewPermissions
            if self.request.method == "GET"
            else TaskWritePermissions
        )
        return [p() for p in perms]


class TaskListCreateView(_TaskRoleScopedAPIView):
    """List scoped tasks or create a new task."""

    @swagger_auto_schema(
        query_serializer=TaskListQuerySerializer,
        responses={200: TaskSerializer(many=True)},
    )
    def get(self, request):
        query = TaskListQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)

        tasks = TaskService.list_tasks(request.user, query.validated_data)
        return paginated_response(tasks, request, TaskSerializer, view=self)

    @swagger_auto_schema(
        request_body=TaskCreateSerializer,
        responses={201: TaskSerializer},
    )
    def post(self, request):
        serializer = TaskCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        task = TaskService.create_task(serializer.validated_data)
        return success_response(
            data=TaskSerializer(task).data,
            message=CREATE_SUCCESS,
            http_status=status.HTTP_201_CREATED,
        )


class TaskDetailView(_TaskRoleScopedAPIView):
    """Retrieve, partially update, or soft-delete a task."""

    @swagger_auto_schema(responses={200: TaskSerializer})
    def get(self, request, pk):
        task = TaskService.get_task(request.user, pk)
        return success_response(data=TaskSerializer(task).data)

    @swagger_auto_schema(
        request_body=TaskUpdateSerializer,
        responses={200: TaskSerializer},
    )
    def patch(self, request, pk):
        serializer = TaskUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        task = TaskService.update_task(pk, serializer.validated_data)
        return success_response(
            data=TaskSerializer(task).data,
            message=UPDATE_SUCCESS,
        )

    @swagger_auto_schema(responses={200: "Deleted"})
    def delete(self, request, pk):
        TaskService.delete_task(pk)
        return success_response(message=DELETE_SUCCESS)


class TaskAssignView(CustomAPIView):
    """Assign managers and supervisors to a task."""

    permission_classes = TaskAssignPermissions

    @swagger_auto_schema(
        request_body=TaskAssignRequestSerializer,
        responses={200: TaskAssignmentSerializer(many=True)},
    )
    def post(self, request, pk):
        serializer = TaskAssignRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        assignments = TaskService.assign_users(pk, serializer.validated_data)
        return success_response(
            data=TaskAssignmentSerializer(assignments, many=True).data,
            message="Assigned successfully.",
        )


class TaskRestoreView(CustomAPIView):
    """Restore a soft-deleted task."""

    permission_classes = TaskWritePermissions

    @swagger_auto_schema(
        request_body=openapi.Schema(type=openapi.TYPE_OBJECT, properties={}),
        responses={200: TaskSerializer},
    )
    def post(self, request, pk):
        task = TaskService.restore_task(pk)
        return success_response(
            data=TaskSerializer(task).data,
            message=RESTORE_SUCCESS,
        )
