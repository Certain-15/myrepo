from base.permissions import IsAdmin, IsAnyRole

CompanyViewPermissions = (IsAnyRole,)
CompanyWritePermissions = (IsAdmin,)
StoreViewPermissions = (IsAnyRole,)
StoreWritePermissions = (IsAdmin,)
RackViewPermissions = (IsAnyRole,)
RackWritePermissions = (IsAdmin,)
