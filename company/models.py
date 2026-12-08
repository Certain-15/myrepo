from django.db import models
from django.utils.translation import gettext as _

from base.models import BaseModel
from base.strings import UNDEFINED_RACK_NO
# The reserved rack_no of a store's one "undefined location" — stock found
# with no rack (e.g. lying on the floor). Always stored in exactly this
# form: company.services.canonical_rack_no maps any-case "undefined" to it.



class Company(BaseModel):
    """A full manageable entity per RAS-496."""

    name = models.CharField(
        max_length=255,
        verbose_name=_("Name"),
        help_text=_("The company's name."),
    )
    address = models.CharField(
        max_length=255,
        blank=True,
        verbose_name=_("Address"),
        help_text=_("The company's address. Optional."),
    )
    code = models.CharField(
        max_length=50,
        blank=True,
        verbose_name=_("Code"),
        help_text=_("A short reference code for the company. Optional."),
    )

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = _("Company")
        verbose_name_plural = _("Companies")
        ordering = ("-created_at",)


class Store(BaseModel):
    """ "Store/Warehouse" per the requirements doc — one model, ticket uses
    the two words interchangeably. Every store has its own Book/Inventory
    and Valid Barcode Records files (see the inventory app)."""

    name = models.CharField(
        max_length=255,
        verbose_name=_("Name"),
        help_text=_("The store/warehouse's name."),
    )
    company = models.ForeignKey(
        Company,
        on_delete=models.CASCADE,
        related_name="stores",
        verbose_name=_("Company"),
        help_text=_("The company this store/warehouse belongs to."),
    )
    address = models.CharField(
        max_length=255,
        blank=True,
        verbose_name=_("Address"),
        help_text=_("The store/warehouse's address. Optional."),
    )
    code = models.CharField(
        max_length=50,
        blank=True,
        verbose_name=_("Code"),
        help_text=_("A short reference code for the store/warehouse. Optional."),
    )

    def __str__(self):
        # Deliberately doesn't touch self.company.name here — __str__ can be
        # called from contexts with no select_related (admin dropdowns, the
        # shell, logging), and every such call would be its own query.
        return self.name

    class Meta:
        verbose_name = _("Store")
        verbose_name_plural = _("Stores")
        ordering = ("-created_at",)


class Rack(BaseModel):
    """A rack/location/bin belonging to a Store — a fixed physical layout,
    predefined once per store and reused by every stock-count Task run
    against that store (a Task is never a FK on Rack; Company > Store > Rack
    is the only ownership chain, matching a store's real, stable floor
    plan). Managed (CRUD) the same way as Company/Store, instead of being
    silently auto-created the first time a scan file is uploaded.
    scanning.ScanUploadView requires this row to already exist for
    (store, rack_no) and rejects the upload otherwise. "Done"/"Pending"
    status and total-records are per (task, rack) — see
    scanning.views.RackListView — not stored here, since the same rack
    is "done" for one task's count and "pending" for the next.

    The one rack that IS created on demand is the store's reserved
    UNDEFINED_RACK_NO ("undefined location", e.g. items on the floor):
    company.services.get_or_create_undefined_rack makes it the first time a
    scan row arrives with a blank (or "undefined") Rack_No. A store has at
    most one — enforced in the database, case-insensitively, below — and a
    rack can't be renamed to or from it (RackSerializer.validate_rack_no)."""

    store = models.ForeignKey(
        Store,
        on_delete=models.CASCADE,
        related_name="racks",
        verbose_name=_("Store"),
        help_text=_("The store/warehouse this rack belongs to."),
    )
    rack_no = models.CharField(
        max_length=100,
        verbose_name=_("Rack Number"),
        help_text=_("The rack/location/bin code, e.g. 'Z1-R3A1'."),
    )
    area = models.CharField(
        max_length=255,
        blank=True,
        verbose_name=_("Area"),
        help_text=_("The rack's area/zone within the store. Optional."),
    )

    def __str__(self):
        return self.rack_no

    @property
    def is_undefined(self):
        return self.rack_no == UNDEFINED_RACK_NO

    class Meta:
        verbose_name = _("Rack")
        verbose_name_plural = _("Racks")
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=["store", "rack_no"], name="unique_store_rack"
            ),
            # unique_store_rack already stops a second exact "UNDEFINED";
            # this also stops a case variant ("undefined") written by a path
            # that skips canonical_rack_no (Django admin, the shell). Like
            # unique_store_rack it covers soft-deleted rows too.
            models.UniqueConstraint(
                fields=["store"],
                condition=models.Q(rack_no__iexact=UNDEFINED_RACK_NO),
                name="one_undefined_rack_per_store",
            ),
        ]
