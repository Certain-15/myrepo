from base.choices import ChoiceEnum


class RoleType(ChoiceEnum):
    """
    Only Admin, Manager, and Supervisor are real login/dashboard roles — "scanning
    teammates" are people who physically scan but have no account of their own.
    """

    admin = ("admin", "Admin")
    manager = ("manager", "Manager")
    supervisor = ("supervisor", "Supervisor")
