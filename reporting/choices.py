from base.choices import ChoiceEnum


class VarianceReportStatus(ChoiceEnum):
    pending = ("pending", "Pending")
    ready = ("ready", "Ready")
    failed = ("failed", "Failed")
