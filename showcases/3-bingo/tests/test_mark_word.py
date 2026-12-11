'''Tests for marking words and server-side bingo detection (REQ-12 to REQ-15, REQ-17).'''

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


def new_game():
    service = GameService(word_list_client=FakeWordListClient())
    created = service.create_game(TOPIC)
    return service, created['join_code']


def grid_of(service, code, nickname):
    return service.get_card(code, nickname)['grid']


def mark_indices(service, code, nickname, indices):
    grid = grid_of(service, code, nickname)
    result = None
    for index in indices:
        if index == 12:
            continue
        result = service.mark_word(code, nickname, grid[index], True)
    return result


def test_req_12_mark_and_unmark_a_word():
    '''REQ-12: a player marks and unmarks words on their own card.'''
    service, code = new_game()
    service.join_game(code, 'alice')
    card = service.get_card(code, 'alice')
    word = card['cells'][0]['word']

    marked = service.mark_word(code, 'alice', word, True)
    assert marked['card']['cells'][0]['marked'] is True
    assert word in marked['card']['marked']

    unmarked = service.mark_word(code, 'alice', word, False)
    assert unmarked['card']['cells'][0]['marked'] is False
    assert word not in unmarked['card']['marked']


def test_req_12_marking_twice_keeps_a_single_mark():
    '''REQ-12: repeated marks are idempotent.'''
    service, code = new_game()
    service.join_game(code, 'alice')
    word = service.get_card(code, 'alice')['cells'][0]['word']

    service.mark_word(code, 'alice', word, True)
    result = service.mark_word(code, 'alice', word, True)

    assert result['card']['marked_indices'].count(0) == 1
    assert result['card']['cells'][0]['marked'] is True


def test_req_12_marking_again_does_not_lose_a_bingo():
    '''REQ-12: repeated marks are idempotent and never clear a line or bingo.'''
    service, code = new_game()
    service.join_game(code, 'alice')
    grid = grid_of(service, code, 'alice')

    for index in range(4):
        service.mark_word(code, 'alice', grid[index], True)

    # activating an already marked cell again must not toggle it off
    service.mark_word(code, 'alice', grid[3], True)
    card = service.get_card(code, 'alice')
    assert all(card['cells'][index]['marked'] for index in range(4))
    assert card['cells'][4]['marked'] is False
    assert card['bingo_count'] == 0

    # completing the row and then marking an existing cell again keeps the bingo
    service.mark_word(code, 'alice', grid[4], True)
    assert service.get_card(code, 'alice')['bingo_count'] == 1

    result = service.mark_word(code, 'alice', grid[0], True)
    card = service.get_card(code, 'alice')
    assert result['card']['cells'][0]['marked'] is True
    assert card['bingo_count'] == 1
    assert len(card['bingos']) == 1
    assert result['new_bingos'] == []


def test_req_13_rejects_extraneous_mark_without_changing_the_card():
    '''REQ-13: a word that is not on the card is rejected and no state changes.'''
    service, code = new_game()
    service.join_game(code, 'alice')
    before = service.get_card(code, 'alice')

    with pytest.raises(GameError) as excinfo:
        service.mark_word(code, 'alice', 'definitely-not-on-the-card', True)

    assert str(excinfo.value)
    assert service.get_card(code, 'alice') == before


def test_req_13_rejects_a_word_from_another_players_card():
    '''REQ-13: marks are only accepted for words on the requesting player card.'''
    service, code = new_game()
    service.join_game(code, 'alice')
    service.join_game(code, 'bob')

    alice_words = {word.casefold() for word in service.get_card(code, 'alice')['words']}
    foreign = [
        word
        for word in service.get_card(code, 'bob')['words']
        if word.casefold() not in alice_words
    ]
    if not foreign:
        pytest.skip('this random pair of cards happens to hold the same words')

    before = service.get_card(code, 'alice')
    with pytest.raises(GameError):
        service.mark_word(code, 'alice', foreign[0], True)
    assert service.get_card(code, 'alice') == before


def test_req_13_rejects_marks_from_players_who_did_not_join():
    '''REQ-13: only players in the game can mark words.'''
    service, code = new_game()
    service.join_game(code, 'alice')
    word = service.get_card(code, 'alice')['words'][0]

    with pytest.raises(GameError):
        service.mark_word(code, 'ghost', word, True)
    with pytest.raises(NotFoundError):
        service.mark_word('ZZZZZZ', 'alice', word, True)


def test_req_13_rejects_empty_or_missing_words():
    '''REQ-13: mark requests without a usable word are rejected.'''
    service, code = new_game()
    service.join_game(code, 'alice')
    before = service.get_card(code, 'alice')

    for word in ('', '   ', None, 42):
        with pytest.raises(GameError):
            service.mark_word(code, 'alice', word, True)

    assert service.get_card(code, 'alice') == before


def test_req_14_completed_row_is_detected_by_the_server():
    '''REQ-14: the server evaluates completed lines after each accepted mark.'''
    service, code = new_game()
    service.join_game(code, 'alice')

    result = mark_indices(service, code, 'alice', range(5))

    assert [(b['line_type'], b['line_index']) for b in result['new_bingos']] == [('row', 0)]
    assert result['bingo_count'] == 1
    assert service.get_card(code, 'alice')['bingo_count'] == 1


def test_req_14_incomplete_line_is_not_a_bingo():
    '''REQ-14: four of five cells in a row is not a bingo.'''
    service, code = new_game()
    service.join_game(code, 'alice')

    result = mark_indices(service, code, 'alice', range(4))

    assert result['new_bingos'] == []
    assert result['bingo_count'] == 0


def test_req_14_completed_column_is_detected():
    '''REQ-14: a completed column is detected without a client claim.'''
    service, code = new_game()
    service.join_game(code, 'alice')

    result = mark_indices(service, code, 'alice', [0, 5, 10, 15, 20])

    assert [(b['line_type'], b['line_index']) for b in result['new_bingos']] == [('column', 0)]


def test_req_14_completed_diagonals_are_detected():
    '''REQ-14: both diagonals are detected, using the free centre.'''
    service, code = new_game()
    service.join_game(code, 'alice')

    result = mark_indices(service, code, 'alice', [0, 6, 18, 24])
    assert [(b['line_type'], b['line_index']) for b in result['new_bingos']] == [('diagonal', 0)]

    service2, code2 = new_game()
    service2.join_game(code2, 'alice')
    result2 = mark_indices(service2, code2, 'alice', [4, 8, 16, 20])
    assert [(b['line_type'], b['line_index']) for b in result2['new_bingos']] == [('diagonal', 1)]


def test_req_15_bingos_accumulate_for_one_player():
    '''REQ-15: a player can hold several bingos in the same game.'''
    service, code = new_game()
    service.join_game(code, 'alice')

    mark_indices(service, code, 'alice', range(5))
    result = mark_indices(service, code, 'alice', range(5, 10))

    assert result['bingo_count'] == 2
    assert len(result['card']['bingos']) == 2
    assert [b['line_index'] for b in result['card']['bingos']] == [0, 1]


def test_req_15_the_same_line_is_only_counted_once():
    '''REQ-15: re-finishing an already counted line does not add a bingo.'''
    service, code = new_game()
    service.join_game(code, 'alice')
    mark_indices(service, code, 'alice', range(5))

    grid = grid_of(service, code, 'alice')
    service.mark_word(code, 'alice', grid[0], False)
    result = service.mark_word(code, 'alice', grid[0], True)

    assert result['bingo_count'] == 1
    assert result['new_bingos'] == []


def test_req_17_leaderboard_updates_as_soon_as_the_mark_is_accepted():
    '''REQ-17: the leaderboard shows the bingo directly after the accepted mark.'''
    service, code = new_game()
    service.join_game(code, 'alice')

    assert service.get_leaderboard(code)[0]['bingo_count'] == 0

    mark_indices(service, code, 'alice', range(5))

    entries = service.get_leaderboard(code)
    assert entries[0]['nickname'] == 'alice'
    assert entries[0]['bingo_count'] == 1
    assert service.get_game_state(code)['leaderboard'][0]['bingo_count'] == 1
