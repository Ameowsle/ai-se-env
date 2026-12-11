# Implements: REQ-11, REQ-12, REQ-13, REQ-21, REQ-22, REQ-23, REQ-27, CLS-StateStore, CLS-JsonStateStore
'''Persistence boundary: the interface plus the JSON file implementation.'''

import json
import os
import tempfile

from .chore_state import ChoreState
from .errors import ChoreError

_EMPTY_STATE = {'housemates': [], 'chores': [], 'assignments': [], 'swaps': []}


class StateStore:
    '''Storage abstraction (the test suite substitutes an in-memory store).'''

    def set_path(self, path):
        raise NotImplementedError

    def ensure_initialized(self):
        raise NotImplementedError

    def load(self):
        raise NotImplementedError

    def save(self, state):
        raise NotImplementedError


class JsonStateStore(StateStore):
    '''Stores the whole state as a single JSON document, written atomically.'''

    def __init__(self, path='chores.json'):
        self._path = str(path)

    def set_path(self, path):
        self._path = str(path)

    def ensure_initialized(self):
        target = os.path.abspath(self._path)
        directory = os.path.dirname(target)
        os.makedirs(directory, exist_ok=True)
        if not os.path.exists(target):
            self._write(dict(_EMPTY_STATE))

    def load(self):
        self.ensure_initialized()
        try:
            with open(self._path, 'r', encoding='utf-8') as handle:
                data = json.load(handle)
        except OSError as error:
            raise ChoreError('cannot read data file %r: %s' % (self._path, error)) from None
        except json.JSONDecodeError as error:
            raise ChoreError('data file %r is not valid JSON: %s' % (self._path, error)) from None
        if not isinstance(data, dict):
            raise ChoreError('data file %r must contain a JSON object' % (self._path,))
        return ChoreState.from_dict(data)

    def save(self, state):
        self._write(state.to_dict())

    def _write(self, data):
        target = os.path.abspath(self._path)
        directory = os.path.dirname(target)
        os.makedirs(directory, exist_ok=True)
        temporary = tempfile.NamedTemporaryFile(
            'w',
            encoding='utf-8',
            dir=directory,
            prefix='.chores-',
            suffix='.tmp',
            delete=False,
        )
        try:
            with temporary:
                json.dump(data, temporary, indent=2)
                temporary.write(chr(10))
            os.replace(temporary.name, target)
        except BaseException:
            try:
                os.unlink(temporary.name)
            except OSError:
                pass
            raise
