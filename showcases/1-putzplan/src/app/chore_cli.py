# Implements: REQ-5, REQ-13, REQ-20, REQ-21, REQ-27, CLS-ChoreCli
'''Command line parsing, dispatch and plain text table rendering.'''

import sys

from .chore_service import ChoreService
from .errors import ChoreError


class ChoreCli:
    def __init__(self, service=None, stdout=None, stderr=None):
        self._service = service if service is not None else ChoreService()
        self._stdout = stdout if stdout is not None else sys.stdout
        self._stderr = stderr if stderr is not None else sys.stderr
        self._default_path = 'chores.json'

    def run(self, argv):
        arguments = list(argv) if argv is not None else []
        try:
            path_was_given = self._has_file_argument(arguments)
            data_path = self.resolve_data_path(arguments)
            command, params = self._parse(arguments)
        except ChoreError as error:
            self.print_error(str(error))
            return 1

        if path_was_given:
            self._service.set_data_path(data_path)
        try:
            rows = self._execute(command, params)
        except ChoreError as error:
            self.print_error(str(error))
            return 1

        self.print_table(rows)
        return 0

    @staticmethod
    def _has_file_argument(argv):
        for argument in argv:
            if argument == '--file':
                return True
            if isinstance(argument, str) and argument.startswith('--file='):
                return True
        return False

    def resolve_data_path(self, argv):
        '''Consume --file PATH / --file=PATH from argv and return the path.'''
        path = self._default_path
        index = 0
        while index < len(argv):
            argument = argv[index]
            if argument == '--file':
                if index + 1 >= len(argv):
                    raise ChoreError('--file requires a path')
                path = argv[index + 1]
                del argv[index:index + 2]
                continue
            if isinstance(argument, str) and argument.startswith('--file='):
                path = argument[len('--file='):]
                del argv[index]
                continue
            index += 1
        if not str(path).strip():
            raise ChoreError('--file requires a path')
        return path

    def print_table(self, rows):
        table = [['' if cell is None else str(cell) for cell in row] for row in rows or []]
        if not table:
            return
        width = max(len(row) for row in table)
        table = [row + [''] * (width - len(row)) for row in table]
        widths = [max(len(row[index]) for row in table) for index in range(width)]

        lines = []
        for position, row in enumerate(table):
            line = ' | '.join(cell.ljust(widths[index]) for index, cell in enumerate(row))
            lines.append(line.rstrip())
            if position == 0:
                lines.append('-+-'.join('-' * size for size in widths))
        print(chr(10).join(lines), file=self._stdout)

    def print_error(self, message):
        print('error: %s' % (message,), file=self._stderr)

    def _parse(self, arguments):
        if not arguments:
            raise ChoreError(
                'no command given (try: housemate add NAME, chore add NAME, assign, assignments, swap A B)'
            )
        head = arguments[0].lower()
        tail = arguments[1:]

        if head in ('housemate', 'chore'):
            if len(tail) != 2 or tail[0].lower() not in ('add', 'remove'):
                raise ChoreError('usage: %s add|remove NAME' % (head,))
            return '%s-%s' % (head, tail[0].lower()), {'name': tail[1]}

        if head == 'assign':
            reassign = False
            rest = []
            for item in tail:
                if item == '--reassign':
                    reassign = True
                else:
                    rest.append(item)
            if rest:
                raise ChoreError('usage: assign [--reassign]')
            return 'assign', {'reassign': reassign}

        if head == 'swap':
            if len(tail) != 2:
                raise ChoreError('usage: swap HOUSEMATE_A HOUSEMATE_B')
            return 'swap', {'housemate_a': tail[0], 'housemate_b': tail[1]}

        if head in ('assignments', 'hall-of-shame', 'history', 'fairness'):
            if tail:
                raise ChoreError('%s takes no arguments' % (head,))
            return head, {}

        if head in ('done', 'skip'):
            if len(tail) != 3:
                raise ChoreError('usage: %s HOUSEMATE CHORE ISO_WEEK' % (head,))
            return head, {'housemate': tail[0], 'chore': tail[1], 'iso_week': tail[2]}

        raise ChoreError('unknown command %r' % (arguments[0],))

    def _execute(self, command, params):
        if command == 'housemate-add':
            return self._service.add_housemate(params['name'])
        if command == 'housemate-remove':
            return self._service.remove_housemate(params['name'])
        if command == 'chore-add':
            return self._service.add_chore(params['name'])
        if command == 'chore-remove':
            return self._service.remove_chore(params['name'])
        if command == 'assign':
            return self._service.assign_current_week(params['reassign'])
        if command == 'assignments':
            return self._service.get_current_assignments()
        if command == 'swap':
            return self._service.swap_chores(params['housemate_a'], params['housemate_b'])
        if command == 'done':
            return self._service.mark_done(
                params['housemate'], params['chore'], params['iso_week']
            )
        if command == 'skip':
            return self._service.report_skip(
                params['housemate'], params['chore'], params['iso_week']
            )
        if command == 'hall-of-shame':
            return self._service.get_hall_of_shame()
        if command == 'history':
            return self._service.get_history()
        if command == 'fairness':
            return self._service.get_fairness_counts()
        raise ChoreError('unknown command %r' % (command,))
