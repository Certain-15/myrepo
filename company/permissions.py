from base.base_permissions import IsAdmin, IsAnyRole

CompanyViewPermissions = (IsAnyRole,)
CompanyWritePermissions = (IsAdmin,)
StoreViewPermissions = (IsAnyRole,)
StoreWritePermissions = (IsAdmin,)
RackViewPermissions = (IsAnyRole,)
RackWritePermissions = (IsAdmin,)
