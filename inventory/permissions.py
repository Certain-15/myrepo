from base.permissions import IsAdminOrManager, IsAnyRole

InventoryViewPermissions = (IsAnyRole,)
InventoryWritePermissions = (IsAdminOrManager,)
