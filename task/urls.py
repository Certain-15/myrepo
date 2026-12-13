from django.urls import path

from task.views import (
    TaskListCreateView,
    TaskDetailView,
    TaskRestoreView,
    TaskAssignView,
)

urlpatterns = [
    path("", TaskListCreateView.as_view(), name="task-list-create"),
    path("<str:pk>/", TaskDetailView.as_view(), name="task-detail"),
    path("<str:pk>/assign/", TaskAssignView.as_view(), name="task-assign"),
    path("<str:pk>/restore/", TaskRestoreView.as_view(), name="task-restore"),
]
