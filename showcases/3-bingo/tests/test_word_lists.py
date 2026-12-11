'''Tests for the local JSON word-list service (REQ-4, REQ-5, REQ-6).'''

import json
import urllib.parse

import pytest

from app.errors import WordListError
from app.game_service import GameService
from app.word_list_client import WordListClient
from app.word_list_service import _load_topic, start_word_list_service

DEAD_URL = 'http://127.0.0.1:1'  # nothing listens here: local files must be used
PYTHON_WORDS = [f'python {i}' for i in range(1, 31)]
AGILE_WORDS = [f'agile {i}' for i in range(1, 25)]


@pytest.fixture
def word_lists(tmp_path):
    (tmp_path / 'python.json').write_text(json.dumps({'words': PYTHON_WORDS}), encoding='utf-8')
    (tmp_path / 'agile.json').write_text(json.dumps(AGILE_WORDS), encoding='utf-8')
    (tmp_path / 'short.json').write_text(json.dumps({'words': ['one', 'two', 'three']}), encoding='utf-8')
    return tmp_path


def client_for(directory):
    return WordListClient(base_url=DEAD_URL, timeout=0.2, word_lists_dir=str(directory))


def test_req_4_topics_are_listed_from_the_json_files(word_lists):
    '''REQ-4: the available topics come from the local JSON word-list files.'''
    client = client_for(word_lists)

    assert client.get_topics() == ['agile', 'python', 'short']


def test_req_4_words_are_served_per_topic(word_lists):
    '''REQ-4: each topic serves its own word list.'''
    client = client_for(word_lists)

    assert client.fetch_words('python') == PYTHON_WORDS
    assert client.fetch_words('agile') == AGILE_WORDS


def test_req_4_unknown_topic_raises_a_word_list_error(word_lists):
    '''REQ-4: an unknown topic is reported as unavailable.'''
    client = client_for(word_lists)

    with pytest.raises(WordListError) as excinfo:
        client.fetch_words('bavarian-cuisine')

    assert str(excinfo.value)


def test_req_4_word_list_service_exposes_topics_and_words(word_lists):
    '''REQ-4: the word-list HTTP service lists topics and serves words.'''
    server = start_word_list_service('127.0.0.1', 0, str(word_lists))
    try:
        port = server.server_address[1]
        client = WordListClient(
            base_url=f'http://127.0.0.1:{port}',
            timeout=5.0,
            word_lists_dir=str(word_lists),
        )

        assert client.get_topics() == ['agile', 'python', 'short']
        assert client.fetch_words('python') == PYTHON_WORDS
    finally:
        server.shutdown()
        server.server_close()


def test_req_4_load_topic_reads_and_validates_json_files(word_lists):
    '''REQ-4: word lists are plain JSON files, invalid file names are refused.'''
    assert _load_topic(str(word_lists), 'agile') == AGILE_WORDS

    with pytest.raises(FileNotFoundError):
        _load_topic(str(word_lists), 'nope')
    with pytest.raises(ValueError):
        _load_topic(str(word_lists), '///')


def test_req_5_game_creation_uses_the_local_json_word_list(word_lists):
    '''REQ-5: a game can be created from a local JSON list of 24+ distinct words.'''
    service = GameService(word_list_client=client_for(word_lists))

    created = service.create_game('python')
    card = service.join_game(created['join_code'], 'alice')['card']

    words = [cell['word'] for index, cell in enumerate(card['cells']) if index != 12]
    assert len(words) == 24
    assert set(words) <= set(PYTHON_WORDS)


def test_req_5_game_creation_rejects_a_short_local_word_list(word_lists):
    '''REQ-5: a local list with fewer than 24 distinct words is rejected.'''
    service = GameService(word_list_client=client_for(word_lists))

    with pytest.raises(WordListError):
        service.create_game('short')

    assert service._games == {}


def test_req_6_words_come_only_from_local_files(word_lists):
    '''REQ-6: buzzwords are read from local JSON files, never from a remote service.'''
    client = client_for(word_lists)  # base_url refuses connections

    assert client.fetch_words('agile') == AGILE_WORDS

    default_host = urllib.parse.urlsplit(WordListClient().base_url).hostname
    assert default_host in {'127.0.0.1', 'localhost', '::1'}
