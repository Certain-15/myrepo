from base.choices import ChoiceEnum

class RoleType(ChoiceEnum):
    """Confirmed roles per RAS-496 (docs/RAS-496/RAS-496-Requirements.docx, Section 3).

    Only Admin, Manager, and Supervisor are real login/dashboard roles — "scanning
    teammates" are people who physically scan but have no account of their own.
    """

    admin = ("admin", "Admin")
    manager = ("manager", "Manager")
    supervisor = ("supervisor", "Supervisor")