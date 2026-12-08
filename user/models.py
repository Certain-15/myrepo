from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models.functions import Lower
from django.utils.translation import gettext as _
from user.managers import CustomUserManager
from base.models import BaseModel
from user.choices import RoleType
from base.strings import EMAIL_ALREADY_EXISTS



class CustomUser(AbstractUser, BaseModel):
    """A login account — Admin, Manager, or Supervisor per RAS-496. Extends
    Django's AbstractUser for the built-in auth/permissions machinery, with
    email as the login identifier instead of username."""

    username = None
    email = models.EmailField(
        unique=True,
        verbose_name=_("Email"),
        help_text=_("The user's email address — used to log in."),
    )
    first_name = models.CharField(
        max_length=50,
        null=True,
        blank=True,
        verbose_name=_("First Name"),
        help_text=_("The user's first name. Optional."),
    )
    last_name = models.CharField(
        max_length=50,
        null=True,
        blank=True,
        verbose_name=_("Last Name"),
        help_text=_("The user's last name. Optional."),
    )
    role = models.CharField(
        max_length=20,
        choices=RoleType.get_choices(),
        verbose_name=_("Role"),
        help_text=_(
            "Admin, Manager, or Supervisor — the only real dashboard roles."
        ),
    )

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []
    objects = CustomUserManager()

    def __str__(self):
        return self.email

    def save(self, *args, **kwargs):
        # Safety net for every path that reaches save() without going
        # through the manager (serializer create/update, the admin,
        # get_or_create) — stored emails are always lowercase.
        self.email = type(self).objects.normalize_email(self.email)
        super().save(*args, **kwargs)

    class Meta:
        ordering = ("-date_joined",)
        verbose_name = _("User")
        verbose_name_plural = _("Users")
        constraints = [
            # DB-level backstop for writes that skip save() (bulk_create,
            # .update()). unique=True stays on the field too — auth.E003
            # requires it for USERNAME_FIELD, and the exact index still
            # backs lookups now that stored emails are lowercase.
            models.UniqueConstraint(
                Lower("email"),
                name="unique_user_email_ci",
                violation_error_message=EMAIL_ALREADY_EXISTS,
            )
        ]


class Token(BaseModel):
    """DB-backed record of issued JWT access tokens, so logout can revoke one
    immediately rather than waiting for it to expire (see
    base.base_authentication.JWTCustomAuthentication)."""

    user = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name="tokens",
        verbose_name=_("User"),
        help_text=_("The user this access token was issued to."),
    )
    token = models.TextField(
        verbose_name=_("Token"),
        help_text=_("The raw JWT access token string."),
    )

    def __str__(self):
        return self.token[:4] + "*" * 20

    class Meta:
        ordering = ("-created_at",)
        verbose_name = _("Registered Token")
        verbose_name_plural = _("Registered Tokens")
