'''Tests for the PlayerSession mark semantics (requirements REQ-9, REQ-10, REQ-16, REQ-25).'''

from app.card import CENTRE, SIZE, Card
from app.player_session import PlayerSession

ROW_0 = [0, 1, 2, 3, 4]
MIDDLE_COLUMN = [2, 7, 12, 17, 22]
DIAGONAL = [0, 6, 12, 18, 24]


def _session(nickname='Alice'):
    squares = ['w%02d' % index for index in range(SIZE * SIZE)]
    squares[CENTRE] = None
    return PlayerSession(nickname, Card(squares))


def _line_words(session, indices):
    return [
        session.card.squares[index]
        for index in indices
        if session.card.squares[index] is not None
    ]


def test_req_10_mark_is_idempotent():
    '''REQ-10: A mark request shall be idempotent: marking a word that is already marked on that player's card shall leave the mark set and return the unchanged marks state, without an error and without toggling the mark off.'''
    session = _session()
    assert session.mark('w00')
    assert session.marks == {'w00'}
    # The regression: a second mark used to unmark the square again.
    assert session.mark('w00')
    assert session.marks == {'w00'}
    assert session.mark('w00')
    assert session.marks == {'w00'}


def test_req_10_repeated_mark_returns_the_unchanged_marks():
    '''REQ-10: marking an already marked word returns the unchanged marks state.'''
    session = _session()
    for word in ('w01', 'w02', 'w03'):
        session.mark(word)
    before = session.snapshot()
    session.mark('w02')
    after = session.snapshot()
    assert after['marks'] == before['marks'] == ['w01', 'w02', 'w03']
    assert after['card'] == before['card']


def test_req_10_repeated_mark_never_adds_a_second_copy():
    '''REQ-10: the mark set only grows by distinct words, so a repeated mark cannot duplicate a mark.'''
    session = _session()
    session.mark('w06')
    session.mark('w06')
    assert session.marks == {'w06'}
    assert len(session.marks) == 1


def test_req_10_repeated_mark_cannot_lose_a_bingo():
    '''REQ-10/REQ-11: a repeated mark must not clear the square, so a completed row cannot be lost by tapping the same square twice.'''
    session = _session()
    row = _line_words(session, ROW_0)
    assert len(row) == SIZE
    for word in row:
        session.mark(word)
    assert session.card.is_bingo(session.marks) is True
    session.mark(row[0])  # tapping an already marked square again
    assert session.marks == set(row)
    assert session.card.is_bingo(session.marks) is True


def test_req_10_mark_rejects_a_word_that_is_not_on_the_card():
    '''REQ-10: the game service shall reject a mark for a word that is not on that player's card.'''
    session = _session()
    assert session.mark('w01')
    assert not session.mark('not-on-card')
    assert session.marks == {'w01'}
    # the free centre field is not a word and can never be marked
    assert not session.mark(None)
    assert session.marks == {'w01'}


def test_req_10_marks_are_recorded_per_player():
    '''REQ-10: every mark is recorded per player; one player's mark does not leak into another session.'''
    alice = _session('Alice')
    bob = _session('Bob')
    alice.mark('w04')
    assert alice.marks == {'w04'}
    assert bob.marks == set()


def test_req_25_unmark_removes_a_mark():
    '''REQ-25: A player shall be able to remove a mark again as long as no bingo has been declared for that player; removal shall happen only through this explicit unmark action and never as a side effect of marking the same word again.'''
    session = _session()
    session.mark('w10')
    assert session.marks == {'w10'}
    session.unmark('w10')
    assert session.marks == set()
    # and it can be marked again afterwards
    session.mark('w10')
    assert session.marks == {'w10'}


def test_req_25_unmark_only_removes_the_given_word():
    '''REQ-25: the unmark action only clears the word it names.'''
    session = _session()
    for word in ('w11', 'w12', 'w16'):
        session.mark(word)
    session.unmark('w12')
    assert session.marks == {'w11', 'w16'}


def test_req_25_unmark_of_an_unmarked_word_is_harmless():
    '''REQ-25: unmarking a word that is not marked keeps the other marks and does not raise.'''
    session = _session()
    session.mark('w20')
    session.unmark('w21')
    assert session.marks == {'w20'}


def test_req_16_snapshot_contains_card_and_own_marks():
    '''REQ-16: the poll payload contains the player card and the player's own marks.'''
    session = _session()
    session.mark('w18')
    snapshot = session.snapshot()
    assert snapshot['nickname'] == 'Alice'
    assert len(snapshot['card']) == SIZE * SIZE
    assert snapshot['card'][CENTRE] is None
    assert snapshot['marks'] == ['w18']
