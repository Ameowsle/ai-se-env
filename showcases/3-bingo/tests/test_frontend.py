'''Tests for the web front end (REQ-12, REQ-18, REQ-20, REQ-21, REQ-29, REQ-30).'''

import re
from pathlib import Path

import pytest

import app

STATIC = Path(app.__file__).parent / 'static'
POLL = re.compile(r'setInterval\s*\([^;]*?,\s*(\d+)\s*\)')


def read_file(name):
    path = STATIC / name
    if not path.is_file():
        pytest.skip(f'front-end file {name} is not present')
    return path.read_text(encoding='utf-8')


def all_frontend_text():
    if not STATIC.is_dir():
        pytest.skip('front-end static directory is not present')
    texts = [
        path.read_text(encoding='utf-8')
        for path in sorted(STATIC.iterdir())
        if path.suffix in {'.html', '.js', '.css'}
    ]
    if not texts:
        pytest.skip('no front-end files found')
    return '\n'.join(texts)


def player_frontend_text():
    if not STATIC.is_dir():
        pytest.skip('front-end static directory is not present')
    texts = []
    for name in ('player.html', 'player.js'):
        path = STATIC / name
        if path.is_file():
            texts.append(path.read_text(encoding='utf-8'))
    if not texts:
        pytest.skip('player front end is not present')
    return '\n'.join(texts)


def test_req_20_player_view_runs_in_a_browser():
    '''REQ-20: the player view is HTML/JavaScript with join form, card and leaderboard.'''
    html = read_file('player.html')
    low = html.lower()
    combined = all_frontend_text().lower()

    assert '<script' in low or '.js' in low
    assert '<input' in low
    assert 'nickname' in low or 'nickname' in combined
    assert 'code' in low
    assert 'card' in combined
    assert 'leaderboard' in combined


def test_req_21_host_view_creates_games_and_shows_state():
    '''REQ-21: the host view picks a topic and shows join code, players and leaderboard.'''
    html = read_file('host.html')
    low = html.lower()
    combined = all_frontend_text().lower()

    assert '<script' in low or '.js' in low
    assert 'topic' in combined
    assert 'code' in low
    assert 'player' in combined
    assert 'leaderboard' in combined


def test_req_18_front_end_polls_at_most_once_per_second():
    '''REQ-18: every polling interval in the front end is at least one second.'''
    text = all_frontend_text()

    intervals = [int(value) for value in POLL.findall(text)]
    if not intervals:
        pytest.skip('front end does not use setInterval')

    assert min(intervals) >= 1000


def test_req_12_marking_the_same_word_again_keeps_it_marked():
    '''REQ-12: activating an already marked cell must not send an unmark.'''
    text = player_frontend_text()
    low = text.lower()

    assert any(
        pattern in low
        for pattern in ('marked: true', 'marked:true', 'marked = true')
    ), 'marking a cell must send the explicit desired state marked=true'
    assert not any(
        pattern in low
        for pattern in ('marked: !', 'marked:!', 'marked = !', 'marked=!')
    ), 'the mark request must not toggle the current cell state'
    assert '!cell.marked' not in low


def test_req_30_player_view_unmark_is_a_separate_explicit_action():
    '''REQ-30: unmarking is a distinct control that sends marked=false.'''
    text = player_frontend_text()
    low = text.lower()

    assert 'unmark' in low
    assert any(
        pattern in low
        for pattern in ('marked: false', 'marked:false', 'marked = false')
    ), 'unmarking must send the explicit desired state marked=false'
