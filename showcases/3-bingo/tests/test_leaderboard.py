'''Tests for the leaderboard (REQ-16).'''

from app.game import Game
from app.leaderboard import Leaderboard

TOPIC = 'software-engineering'
WORDS = [f'Buzzword {i}' for i in range(1, 31)]


def make_game():
    game = Game()
    game.initialize('ABC234', 'host-token', TOPIC, WORDS)
    return game


def complete_row(game, nickname, row, now):
    grid = game.get_card(nickname)['grid']
    for column in range(5):
        index = row * 5 + column
        if index == 12:
            continue
        game.mark_word(nickname, grid[index], True, now)


class FakePlayer:
    def __init__(self, nickname, count, latest):
        self.nickname = nickname
        self._count = count
        self._latest = latest

    def bingo_count(self):
        return self._count

    def latest_bingo_time(self):
        return self._latest


def test_req_16_leaderboard_entry_shows_nickname_and_bingo_count():
    '''REQ-16: leaderboard entries expose at least nickname and bingo count.'''
    game = make_game()
    game.add_player('alice')

    complete_row(game, 'alice', 0, 100.0)

    entries = game.leaderboard()
    assert len(entries) == 1

    entry = entries[0]
    assert entry.nickname == 'alice'
    assert entry.bingo_count == 1
    assert entry.latest_bingo_at == 100.0
    assert entry._to_dict() == {
        'nickname': 'alice',
        'bingo_count': 1,
        'latest_bingo_at': 100.0,
    }


def test_req_16_players_are_ranked_by_bingo_count():
    '''REQ-16: players are ranked by number of bingos, zero-bingo players included.'''
    game = make_game()
    for nickname in ('alice', 'bob', 'carol'):
        game.add_player(nickname)

    complete_row(game, 'alice', 0, 100.0)
    complete_row(game, 'bob', 0, 200.0)
    complete_row(game, 'bob', 1, 300.0)

    entries = game.leaderboard()
    assert [entry.nickname for entry in entries] == ['bob', 'alice', 'carol']
    assert [entry.bingo_count for entry in entries] == [2, 1, 0]


def test_req_16_ties_are_broken_by_the_earlier_latest_bingo():
    '''REQ-16: equal bingo counts are ordered by the earlier latest bingo.'''
    game = make_game()
    game.add_player('alice')
    game.add_player('bob')

    complete_row(game, 'alice', 0, 200.0)
    complete_row(game, 'bob', 0, 100.0)

    assert [entry.nickname for entry in game.leaderboard()] == ['bob', 'alice']

    # a second, later bingo moves alice in front on count alone
    complete_row(game, 'alice', 1, 300.0)
    assert [entry.nickname for entry in game.leaderboard()] == ['alice', 'bob']


def test_req_16_leaderboard_ordering_rule():
    '''REQ-16: count first, then latest bingo time, then players without bingos.'''
    board = Leaderboard()

    board.update(
        [
            FakePlayer('zero', 0, None),
            FakePlayer('late', 1, 300.0),
            FakePlayer('early', 1, 100.0),
            FakePlayer('leader', 2, 500.0),
        ]
    )

    assert [(entry.nickname, entry.bingo_count) for entry in board.entries()] == [
        ('leader', 2),
        ('early', 1),
        ('late', 1),
        ('zero', 0),
    ]


def test_req_16_snapshot_exposes_player_count_and_leaderboard():
    '''REQ-16: the host snapshot carries the player count and the leaderboard.'''
    game = make_game()
    game.add_player('alice')
    game.add_player('bob')
    complete_row(game, 'alice', 0, 50.0)

    snapshot = game.snapshot()

    assert snapshot['join_code'] == 'ABC234'
    assert snapshot['topic'] == TOPIC
    assert snapshot['closed'] is False
    assert snapshot['player_count'] == 2
    assert snapshot['leaderboard'][0]['nickname'] == 'alice'
    assert snapshot['leaderboard'][0]['bingo_count'] == 1
    assert snapshot['leaderboard'][1]['bingo_count'] == 0
