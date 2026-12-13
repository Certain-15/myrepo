from base.permissions import IsAdmin, IsAnyRole

TaskViewPermissions = (IsAnyRole,)
TaskWritePermissions = (IsAdmin,)
TaskAssignPermissions = (IsAdmin,)
