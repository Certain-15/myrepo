from django.contrib import admin

from task.models import Task, TaskAssignment


class TaskAssignmentInline(admin.TabularInline):
    model = TaskAssignment
    extra = 0
    autocomplete_fields = ("user",)


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ("name", "store", "scheduled_at", "created_at")
    list_select_related = ("store", "store__company")
    list_filter = ("store",)
    search_fields = ("name",)
    inlines = (TaskAssignmentInline,)


@admin.register(TaskAssignment)
class TaskAssignmentAdmin(admin.ModelAdmin):
    list_display = ("task", "user", "role", "created_at")
    list_select_related = ("task", "user")
    list_filter = ("role",)
