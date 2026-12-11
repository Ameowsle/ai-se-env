'''Tests for closing a game (REQ-22, REQ-23, REQ-28).'''

import pytest

from app.errors import GameError, UnauthorizedError, WordListError
from app.game_service import GameService

TOPIC = 'software-engineering'
WORDS = [f'Buzzword {i}' for i in range(1, 31)]


class FakeWordListClient:
    '''Stand-in for the word-list service used by the game service.'''

    def __init__(self, words_by_topic=None):
        self.words_by_topic = dict(words_by_topic or {TOPIC: WORDS})

    def get_topics(self):
        return sorted(self.words_by_topic)

    def fetch_words(self, topic):
        if topic not in self.words_by_topic:
            raise WordListError(f'word list for topic {topic!r} is unavailable')
        return list(self.words_by_topic[topic])


def new_game():
    service = GameService(word_list_client=FakeWordListClient())
    created = service.create_game(TOPIC)
    return service, created['join_code'], created['host_token']


def complete_row(service, code, nickname):
    grid = service.get_card(code, nickname)['grid']
    for index in range(5):
        service.mark_word(code, nickname, grid[index], True)


def test_req_22_close_requires_the_host_token():
    '''REQ-22: closing without the matching host token is rejected.'''
    service, code, _token = new_game()
    other = service.create_game(TOPIC)

    for bad_token in (None, '', 'wrong-token', other['host_token']):
        with pytest.raises(UnauthorizedError):
            service.close_game(code, bad_token)

    assert service.get_game_state(code)['closed'] is False
    # the rejected host action did not affect the game at all
    service.join_game(code, 'alice')
    assert service.get_game_state(code)['player_count'] == 1


def test_req_22_valid_host_token_closes_the_game():
    '''REQ-22: the host token issued at creation authorises closing the game.'''
    service, code, token = new_game()

    result = service.close_game(code, token)

    assert result['closed'] is True
    assert result['join_code'] == code
    assert service.get_game_state(code)['closed'] is True


def test_req_23_closed_game_rejects_joins_but_keeps_the_leaderboard():
    '''REQ-23: after closing, new joins fail while the leaderboard stays readable.'''
    service, code, token = new_game()
    service.join_game(code, 'alice')
    complete_row(service, code, 'alice')

    leaderboard = service.get_leaderboard(code)
    assert leaderboard[0]['bingo_count'] == 1

    service.close_game(code, token)

    with pytest.raises(GameError):
        service.join_game(code, 'bob')

    assert service.get_game_state(code)['player_count'] == 1
    assert service.get_leaderboard(code) == leaderboard
    assert service.get_game_state(code)['leaderboard'] == leaderboard
    assert service.get_card(code, 'alice')['size'] == 5
