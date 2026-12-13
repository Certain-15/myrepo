import csv
import io
from functools import reduce
from operator import or_

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from base.file_parsers import parse_tabular_file
from base.strings import (
    COMPANY_NOT_FOUND,
    DELETED_RACK_EXISTS,
    RACK_CODE_EXCEL_SHORTENED,
    RACK_DOWNLOAD_STORE_REQUIRED,
    RACK_NOT_FOUND,
    STORE_NOT_FOUND,
    UNDEFINED_RACK_NO_RESERVED,
)
from base.upload_checks import excel_shortened
from base.utils import (
    CustomException,
    bulk_update_by_ids,
    clean_code,
    clean_str,
    get_object_or_404_drf,
)
from company.models import UNDEFINED_RACK_NO, Company, Rack, Store
from user.services import UserService

RACK_NO_COLUMN = "Rack No"
RACK_AREA_COLUMN = "Area"
RACK_FILE_HEADERS = (RACK_NO_COLUMN, RACK_AREA_COLUMN)
UNDEFINED_RACK_AREA = "Undefined location (e.g. floor)"


class CompanyService:
    """Business logic layer for Company, Store, and Rack operations."""

    # ---- Rack code rules ----

    @staticmethod
    def canonical_rack_no(value):
        rack_no = clean_code(value)
        return UNDEFINED_RACK_NO if rack_no.upper() == UNDEFINED_RACK_NO else rack_no

    @staticmethod
    def location_or_undefined(value):
        return CompanyService.canonical_rack_no(value) or UNDEFINED_RACK_NO

    @staticmethod
    def get_or_create_undefined_rack(store_id):
        racks = list(
            Rack.global_objects.filter(
                store_id=store_id, rack_no__iexact=UNDEFINED_RACK_NO
            )
        )
        rack = next(
            (r for r in racks if r.rack_no == UNDEFINED_RACK_NO),
            racks[0] if racks else None,
        )
        if rack is None:
            rack, _ = Rack.global_objects.get_or_create(
                store_id=store_id,
                rack_no=UNDEFINED_RACK_NO,
                defaults={"area": UNDEFINED_RACK_AREA},
            )
        if rack.is_deleted:
            rack.restore()
        return rack

    @staticmethod
    def deleted_rack_message(rack_no, rack_id):
        return DELETED_RACK_EXISTS.format(rack_no=rack_no, rack_id=rack_id)

    @staticmethod
    def build_racks_csv(rows):
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(RACK_FILE_HEADERS)
        writer.writerows(rows)
        return buffer.getvalue().encode("utf-8-sig")

    # ---- Scoping & shared helpers ----

    @staticmethod
    def _scoped_to_assignments(queryset, user, user_lookup):
        if not user.is_authenticated or UserService.is_admin(user):
            return queryset
        return queryset.filter(**{user_lookup: user}).distinct()

    @staticmethod
    def _apply_search(queryset, search, search_fields):
        if not search or not search_fields:
            return queryset
        query = reduce(or_, (Q(**{f"{field}__icontains": search}) for field in search_fields))
        return queryset.filter(query)

    # ---- Company ----

    @staticmethod
    def list_companies(request_user, query_params=None):
        params = query_params or {}
        manager = Company.deleted_objects if params.get("is_deleted") else Company.objects
        qs = CompanyService._scoped_to_assignments(
            manager.all(), request_user, "stores__tasks__assignments__user"
        )
        return CompanyService._apply_search(
            qs, params.get("search"), ("name", "code", "address")
        )

    @staticmethod
    def get_company(request_user, pk):
        qs = CompanyService._scoped_to_assignments(
            Company.objects.all(), request_user, "stores__tasks__assignments__user"
        )
        return get_object_or_404_drf(qs, pk, message=COMPANY_NOT_FOUND)

    @staticmethod
    def create_company(validated_data):
        return Company.objects.create(**validated_data)

    @staticmethod
    def update_company(pk, validated_data):
        company = get_object_or_404_drf(Company.objects, pk, message=COMPANY_NOT_FOUND)
        for attr, value in validated_data.items():
            setattr(company, attr, value)
        company.save()
        return company

    @staticmethod
    def delete_company(pk):
        company = get_object_or_404_drf(Company.objects, pk, message=COMPANY_NOT_FOUND)
        company.soft_delete()

    @staticmethod
    def restore_company(pk):
        company = get_object_or_404_drf(
            Company.deleted_objects, pk, message=COMPANY_NOT_FOUND
        )
        company.restore()
        return company

    @staticmethod
    @transaction.atomic
    def bulk_delete_companies(ids):
        return bulk_update_by_ids(
            ids,
            Company.objects,
            is_deleted=True,
            deleted_at=timezone.now(),
            restored_at=None,
        )

    @staticmethod
    @transaction.atomic
    def bulk_restore_companies(ids):
        return bulk_update_by_ids(
            ids,
            Company.deleted_objects,
            is_deleted=False,
            deleted_at=None,
            restored_at=timezone.now(),
        )

    # ---- Store ----

    @staticmethod
    def list_stores(request_user, query_params=None):
        params = query_params or {}
        manager = Store.deleted_objects if params.get("is_deleted") else Store.objects
        qs = CompanyService._scoped_to_assignments(
            manager.select_related("company"),
            request_user,
            "tasks__assignments__user",
        )
        if params.get("company"):
            qs = qs.filter(company_id=params["company"])
        return CompanyService._apply_search(
            qs, params.get("search"), ("name", "code", "address", "company__name")
        )

    @staticmethod
    def get_store(request_user, pk):
        qs = CompanyService._scoped_to_assignments(
            Store.objects.select_related("company"),
            request_user,
            "tasks__assignments__user",
        )
        return get_object_or_404_drf(qs, pk, message=STORE_NOT_FOUND)

    @staticmethod
    def create_store(validated_data):
        data = dict(validated_data)
        company = get_object_or_404_drf(
            Company.objects, data.pop("company_id"), message=COMPANY_NOT_FOUND
        )
        store = Store.objects.create(company=company, **data)
        return Store.objects.select_related("company").get(pk=store.pk)

    @staticmethod
    def update_store(pk, validated_data):
        store = get_object_or_404_drf(
            Store.objects.select_related("company"), pk, message=STORE_NOT_FOUND
        )
        data = dict(validated_data)
        if "company_id" in data:
            store.company = get_object_or_404_drf(
                Company.objects, data.pop("company_id"), message=COMPANY_NOT_FOUND
            )
        for attr, value in data.items():
            setattr(store, attr, value)
        store.save()
        return store

    @staticmethod
    def delete_store(pk):
        store = get_object_or_404_drf(Store.objects, pk, message=STORE_NOT_FOUND)
        store.soft_delete()

    @staticmethod
    def restore_store(pk):
        store = get_object_or_404_drf(
            Store.deleted_objects.select_related("company"), pk, message=STORE_NOT_FOUND
        )
        store.restore()
        return store

    @staticmethod
    @transaction.atomic
    def bulk_delete_stores(ids):
        return bulk_update_by_ids(
            ids,
            Store.objects,
            is_deleted=True,
            deleted_at=timezone.now(),
            restored_at=None,
        )

    @staticmethod
    @transaction.atomic
    def bulk_restore_stores(ids):
        return bulk_update_by_ids(
            ids,
            Store.deleted_objects,
            is_deleted=False,
            deleted_at=None,
            restored_at=timezone.now(),
        )

    # ---- Rack ----

    @staticmethod
    def list_racks(request_user, query_params=None):
        params = query_params or {}
        manager = Rack.deleted_objects if params.get("is_deleted") else Rack.objects
        qs = CompanyService._scoped_to_assignments(
            manager.select_related("store"),
            request_user,
            "store__tasks__assignments__user",
        )
        if params.get("store"):
            qs = qs.filter(store_id=params["store"])
        return CompanyService._apply_search(
            qs, params.get("search"), ("rack_no", "area", "store__name")
        )

    @staticmethod
    def get_rack(request_user, pk):
        qs = CompanyService._scoped_to_assignments(
            Rack.objects.select_related("store"),
            request_user,
            "store__tasks__assignments__user",
        )
        return get_object_or_404_drf(qs, pk, message=RACK_NOT_FOUND)

    @staticmethod
    def delete_rack(pk):
        rack = get_object_or_404_drf(Rack.objects, pk, message=RACK_NOT_FOUND)
        rack.soft_delete()

    @staticmethod
    def restore_rack(pk):
        rack = get_object_or_404_drf(
            Rack.deleted_objects.select_related("store"), pk, message=RACK_NOT_FOUND
        )
        rack.restore()
        return rack

    @staticmethod
    @transaction.atomic
    def bulk_delete_racks(ids):
        return bulk_update_by_ids(
            ids,
            Rack.objects,
            is_deleted=True,
            deleted_at=timezone.now(),
            restored_at=None,
        )

    @staticmethod
    @transaction.atomic
    def bulk_restore_racks(ids):
        return bulk_update_by_ids(
            ids,
            Rack.deleted_objects,
            is_deleted=False,
            deleted_at=None,
            restored_at=timezone.now(),
        )

    # ---- Rack CRUD & validation ----

    @staticmethod
    def _validate_rack_data(store, rack_no, instance=None):
        rack_no = CompanyService.canonical_rack_no(rack_no)
        if instance is not None and instance.is_undefined != (
            rack_no == UNDEFINED_RACK_NO
        ):
            raise ValidationError(
                {
                    "rack_no": UNDEFINED_RACK_NO_RESERVED.format(
                        undefined_rack_no=UNDEFINED_RACK_NO
                    )
                }
            )

        deleted = Rack.deleted_objects.filter(store=store, rack_no=rack_no)
        active = Rack.objects.filter(store=store, rack_no=rack_no)
        if instance is not None:
            deleted = deleted.exclude(pk=instance.pk)
            active = active.exclude(pk=instance.pk)

        deleted_id = deleted.values_list("id", flat=True).first()
        if deleted_id:
            raise ValidationError(
                {"rack_no": CompanyService.deleted_rack_message(rack_no, deleted_id)}
            )
        if active.exists():
            raise ValidationError(
                {"rack_no": f"Rack '{rack_no}' already exists for this store."}
            )
        return rack_no

    @staticmethod
    def create_rack(validated_data):
        data = dict(validated_data)
        store = get_object_or_404_drf(
            Store.objects, data.pop("store_id"), message=STORE_NOT_FOUND
        )
        data["rack_no"] = CompanyService._validate_rack_data(store, data["rack_no"])
        rack = Rack.objects.create(store=store, **data)
        return Rack.objects.select_related("store").get(pk=rack.pk)

    @staticmethod
    def update_rack(pk, validated_data):
        rack = get_object_or_404_drf(
            Rack.objects.select_related("store"), pk, message=RACK_NOT_FOUND
        )
        data = dict(validated_data)
        store = (
            get_object_or_404_drf(
                Store.objects, data.pop("store_id"), message=STORE_NOT_FOUND
            )
            if "store_id" in data
            else rack.store
        )
        store_changed = store.pk != rack.store_id
        rack.store = store
        if "rack_no" in data or store_changed:
            rack_no = data.get("rack_no", rack.rack_no)
            data["rack_no"] = CompanyService._validate_rack_data(
                store, rack_no, instance=rack
            )

        for attr, value in data.items():
            setattr(rack, attr, value)
        rack.save()
        return rack

    # ---- Bulk CSV/XLSX imports & rack download ----

    @staticmethod
    def bulk_create_companies(parsed_rows):
        to_create = []
        skipped = []
        for i, row in enumerate(parsed_rows, start=1):
            name = clean_str(row.get("Name"))
            if not name:
                skipped.append({"row": i, "reason": "Missing required field 'Name'."})
                continue
            to_create.append(
                Company(
                    name=name,
                    address=clean_str(row.get("Address")),
                    code=clean_str(row.get("Code")),
                )
            )
        Company.objects.bulk_create(to_create)
        return to_create, skipped

    @staticmethod
    def bulk_create_stores(parsed_rows, company_id):
        to_create = []
        skipped = []
        for i, row in enumerate(parsed_rows, start=1):
            name = clean_str(row.get("Name"))
            if not name:
                skipped.append({"row": i, "reason": "Missing required field 'Name'."})
                continue
            to_create.append(
                Store(
                    name=name,
                    company_id=company_id,
                    address=clean_str(row.get("Address")),
                    code=clean_str(row.get("Code")),
                )
            )
        Store.objects.bulk_create(to_create)
        return to_create, skipped

    @staticmethod
    def bulk_create_racks(parsed_rows, store_id):
        existing_rack_nos = set()
        deleted_racks = {}
        for rack in Rack.global_objects.filter(store_id=store_id).only(
            "id", "rack_no", "area", "is_deleted"
        ):
            if rack.is_deleted:
                deleted_racks[rack.rack_no] = rack
            else:
                existing_rack_nos.add(rack.rack_no)

        racks = []
        to_create = []
        to_restore = []
        skipped = []
        seen_in_file = set()
        for i, row in enumerate(parsed_rows, start=1):
            rack_no = CompanyService.canonical_rack_no(row.get(RACK_NO_COLUMN))
            if not rack_no:
                skipped.append(
                    {"row": i, "reason": f"Missing required field '{RACK_NO_COLUMN}'."}
                )
                continue
            if excel_shortened(rack_no):
                skipped.append(
                    {
                        "row": i,
                        "reason": RACK_CODE_EXCEL_SHORTENED.format(rack_no=rack_no),
                    }
                )
                continue
            if rack_no in deleted_racks and rack_no not in seen_in_file:
                seen_in_file.add(rack_no)
                rack = deleted_racks[rack_no]
                area = clean_str(row.get(RACK_AREA_COLUMN))
                if area:
                    rack.area = area
                to_restore.append(rack)
                racks.append(rack)
                continue
            if rack_no in existing_rack_nos or rack_no in seen_in_file:
                skipped.append(
                    {
                        "row": i,
                        "reason": f"Rack '{rack_no}' already exists for store {store_id}.",
                    }
                )
                continue
            seen_in_file.add(rack_no)
            rack = Rack(
                store_id=store_id,
                rack_no=rack_no,
                area=clean_str(row.get(RACK_AREA_COLUMN)),
            )
            to_create.append(rack)
            racks.append(rack)

        Rack.objects.bulk_create(to_create)
        if to_restore:
            now = timezone.now()
            for rack in to_restore:
                rack.is_deleted = False
                rack.deleted_at = None
                rack.restored_at = now
                rack.modified_at = now
            Rack.global_objects.bulk_update(
                to_restore,
                ["is_deleted", "deleted_at", "restored_at", "modified_at", "area"],
            )
        return racks, skipped, len(to_restore)

    @staticmethod
    @transaction.atomic
    def bulk_upload_companies(uploaded_file):
        parsed_rows = parse_tabular_file(uploaded_file)
        return CompanyService.bulk_create_companies(parsed_rows)

    @staticmethod
    @transaction.atomic
    def bulk_upload_stores(uploaded_file, company_id):
        get_object_or_404_drf(Company.objects, company_id, message=COMPANY_NOT_FOUND)
        parsed_rows = parse_tabular_file(uploaded_file)
        created, skipped = CompanyService.bulk_create_stores(
            parsed_rows, company_id=company_id
        )
        created = list(
            Store.objects.select_related("company").filter(id__in=[s.id for s in created])
        )
        return created, skipped

    @staticmethod
    @transaction.atomic
    def bulk_upload_racks(uploaded_file, store_id):
        get_object_or_404_drf(Store.objects, store_id, message=STORE_NOT_FOUND)
        parsed_rows = parse_tabular_file(uploaded_file)
        racks, skipped, restored = CompanyService.bulk_create_racks(
            parsed_rows, store_id=store_id
        )
        created = list(
            Rack.objects.select_related("store").filter(id__in=[r.id for r in racks])
        )
        return created, skipped, restored

    @staticmethod
    def get_racks_download_data(request_user, query_params=None):
        params = dict(query_params or {})
        store_id = str(params.get("store") or "").strip()
        if not store_id:
            raise CustomException(RACK_DOWNLOAD_STORE_REQUIRED)

        store = CompanyService.get_store(request_user, store_id)
        params["store"] = store.pk
        racks = CompanyService.list_racks(request_user, params)
        rows = racks.order_by("rack_no").values_list("rack_no", "area")
        return store, rows


# Backward-compatible module-level aliases for other apps.
canonical_rack_no = CompanyService.canonical_rack_no
location_or_undefined = CompanyService.location_or_undefined
get_or_create_undefined_rack = CompanyService.get_or_create_undefined_rack
deleted_rack_message = CompanyService.deleted_rack_message
build_racks_csv = CompanyService.build_racks_csv
bulk_create_companies = CompanyService.bulk_create_companies
bulk_create_stores = CompanyService.bulk_create_stores
bulk_create_racks = CompanyService.bulk_create_racks
