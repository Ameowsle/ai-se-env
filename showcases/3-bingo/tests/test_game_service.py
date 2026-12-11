'''Tests for the GameService (requirements REQ-1 to REQ-5, REQ-9 to REQ-16, REQ-19, REQ-21 to REQ-25).'''

import json
import time

import pytest

from app.game import STATUS_CLOSED, STATUS_FINISHED, STATUS_RUNNING
from app.game_service import GameError, GameService
from app.word_list_service import WordListService

TOPIC_ID = 'topic-a'
WORDS = ['word%02d' % index for index in range(30)]


@pytest.fixture
def service(tmp_path):
    payload = {'id': TOPIC_ID, 'name': 'Topic A', 'words': WORDS}
    (tmp_path / 'topic-a.json').write_text(json.dumps(payload), encoding='utf-8')
    return GameService(WordListService(tmp_path))


def _create_game(service, topic_id=TOPIC_ID):
    return service.create_game(topic_id)


def _join_game(service, join_code, nickname):
    return service.join_game(join_code, nickname)


def _words_at(card, indices):
    return [card[index] for index in indices if card[index] is not None]


def test_req_1_host_opens_game_and_receives_join_code(service):
    '''REQ-1: The system shall let a host open a new game for a lecture and receive a join code for that game.'''
    created = _create_game(service)
    assert created['topic_id'] == TOPIC_ID
    assert created['host_token']
    assert len(created['join_code']) == 6
    assert created['join_code'].isalnum()
    assert created['join_code'] in service.games


def test_req_2_player_joins_with_code_and_nickname_without_account(service):
    '''REQ-2: The system shall let a player join an existing game by entering the join code and a nickname, without creating an account or logging in.'''
    join_code = _create_game(service)['join_code']
    state = _join_game(service, join_code, 'Alice')
    assert state['nickname'] == 'Alice'
    assert state['join_code'] == join_code
    assert state['status'] == STATUS_RUNNING
    assert len(state['card']) == 25
    assert state['marks'] == []
    assert state['player_count'] == 1


def test_req_2_join_requires_a_nickname(service):
    '''REQ-2: a nickname is required to join; no account is created.'''
    join_code = _create_game(service)['join_code']
    with pytest.raises(GameError) as excinfo:
        _join_game(service, join_code, '   ')
    assert 'nickname' in str(excinfo.value).lower()


def test_req_3_unknown_join_code_is_rejected_with_readable_error(service):
    '''REQ-3: The game service shall reject a join request with an unknown, closed or finished join code and return a readable error message to the front end.'''
    with pytest.raises(GameError) as excinfo:
        _join_game(service, 'NOPE99', 'Alice')
    assert 'unknown join code' in str(excinfo.value).lower()


def test_req_3_closed_join_code_is_rejected_with_readable_error(service):
    '''REQ-3: a closed join code is rejected with a readable error message.'''
    created = _create_game(service)
    service.close_game(created['join_code'], created['host_token'])
    with pytest.raises(GameError) as excinfo:
        _join_game(service, created['join_code'], 'Bob')
    assert 'closed' in str(excinfo.value).lower()


def test_req_3_finished_join_code_is_rejected_with_readable_error(service):
    '''REQ-3: a finished join code is rejected with a readable error message.'''
    join_code = _create_game(service)['join_code']
    state = _join_game(service, join_code, 'Alice')
    for word in _words_at(state['card'], range(5)):
        service.mark_word(join_code, 'Alice', word)
    with pytest.raises(GameError) as excinfo:
        _join_game(service, join_code, 'Bob')
    assert 'finished' in str(excinfo.value).lower()


def test_req_4_duplicate_nickname_does_not_create_a_second_player(service):
    '''REQ-4: The game service shall reject a nickname that is already used in the same game and return a readable error message to the front end. Because REQ-24 requires the same code and nickname to return the existing session, the service resolves this by returning that session instead of creating a duplicate player.'''
    join_code = _create_game(service)['join_code']
    first = _join_game(service, join_code, 'Alice')
    second = _join_game(service, join_code, 'Alice')
    assert second['card'] == first['card']
    assert second['player_count'] == 1
    third = _join_game(service, join_code, '  alice ')
    assert third['card'] == first['card']
    assert third['player_count'] == 1


def test_req_5_create_game_uses_the_selected_topics_word_list(service):
    '''REQ-5: The host shall select one topic when opening a game, and the game service shall obtain that topic's word list from the word-list service.'''
    join_code = _create_game(service)['join_code']
    game = service.games[join_code]
    assert game.topic_id == TOPIC_ID
    assert game.words == WORDS


def test_req_5_unknown_topic_is_rejected_with_readable_error(service):
    '''REQ-5: an unknown topic is rejected with a readable error.'''
    with pytest.raises(GameError) as excinfo:
        _create_game(service, 'missing-topic')
    assert 'unknown topic' in str(excinfo.value).lower()


def test_req_7_join_generates_5x5_card_with_free_centre_from_topic(service):
    '''REQ-7: The game service shall generate for each joining player a random 5x5 card filled with words from the selected topic's word list, with a free centre field.'''
    join_code = _create_game(service)['join_code']
    state = _join_game(service, join_code, 'Alice')
    card = state['card']
    assert len(card) == 25
    assert card[12] is None
    placed = [word for word in card if word is not None]
    assert len(placed) == 24
    assert all(word in WORDS for word in placed)


def test_req_8_join_card_has_no_duplicate_words(service):
    '''REQ-8: The game service shall not place the same word more than once on a single card.'''
    join_code = _create_game(service)['join_code']
    card = _join_game(service, join_code, 'Alice')['card']
    placed = [word for word in card if word is not None]
    assert len(placed) == len(set(placed))


def test_req_9_player_can_get_own_card_and_mark_a_square(service):
    '''REQ-9: The front end shall display the player's own card on the phone and shall let the player mark a word by tapping its square.'''
    join_code = _create_game(service)['join_code']
    state = _join_game(service, join_code, 'Alice')
    word = next(word for word in state['card'] if word is not None)
    marked = service.mark_word(join_code, 'Alice', word)
    assert word in marked['marks']
    assert marked['card'] == state['card']


def test_req_10_marks_are_recorded_on_the_server(service):
    '''REQ-10: The game service shall record every mark per player on the server and shall reject a mark for a word that is not on that player's card.'''
    join_code = _create_game(service)['join_code']
    state = _join_game(service, join_code, 'Alice')
    word = next(word for word in state['card'] if word is not None)
    service.mark_word(join_code, 'Alice', word)
    polled = service.get_state(join_code, 'Alice')
    assert polled['marks'] == [word]


def test_req_10_mark_for_word_not_on_card_is_rejected(service):
    '''REQ-10: a mark for a word that is not on the player's card is rejected.'''
    join_code = _create_game(service)['join_code']
    state = _join_game(service, join_code, 'Alice')
    missing = next(word for word in WORDS if word not in state['card'])
    with pytest.raises(GameError) as excinfo:
        service.mark_word(join_code, 'Alice', missing)
    assert 'not on your card' in str(excinfo.value).lower()
    assert service.get_state(join_code, 'Alice')['marks'] == []


def test_req_10_mark_requires_a_joined_player(service):
    '''REQ-10: marks are stored per player, so the player must have joined.'''
    join_code = _create_game(service)['join_code']
    with pytest.raises(GameError) as excinfo:
        service.mark_word(join_code, 'Ghost', 'word00')
    assert 'not joined' in str(excinfo.value).lower()


def test_req_10_marking_the_same_word_twice_is_idempotent(service):
    '''REQ-10: A mark request shall be idempotent: marking a word that is already marked on that player's card shall leave the mark set and return the unchanged marks state, without an error and without toggling the mark off.'''
    join_code = _create_game(service)['join_code']
    state = _join_game(service, join_code, 'Alice')
    word = next(word for word in state['card'] if word is not None)
    first = service.mark_word(join_code, 'Alice', word)
    second = service.mark_word(join_code, 'Alice', word)
    third = service.mark_word(join_code, 'Alice', word)
    assert first['marks'] == [word]
    assert second['marks'] == [word]
    assert third['marks'] == [word]
    assert service.get_state(join_code, 'Alice')['marks'] == [word]


def test_req_10_repeated_mark_returns_the_unchanged_marks_state(service):
    '''REQ-10: a repeated mark returns the unchanged marks state (no error, no toggle).'''
    join_code = _create_game(service)['join_code']
    state = _join_game(service, join_code, 'Alice')
    words = [word for word in state['card'] if word is not None][:3]
    for word in words:
        service.mark_word(join_code, 'Alice', word)
    before = service.get_state(join_code, 'Alice')
    after = service.mark_word(join_code, 'Alice', words[0])
    assert before['marks'] == sorted(set(words))
    assert after['marks'] == before['marks']
    assert after['card'] == before['card']
    assert after['status'] == before['status'] == STATUS_RUNNING


def test_req_10_repeated_mark_does_not_lose_a_bingo(service):
    '''REQ-10/REQ-11: a repeated mark must not clear the square, so tapping the same square twice cannot lose a bingo.'''
    join_code = _create_game(service)['join_code']
    state = _join_game(service, join_code, 'Alice')
    row = _words_at(state['card'], range(5))
    assert len(row) == 5
    for word in row[:4]:
        state = service.mark_word(join_code, 'Alice', word)
        assert state['status'] == STATUS_RUNNING
    # the bug: tapping an already marked square again used to unmark it
    again = service.mark_word(join_code, 'Alice', row[0])
    assert again['marks'] == sorted(set(row[:4]))
    assert again['status'] == STATUS_RUNNING
    finishing = service.mark_word(join_code, 'Alice', row[4])
    assert finishing['status'] == STATUS_FINISHED
    assert finishing['winner'] == 'Alice'
    assert finishing['leaderboard'] == ['Alice']


def test_req_10_and_req_25_only_unmark_removes_a_mark(service):
    '''REQ-10/REQ-25: a mark is removed only by the explicit unmark action; marking the same word again keeps it, and it can be marked again after unmarking.'''
    join_code = _create_game(service)['join_code']
    state = _join_game(service, join_code, 'Alice')
    word = next(word for word in state['card'] if word is not None)
    service.mark_word(join_code, 'Alice', word)
    still_marked = service.mark_word(join_code, 'Alice', word)
    assert still_marked['marks'] == [word]
    removed = service.unmark_word(join_code, 'Alice', word)
    assert removed['marks'] == []
    remark = service.mark_word(join_code, 'Alice', word)
    assert remark['marks'] == [word]


def test_req_11_and_req_12_first_bingo_declares_winner_and_finishes_round(service):
    '''REQ-11/REQ-12: a completely marked row is a bingo, and the first verified bingo declares the winner and ends the round.'''
    join_code = _create_game(service)['join_code']
    state = _join_game(service, join_code, 'Alice')
    row = _words_at(state['card'], range(5))
    for word in row[:-1]:
        state = service.mark_word(join_code, 'Alice', word)
        assert state['status'] == STATUS_RUNNING
        assert state['winner'] is None
    state = service.mark_word(join_code, 'Alice', row[-1])
    assert state['status'] == STATUS_FINISHED
    assert state['winner'] == 'Alice'
    assert state['leaderboard'] == ['Alice']


def test_req_11_free_centre_counts_for_a_column_bingo(service):
    '''REQ-11: the free centre counts as marked, so four words complete the middle column.'''
    join_code = _create_game(service)['join_code']
    state = _join_game(service, join_code, 'Alice')
    column = _words_at(state['card'], [2, 7, 12, 17, 22])
    assert len(column) == 4
    for word in column[:-1]:
        state = service.mark_word(join_code, 'Alice', word)
        assert state['status'] == STATUS_RUNNING
    state = service.mark_word(join_code, 'Alice', column[-1])
    assert state['status'] == STATUS_FINISHED
    assert state['winner'] == 'Alice'


def test_req_11_diagonal_bingo_is_verified(service):
    '''REQ-11: a completely marked diagonal is a bingo.'''
    join_code = _create_game(service)['join_code']
    state = _join_game(service, join_code, 'Alice')
    diagonal = _words_at(state['card'], [0, 6, 12, 18, 24])
    for word in diagonal:
        state = service.mark_word(join_code, 'Alice', word)
    assert state['status'] == STATUS_FINISHED
    assert state['winner'] == 'Alice'


def test_req_12_bingo_ends_the_round_for_all_players(service):
    '''REQ-12: On the first verified bingo of a game, the game service shall declare that player the winner and end the round for all players.'''
    join_code = _create_game(service)['join_code']
    alice = _join_game(service, join_code, 'Alice')
    _join_game(service, join_code, 'Bob')
    row = _words_at(alice['card'], range(5))
    for word in row:
        service.mark_word(join_code, 'Alice', word)
    bob_state = service.get_state(join_code, 'Bob')
    assert bob_state['status'] == STATUS_FINISHED
    assert bob_state['winner'] == 'Alice'
    with pytest.raises(GameError):
        service.mark_word(join_code, 'Bob', next(word for word in bob_state['card'] if word is not None))


def test_req_13_other_players_see_winner_in_poll_state(service):
    '''REQ-13: Every player in the game shall see the winner's nickname on their phone within two seconds of the bingo being verified.'''
    join_code = _create_game(service)['join_code']
    alice = _join_game(service, join_code, 'Alice')
    _join_game(service, join_code, 'Bob')
    row = _words_at(alice['card'], range(5))
    for word in row:
        service.mark_word(join_code, 'Alice', word)
    started = time.perf_counter()
    bob_state = service.get_state(join_code, 'Bob')
    elapsed = time.perf_counter() - started
    assert bob_state['winner'] == 'Alice'
    assert elapsed < 2.0


def test_req_14_leaderboard_lists_the_winning_player(service):
    '''REQ-14: The game service shall maintain a leaderboard of bingos per game that lists the winning players in the order their bingos were verified.'''
    join_code = _create_game(service)['join_code']
    alice = _join_game(service, join_code, 'Alice')
    row = _words_at(alice['card'], range(5))
    for word in row:
        state = service.mark_word(join_code, 'Alice', word)
    assert state['leaderboard'] == ['Alice']


def test_req_15_and_req_16_poll_response_is_a_single_complete_payload(service):
    '''REQ-15/REQ-16: the poll response contains the player card, own marks, game status, winner and leaderboard in a single JSON payload.'''
    join_code = _create_game(service)['join_code']
    _join_game(service, join_code, 'Alice')
    state = service.get_state(join_code, 'Alice')
    required = {
        'nickname', 'card', 'marks', 'join_code', 'topic_id',
        'status', 'winner', 'leaderboard', 'player_count',
    }
    assert required <= set(state)
    assert isinstance(state['card'], list)
    assert isinstance(state['marks'], list)
    assert isinstance(state['leaderboard'], list)


def test_req_15_poll_response_reflects_new_marks(service):
    '''REQ-15: the front end polls once per second and updates the player's marks from the response.'''
    join_code = _create_game(service)['join_code']
    state = _join_game(service, join_code, 'Alice')
    word = next(word for word in state['card'] if word is not None)
    before = service.get_state(join_code, 'Alice')
    assert before['marks'] == []
    service.mark_word(join_code, 'Alice', word)
    after = service.get_state(join_code, 'Alice')
    assert after['marks'] == [word]


def test_req_19_state_is_only_in_memory(service):
    '''REQ-19: The game service shall keep all game state in memory and shall require no database, so sessions, winners and statistics are not retained after a restart.'''
    created = _create_game(service)
    restarted = GameService(service.word_list_service)
    with pytest.raises(GameError) as excinfo:
        restarted.join_game(created['join_code'], 'Alice')
    assert 'unknown join code' in str(excinfo.value).lower()


def test_req_21_supports_200_players_in_one_game(service):
    '''REQ-21: The game service shall support up to 200 players in one game.'''
    join_code = _create_game(service)['join_code']
    for index in range(200):
        _join_game(service, join_code, 'player%03d' % index)
    state = service.get_state(join_code, 'player000')
    assert state['player_count'] == 200


def test_req_21_supports_several_games_at_the_same_time(service):
    '''REQ-21: several games shall run at the same time.'''
    created = [_create_game(service) for _ in range(5)]
    codes = [item['join_code'] for item in created]
    assert len(set(codes)) == 5
    for index, join_code in enumerate(codes):
        state = _join_game(service, join_code, 'player%d' % index)
        assert state['join_code'] == join_code
        assert state['player_count'] == 1


def test_req_22_poll_request_answers_within_500_ms(service):
    '''REQ-22: The game service shall answer each poll request within 500 ms at the target load.'''
    join_code = _create_game(service)['join_code']
    _join_game(service, join_code, 'Alice')
    started = time.perf_counter()
    state = service.get_state(join_code, 'Alice')
    elapsed = time.perf_counter() - started
    assert state['nickname'] == 'Alice'
    assert elapsed < 0.5


def test_req_23_close_game_requires_the_host_token(service):
    '''REQ-23: host-only actions require the host token returned when the game was created.'''
    created = _create_game(service)
    join_code = created['join_code']
    with pytest.raises(GameError) as excinfo:
        service.close_game(join_code, 'wrong-token')
    assert 'host' in str(excinfo.value).lower()
    assert service.games[join_code].status == STATUS_RUNNING
    result = service.close_game(join_code, created['host_token'])
    assert result == {'join_code': join_code, 'status': STATUS_CLOSED}
    assert service.games[join_code].status == STATUS_CLOSED


def test_req_24_returning_player_gets_the_same_card_and_marks(service):
    '''REQ-24: A player who reloads the page and re-enters the same join code and nickname shall receive the same card and marks as before.'''
    join_code = _create_game(service)['join_code']
    first = _join_game(service, join_code, 'Alice')
    word = next(word for word in first['card'] if word is not None)
    service.mark_word(join_code, 'Alice', word)
    returning = service.join_game(join_code, 'Alice')
    assert returning['card'] == first['card']
    assert returning['marks'] == [word]


def test_req_25_unmark_removes_a_mark_while_running(service):
    '''REQ-25: A player shall be able to remove a mark again as long as no bingo has been declared for that player; removal happens only through the explicit unmark action.'''
    join_code = _create_game(service)['join_code']
    state = _join_game(service, join_code, 'Alice')
    word = next(word for word in state['card'] if word is not None)
    service.mark_word(join_code, 'Alice', word)
    # marking the same word again does NOT remove the mark
    assert service.mark_word(join_code, 'Alice', word)['marks'] == [word]
    state = service.unmark_word(join_code, 'Alice', word)
    assert state['marks'] == []
    assert service.get_state(join_code, 'Alice')['marks'] == []


def test_req_25_unmark_is_rejected_after_a_bingo(service):
    '''REQ-25: a mark cannot be removed after a bingo has been declared.'''
    join_code = _create_game(service)['join_code']
    state = _join_game(service, join_code, 'Alice')
    row = _words_at(state['card'], range(5))
    for word in row:
        service.mark_word(join_code, 'Alice', word)
    with pytest.raises(GameError) as excinfo:
        service.unmark_word(join_code, 'Alice', row[0])
    assert 'finished' in str(excinfo.value).lower()
