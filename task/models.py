from django.db import models
from django.utils.translation import gettext as _
from base.models import BaseModel
from user.choices import RoleType
from company.models import Store


class Task(BaseModel):
    """One stock-count activity, scoped to a single Company (via
    store.company) and Store/Warehouse. No status field — not confirmed in
    the requirements doc; a task's progress is derived from its racks'
    status instead (see the scanning app)."""

    name = models.CharField(
        max_length=255,
        verbose_name=_("Name"),
        help_text=_("A short name identifying this stock-count task."),
    )
    scheduled_at = models.DateTimeField(
        verbose_name=_("Scheduled At"),
        help_text=_("Date/time this stock count is scheduled for."),
    )
    start_date_time = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name=_("Start Date/Time"),
        help_text=_("When counting actually started. Optional."),
    )
    end_date_time = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name=_("End Date/Time"),
        help_text=_("When counting actually finished. Optional."),
    )
    store = models.ForeignKey(
        Store,
        on_delete=models.CASCADE,
        related_name="tasks",
        verbose_name=_("Store"),
        help_text=_("The store/warehouse this task counts stock for."),
    )

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = _("Task")
        verbose_name_plural = _("Tasks")
        ordering = ("-created_at",)


class TaskAssignment(BaseModel):
    """A manager or supervisor assigned to a Task — a Task can have multiple
    of each (confirmed). Role is restricted to manager/supervisor at the
    serializer layer; Admin doesn't get "assigned", Admin already sees
    everything."""

    task = models.ForeignKey(
        Task,
        on_delete=models.CASCADE,
        related_name="assignments",
        verbose_name=_("Task"),
        help_text=_("The task this assignment grants access to."),
    )
    user = models.ForeignKey(
        "user.CustomUser",
        on_delete=models.CASCADE,
        related_name="task_assignments",
        verbose_name=_("User"),
        help_text=_("The manager or supervisor being assigned."),
    )
    role = models.CharField(
        max_length=20,
        choices=RoleType.get_choices(),
        verbose_name=_("Role"),
        help_text=_(
            "The role this user is assigned as on this task — manager or supervisor."
        ),
    )

    def __str__(self):
        # No FK traversal — see company.models.Store.__str__ for why.
        return f"{self.role} assignment on task {self.task_id}"

    class Meta:
        verbose_name = _("Task Assignment")
        verbose_name_plural = _("Task Assignments")
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=["task", "user"], name="unique_task_user_assignment"
            )
        ]
