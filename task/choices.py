from base.choices import ChoiceEnum


class TaskStatus(ChoiceEnum):
    """Derived progress status of a Task based on its store's scanned racks."""

    not_started = ("not_started", "Not started")
    in_progress = ("in_progress", "In progress")
    completed = ("completed", "Completed")
