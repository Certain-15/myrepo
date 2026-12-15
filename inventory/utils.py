from base.strings import ITEM_BARCODES_SHARED, RACK_CODES_NOT_IN_STORE
from base.upload_checks import RowProblems, listed
from company.models import UNDEFINED_RACK_NO, Rack


class UploadRowChecks:
    """Collects blocking RowProblems and non-blocking upload warnings in one pass."""

    def __init__(self, model, columns, identifier_fields):
        self.columns = columns
        self.problems = RowProblems(model, identifier_fields)
        self.rack_nos = set()
        self.item_by_barcode = {}
        self.shared_barcodes = {}

    def keep(self, row_number, record):
        return self.problems.check(record, row_number, self.columns)

    def note_rack(self, rack_no):
        if rack_no:
            self.rack_nos.add(rack_no)

    def note_item_barcodes(self, item_number, barcodes):
        for barcode in barcodes:
            if self.item_by_barcode.setdefault(barcode, item_number) != item_number:
                self.shared_barcodes[barcode] = None

    def warnings(self, task):
        warnings = []
        if self.shared_barcodes:
            warnings.append(
                ITEM_BARCODES_SHARED.format(
                    count=len(self.shared_barcodes),
                    listed=listed(self.shared_barcodes),
                )
            )
        codes = self.rack_nos - {UNDEFINED_RACK_NO}
        if codes:
            known = set(
                Rack.objects.filter(
                    store_id=task.store_id, rack_no__in=codes
                ).values_list("rack_no", flat=True)
            )
            unknown = sorted(codes - known)
            if unknown:
                warnings.append(
                    RACK_CODES_NOT_IN_STORE.format(
                        count=len(unknown), listed=listed(unknown)
                    )
                )
        return warnings
