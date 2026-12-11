# Implements: REQ-23, REQ-24, REQ-25, CLS-HallOfShameReport
class HallOfShameReport:
    def build(self, state):
        counts = {}
        names = {}
        for skip in state.skips:
            key = skip.housemate_name.casefold()
            counts[key] = counts.get(key, 0) + 1
            names.setdefault(key, skip.housemate_name)

        rows = [(names[key], counts[key]) for key in counts]
        rows.sort(key=lambda row: (-row[1], row[0].casefold(), row[0]))
        return rows

    def render(self, rows):
        string_rows = [(name, str(count)) for name, count in rows]
        return _format_table(("Housemate", "Skips"), string_rows)


def _format_table(headers, rows):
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
