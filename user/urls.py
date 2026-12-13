from django.urls import path

from user.views import (
    LoginView,
    LogoutView,
    UserBulkDeleteView,
    UserBulkRestoreView,
    UserDetailView,
    UserListCreateView,
    UserRestoreView,
)

urlpatterns = [
    path("login/", LoginView.as_view(), name="user-login"),
    path("logout/", LogoutView.as_view(), name="user-logout"),
    path("bulk-restore/", UserBulkRestoreView.as_view(), name="user-bulk-restore"),
    path("bulk-delete/", UserBulkDeleteView.as_view(), name="user-bulk-delete"),
    path("", UserListCreateView.as_view(), name="user-list-create"),
    path("<str:pk>/", UserDetailView.as_view(), name="user-detail"),
    path("<str:pk>/restore/", UserRestoreView.as_view(), name="user-restore"),
]
