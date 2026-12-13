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
from rest_framework.exceptions import PermissionDenied
from user.choices import RoleType
from company.models import Rack, Store
from user.models import CustomUser
from task.models import Task, TaskAssignment
from base.strings import (
    STORE_NOT_FOUND,
    NOT_STARTED,
    IN_PROGRESS,
    COMPLETED,
    TASK_NOT_FOUND,
    UNDEFINED_RACK_NO,
)
from user.services import UserService
from django.db import transaction
from base.utils import CustomException, get_record_or_404
from django.db.models import F, Q
import functools
import operator

TASK_STATUS_CHOICES = [
    (NOT_STARTED, "Not started"),
    (IN_PROGRESS, "In progress"),
    (COMPLETED, "Completed"),
]


class TaskService:
    """Handle the business logic for the task module."""

    @staticmethod
    def annotate_rack_progress(queryset):
        """Adds racks_total / racks_done to a Task queryset, in the same query
        (no per-task lookups). "Done" is exactly what GET /scanning/{task}/
        rack-status/ calls done — a rack of the task's store with at least one
        scan record for THIS task — so a rack another task already finished
        never counts here.

        The store's UNDEFINED rack (stock found with no rack) is left out of
        BOTH counts: progress is about the real racks, so floor scans alone
        leave a task not_started, and a task with every real rack scanned is
        completed whether or not anything turned up on the floor. Counting it
        in only one of the two would let racks_done exceed racks_total, or
        hold every task at in_progress until somebody scanned the floor."""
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
    def base_query(manager=None):
        """Used as a base query to get task related fields."""
        qs = (
            (manager or Task.objects)
            .select_related("store", "store__company")
            .prefetch_related("assignments__user")
        )
        return TaskService.annotate_rack_progress(qs)

    @staticmethod
    def scoped_task(queryset, user):
        """Used to check user is scoped to task or not."""
        if not user.is_authenticated or UserService.is_admin(user):
            return queryset
        return queryset.filter(assignments__user=user).distinct()

    @staticmethod
    def create_task(validated_data):
        """Used to create a new task."""
        data = dict(validated_data)
        store = get_record_or_404(
            Store.objects, data.pop("store_id"), message=STORE_NOT_FOUND
        )
        task = Task.objects.create(store=store, **data)
        return TaskService.base_query().get(pk=task.pk)

    @staticmethod
    def filter_status(queryset, values):
        """Used to filter the task by status"""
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
        """Used to list the available tasks."""
        params = query_params or {}
        manager = Task.deleted_objects if params.get("is_deleted") else Task.objects

        qs = TaskService.scoped_task(TaskService.base_query(manager), request_user)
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
        print(statuses)
        if statuses:
            qs = TaskService.filter_status(qs, statuses)

        return qs

    @staticmethod
    def get_task(request_user, pk):
        """Used to get the task by id."""
        qs = TaskService.scoped_task(TaskService.base_query(), request_user)
        return get_record_or_404(qs, pk, message=TASK_NOT_FOUND)

    @staticmethod
    def update_task(pk, validated_data):
        """Used to update the task by id."""
        task = get_record_or_404(Task.objects, pk, message=TASK_NOT_FOUND)
        data = dict(validated_data)

        if "store_id" in data:
            task.store = get_record_or_404(
                Store.objects, data.pop("store_id"), message=STORE_NOT_FOUND
            )
        for attr, value in data.items():
            setattr(task, attr, value)
        task.save()
        return TaskService.base_query().get(pk=task.pk)

    @staticmethod
    def delete_task(pk):
        """Used to soft-delete the task by id."""
        task = get_record_or_404(Task.objects, pk, message=TASK_NOT_FOUND)
        task.soft_delete()

    @staticmethod
    def restore_task(pk):
        """Used to restore the task by id."""
        task = get_record_or_404(Task.deleted_objects, pk, message=TASK_NOT_FOUND)
        task.restore()
        return TaskService.base_query().get(pk=task.pk)

    @staticmethod
    def get_assigned_task_or_403(user, task_id):
        """Fetch an active Task or raise PermissionDenied if non-admin is unassigned."""
        task = get_record_or_404(Task.objects, task_id, message=TASK_NOT_FOUND)
        if not UserService.is_admin(user):
            if not TaskAssignment.objects.filter(task=task, user=user).exists():
                raise PermissionDenied("You are not assigned to this task.")
        return task

    @staticmethod
    @transaction.atomic
    def assign_task(pk, validated_data):
        """Used to assign task to managers or supervisors."""
        task = get_record_or_404(Task.objects, pk, message=TASK_NOT_FOUND)

        manager_ids = set(validated_data.get("manager_ids", ""))
        supervisor_ids = set(validated_data.get("supervisor_ids", ""))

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
