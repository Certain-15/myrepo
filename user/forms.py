from django.contrib.auth.forms import UserChangeForm, UserCreationForm
from user.models import CustomUser
from user.services import UserService
from django import forms


class EmailClashFormMixin:
    """Same case-insensitive, soft-deleted-aware check as the API
    serializers. Django's own model validation only sees active users, so
    without this a soft-deleted user's address passed the form and 500'd on
    the unique index."""

    def clean_email(self):
        email = CustomUser.objects.normalize_email(self.cleaned_data["email"])
        exclude_pk = None if self.instance._state.adding else self.instance.pk
        message = UserService.email_clash_message(email, exclude_pk=exclude_pk)
        if message:
            raise forms.ValidationError(message)
        return email


class CustomUserCreationForm(EmailClashFormMixin, UserCreationForm):
    """Form used to create new user."""

    class Meta(UserCreationForm.Meta):
        model = CustomUser
        fields = ("email", "role")


class CustomUserChangeForm(EmailClashFormMixin, UserChangeForm):
    """Form used to update user."""

    class Meta(UserChangeForm.Meta):
        model = CustomUser
        fields = "__all__"
