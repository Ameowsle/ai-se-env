# Implements: REQ-2, REQ-3, REQ-4, REQ-5, REQ-6, REQ-7, REQ-9, REQ-10, REQ-12, REQ-17, REQ-18, REQ-19, REQ-22, REQ-24, REQ-26, REQ-27, REQ-34, REQ-37, REQ-38, REQ-39, REQ-40, CLS-Housemate, CLS-Chore, CLS-Assignment, CLS-SkipRecord, CLS-SwapRecord
class Housemate:
    def __init__(self, name, active=True):
        self.name = name
        self.active = bool(active)

    def deactivate(self):
        self.active = False

    def reactivate(self):
        self.active = True


class Chore:
    def __init__(self, name, active=True):
        self.name = name
        self.active = bool(active)

    def deactivate(self):
        self.active = False

    def reactivate(self):
        self.active = True


class Assignment:
    def __init__(self, week_label, housemate_name, chore_name, active_set_version):
        self.week_label = week_label
        self.housemate_name = housemate_name
        self.chore_name = chore_name
        self.active_set_version = active_set_version

    def reassign(self, new_housemate_name):
        self.housemate_name = new_housemate_name


class SkipRecord:
    def __init__(self, week_label, housemate_name, chore_name):
        self.week_label = week_label
        self.housemate_name = housemate_name
        self.chore_name = chore_name

    def reassign(self, new_housemate_name):
        self.housemate_name = new_housemate_name


class SwapRecord:
    def __init__(self, week_label, housemate_a, housemate_b):
        self.week_label = week_label
        self.housemate_a = housemate_a
        self.housemate_b = housemate_b

    @classmethod
    def create(cls, week_label, housemate_a, housemate_b):
        return cls(week_label, housemate_a, housemate_b)
