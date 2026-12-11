# Implements: REQ-1, REQ-15, REQ-27, REQ-28, REQ-31, REQ-32, REQ-35, REQ-38, CLS-FlatShareCLI
import sys

from .errors import FlatShareError
from .report import HallOfShameReport
from .store import StateStore
from .week_label import WeekLabel


class FlatShareCLI:
    _USAGE = (
        "usage: flatshare [--data-file PATH] COMMAND [ARGS]\n"
        "\n"
        "commands:\n"
        "  add-housemate NAME\n"
        "  remove-housemate NAME\n"
        "  add-chore NAME\n"
        "  remove-chore NAME\n"
        "  generate [YYYY-Www]\n"
        "  swap NAME NAME [YYYY-Www]\n"
        "  skip HOUSEMATE CHORE [YYYY-Www]\n"
        "  hall-of-shame\n"
    )

    def run(self, argv):
        try:
            args, data_path = self._parse_global_options(argv)
        except FlatShareError as exc:
            self._print_error(exc)
            return 1

        if not args:
            self._print_usage(sys.stderr)
            return 1
        if args[0] in ("-h", "--help", "help"):
            self._print_usage(sys.stdout)
            return 0

        command = args[0].lower().replace("_", "-")
        rest = args[1:]
        store = StateStore()

        try:
            state = store.load(data_path)
        except FlatShareError as exc:
            self._print_error(exc)
            return 1

        try:
            if command == "add-housemate":
                return self._add_housemate(state, store, data_path, rest)
            if command == "remove-housemate":
                return self._remove_housemate(state, store, data_path, rest)
            if command == "add-chore":
                return self._add_chore(state, store, data_path, rest)
            if command == "remove-chore":
                return self._remove_chore(state, store, data_path, rest)
            if command == "generate":
                return self._generate(state, store, data_path, rest)
            if command == "swap":
                return self._swap(state, store, data_path, rest)
            if command == "skip":
                return self._skip(state, store, data_path, rest)
            if command == "hall-of-shame":
                return self._hall_of_shame(state, rest)
            raise FlatShareError("unknown command: %s" % args[0])
        except FlatShareError as exc:
            self._print_error(exc)
            return 1

    def _add_housemate(self, state, store, data_path, args):
        if len(args) != 1:
            raise FlatShareError("usage: add-housemate NAME")
        housemate = state.add_housemate(args[0])
        store.save(data_path, state)
        print("Housemate added: %s" % housemate.name)
        return 0

    def _remove_housemate(self, state, store, data_path, args):
        if len(args) != 1:
            raise FlatShareError("usage: remove-housemate NAME")
        housemate = state.remove_housemate(args[0])
        store.save(data_path, state)
        print("Housemate removed: %s" % housemate.name)
        return 0

    def _add_chore(self, state, store, data_path, args):
        if len(args) != 1:
            raise FlatShareError("usage: add-chore NAME")
        chore = state.add_chore(args[0])
        store.save(data_path, state)
        print("Chore added: %s" % chore.name)
        return 0

    def _remove_chore(self, state, store, data_path, args):
        if len(args) != 1:
            raise FlatShareError("usage: remove-chore NAME")
        chore = state.remove_chore(args[0])
        store.save(data_path, state)
        print("Chore removed: %s" % chore.name)
        return 0

    def _generate(self, state, store, data_path, args):
        if len(args) > 1:
            raise FlatShareError("usage: generate [YYYY-Www]")

        if args:
            week = WeekLabel.parse(args[0])
        else:
            week = WeekLabel.current()
        week_text = week.as_string()

        existing = state.assignments_for(week_text)
        if existing:
            assignments = existing
        else:
            assignments = state.generate_assignments(week_text)
            store.save(data_path, state)

        print(self.render_assignments(assignments))
        return 0

    def _swap(self, state, store, data_path, args):
        if len(args) not in (2, 3):
            raise FlatShareError("usage: swap NAME NAME [YYYY-Www]")

        if len(args) == 3:
            week = WeekLabel.parse(args[2])
        else:
            week = WeekLabel.current()

        assignments = state.swap_chores(args[0], args[1], week.as_string())
        store.save(data_path, state)
        print(self.render_assignments(assignments))
        return 0

    def _skip(self, state, store, data_path, args):
        if len(args) not in (2, 3):
            raise FlatShareError("usage: skip HOUSEMATE CHORE [YYYY-Www]")

        if len(args) == 3:
            week = WeekLabel.parse(args[2])
        else:
            week = WeekLabel.current()

        record = state.record_skip(args[0], args[1], week.as_string())
        store.save(data_path, state)
        print(
            "Skip recorded: %s / %s / %s"
            % (record.housemate_name, record.chore_name, record.week_label)
        )
        return 0

    def _hall_of_shame(self, state, args):
        if args:
            raise FlatShareError("usage: hall-of-shame")
        report = HallOfShameReport()
        rows = report.build(state)
        print(report.render(rows))
        return 0

    def render_assignments(self, assignments):
        sorted_assignments = sorted(
            assignments,
            key=lambda assignment: (
                assignment.housemate_name.casefold(),
                assignment.housemate_name,
                assignment.chore_name.casefold(),
                assignment.chore_name,
            ),
        )
        rows = [
            (assignment.housemate_name, assignment.chore_name)
            for assignment in sorted_assignments
        ]
        return self._format_table(("Housemate", "Chore"), rows)

    def _render_assignments(self, assignments):
        return self.render_assignments(assignments)

    def _parse_global_options(self, argv):
        if argv is None:
            argv = []
        args = list(argv)
        remaining = []
        data_path = "flatshare.json"
        index = 0

        while index < len(args):
            arg = args[index]
            if arg in ("--data-file", "--data", "--file", "-f"):
                if index + 1 >= len(args):
                    raise FlatShareError("option %s requires a path" % arg)
                data_path = args[index + 1]
                if data_path == "":
                    raise FlatShareError("option %s requires a non-empty path" % arg)
                index += 2
            elif arg.startswith("--data-file="):
                data_path = arg.split("=", 1)[1]
                if data_path == "":
                    raise FlatShareError("option --data-file requires a non-empty path")
                index += 1
            elif arg.startswith("--data="):
                data_path = arg.split("=", 1)[1]
                if data_path == "":
                    raise FlatShareError("option --data requires a non-empty path")
                index += 1
            elif arg.startswith("--file="):
                data_path = arg.split("=", 1)[1]
                if data_path == "":
                    raise FlatShareError("option --file requires a non-empty path")
                index += 1
            else:
                remaining.append(arg)
                index += 1

        return remaining, data_path

    def _format_table(self, headers, rows):
        header_cells = [str(header) for header in headers]
        string_rows = [[str(cell) for cell in row] for row in rows]
        widths = []
        for column, header in enumerate(header_cells):
            width = len(header)
            for row in string_rows:
                if column < len(row):
                    width = max(width, len(row[column]))
            widths.append(width)

        lines = []
        lines.append(
            "  ".join(
                header_cells[index].ljust(widths[index])
                for index in range(len(header_cells))
            ).rstrip()
        )
        lines.append("  ".join("-" * width for width in widths))

        for row in string_rows:
            cells = []
            for index in range(len(header_cells)):
                value = row[index] if index < len(row) else ""
                cells.append(value.ljust(widths[index]))
            lines.append("  ".join(cells).rstrip())

        return "\n".join(lines)

    def _print_usage(self, stream):
        print(self._USAGE, file=stream)

    def _print_error(self, exc):
        print("Error: %s" % exc, file=sys.stderr)
