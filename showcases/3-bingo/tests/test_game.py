'''Tests for the Game aggregate (requirements REQ-12, REQ-14, REQ-23, REQ-24).'''

from app.game import Game, STATUS_FINISHED, STATUS_RUNNING

WORDS = ['word%02d' % index for index in range(30)]


def test_req_23_verify_host_token():
    '''REQ-23: The game service shall accept host-only actions (such as opening, starting and closing a game) only with the host token returned when the game was created.'''
    game = Game.create('ABC123', 'topic-a', 'secret-token', WORDS)
    assert game.verify_host('secret-token') is True
    assert game.verify_host('wrong-token') is False
    assert game.verify_host('') is False
    assert game.verify_host(None) is False


def test_req_12_record_bingo_declares_winner_and_finishes_round():
    '''REQ-12: On the first verified bingo of a game, the game service shall declare that player the winner and end the round for all players.'''
    game = Game.create('ABC123', 'topic-a', 'secret-token', WORDS)
    alice = game.add_player('Alice', WORDS)
    assert game.status == STATUS_RUNNING
    game.record_bingo(alice)
    assert game.status == STATUS_FINISHED
    assert game.winner_nickname == 'Alice'
    assert game.leaderboard == ['Alice']


def test_req_14_leaderboard_lists_bingos_in_verification_order():
    '''REQ-14: The game service shall maintain a leaderboard of bingos per game that lists the winning players in the order their bingos were verified.'''
    game = Game.create('ABC123', 'topic-a', 'secret-token', WORDS)
    alice = game.add_player('Alice', WORDS)
    bob = game.add_player('Bob', WORDS)
    game.record_bingo(alice)
    game.record_bingo(bob)
    assert game.leaderboard == ['Alice', 'Bob']
    assert game.winner_nickname == 'Alice'


def test_req_14_leaderboard_does_not_list_same_player_twice():
    '''REQ-14: a player appears once in the leaderboard.'''
    game = Game.create('ABC123', 'topic-a', 'secret-token', WORDS)
    alice = game.add_player('Alice', WORDS)
    game.record_bingo(alice)
    game.record_bingo(alice)
    assert game.leaderboard == ['Alice']


def test_req_24_find_player_is_case_insensitive_and_returns_same_session():
    '''REQ-24: A player who reloads the page and re-enters the same join code and nickname shall receive the same card and marks as before.'''
    game = Game.create('ABC123', 'topic-a', 'secret-token', WORDS)
    session = game.add_player('Alice', WORDS)
    assert game.find_player('Alice') is session
    assert game.find_player('alice') is session
    assert game.find_player('  ALICE  ') is session
    assert game.find_player('Bob') is None
