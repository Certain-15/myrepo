from rest_framework.permissions import BasePermission

from user.choices import RoleType


def _has_role(request, *roles):
    return bool(
        request.user and request.user.is_authenticated and request.user.role in roles
    )


class IsAdmin(BasePermission):
    def has_permission(self, request, view):
        return _has_role(request, RoleType.admin.value[0])


class IsManager(BasePermission):
    def has_permission(self, request, view):
        return _has_role(request, RoleType.manager.value[0])


class IsSupervisor(BasePermission):
    def has_permission(self, request, view):
        return _has_role(request, RoleType.supervisor.value[0])


class IsAdminOrManager(BasePermission):
    """Admin has full access to everything per the plan's flagged default —
    Manager owns the Book/Inventory and Valid Barcode Records uploads and the
    variance report."""

    def has_permission(self, request, view):
        return _has_role(request, RoleType.admin.value[0], RoleType.manager.value[0])


class IsAdminOrSupervisor(BasePermission):
    def has_permission(self, request, view):
        return _has_role(request, RoleType.admin.value[0], RoleType.supervisor.value[0])


class IsAnyRole(BasePermission):
    """Any authenticated Admin/Manager/Supervisor — used for the shared
    view-only endpoints (rack/status list) all three roles can see."""

    def has_permission(self, request, view):
        return _has_role(
            request,
            RoleType.admin.value[0],
            RoleType.manager.value[0],
            RoleType.supervisor.value[0],
        )
