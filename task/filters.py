import functools
import operator

import django_filters
from django.db.models import F, Q

from task.models import Task
from task.services import COMPLETED, IN_PROGRESS, NOT_STARTED, TASK_STATUS_CHOICES


class TaskFilter(django_filters.FilterSet):
    """?store=<id> as before, plus ?status= — repeatable, e.g.
    ?status=not_started&status=in_progress for every task that still has
    racks to scan. Needs racks_total/racks_done, so it only works on a
    queryset annotated by task.services.annotate_rack_progress."""

    status = django_filters.MultipleChoiceFilter(
        choices=TASK_STATUS_CHOICES, method="filter_status"
    )

    class Meta:
        model = Task
        fields = ("store", "status")

    def filter_status(self, queryset, name, values):
        rules = {
            NOT_STARTED: Q(racks_done=0),
            IN_PROGRESS: Q(racks_done__gt=0, racks_done__lt=F("racks_total")),
            COMPLETED: Q(racks_done__gt=0, racks_done__gte=F("racks_total")),
        }
        return queryset.filter(
            functools.reduce(operator.or_, (rules[value] for value in values))
        )
