import functools
import logging
import operator

from django.db import transaction
from django.db.models import (
    Case,
    CharField,
    Count,
    ExpressionWrapper,
    F,
    IntegerField,
    OuterRef,
    Q,
    Subquery,
    Value,
    When,
)
from django.db.models.functions import Coalesce
from rest_framework.exceptions import PermissionDenied, ValidationError

from base.strings import STORE_NOT_FOUND, TASK_NOT_FOUND
from base.utils import CustomException, get_object_or_404_drf
from company.models import UNDEFINED_RACK_NO, Rack, Store
from task.choices import TaskStatus
from task.models import Task, TaskAssignment
from user.choices import RoleType
from user.models import CustomUser
from user.services import UserService

logger = logging.getLogger(__name__)

NOT_STARTED = TaskStatus.not_started.value[0]
IN_PROGRESS = TaskStatus.in_progress.value[0]
COMPLETED = TaskStatus.completed.value[0]
TASK_STATUS_CHOICES = list(TaskStatus.get_choices())


class TaskService:
    """Business logic layer for Task CRUD, rack-progress annotation, and assignments."""

    @staticmethod
    def derive_task_status(racks_total, racks_done):
        if racks_done == 0:
            return NOT_STARTED
        return COMPLETED if racks_done >= racks_total else IN_PROGRESS

    @staticmethod
    def annotate_rack_progress(queryset):
        total = (
            Rack.objects.filter(store_id=OuterRef("store_id"))
            .exclude(rack_no=UNDEFINED_RACK_NO)
            .order_by()
            .values("store_id")
            .annotate(n=Count("id"))
            .values("n")
        )
        done = (
            Rack.objects.filter(
                store_id=OuterRef("store_id"), scan_records__task_id=OuterRef("pk")
            )
            .exclude(rack_no=UNDEFINED_RACK_NO)
            .order_by()
            .values("store_id")
            .annotate(n=Count("id", distinct=True))
            .values("n")
        )
        queryset = queryset.annotate(
            racks_total=Coalesce(Subquery(total, output_field=IntegerField()), 0),
            racks_done=Coalesce(Subquery(done, output_field=IntegerField()), 0),
        )
        return queryset.annotate(
            racks_pending=ExpressionWrapper(
                F("racks_total") - F("racks_done"), output_field=IntegerField()
            ),
            status=Case(
                When(racks_done=0, then=Value(NOT_STARTED)),
                When(racks_done__gte=F("racks_total"), then=Value(COMPLETED)),
                default=Value(IN_PROGRESS),
                output_field=CharField(),
            ),
        )

    @staticmethod
    def _base_queryset(manager=None):
        qs = (manager or Task.objects).select_related(
            "store", "store__company"
        ).prefetch_related("assignments__user")
        return TaskService.annotate_rack_progress(qs)

    @staticmethod
    def _scoped_queryset(queryset, user):
        if not user.is_authenticated or UserService.is_admin(user):
            return queryset
        return queryset.filter(assignments__user=user).distinct()

    @staticmethod
    def get_assigned_task_or_403(user, task_id):
        task = get_object_or_404_drf(Task.objects, task_id, message=TASK_NOT_FOUND)
        if not UserService.is_admin(user):
            if not TaskAssignment.objects.filter(task=task, user=user).exists():
                raise PermissionDenied("You are not assigned to this task.")
        return task

    @staticmethod
    def filter_status(queryset, values):
        rules = {
            NOT_STARTED: Q(racks_done=0),
            IN_PROGRESS: Q(racks_done__gt=0, racks_done__lt=F("racks_total")),
            COMPLETED: Q(racks_done__gt=0, racks_done__gte=F("racks_total")),
        }
        return queryset.filter(
            functools.reduce(operator.or_, (rules[value] for value in values))
        )

    @staticmethod
    def list_tasks(request_user, query_params=None):
        params = query_params or {}
        manager = Task.deleted_objects if params.get("is_deleted") else Task.objects
        qs = TaskService._scoped_queryset(
            TaskService._base_queryset(manager), request_user
        )
        if params.get("store"):
            qs = qs.filter(store_id=params["store"])
        if params.get("search"):
            search = params["search"]
            qs = qs.filter(
                Q(name__icontains=search)
                | Q(store__name__icontains=search)
                | Q(store__company__name__icontains=search)
            )
        statuses = params.get("status")
        if statuses:
            qs = TaskService.filter_status(qs, statuses)
        return qs

    @staticmethod
    def get_task(request_user, pk):
        qs = TaskService._scoped_queryset(TaskService._base_queryset(), request_user)
        return get_object_or_404_drf(qs, pk, message=TASK_NOT_FOUND)

    @staticmethod
    def create_task(validated_data):
        data = dict(validated_data)
        store = get_object_or_404_drf(
            Store.objects, data.pop("store_id"), message=STORE_NOT_FOUND
        )
        task = Task.objects.create(store=store, **data)
        return TaskService._base_queryset().get(pk=task.pk)

    @staticmethod
    def update_task(pk, validated_data):
        task = get_object_or_404_drf(Task.objects, pk, message=TASK_NOT_FOUND)
        data = dict(validated_data)
        if "store_id" in data:
            task.store = get_object_or_404_drf(
                Store.objects, data.pop("store_id"), message=STORE_NOT_FOUND
            )
        for attr, value in data.items():
            setattr(task, attr, value)
        task.save()
        return TaskService._base_queryset().get(pk=task.pk)

    @staticmethod
    def delete_task(pk):
        task = get_object_or_404_drf(Task.objects, pk, message=TASK_NOT_FOUND)
        task.soft_delete()

    @staticmethod
    def restore_task(pk):
        task = get_object_or_404_drf(Task.deleted_objects, pk, message=TASK_NOT_FOUND)
        task.restore()
        return TaskService._base_queryset().get(pk=task.pk)

    @staticmethod
    @transaction.atomic
    def assign_users(pk, validated_data):
        task = get_object_or_404_drf(Task.objects, pk, message=TASK_NOT_FOUND)
        manager_ids = set(validated_data.get("manager_ids", []))
        supervisor_ids = set(validated_data.get("supervisor_ids", []))
        if not manager_ids and not supervisor_ids:
            raise ValidationError(
                "Provide at least one manager_ids or supervisor_ids."
            )

        all_ids = manager_ids | supervisor_ids
        users_by_id = {u.id: u for u in CustomUser.objects.filter(id__in=all_ids)}
        missing = all_ids - set(users_by_id)
        if missing:
            raise CustomException(
                f"Unknown user id(s): {sorted(str(m) for m in missing)}"
            )

        role_mismatches = [
            str(uid)
            for uid in manager_ids
            if users_by_id[uid].role != RoleType.manager.value[0]
        ] + [
            str(uid)
            for uid in supervisor_ids
            if users_by_id[uid].role != RoleType.supervisor.value[0]
        ]
        if role_mismatches:
            raise CustomException(
                f"These users don't have a matching role: {role_mismatches}"
            )

        existing_ids = set(
            TaskAssignment.objects.filter(task=task, user_id__in=all_ids).values_list(
                "user_id", flat=True
            )
        )
        new_rows = [
            TaskAssignment(task=task, user_id=uid, role=RoleType.manager.value[0])
            for uid in manager_ids
            if uid not in existing_ids
        ] + [
            TaskAssignment(task=task, user_id=uid, role=RoleType.supervisor.value[0])
            for uid in supervisor_ids
            if uid not in existing_ids
        ]
        TaskAssignment.objects.bulk_create(new_rows)

  
        return TaskAssignment.objects.filter(task=task).select_related("user")


# Backward-compatible module-level aliases for task.filters and other apps.
get_assigned_task_or_403 = TaskService.get_assigned_task_or_403
derive_task_status = TaskService.derive_task_status
annotate_rack_progress = TaskService.annotate_rack_progress
