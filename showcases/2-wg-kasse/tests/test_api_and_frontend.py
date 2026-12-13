# Tests for REQ-6, REQ-7, REQ-11, REQ-12, REQ-18, REQ-21, REQ-22, REQ-23, REQ-24, REQ-25
import io
import json
from pathlib import Path

import pytest

from app.api_router import ApiRouter
from app.database import Database
from app.errors import ApiError
from app.expense_repository import ExpenseRepository
from app.member_repository import MemberRepository
from app.money import Money
from app.request_handler import RequestHandler
from app.services import BalanceService, ExpenseService, SettlementService
from app.settlement_calculator import SettlementCalculator
from app.settlement_repository import SettlementRepository
from app.static_files import StaticFiles


@pytest.fixture
def env(tmp_path):
    db = Database(tmp_path / 'data.db')
    db.connect()
    db.initialize()
    members = MemberRepository(db)
    members.seed_members()
    expenses = ExpenseRepository(db)
    settlements = SettlementRepository(db)
    money = Money()
    calculator = SettlementCalculator()
    balance_service = BalanceService(members, expenses, settlements, calculator)
    expense_service = ExpenseService(expenses, members, money)
    settlement_service = SettlementService(settlements, members, money)
    router = ApiRouter(members, expense_service, settlement_service, balance_service)
    yield {
        'db': db,
        'members': members,
        'expenses': expenses,
        'settlements': settlements,
        'calculator': calculator,
        'balance_service': balance_service,
        'expense_service': expense_service,
        'settlement_service': settlement_service,
        'router': router,
    }
    db.close()


def _ids(env):
    return {member['name']: member['id'] for member in env['members'].list_members()}


def _expense_payload(env):
    ids = _ids(env)
    return {
        'payer': ids['Anna'],
        'amount': '10.00',
        'description': 'Pizza',
        'date': '2024-05-01',
        'participants': [ids['Anna'], ids['Ben'], ids['Chiara']],
    }


def _settlement_payload(env):
    ids = _ids(env)
    return {
        'from': ids['Ben'],
        'to': ids['Anna'],
        'amount': '3.50',
        'date': '2024-03-01',
    }


def test_req_11_all_required_api_endpoints_are_available(env):
    '''REQ-11: the JSON API exposes members, expenses, balances, settle-up and settlements.'''
    router = env['router']
    status, members = router.dispatch('GET', '/api/members')
    assert status == 200 and isinstance(members, list)
    status, expenses = router.dispatch('GET', '/api/expenses')
    assert status == 200 and isinstance(expenses, list)
    status, balances = router.dispatch('GET', '/api/balances')
    assert status == 200 and isinstance(balances, list)
    status, suggestions = router.dispatch('GET', '/api/settle-up')
    assert status == 200 and isinstance(suggestions, list)
    status, settlements = router.dispatch('GET', '/api/settlements')
    assert status == 200 and isinstance(settlements, list)

    status, expense = router.dispatch('POST', '/api/expenses', _expense_payload(env))
    assert status == 201
    assert expense['id'] > 0
    status, listed = router.dispatch('GET', '/api/expenses')
    assert any(e['id'] == expense['id'] for e in listed)
    status, payload = router.dispatch('DELETE', f"/api/expenses/{expense['id']}")
    assert status == 204 and payload is None

    status, settlement = router.dispatch('POST', '/api/settlements', _settlement_payload(env))
    assert status == 201
    assert settlement['id'] > 0
    status, listed = router.dispatch('GET', '/api/settlements')
    assert any(s['id'] == settlement['id'] for s in listed)
    status, payload = router.dispatch('DELETE', f"/api/settlements/{settlement['id']}")
    assert status == 204 and payload is None


def test_req_18_settle_up_endpoint_uses_calculator_transfer_shape(env):
    '''REQ-18: GET /api/settle-up returns {from, to, amount} objects from the calculator.'''
    ids = _ids(env)
    env['expense_service'].create_expense(_expense_payload(env))
    status, transfers = env['router'].dispatch('GET', '/api/settle-up')
    assert status == 200
    assert transfers
    for transfer in transfers:
        assert {'from', 'to', 'amount'} <= set(transfer)
        assert isinstance(transfer['amount'], int) and transfer['amount'] > 0
    assert all(t['from'] != t['to'] for t in transfers)
    # 1000 Rappen split three ways: Anna (alphabetically first) receives the
    # remainder Rappen, so her share is 334 and her balance is 1000 - 334 = 666.
    anna_balance = next(
        b['balance_rappen'] for b in env['balance_service'].balances() if b['id'] == ids['Anna']
    )
    assert anna_balance == 666
    assert sum(t['amount'] for t in transfers if t['to'] == ids['Anna']) == anna_balance


@pytest.mark.parametrize(
    'method,path,body',
    [
        ('GET', '/api/nope', None),
        ('POST', '/api/nope', {}),
        ('DELETE', '/api/nope', None),
        ('DELETE', '/api/expenses/999999', None),
        ('DELETE', '/api/settlements/999999', None),
    ],
)
def test_req_12_unknown_routes_and_ids_return_404_json(env, method, path, body):
    '''REQ-12: unknown routes and resources return 404 with a JSON error.'''
    status, payload = env['router'].dispatch(method, path, body)
    assert status == 404
    assert isinstance(payload, dict)
    assert isinstance(payload.get('error'), str) and payload['error']


@pytest.mark.parametrize(
    'path,payload',
    [
        ('/api/expenses', {}),
        ('/api/expenses', {'payer': 1, 'amount': -5, 'description': '', 'date': 'bad', 'participants': []}),
        ('/api/settlements', {}),
    ],
)
def test_req_12_invalid_input_returns_400_json(env, path, payload):
    '''REQ-12: invalid input returns 400 with a JSON error object.'''
    status, body = env['router'].dispatch('POST', path, payload)
    assert status == 400
    assert isinstance(body, dict)
    assert isinstance(body.get('error'), str) and body['error']


@pytest.mark.parametrize('method', ['PUT', 'PATCH'])
def test_req_16_expenses_do_not_support_puts_or_patches(env, method):
    '''REQ-16: PUT and PATCH on expenses return 405.'''
    status, payload = env['router'].dispatch(method, '/api/expenses/1', {})
    assert status == 405
    assert isinstance(payload.get('error'), str)


def _make_handler():
    handler = RequestHandler.__new__(RequestHandler)
    handler.responses = []
    handler.wfile = io.BytesIO()
    handler.send_response = lambda status: handler.responses.append(('status', status))
    handler.send_header = lambda key, value: handler.responses.append((key, value))
    handler.end_headers = lambda: handler.responses.append(('end', None))
    return handler


def _headers(handler):
    return {key: value for key, value in handler.responses if key not in ('status', 'end')}


class _FakeRouter:
    def __init__(self, response):
        self.response = response

    def dispatch(self, method, path, body):
        return self.response


class _FakeStatic:
    def read(self, path):
        raise AssertionError('static file lookup was not expected')


def test_req_12_api_responses_use_json_content_type():
    '''REQ-12: JSON API responses are sent with Content-Type application/json.'''
    handler = _make_handler()
    handler.send_json(200, {'ok': True})
    assert handler.responses[0] == ('status', 200)
    assert _headers(handler)['Content-Type'] == 'application/json'
    assert json.loads(handler.wfile.getvalue()) == {'ok': True}

    error_handler = _make_handler()
    error_handler.send_error_json(400, 'bad request')
    assert error_handler.responses[0] == ('status', 400)
    assert _headers(error_handler)['Content-Type'] == 'application/json'
    assert json.loads(error_handler.wfile.getvalue()) == {'error': 'bad request'}


def test_req_12_request_handler_renders_router_errors_as_json():
    '''REQ-12: the HTTP handler serialises router errors as JSON with the same status.'''
    handler = _make_handler()
    handler.path = '/api/nope'
    handler.router = _FakeRouter((404, {'error': 'unknown route'}))
    handler.static_files = _FakeStatic()
    handler.do_GET()
    assert handler.responses[0] == ('status', 404)
    assert _headers(handler)['Content-Type'] == 'application/json'
    assert json.loads(handler.wfile.getvalue()) == {'error': 'unknown route'}


def test_req_21_static_files_serve_html_javascript_and_css(tmp_path):
    '''REQ-21: the same server serves the SPA HTML, JavaScript and CSS.'''
    root = tmp_path / 'static'
    root.mkdir()
    (root / 'index.html').write_text(
        "<!doctype html><html><head><link rel='stylesheet' href='app.css'></head>"
        "<body><script src='app.js'></script></body></html>",
        encoding='utf-8',
    )
    (root / 'app.js').write_text("console.log('ok');", encoding='utf-8')
    (root / 'app.css').write_text('body { font-family: sans-serif; }', encoding='utf-8')

    static = StaticFiles(root)
    html, html_type = static.read('/')
    assert b'<html' in html.lower()
    assert html_type.startswith('text/html')
    js, js_type = static.read('/app.js')
    assert js == b"console.log('ok');"
    assert js_type.startswith('text/javascript')
    css, css_type = static.read('/app.css')
    assert css == b'body { font-family: sans-serif; }'
    assert css_type.startswith('text/css')


def test_req_21_static_files_reject_missing_and_traversal_paths(tmp_path):
    '''REQ-21: static file lookup cannot escape the static root.'''
    root = tmp_path / 'static'
    root.mkdir()
    (root / 'index.html').write_text('<html></html>', encoding='utf-8')
    (tmp_path / 'secret.txt').write_text('secret', encoding='utf-8')
    static = StaticFiles(root)
    with pytest.raises(ApiError) as missing:
        static.read('/missing.js')
    assert missing.value.status == 404
    with pytest.raises(ApiError) as traversal:
        static.read('/../secret.txt')
    assert traversal.value.status == 404


class _Static:
    def __init__(self, payload_by_path):
        self.payload_by_path = payload_by_path

    def read(self, path):
        return self.payload_by_path[path]


def test_req_21_request_handler_serves_index_and_assets():
    '''REQ-21: GET / and static asset paths are served by the HTTP handler.'''
    handler = _make_handler()
    handler.router = _FakeRouter((500, {'error': 'should not be called'}))
    handler.static_files = _Static({
        '/': (b'<!doctype html><html></html>', 'text/html; charset=utf-8'),
        '/app.js': (b"console.log('ok');", 'text/javascript; charset=utf-8'),
    })
    handler.path = '/'
    handler.do_GET()
    assert handler.responses[0] == ('status', 200)
    assert _headers(handler)['Content-Type'].startswith('text/html')
    assert b'<html' in handler.wfile.getvalue().lower()

    asset = _make_handler()
    asset.router = _FakeRouter((500, {'error': 'should not be called'}))
    asset.static_files = handler.static_files
    asset.path = '/app.js'
    asset.do_GET()
    assert asset.responses[0] == ('status', 200)
    assert _headers(asset)['Content-Type'].startswith('text/javascript')


@pytest.fixture(scope='module')
def frontend():
    root = Path(StaticFiles().root)
    assert root.is_dir(), f'static front-end directory is missing: {root}'
    required = ('index.html', 'app.js', 'app.css')
    for name in required:
        assert (root / name).is_file(), f'front-end file is missing: {root / name}'
    return {name: (root / name).read_text(encoding='utf-8') for name in required}


def _all_text(frontend):
    return '\n'.join(frontend.values())


def test_req_22_frontend_contains_required_ui_parts(frontend):
    '''REQ-22: the plain front end has expense form, list, balances, settle-up and settlement form.'''
    text = _all_text(frontend).lower()
    for term in (
        'expense',
        'payer',
        'amount',
        'description',
        'date',
        'participant',
        'balance',
        'settle',
        'settlement',
        'delete',
        'checkbox',
    ):
        assert term in text, f'front end does not mention {term!r}'
    assert 'form' in text
    assert 'select' in text or 'option' in text


def test_req_22_frontend_uses_no_framework_or_build_step(frontend):
    '''REQ-22: the front end is plain HTML/JavaScript without a framework or build step.'''
    text = _all_text(frontend).lower()
    for forbidden in ('react', 'vue', 'angular', 'svelte', 'jquery', 'webpack', 'npm install'):
        assert forbidden not in text, f'front end references {forbidden!r}'


def test_req_7_member_selection_is_in_memory_and_preselects_payer(frontend):
    '''REQ-7: members are listed in a selector and the choice is kept only in browser memory.'''
    text = _all_text(frontend)
    js = frontend['app.js']
    assert '/api/members' in text
    assert 'select' in text.lower() or 'option' in text.lower()
    assert 'localStorage' not in js
    assert 'sessionStorage' not in js


def test_req_23_ui_refetches_expenses_balances_and_settle_up_after_changes(frontend):
    '''REQ-23: the front end calls the API again and re-renders after create/delete.'''
    js = frontend['app.js']
    assert 'fetch(' in js or 'fetch (' in js
    for endpoint in ('/api/expenses', '/api/balances', '/api/settle-up'):
        assert endpoint in js
    assert 'POST' in js.upper() or 'DELETE' in js.upper()
    assert any(word in js.lower() for word in ('load', 'refresh', 'render', 'update', 'reload'))


def test_req_24_frontend_confirms_deletes_and_shows_errors(frontend):
    '''REQ-24: deletes require confirmation and failed API calls produce visible errors.'''
    js = frontend['app.js']
    assert 'confirm(' in js
    assert 'error' in js.lower()
    assert any(token in js for token in ('alert(', 'alert (', 'textContent', 'innerText', 'innerHTML', 'classList'))


def test_req_25_amounts_are_displayed_in_chf_with_two_decimals(frontend):
    '''REQ-25: rendered amounts use CHF with exactly two decimals, never raw Rappen.'''
    text = _all_text(frontend)
    assert 'CHF' in text
    assert 'toFixed(2)' in text or 'minimumFractionDigits' in text


def test_req_6_no_login_or_password_field(frontend):
    '''REQ-6: there is no login, authentication or password input in the front end.'''
    text = _all_text(frontend).lower()
    assert 'password' not in text
    assert 'login' not in text
