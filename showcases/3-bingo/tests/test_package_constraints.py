'''Tests for the technology constraints (REQ-6, REQ-25).'''

import ast
import sys
from pathlib import Path

import pytest

import app

PACKAGE_DIR = Path(app.__file__).parent
FORBIDDEN_MARKERS = (
    'api.openai.com',
    'anthropic',
    'googleapis',
    'generativelanguage',
    'import requests',
    'import httpx',
    'import openai',
)


def test_req_6_no_external_or_llm_services_are_called():
    '''REQ-6: buzzwords never come from external, third-party or LLM services.'''
    offenders = []

    for path in sorted(PACKAGE_DIR.glob('*.py')):
        text = path.read_text(encoding='utf-8').lower()
        for marker in FORBIDDEN_MARKERS:
            if marker in text:
                offenders.append((path.name, marker))

    assert offenders == []


def test_req_25_package_uses_only_the_standard_library():
    '''REQ-25: the service is pure Python standard library, no third-party packages.'''
    stdlib = getattr(sys, 'stdlib_module_names', None)
    if stdlib is None:
        pytest.skip('sys.stdlib_module_names is not available')

    local_modules = {path.stem for path in PACKAGE_DIR.glob('*.py')} | {'app'}
    offenders = []

    for path in sorted(PACKAGE_DIR.glob('*.py')):
        tree = ast.parse(path.read_text(encoding='utf-8'))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [alias.name.split('.')[0] for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    continue
                names = [(node.module or '').split('.')[0]]
            else:
                continue

            for name in names:
                if not name:
                    continue
                if name not in stdlib and name not in local_modules:
                    offenders.append((path.name, name))

    assert offenders == []
