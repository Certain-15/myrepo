import uuid
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext as _
from base.managers import DeletedManager, GlobalManager, SoftDeleteManager


class BaseModel(models.Model):
    """Abstract base model shared by every model in this project — UUID
    primary key, timestamps, and soft delete."""

    id = models.UUIDField(
        default=uuid.uuid4,
        editable=False,
        primary_key=True,
        verbose_name=_("ID"),
        help_text=_("Unique identifier, generated automatically."),
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name=_("Created At"),
        help_text=_("When this record was created."),
    )
    modified_at = models.DateTimeField(
        auto_now=True,
        verbose_name=_("Modified At"),
        help_text=_("When this record was last modified."),
    )
    is_deleted = models.BooleanField(
        default=False,
        verbose_name=_("Is Deleted"),
        help_text=_(
            "Soft-delete flag — deleted records are excluded from the default manager."
        ),
    )
    deleted_at = models.DateTimeField(
        blank=True,
        null=True,
        verbose_name=_("Deleted At"),
        help_text=_("When this record was soft-deleted, if it has been."),
    )
    restored_at = models.DateTimeField(
        blank=True,
        null=True,
        verbose_name=_("Restored At"),
        help_text=_("When this record was last restored from a soft delete, if ever."),
    )

    objects = SoftDeleteManager()  # excludes soft-deleted rows
    deleted_objects = DeletedManager()  # only soft-deleted rows
    global_objects = GlobalManager()  # everything, deleted or not

    def soft_delete(self):
        self.is_deleted = True
        self.deleted_at = timezone.now()
        self.restored_at = None
        self.save(
            update_fields=["is_deleted", "deleted_at", "restored_at", "modified_at"]
        )

    def restore(self):
        """soft_delete() undone — the one place a single row is restored
        (POST .../restore/, the store's UNDEFINED rack coming back), so every
        path sets the same three fields. update_fields, so a restore never
        writes back whatever else this instance happens to hold."""
        self.is_deleted = False
        self.deleted_at = None
        self.restored_at = timezone.now()
        self.save(
            update_fields=["is_deleted", "deleted_at", "restored_at", "modified_at"]
        )

    class Meta:
        abstract = True
        ordering = ("-created_at",)
