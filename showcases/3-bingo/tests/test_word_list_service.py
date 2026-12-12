'''Tests for the WordListService (requirements REQ-5, REQ-6, REQ-20).'''

import json

import pytest

from app.word_list_service import WordListService


def _write(path, payload):
    path.write_text(json.dumps(payload), encoding='utf-8')


@pytest.fixture
def data_dir(tmp_path):
    _write(tmp_path / 'python.json', {
        'id': 'python-basics',
        'name': 'Python Basics',
        'words': ['variable', 'loop', 'function'],
    })
    _write(tmp_path / 'web.json', {
        'id': 'web',
        'name': 'Web Development',
        'words': ['html', 'css', 'javascript'],
    })
    return tmp_path


def test_req_6_serves_topics_as_json_read_from_files(data_dir):
    '''REQ-6: The word-list service shall serve the list of available topics and, per topic, its word list as JSON read from JSON files, and shall require no API key.'''
    topics = WordListService(data_dir).get_topics()
    assert [topic['id'] for topic in topics] == ['python-basics', 'web']
    assert topics[0] == {
        'id': 'python-basics',
        'name': 'Python Basics',
        'word_count': 3,
    }


def test_req_6_serves_per_topic_word_lists_as_json(data_dir):
    '''REQ-6: the word-list service serves each topic's word list as JSON.'''
    service = WordListService(data_dir)
    assert service.get_words('python-basics') == ['variable', 'loop', 'function']
    assert service.get_words('web') == ['html', 'css', 'javascript']


def test_req_6_malformed_json_files_are_ignored(data_dir):
    '''REQ-6: the service reads JSON files and skips files that are not topic objects.'''
    (data_dir / 'broken.json').write_text('{not valid json', encoding='utf-8')
    (data_dir / 'list.json').write_text('[1, 2, 3]', encoding='utf-8')
    topics = WordListService(data_dir).get_topics()
    assert [topic['id'] for topic in topics] == ['python-basics', 'web']


def test_req_5_get_words_returns_the_selected_topics_list(data_dir):
    '''REQ-5: The host shall select one topic when opening a game, and the game service shall obtain that topic's word list from the word-list service.'''
    assert WordListService(data_dir).get_words('web') == ['html', 'css', 'javascript']


def test_req_5_unknown_topic_raises_readable_value_error(data_dir):
    '''REQ-5/REQ-3: an unknown topic produces a readable error naming available topics.'''
    with pytest.raises(ValueError) as excinfo:
        WordListService(data_dir).get_words('missing')
    message = str(excinfo.value)
    assert 'Unknown topic' in message
    assert 'python-basics' in message


def test_req_5_empty_topic_raises_value_error(data_dir):
    '''REQ-5: a topic must be selected.'''
    with pytest.raises(ValueError):
        WordListService(data_dir).get_words('')


def test_req_5_topic_with_empty_word_list_raises_value_error(tmp_path):
    '''REQ-5: a topic without words cannot be used for a game.'''
    _write(tmp_path / 'empty.json', {'id': 'empty', 'name': 'Empty', 'words': []})
    with pytest.raises(ValueError):
        WordListService(tmp_path).get_words('empty')


def test_req_20_word_list_service_requires_no_api_key(tmp_path):
    '''REQ-20: The system shall not depend on any external API key or LLM service, and LLM-generated cards are out of scope.'''
    _write(tmp_path / 'local.json', {'id': 'local', 'name': 'Local', 'words': ['a']})
    service = WordListService(tmp_path)
    assert service.get_topics()[0]['id'] == 'local'
    assert service.get_words('local') == ['a']
