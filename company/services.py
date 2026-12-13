from django.utils import timezone
from company.models import Company, Store, Rack
import io
import csv
from user.services import UserService
from rest_framework.exceptions import NotFound, ValidationError
from django.db.models import Q
from django.db import transaction
from base.utils import CustomException, clean_str, clean_code, get_record_or_404
from base.file_parsers import parse_tabular_file
from base.strings import (
    COMPANY_NOT_FOUND,
    STORE_NOT_FOUND,
    RACK_NOT_FOUND,
    UNDEFINED_RACK_NO,
    UNDEFINED_RACK_NO_RESERVED,
    DELETED_RACK_EXISTS,
    RACK_DOWNLOAD_STORE_REQUIRED,
)

RACK_NO_COLUMN = "Rack No"
RACK_AREA_COLUMN = "Area"
RACK_FILE_HEADERS = (RACK_NO_COLUMN, RACK_AREA_COLUMN)


class CompanyService:
    """Handle the business logic for the company module."""

    @staticmethod
    def create_company(data):
        """Used to create a new company."""
        return Company.objects.create(**data)

    @staticmethod
    def scope_assign(queryset, user, user_lookup):
        """Used to check the scope of the user."""
        if not user.is_authenticated or UserService.is_admin(user):
            return queryset
        return queryset.filter(**{user_lookup: user}).distinct()

    @staticmethod
    def get_company(request_user, pk):
        """Used to the company data by id."""
        qs = CompanyService.scope_assign(
            Company.objects.all(), request_user, "stores__tasks__assignments__user"
        )
        return get_record_or_404(qs, pk, message=COMPANY_NOT_FOUND)

    @staticmethod
    def update_company(pk, data):
        """Used to update the company by id."""
        company = get_record_or_404(Company.objects, pk, message=COMPANY_NOT_FOUND)
        for attr, value in data.items():
            setattr(company, attr, value)
        company.save()
        return company

    @staticmethod
    def delete_company(pk):
        """Used for soft-delete company record by id."""
        company = get_record_or_404(Company.objects, pk, message=COMPANY_NOT_FOUND)
        company.soft_delete()

    @staticmethod
    def apply_search(queryset, search, search_fields):
        """Used tp apply filters on the basis of search_fields."""
        if not search or not search_fields:
            return queryset
        query = Q()
        for field in search_fields:
            query |= Q(**{f"{field}__icontains": search})
        return queryset.filter(query)

    @staticmethod
    def list_companies(request_user, query_params=None):
        """Used to list all companies record."""
        params = query_params or {}
        manager = (
            Company.deleted_objects if params.get("is_deleted") else Company.objects
        )
        qs = CompanyService.scope_assign(
            manager.all(), request_user, "stores__tasks__assignments__user"
        )
        return CompanyService.apply_search(
            qs, params.get("search"), ("name", "code", "address")
        )

    @staticmethod
    def restore_company(pk):
        """Used to restore the company record by id."""
        company = get_record_or_404(
            Company.deleted_objects, pk, message=COMPANY_NOT_FOUND
        )
        company.restore()
        return company

    @staticmethod
    def bulk_update_ids(ids, manager, **fields):
        """Used for the bulk update by ids."""
        unique_ids = set(ids)
        queryset = manager.filter(pk__in=unique_ids)

        if queryset.count() != len(unique_ids):
            raise NotFound("Some IDs are invalid or dont's exist.")

        return queryset.update(modified_at=timezone.now(), **fields)

    @staticmethod
    @transaction.atomic
    def bulk_delete_companies(ids):
        """Used for the bulk soft-delete the companies."""
        return CompanyService.bulk_update_ids(
            ids,
            Company.objects,
            is_deleted=True,
            deleted_at=timezone.now(),
            restored_at=None,
        )

    @staticmethod
    @transaction.atomic
    def bulk_restore_companies(ids):
        """Used for the bulk-restore companies by ids."""
        return CompanyService.bulk_update_ids(
            ids,
            Company.deleted_objects,
            is_deleted=False,
            deleted_at=None,
            restored_at=timezone.now(),
        )

    @staticmethod
    def bulk_create_companies(parsed_rows):
        """No FK to resolve — one bulk_create covers the whole file."""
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
    def bulk_upload_companies(uploaded_files):
        """Used for the bulk create companies by upload file."""
        parsed_rows = parse_tabular_file(uploaded_files)
        return CompanyService.bulk_create_companies(parsed_rows)

    @staticmethod
    def get_store(request_user, pk):
        """Used to get the store information."""
        qs = CompanyService.scope_assign(
            Store.objects.select_related("company"),
            request_user,
            "tasks__assignments__user",
        )
        return get_record_or_404(qs, pk, message=STORE_NOT_FOUND)

    @staticmethod
    def create_store(data):
        """Used to create a new store."""
        data = dict(data)
        company = get_record_or_404(
            Company.objects, data.pop("company_id"), message=COMPANY_NOT_FOUND
        )

        store = Store.objects.create(company=company, **data)
        return Store.objects.select_related("company").get(pk=store.pk)

    @staticmethod
    def list_stores(request_user, query_params=None):
        """Used to list the stores."""
        params = query_params or {}
        manager = Store.deleted_objects if params.get("is_deleted") else Store.objects
        qs = CompanyService.scope_assign(
            manager.select_related("company"), request_user, "tasks__assignments__user"
        )

        if params.get("company"):
            qs = qs.filter(company_id=params["company"])

        return CompanyService.apply_search(
            qs, params.get("search"), ("name", "code", "address", "company__name")
        )

    @staticmethod
    def update_store(pk, validated_data):
        """Used for the update store records."""
        store = get_record_or_404(
            Store.objects.select_related("company"), pk, message=STORE_NOT_FOUND
        )
        data = dict(validated_data)

        if "company_id" in data:
            store.company = get_record_or_404(
                Company.objects, data.pop("company_id"), message=COMPANY_NOT_FOUND
            )
        for attr, value in data.items():
            setattr(store, attr, value)
        store.save()
        return store

    @staticmethod
    def delete_store(pk):
        """Used for soft-delete the store by id."""
        store = get_record_or_404(Store.objects, pk, message=STORE_NOT_FOUND)
        store.soft_delete()

    @staticmethod
    def canonical_rack_no(value):
        """Used to check the clean rack no."""
        rack_no = clean_code(value)
        return UNDEFINED_RACK_NO if rack_no.upper() == UNDEFINED_RACK_NO else rack_no

    @staticmethod
    def location_or_undefined(value):
        """Return canonical rack_no, falling back to UNDEFINED_RACK_NO when blank."""
        return CompanyService.canonical_rack_no(value) or UNDEFINED_RACK_NO

    @staticmethod
    def get_or_create_undefined_rack(store_id):
        """Return the store's UNDEFINED rack, creating or restoring it if needed."""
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
                defaults={"area": "Undefined location (e.g. floor)"},
            )
        if rack.is_deleted:
            rack.restore()
        return rack

    @staticmethod
    def deleted_rack_message(rack_no, rack_id):
        """Used to display the message for the deleted rack."""
        return DELETED_RACK_EXISTS.format(rack_no=rack_no, rack_id=rack_id)

    def validate_rack(store, rack_no, instance=None):
        """Used to check the rack record."""
        rack_no = CompanyService.canonical_rack_no(rack_no)
        if instance is not None and instance.is_undefined != (
            rack_no == UNDEFINED_RACK_NO
        ):
            raise ValidationError(
                UNDEFINED_RACK_NO_RESERVED.format(undefined_rack_no=UNDEFINED_RACK_NO)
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
            raise ValidationError({"rack_no": "Rack already exists for this store."})
        return rack_no

    @staticmethod
    def create_rack(data):
        """Used to create a new rack."""
        data = dict(data)
        store = get_record_or_404(
            Store.objects, data.pop("store_id"), message=STORE_NOT_FOUND
        )
        data["rack_no"] = CompanyService.validate_rack(store, data["rack_no"])
        rack = Rack.objects.create(store=store, **data)
        return Rack.objects.select_related("store").get(pk=rack.pk)

    @staticmethod
    def list_racks(request_user, query_params=None):
        """Used to list the available racks."""
        params = query_params or {}
        manager = Rack.deleted_objects if params.get("is_deleted") else Rack.objects
        qs = CompanyService.scope_assign(
            manager.select_related("store"),
            request_user,
            "store__tasks__assignments__user",
        )

        if params.get("store"):
            qs = qs.filter(store_id=params["store"])

        return CompanyService.apply_search(
            qs, params.get("search"), ("rack_no", "area", "store__name")
        )

    @staticmethod
    def get_rack(request_user, pk):
        """Used to get the rack record by id."""
        qs = CompanyService.scope_assign(
            Rack.objects.select_related("store"),
            request_user,
            "store__tasks__assignments__user",
        )
        return get_record_or_404(qs, pk, message=RACK_NOT_FOUND)

    @staticmethod
    def delete_rack(pk):
        """soft delete the rack by id."""
        rack = get_record_or_404(Rack.objects, pk, message=RACK_NOT_FOUND)
        rack.soft_delete()

    @staticmethod
    def update_rack(pk, validated_data):
        """Update the rack by id."""
        rack = get_record_or_404(
            Rack.objects.select_related("store"), pk, message=RACK_NOT_FOUND
        )
        data = dict(validated_data)
        if "store_id" in data:
            store = get_record_or_404(
                Store.objects, data.pop("store_id"), message=STORE_NOT_FOUND
            )
        else:
            store = rack.store

        store_changed = store.pk != rack.store_id
        rack.store = store

        if "rack_no" in data or store_changed:
            rack_no = data.get("rack_no", rack.rack_no)
            data["rack_no"] = CompanyService.validate_rack(
                store, rack_no, instance=rack
            )

        for attr, value in data.items():
            setattr(rack, attr, value)
        rack.save()
        return rack

    @staticmethod
    def build_racks_csv(rows):
        """`rows` of (rack_no, area) as the exact CSV bulk_create_racks reads
        back. utf-8-sig so Excel opens a non-ASCII area correctly;
        parse_tabular_file strips the BOM again on the way back in."""
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(RACK_FILE_HEADERS)
        writer.writerows(rows)
        return buffer.getvalue().encode("utf-8-sig")

    @staticmethod
    def get_racks_download(request_user, query_params=None):
        """Get the racks available records file."""
        params = dict(query_params or {})
        store_id = str(params.get("store") or "").strip()

        if not store_id:
            raise CustomException(RACK_DOWNLOAD_STORE_REQUIRED)

        store = CompanyService.get_store(request_user, store_id)
        params["store"] = store.pk
        racks = CompanyService.list_racks(request_user, params)
        rows = racks.order_by("rack_no").values_list("rack_no", "area")
        return store, rows
