from django.contrib.auth.models import UserManager
from user.choices import RoleType


class CustomUserManager(UserManager):
    @classmethod
    def normalize_email(cls, email):
        # The whole address, not just the domain (Django's default) —
        # Foo@X.com and foo@x.com are one account. Every write path (this
        # manager, CustomUser.save, AbstractUser.clean in the admin forms,
        # the serializers) normalizes through here.
        return (email or "").strip().lower()

    def get_by_natural_key(self, username):
        # ModelBackend (API login), the admin login and createsuperuser all
        # look the user up through this, so overriding it makes every one of
        # them case-insensitive.
        return self.get(email__iexact=self.normalize_email(username))

    def _create_user(self, email, password, **extra_fields):
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email=None, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email=None, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("role", RoleType.admin.value[0])
        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")
        return self.create_user(email, password, **extra_fields)

    def get_queryset(self):
        # Matches base.managers.SoftDeleteManager's convention — the
        # is_deleted flag, not deleted_at, is the source of truth (this was
        # left on the old deleted_at__isnull check when is_deleted was
        # introduced; fixed here so a soft-deleted user is actually excluded).
        return super().get_queryset().filter(is_deleted=False)
