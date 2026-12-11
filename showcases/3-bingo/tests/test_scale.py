'''Tests for many players and several games at the same time (REQ-26).'''

from concurrent.futures import ThreadPoolExecutor

from app.errors import WordListError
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


def test_req_26_200_players_join_one_game_concurrently():
    '''REQ-26: one game accepts 200 players joining concurrently.'''
    service = GameService(word_list_client=FakeWordListClient())
    code = service.create_game(TOPIC)['join_code']

    with ThreadPoolExecutor(max_workers=16) as pool:
        joined = list(pool.map(lambda index: service.join_game(code, f'player{index}'), range(200)))

    assert {result['nickname'] for result in joined} == {f'player{index}' for index in range(200)}
    assert service.get_game_state(code)['player_count'] == 200


def test_req_26_five_games_run_at_the_same_time():
    '''REQ-26: five games can run simultaneously with their own players.'''
    topics = {f'topic{i}': [f'topic{i}-word{j}' for j in range(1, 31)] for i in range(5)}
    service = GameService(word_list_client=FakeWordListClient(topics))

    codes = [service.create_game(topic)['join_code'] for topic in topics]
    assert len(set(codes)) == 5

    def join(index):
        return service.join_game(codes[index % 5], f'player{index}')

    with ThreadPoolExecutor(max_workers=16) as pool:
        list(pool.map(join, range(100)))

    assert [service.get_game_state(code)['player_count'] for code in codes] == [20] * 5


def test_req_26_concurrent_marks_do_not_double_count_a_bingo():
    '''REQ-26: concurrent marks on one card still yield exactly one bingo.'''
    service = GameService(word_list_client=FakeWordListClient())
    code = service.create_game(TOPIC)['join_code']
    service.join_game(code, 'alice')

    grid = service.get_card(code, 'alice')['grid']
    row_words = [grid[index] for index in range(5)]

    with ThreadPoolExecutor(max_workers=5) as pool:
        list(pool.map(lambda word: service.mark_word(code, 'alice', word, True), row_words))

    card = service.get_card(code, 'alice')
    assert card['bingo_count'] == 1
    assert len(card['bingos']) == 1
