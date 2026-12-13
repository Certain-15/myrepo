from rest_framework.permissions import AllowAny

from base.base_permissions import IsAdmin, IsAnyRole

LoginPermissions = (AllowAny,)
UserViewPermissions = (IsAnyRole,)
UserWritePermissions = (IsAdmin,)
