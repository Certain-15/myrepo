from rest_framework.permissions import AllowAny

from base.permissions import IsAdmin, IsAnyRole

LoginPermissions = (AllowAny,)
UserViewPermissions = (IsAnyRole,)
UserWritePermissions = (IsAdmin,)
