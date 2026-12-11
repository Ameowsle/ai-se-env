'''Tests for cross-game isolation and in-memory state (REQ-24, REQ-27).'''

from pathlib import Path

import pytest

import app
from app.errors import GameError, NotFoundError, WordListError
from app.game import Game
from app.game_service import GameService

TOPICS = {
    'alpha': [f'alpha{i}' for i in range(1, 31)],
    'beta': [f'beta{i}' for i in range(1, 31)],
}


class FakeWordListClient:
    '''Stand-in for the word-list service used by the game service.'''

    def __init__(self, words_by_topic=None):
        self.words_by_topic = dict(words_by_topic or TOPICS)

    def get_topics(self):
        return sorted(self.words_by_topic)

    def fetch_words(self, topic):
        if topic not in self.words_by_topic:
            raise WordListError(f'word list for topic {topic!r} is unavailable')
        return list(self.words_by_topic[topic])


def two_games():
    service = GameService(word_list_client=FakeWordListClient())
    alpha = service.create_game('alpha')
    beta = service.create_game('beta')
    return service, alpha, beta


def complete_row(service, code, nickname):
    grid = service.get_card(code, nickname)['grid']
    for index in range(5):
        service.mark_word(code, nickname, grid[index], True)


def test_req_27_marks_and_bingos_do_not_leak_between_games():
    '''REQ-27: a bingo in one game never shows up in another game.'''
    service, alpha, beta = two_games()
    service.join_game(alpha['join_code'], 'alice')
    service.join_game(beta['join_code'], 'alice')

    beta_card_before = service.get_card(beta['join_code'], 'alice')
    complete_row(service, alpha['join_code'], 'alice')

    assert service.get_leaderboard(alpha['join_code'])[0]['bingo_count'] == 1
    assert [entry['bingo_count'] for entry in service.get_leaderboard(beta['join_code'])] == [0]
    assert service.get_card(beta['join_code'], 'alice') == beta_card_before


def test_req_27_players_are_only_visible_in_their_own_game():
    '''REQ-27: a player of one game cannot be read or changed through another code.'''
    service, alpha, beta = two_games()
    service.join_game(alpha['join_code'], 'bob')
    word = service.get_card(alpha['join_code'], 'bob')['words'][0]

    with pytest.raises(GameError):
        service.get_card(beta['join_code'], 'bob')
    with pytest.raises(GameError):
        service.mark_word(beta['join_code'], 'bob', word, True)

    assert service.get_leaderboard(beta['join_code']) == []


def test_req_27_each_game_uses_the_words_of_its_own_topic():
    '''REQ-27: cards only contain words of the topic selected for that game.'''
    service, alpha, beta = two_games()

    alpha_card = service.join_game(alpha['join_code'], 'alice')['card']
    beta_card = service.join_game(beta['join_code'], 'alice')['card']

    assert all(word.startswith('alpha') for word in alpha_card['words'])
    assert all(word.startswith('beta') for word in beta_card['words'])


def test_req_27_closing_one_game_leaves_the_other_open():
    '''REQ-27 / REQ-23: closing a game only affects that game.'''
    service, alpha, beta = two_games()
    service.join_game(alpha['join_code'], 'alice')

    service.close_game(alpha['join_code'], alpha['host_token'])

    with pytest.raises(GameError):
        service.join_game(alpha['join_code'], 'bob')

    service.join_game(beta['join_code'], 'bob')
    assert service.get_game_state(beta['join_code'])['closed'] is False
    assert service.get_game_state(beta['join_code'])['player_count'] == 1


def test_req_24_all_state_lives_in_memory_only():
    '''REQ-24: a new service instance knows nothing about games of an old one.'''
    client = FakeWordListClient()
    first = GameService(word_list_client=client)
    code = first.create_game('alpha')['join_code']
    first.join_game(code, 'alice')

    second = GameService(word_list_client=client)

    with pytest.raises(NotFoundError):
        second.get_game_state(code)
    assert second._games == {}
    assert Game().snapshot()['player_count'] == 0


def test_req_24_the_package_uses_no_persistence_library():
    '''REQ-24: no database or persistence module is used by the service.'''
    package_dir = Path(app.__file__).parent
    offenders = []

    for path in package_dir.glob('*.py'):
        text = path.read_text(encoding='utf-8')
        for name in ('sqlite3', 'shelve', 'pickle', 'sqlalchemy', 'redis'):
            if f'import {name}' in text or f'from {name}' in text:
                offenders.append((path.name, name))

    assert offenders == []
