# Implements: REQ-1, REQ-8, REQ-30, REQ-32, CLS-FlatShareCLI
import os
import sys


try:
    from .cli import FlatShareCLI
    from .errors import FlatShareError
    from .generator import AssignmentGenerator
    from .models import Assignment, Chore, Housemate, SkipRecord, SwapRecord
    from .report import HallOfShameReport
    from .state import FlatShareState
    from .store import StateStore
    from .week_label import WeekLabel
except ImportError:
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from app.cli import FlatShareCLI
    from app.errors import FlatShareError
    from app.generator import AssignmentGenerator
    from app.models import Assignment, Chore, Housemate, SkipRecord, SwapRecord
    from app.report import HallOfShameReport
    from app.state import FlatShareState
    from app.store import StateStore
    from app.week_label import WeekLabel


def main():
    return FlatShareCLI().run(sys.argv[1:])


if __name__ == "__main__":
    sys.exit(main())
