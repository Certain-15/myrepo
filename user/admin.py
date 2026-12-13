from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from user.models import CustomUser, Token
from user.forms import CustomUserChangeForm, CustomUserCreationForm


@admin.register(CustomUser)
class CustomUserAdmin(DjangoUserAdmin):
    """Must subclass Django's own UserAdmin (with the email-based forms
    above), never plain ModelAdmin — UserAdmin is what actually runs a new
    password through set_password() so it's stored as a hash. A plain
    ModelAdmin renders `password` as an ordinary text field and saves
    whatever's typed there as literal text; login then compares that
    non-hash against Django's hasher and can never succeed, for any
    password — the exact bug an admin-panel-created account hit."""

    add_form = CustomUserCreationForm
    form = CustomUserChangeForm
    model = CustomUser
    ordering = ("email",)

    list_display = (
        "email",
        "role",
        "first_name",
        "last_name",
        "is_active",
        "date_joined",
    )
    list_filter = ("role", "is_active")
    search_fields = ("email", "first_name", "last_name")

    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Personal info", {"fields": ("first_name", "last_name", "role")}),
        (
            "Permissions",
            {
                "fields": (
                    "is_active",
                    "is_staff",
                    "is_superuser",
                    "groups",
                    "user_permissions",
                )
            },
        ),
        ("Important dates", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("email", "role", "password1", "password2"),
            },
        ),
    )


@admin.register(Token)
class TokenAdmin(admin.ModelAdmin):
    """Token model register in admin panel."""

    list_display = ("user", "created_at")
    search_fields = ("user__email",)
