UNDEFINED_RACK_NO = "UNDEFINED"
EMAIL_ALREADY_EXISTS = (
    "A user with this email already exists (emails are not case-sensitive)."
)

NOT_STARTED = "not_started"
IN_PROGRESS = "in_progress"
COMPLETED = "completed"

CREATE_SUCCESS = "Created successfully."
UPDATE_SUCCESS = "Updated successfully."
DELETE_SUCCESS = "Deleted successfully."
RESTORE_SUCCESS = "Restored successfully."
USER_NOT_FOUND = "User not found."
COMPANY_NOT_FOUND = "Company not found."
STORE_NOT_FOUND = "Store not found."
RACK_NOT_FOUND = "Rack not found."
TASK_NOT_FOUND = "Task not found."
SCAN_UPLOAD_NOT_FOUND = "Scan upload not found."

AUTHENTICATION_FAILED = "Authentication failed. Please log in again."
INVALID_CREDENTIALS = "Invalid email or password."
LOGIN_SUCCESS = "Logged in successfully."
LOGOUT_SUCCESS = "Logged out successfully."

EMAIL_ALREADY_EXISTS = (
    "A user with this email already exists (emails are not case-sensitive)."
)
EMAIL_BELONGS_TO_DELETED_USER = "A deleted user already has this email - restore that user instead of creating a new one."

FILE_UPLOAD_LIMIT = "File exceeds the maximum allowed upload size (50 MB)."
UNSUPPORTED_FILE_TYPE = "Unsupported file type. Upload a .csv or .xlsx file."

# ---- downloading a stored file (base.file_downloads) ----
# The upload/report row is still there but its file is gone from media
# storage (e.g. a volume that was reset) — it used to be a 500.
STORED_FILE_MISSING = (
    "This file is no longer stored on the server, so it can't be downloaded. "
    "Upload it again — or, for a report, generate it again."
)
# ?file_format=csv on a workbook whose sheets are different tables
MULTI_TABLE_NOT_CSV = (
    "This report has sheets with different columns, so it can't be one CSV "
    "file. Download it as Excel (file_format=xlsx) or PDF (file_format=pdf)."
)

# ---- reading an uploaded .csv/.xlsx (base.file_parsers, base.upload_checks) ----
# Excel's plain "CSV (Comma delimited)" is saved in the PC's legacy code page
# (Windows-1252 and friends), not UTF-8.
CSV_NOT_UTF8 = (
    "This .csv file isn't saved as UTF-8 text, so it can't be read. In Excel, "
    'use Save As and pick "CSV UTF-8 (Comma delimited)", or upload the file '
    "as .xlsx instead."
)
# not a real .xlsx (a renamed .xls/.csv), damaged, or password-protected
XLSX_UNREADABLE = (
    "This .xlsx file can't be read — it may be damaged, password-protected or "
    "not really an Excel workbook. Open it in Excel, save it again as .xlsx "
    '(or as "CSV UTF-8"), and upload that instead.'
)
# {columns}: "'Item Number'", "'Item Number' and 'Reco'"
NO_DATA_ROWS = (
    "Nothing was uploaded: no row of the file has {columns} filled in. Check "
    "that it's the right file and that its rows are under the header row."
)
# {columns}: "'Item Number'", "'Item Number' or 'Reco'"
MISSING_REQUIRED_COLUMNS = (
    "Nothing was uploaded: the file has no {columns} column. Check its header "
    "row against the sample file (GET /samples/download/)."
)
# {listed}: ROW_PROBLEM entries joined with "; "; then "." or ROW_PROBLEMS_MORE
ROW_PROBLEMS = (
    "Nothing was uploaded: {count} value(s) can't be stored — correct them and "
    "upload again: {listed}"
)
ROW_PROBLEMS_MORE = "; and {more} more."
ROW_PROBLEM = "row {row} {column} ({problem}): '{value}'"
ROW_PROBLEM_SHEET = "sheet '{sheet}' "
VALUE_TOO_LONG = "max {max_length} characters"
NUMBER_TOO_LARGE = "max {digits} digits before the decimal point"
NOT_A_FINITE_NUMBER = "not a finite number"
# a code Excel showed (and then saved) as 8.90527E+12: its real digits are
# gone from the file, so it would match nothing
EXCEL_SHORTENED_CODE = (
    "Excel turned this code into a rounded number — format the column as Text "
    "in Excel, type the codes again and save"
)
# a list of values cut short: "A, B, C and 5 more"
LISTED_AND_MORE = "{shown} and {more} more"

# ---- Book Stock / Valid Barcode Records uploads (inventory) ----
UPLOAD_SUCCESS = "Uploaded successfully."
ITEM_BARCODES_SHARED = (
    "{count} Item barcode(s) are listed under more than one Item Number — the "
    "first row in the file is used: {listed}."
)
RACK_CODES_NOT_IN_STORE = (
    "{count} Bin/Location/Rack code(s) aren't racks of this task's store: {listed}."
)

# ---- scan uploads (scanning) ----
NO_BARCODE_ROWS = "No rows with a Barcode were found in the file."
SCAN_RACK_NOT_DEFINED = (
    "Rack '{rack_no}' is not defined for this task's store. Add it under "
    "company/racks/ first, or leave Rack_No blank (or use '{undefined_rack_no}') "
    "for items with no rack."
)

# ---- companies, stores and racks (company) ----
RACK_DOWNLOAD_STORE_REQUIRED = (
    "store is required — the id of the store whose racks to download."
)
UNDEFINED_RACK_NO_RESERVED = (
    "'{undefined_rack_no}' is reserved for the store's undefined location "
    "(items with no rack, e.g. on the floor) — a rack can't be renamed to or "
    "from it."
)
DELETED_RACK_EXISTS = (
    "Rack '{rack_no}' already exists in this store but is deleted — restore it "
    "(POST /company/racks/{rack_id}/restore/) instead."
)
RACKS_UPLOADED = "{created} created, {skipped} skipped."
# appended to RACKS_UPLOADED when some of the "created" racks were deleted ones
RACKS_RESTORED = "{restored} of them were deleted racks and have been restored."
RACK_CODE_EXCEL_SHORTENED = "Rack '{rack_no}': " + EXCEL_SHORTENED_CODE + "."

# ---- reconcile uploads (reporting) ----
RECONCILE_ROWS_SAVED = "{saved} reconciled row(s) saved."
# {columns}: "'Item Number' and 'Reco'"; {names}: "'Summary', 'Notes'"
RECONCILE_SHEETS_SKIPPED = (
    "{count} sheet(s) without {columns} columns skipped: {names}."
)
# {missing}: RECONCILE_SHEET_MISSING_COLUMNS entries joined with "; "
RECONCILE_NO_USABLE_SHEET = (
    "Nothing was uploaded: no sheet of the file has both {columns} columns — "
    "{missing}."
)
RECONCILE_SHEET_MISSING_COLUMNS = "sheet '{sheet}' has no {columns} column"
