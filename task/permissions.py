from base.base_permissions import IsAdmin, IsAnyRole

TaskViewPermissions = (IsAnyRole,)
TaskWritePermissions = (IsAdmin,)
TaskAssignPermissions = (IsAdmin,)
