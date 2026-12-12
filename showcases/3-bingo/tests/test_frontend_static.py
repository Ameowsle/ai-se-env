'''Tests for the mobile web front end (requirements REQ-9, REQ-17, REQ-25).'''

import re

import pytest

from app import main

INDEX = main.STATIC_DIR / 'index.html'


def _script_sources():
    if not main.STATIC_DIR.is_dir():
        return []
    return [
        (path.name, path.read_text(encoding='utf-8'))
        for path in sorted(main.STATIC_DIR.glob('*.js'))
    ]


SCRIPTS = _script_sources()

MARK_CALL = re.compile(r'/mark\b')
UNMARK_CALL = re.compile(r'/unmark\b')

# Ways a tap handler could wrongly drop a mark locally.
_LOCAL_REMOVALS = (
    re.compile(r'\.marks\s*\.\s*(?:delete|splice|pop|shift)\s*\('),
    re.compile(r'\.marks\s*=\s*[^;\n]*\.filter\s*\('),
    re.compile(r"classList\s*\.\s*toggle\s*\(\s*['\"][^'\"]*mark"),
)

_FUNCTION_PATTERNS = (
    r'(?:async\s+)?function\s+(?P<name>\w+)\s*\([^)]*\)\s*\{',
    r'(?:const|let|var)\s+(?P<name>\w+)\s*=\s*(?:async\s*)?function\s*\([^)]*\)\s*\{',
    r'(?:const|let|var)\s+(?P<name>\w+)\s*=\s*(?:async\s*)?\([^)]*\)\s*=>\s*\{',
)


@pytest.mark.skipif(not INDEX.is_file(), reason='frontend static files are not present')
def test_req_17_frontend_is_html_and_javascript_mobile_web_app():
    '''REQ-17: The front end shall be an HTML and JavaScript web app that runs in a mobile browser without installation and shows the 5x5 card without horizontal scrolling.'''
    html = INDEX.read_text(encoding='utf-8').lower()
    assert '<html' in html or '<!doctype html' in html
    assert '<script' in html
    assert 'viewport' in html


def test_req_17_static_web_assets_are_served_with_web_content_types():
    '''REQ-17/REQ-18: the service serves the HTML and JavaScript web app with browser content types.'''
    assert main.CONTENT_TYPES['.html'].startswith('text/html')
    assert 'javascript' in main.CONTENT_TYPES['.js']


def _block(source, open_brace):
    '''Return the brace-balanced block starting at ``open_brace``.'''
    depth = 0
    for index in range(open_brace, len(source)):
        character = source[index]
        if character == '{':
            depth += 1
        elif character == '}':
            depth -= 1
            if depth == 0:
                return source[open_brace:index + 1]
    return source[open_brace:]


def _functions(source):
    '''Map function name -> body for the usual JavaScript function shapes.'''
    bodies = {}
    for pattern in _FUNCTION_PATTERNS:
        for match in re.finditer(pattern, source):
            bodies.setdefault(match.group('name'), _block(source, match.end() - 1))
    return bodies


def _mark_code(source):
    '''The code that sends a mark request (function bodies, or whole statements as a fallback).'''
    bodies = [body for body in _functions(source).values() if MARK_CALL.search(body)]
    if bodies:
        return bodies
    return [statement for statement in re.split(r'[;\n]', source) if MARK_CALL.search(statement)]


@pytest.mark.skipif(not SCRIPTS, reason='frontend static files are not present')
def test_req_9_second_tap_on_a_marked_square_does_not_remove_the_mark():
    '''REQ-9: The front end shall display the player's own card on the phone and shall let the player mark a word by tapping its square. A tap on an already marked square shall leave that square marked: the front end shall never remove a mark as a side effect of tapping a marked square, and shall remove a mark only through the explicit unmark action defined in REQ-25.'''
    mark_code = []
    for name, source in SCRIPTS:
        mark_code.extend(_mark_code(source))
    assert mark_code, 'the front end never sends a mark request to the game service'
    for block in mark_code:
        assert not UNMARK_CALL.search(block), (
            'tapping a square must never send an unmark request; only the explicit '
            'unmark action may (REQ-25): %s' % block
        )
        for pattern in _LOCAL_REMOVALS:
            assert not pattern.search(block), (
                'tapping a marked square must not remove the mark locally: %s' % block
            )


@pytest.mark.skipif(not SCRIPTS, reason='frontend static files are not present')
def test_req_25_frontend_has_an_explicit_unmark_action():
    '''REQ-25: A player shall be able to remove a mark again as long as no bingo has been declared for that player; removal shall happen only through this explicit unmark action and never as a side effect of marking the same word again.'''
    assert any(UNMARK_CALL.search(source) for _, source in SCRIPTS), (
        'the front end has no explicit unmark action'
    )
