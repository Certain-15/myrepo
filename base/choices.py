from enum import Enum


class ChoiceEnum(Enum):
    @classmethod
    def get_value(cls, member):
        return cls[member].value[0]

    @classmethod
    def get_choices(cls):
        return tuple(x.value for x in cls)

    @classmethod
    def has_value(cls, value):
        return any(value == item.value[0] for item in cls)

    @classmethod
    def get_label(cls, key):
        for item in cls:
            if item.value[0] == key:
                return item.value[1]
        return ""



class RackStatus(ChoiceEnum):
    """A rack's status — set to done the moment a scan file is uploaded for it."""

    pending = ("pending", "Pending")
    done = ("done", "Done")
