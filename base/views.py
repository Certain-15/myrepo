from rest_framework.views import APIView


class CustomAPIView(APIView):
    """Base APIView for all endpoints."""


class ScopedAPIView(CustomAPIView):
    """Handle the separate permission classes."""

    view_permissions = ()
    write_permissions = ()

    def get_permissions(self):
        permission_classes = (
            self.view_permissions
            if self.request.method == "GET"
            else self.write_permissions
        )
        return [p() for p in permission_classes]
