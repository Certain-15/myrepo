from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve
from drf_yasg import openapi
from drf_yasg.views import get_schema_view
from rest_framework.permissions import AllowAny

admin.site.site_header = settings.SWAGGER_TITLE
admin.site.site_url = None

schema_view = get_schema_view(
    openapi.Info(
        title=settings.SWAGGER_TITLE,
        default_version="v1",
        description=settings.SWAGGER_DESCRIPTION,
    ),
    public=True,
    permission_classes=(AllowAny,),
    authentication_classes=(),
)

urlpatterns = [
    path("admin/", admin.site.urls),
    re_path(
        r"^swagger(?P<format>\.json|\.yaml)$",
        schema_view.without_ui(cache_timeout=0),
        name="schema-json",
    ),
    path(
        "swagger/",
        schema_view.with_ui("swagger", cache_timeout=0),
        name="schema-swagger-ui",
    ),
    path("redoc/", schema_view.with_ui("redoc", cache_timeout=0), name="schema-redoc"),
    path(
        "api/v1/",
        include(
            [
                path("user/", include("user.urls")),
                path("company/", include("company.urls")),
                path("task/", include("task.urls")),
                path("scanning/", include("scanning.urls")),
                path("inventory/", include("inventory.urls")),
            ]
        ),
    ),
]

if settings.DEBUG:
    urlpatterns += [
        re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}),
    ]
