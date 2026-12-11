'''Tests for creating a game (REQ-1, REQ-2, REQ-5).'''

import pytest

from app.errors import GameError, UnauthorizedError, WordListError
from app.game_service import GameService

TOPIC = 'software-engineering'
OTHER_TOPIC = 'agile'
WORDS = [f'Buzzword {i}' for i in range(1, 31)]


class FakeWordListClient:
    '''Stand-in for the word-list service used by the game service.'''

    def __init__(self, words_by_topic=None):
        self.words_by_topic = dict(words_by_topic or {TOPIC: WORDS})
        self.fetched = []

    def get_topics(self):
        return sorted(self.words_by_topic)

    def fetch_words(self, topic):
        self.fetched.append(topic)
        if topic not in self.words_by_topic:
            raise WordListError(f'word list for topic {topic!r} is unavailable')
        return list(self.words_by_topic[topic])


def make_service(words_by_topic=None):
    client = FakeWordListClient(words_by_topic)
    return GameService(word_list_client=client), client


def test_req_1_create_game_without_an_account():
    '''REQ-1: the host creates a game by selecting one topic, without an account.'''
    service, client = make_service()

    created = service.create_game(TOPIC)

    assert created['topic'] == TOPIC
    assert created['join_code']
    assert created['host_token']
    assert client.fetched == [TOPIC]
    # nothing resembling an account, password or login is involved
    assert set(created) == {'join_code', 'host_token', 'topic'}
    # the game is immediately usable with the join code alone
    assert service.join_game(created['join_code'], 'alice')['player_count'] == 1


def test_req_1_unknown_topic_is_rejected():
    '''REQ-1: only topics offered by the word-list service can be used.'''
    service, client = make_service()

    with pytest.raises(GameError):
        service.create_game('does-not-exist')

    assert service._games == {}
    assert client.fetched == ['does-not-exist']


@pytest.mark.parametrize('topic', ['', '   ', None, 42])
def test_req_1_blank_topic_is_rejected(topic):
    '''REQ-1: a game always needs a topic; blank input never reaches the word lists.'''
    service, client = make_service()

    with pytest.raises(GameError):
        service.create_game(topic)

    assert service._games == {}
    assert client.fetched == []


def test_req_2_join_code_is_unique_among_open_games():
    '''REQ-2: the join code returned by game creation is unique among open games.'''
    service, _ = make_service()

    codes = [service.create_game(TOPIC)['join_code'] for _ in range(40)]

    assert len(set(codes)) == len(codes)
    assert all(len(code) <= 8 for code in codes)


def test_req_2_host_token_authorises_host_actions():
    '''REQ-2: each game gets its own host token that authorises host-only actions.'''
    service, _ = make_service()
    first = service.create_game(TOPIC)
    second = service.create_game(TOPIC)

    assert first['host_token'] != second['host_token']
    assert first['host_token'] != first['join_code']
    assert len(first['host_token']) >= 16

    assert service.close_game(first['join_code'], first['host_token'])['closed'] is True

    # the token of game one must not authorise actions on game two
    with pytest.raises(UnauthorizedError):
        service.close_game(second['join_code'], first['host_token'])
    assert service.get_game_state(second['join_code'])['closed'] is False


def test_req_5_words_come_from_the_selected_topic():
    '''REQ-5: the game fetches the word list of the selected topic at creation.'''
    service, client = make_service(
        {TOPIC: WORDS, OTHER_TOPIC: [f'Agile {i}' for i in range(1, 31)]}
    )

    created = service.create_game(OTHER_TOPIC)
    assert client.fetched == [OTHER_TOPIC]

    card = service.join_game(created['join_code'], 'alice')['card']
    words = [cell['word'] for index, cell in enumerate(card['cells']) if index != 12]
    assert len(words) == 24
    assert all(word.startswith('Agile ') for word in words)


def test_req_5_unavailable_word_list_is_rejected():
    '''REQ-5: creation fails with an explanatory error when the list is unavailable.'''
    service, _ = make_service({OTHER_TOPIC: WORDS})

    with pytest.raises(WordListError) as excinfo:
        service.create_game(TOPIC)

    assert str(excinfo.value)
    assert service._games == {}


@pytest.mark.parametrize(
    'words',
    [
        pytest.param(WORDS[:23], id='23-words'),
        pytest.param(WORDS[:23] + [WORDS[0]], id='duplicate-word'),
        pytest.param(WORDS[:23] + [''], id='empty-word'),
        pytest.param(WORDS[:23] + ['   '], id='whitespace-word'),
        pytest.param([], id='empty-list'),
        pytest.param(None, id='no-list'),
    ],
)
def test_req_5_fewer_than_24_distinct_words_is_rejected(words):
    '''REQ-5: a list with fewer than 24 distinct non-empty words is rejected.'''
    service, _ = make_service({TOPIC: words})

    with pytest.raises(WordListError) as excinfo:
        service.create_game(TOPIC)

    assert str(excinfo.value)
    assert service._games == {}


def test_req_5_exactly_24_distinct_words_is_accepted():
    '''REQ-5: 24 distinct words are the accepted boundary.'''
    words = WORDS[:24]
    service, _ = make_service({TOPIC: words})

    created = service.create_game(TOPIC)
    card = service.join_game(created['join_code'], 'alice')['card']

    card_words = [cell['word'] for index, cell in enumerate(card['cells']) if index != 12]
    assert sorted(card_words) == sorted(words)
