'''Tests for the HTTP JSON API (REQ-19).'''

import json
import threading
import urllib.error
import urllib.request

import pytest

from app.errors import WordListError
from app.game_service import GameService
from app.main import _start_game_service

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


@pytest.fixture
def server(tmp_path):
    service = GameService(word_list_client=FakeWordListClient())
    httpd = _start_game_service('127.0.0.1', 0, service, str(tmp_path))
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield f'http://127.0.0.1:{httpd.server_address[1]}', service
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


def call(url, method='GET', body=None):
    data = None if body is None else json.dumps(body).encode('utf-8')
    request = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={'Content-Type': 'application/json'},
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, json.loads(response.read().decode('utf-8'))
    except urllib.error.HTTPError as exc:
        payload = exc.read().decode('utf-8')
        return exc.code, json.loads(payload) if payload else {}


def test_req_19_full_json_flow_over_http(server):
    '''REQ-19: create, join, read card, mark and read the leaderboard over HTTP JSON.'''
    base, _service = server

    status, topics = call(base + '/topics')
    assert status == 200
    assert topics['topics'] == [TOPIC]

    status, created = call(base + '/games', 'POST', {'topic': TOPIC})
    assert status == 200
    code = created['join_code']
    token = created['host_token']
    assert code and token

    status, joined = call(base + f'/games/{code}/join', 'POST', {'nickname': 'Alice'})
    assert status == 200
    assert joined['nickname'] == 'Alice'
    card = joined['card']
    assert len(card['cells']) == 25

    status, fetched = call(base + f'/games/{code}/card?nickname=Alice')
    assert status == 200
    assert fetched['grid'] == card['grid']

    word = card['grid'][0]
    status, marked = call(
        base + f'/games/{code}/mark',
        'POST',
        {'nickname': 'Alice', 'word': word, 'marked': True},
    )
    assert status == 200
    assert marked['card']['cells'][0]['marked'] is True

    status, board = call(base + f'/games/{code}/leaderboard')
    assert status == 200
    assert board['leaderboard'][0]['nickname'] == 'Alice'
    assert board['leaderboard'][0]['bingo_count'] == 0

    status, state = call(base + f'/games/{code}/state')
    assert status == 200
    assert state['player_count'] == 1
    assert state['closed'] is False

    status, closed = call(base + f'/games/{code}/close', 'POST', {'host_token': token})
    assert status == 200
    assert closed['closed'] is True


def test_req_19_http_error_mapping(server):
    '''REQ-19: domain errors are returned as JSON with a matching HTTP status.'''
    base, _service = server

    status, body = call(base + '/games', 'POST', {'topic': 'unknown-topic'})
    assert status == 400
    assert body['error']

    status, body = call(base + '/games/ZZZZZZ/state')
    assert status == 404
    assert body['error']

    _status, created = call(base + '/games', 'POST', {'topic': TOPIC})
    code = created['join_code']
    token = created['host_token']

    status, _body = call(base + f'/games/{code}/join', 'POST', {'nickname': 'Alice'})
    assert status == 200

    status, body = call(base + f'/games/{code}/join', 'POST', {'nickname': 'alice'})
    assert status == 400
    assert body['error']

    status, body = call(base + f'/games/{code}/join', 'POST', {'nickname': '  '})
    assert status == 400
    assert body['error']

    status, body = call(base + f'/games/{code}/mark', 'POST', {'nickname': 'Alice', 'word': 'nope'})
    assert status == 400
    assert body['error']

    status, body = call(base + f'/games/{code}/close', 'POST', {'host_token': 'wrong'})
    assert status == 401
    assert body['error']

    status, body = call(base + f'/games/{code}/close', 'POST', {'host_token': token})
    assert status == 200

    status, body = call(base + f'/games/{code}/join', 'POST', {'nickname': 'Bob'})
    assert status == 400
    assert body['error']
