from django import forms
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.contrib.auth.forms import UserChangeForm, UserCreationForm

from user.models import CustomUser, Token
from user.services import email_clash_message


class EmailClashFormMixin:
    """Same case-insensitive, soft-deleted-aware check as the API
    serializers. Django's own model validation only sees active users, so
    without this a soft-deleted user's address passed the form and 500'd on
    the unique index."""

    def clean_email(self):
        email = CustomUser.objects.normalize_email(self.cleaned_data["email"])
        exclude_pk = None if self.instance._state.adding else self.instance.pk
        message = email_clash_message(email, exclude_pk=exclude_pk)
        if message:
            raise forms.ValidationError(message)
        return email


class CustomUserCreationForm(EmailClashFormMixin, UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = CustomUser
        fields = ("email", "role")


class CustomUserChangeForm(EmailClashFormMixin, UserChangeForm):
    class Meta(UserChangeForm.Meta):
        model = CustomUser
        fields = "__all__"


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
    list_display = ("user", "created_at")
    search_fields = ("user__email",)
