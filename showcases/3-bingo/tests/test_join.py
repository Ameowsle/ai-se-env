'''Tests for joining a game (REQ-3, REQ-7, REQ-8, REQ-9, REQ-10, REQ-11, REQ-28).'''

import inspect

import pytest

from app.errors import GameError, NotFoundError, WordListError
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


def new_game(words=None):
    client = FakeWordListClient(None if words is None else {TOPIC: words})
    service = GameService(word_list_client=client)
    created = service.create_game(TOPIC)
    return service, created['join_code'], created['host_token']


def test_req_7_join_with_code_and_nickname():
    '''REQ-7: a player joins by entering the join code and a nickname, no account.'''
    service, code, _ = new_game()

    joined = service.join_game(code, 'Alice')

    assert joined['nickname'] == 'Alice'
    assert joined['player_count'] == 1
    assert len(joined['card']['cells']) == 25
    assert 'password' not in joined


def test_req_3_join_code_lookup_is_case_insensitive():
    '''REQ-3: join codes are case-insensitive.'''
    service, code, _ = new_game()

    service.join_game(code.lower(), 'alice')
    service.join_game(code.upper(), 'bob')
    service.join_game(code[:3].lower() + code[3:].lower(), 'carol')

    assert service.get_game_state(code)['player_count'] == 3
    assert service.get_card(code.lower(), 'alice')['size'] == 5


def test_req_8_unknown_join_code_is_rejected():
    '''REQ-8: an unknown join code produces an explanatory error and no player state.'''
    service, code, _ = new_game()

    with pytest.raises(NotFoundError) as excinfo:
        service.join_game('ZZZZZZ', 'alice')

    assert str(excinfo.value)
    assert service.get_game_state(code)['player_count'] == 0


@pytest.mark.parametrize('nickname', ['', '   ', None, 42, 0])
def test_req_8_empty_nickname_is_rejected(nickname):
    '''REQ-8: an empty nickname is rejected and creates no player state.'''
    service, code, _ = new_game()

    with pytest.raises(GameError) as excinfo:
        service.join_game(code, nickname)

    assert str(excinfo.value)
    assert service.get_game_state(code)['player_count'] == 0
    with pytest.raises(GameError):
        service.get_card(code, nickname if isinstance(nickname, str) else '')


def test_req_8_duplicate_nickname_is_rejected_case_insensitively():
    '''REQ-8: a nickname already in the game is rejected regardless of case.'''
    service, code, _ = new_game()
    service.join_game(code, 'Alice')
    before = service.get_card(code, 'Alice')

    with pytest.raises(GameError):
        service.join_game(code, 'alice')
    with pytest.raises(GameError):
        service.join_game(code, '  ALICE ')

    assert service.get_game_state(code)['player_count'] == 1
    assert service.get_card(code, 'Alice') == before


def test_req_8_closed_game_rejects_joins():
    '''REQ-8: a closed game rejects new players and keeps its existing state.'''
    service, code, token = new_game()
    service.join_game(code, 'alice')
    service.close_game(code, token)

    with pytest.raises(GameError) as excinfo:
        service.join_game(code, 'bob')

    assert str(excinfo.value)
    assert service.get_game_state(code)['player_count'] == 1


def test_req_9_game_is_limited_to_200_players():
    '''REQ-9: the 201st join request is rejected with an explanatory error.'''
    service, code, _ = new_game()

    for index in range(200):
        service.join_game(code, f'player{index}')

    assert service.get_game_state(code)['player_count'] == 200

    with pytest.raises(GameError) as excinfo:
        service.join_game(code, 'player200')

    assert str(excinfo.value)
    assert service.get_game_state(code)['player_count'] == 200
    with pytest.raises(GameError):
        service.get_card(code, 'player200')


def test_req_10_card_is_5x5_with_24_distinct_words_and_free_centre():
    '''REQ-10: every player gets a 5x5 card with 24 distinct words plus a free centre.'''
    service, code, _ = new_game()

    card = service.join_game(code, 'alice')['card']

    assert card['size'] == 5
    assert len(card['cells']) == 25
    assert len(card['board']) == 5
    assert all(len(row) == 5 for row in card['board'])

    centre = card['cells'][12]
    assert centre['free'] is True
    assert centre['word'] == 'FREE'

    words = [cell['word'] for index, cell in enumerate(card['cells']) if index != 12]
    assert len(words) == 24
    assert len({word.casefold() for word in words}) == 24
    assert set(words) <= set(WORDS)


def test_req_10_cards_are_randomised_per_player():
    '''REQ-10: cards are independently randomised for each player.'''
    service, code, _ = new_game()

    grids = [tuple(service.join_game(code, f'player{i}')['card']['grid']) for i in range(3)]

    assert len(set(grids)) == 3


def test_req_11_centre_is_free_and_cannot_be_marked():
    '''REQ-11: the centre cell is free, always marked and cannot be toggled.'''
    service, code, _ = new_game()
    card = service.join_game(code, 'alice')['card']

    assert card['cells'][12]['marked'] is True
    assert card['free_center'] is True

    with pytest.raises(GameError):
        service.mark_word(code, 'alice', 'FREE', True)
    with pytest.raises(GameError):
        service.mark_word(code, 'alice', 'FREE', False)

    assert service.get_card(code, 'alice')['cells'][12]['marked'] is True


def test_req_11_free_centre_counts_for_bingo():
    '''REQ-11: the free centre counts as marked when evaluating lines.'''
    service, code, _ = new_game()
    service.join_game(code, 'alice')
    grid = service.get_card(code, 'alice')['grid']

    result = None
    for index in (10, 11, 13, 14):  # middle row without the free centre
        result = service.mark_word(code, 'alice', grid[index], True)

    assert [(b['line_type'], b['line_index']) for b in result['new_bingos']] == [('row', 2)]


def test_req_28_players_are_identified_by_code_and_nickname_only():
    '''REQ-28: players need no account; join and card reads take only code and nickname.'''
    join_params = list(inspect.signature(GameService.join_game).parameters)
    card_params = list(inspect.signature(GameService.get_card).parameters)

    assert join_params == ['self', 'join_code', 'nickname']
    assert card_params == ['self', 'join_code', 'nickname']

    service, code, _ = new_game()
    service.join_game(code, 'alice')
    assert service.get_card(code, 'alice')['size'] == 5
