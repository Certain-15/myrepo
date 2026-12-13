from base.permissions import IsAdminOrSupervisor, IsAnyRole

RackViewPermissions = (IsAnyRole,)
# Looking at a task's scan data (the listing, its duplicates, an upload's
# original file) and uploading a scan file are open to every role;
# assignment is still checked by get_assigned_task_or_403. Uploading was
# Admin/Supervisor only until the team asked for Managers to upload scan
# files too.
ScanUploadViewPermissions = (IsAnyRole,)
# Changing what's already uploaded — merge, discard — stays with
# Admin/Supervisor.
ScanUploadWritePermissions = (IsAdminOrSupervisor,)
