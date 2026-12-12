# Tests for REQ-1, REQ-2, REQ-3, REQ-4, REQ-5, REQ-10, REQ-18, REQ-19, REQ-27
import ast
import sqlite3
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

import app
from app.app_server import AppServer
from app.config import Config
from app.database import Database
from app.errors import ApiError
from app.expense_repository import ExpenseRepository
from app.member_repository import MemberRepository
from app.money import Money
from app.services import BalanceService, ExpenseService
from app.settlement_calculator import SettlementCalculator
from app.settlement_repository import SettlementRepository


def test_req_1_application_uses_only_stdlib_imports():
    '''REQ-1: the application runs on the Python standard library alone.'''
    app_dir = Path(app.__file__).resolve().parent
    allowed = set(getattr(sys, 'stdlib_module_names', set())) | {'app', '__future__'}
    for source in app_dir.glob('*.py'):
        tree = ast.parse(source.read_text(encoding='utf-8'), filename=str(source))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root = alias.name.split('.', 1)[0]
                    assert root in allowed, f'third-party import {root!r} in {source}'
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    continue
                root = (node.module or '').split('.', 1)[0]
                assert root in allowed, f'third-party import {root!r} in {source}'


def test_req_2_config_defaults_to_localhost_port_8000_and_data_db():
    '''REQ-2/REQ-3: defaults are localhost, port 8000 and data.db next to the server.'''
    config = Config()
    assert config.host in ('127.0.0.1', 'localhost')
    assert config.port == 8000
    assert Path(config.db_path).name == 'data.db'
    assert Path(config.db_path).parent == Path(app.__file__).resolve().parent


def test_req_2_port_and_db_overridable_from_environment(monkeypatch, tmp_path):
    '''REQ-2/REQ-3: the listening port and database path are configurable.'''
    db_path = tmp_path / 'from-env.db'
    monkeypatch.setenv('FLATSHARE_PORT', '8123')
    monkeypatch.setenv('FLATSHARE_DB', str(db_path))
    config = Config.from_env()
    assert config.port == 8123
    assert config.db_path == str(db_path)


def test_req_2_port_and_db_overridable_from_command_line(tmp_path):
    '''REQ-2/REQ-3: command-line arguments override the default port and database.'''
    db_path = tmp_path / 'from-cli.db'
    config = Config.load(['--port', '8234', '--db', str(db_path)])
    assert config.port == 8234
    assert config.db_path == str(db_path)


@pytest.mark.parametrize('bad_port', ['0', '65536', 'not-a-number'])
def test_req_2_invalid_port_is_rejected(bad_port):
    '''REQ-2: ports outside 1..65535 are rejected.'''
    with pytest.raises(ValueError):
        Config(port=bad_port)


def test_req_2_server_is_built_for_localhost(monkeypatch, tmp_path):
    '''REQ-2: the HTTP server is bound to the configured localhost address.'''
    captured = {}

    class FakeHTTPServer:
        def __init__(self, address, handler):
            captured['address'] = address
            captured['handler'] = handler

    monkeypatch.setattr('app.app_server.HTTPServer', FakeHTTPServer)
    config = Config(host='127.0.0.1', port=8000, db_path=tmp_path / 'data.db')
    server = AppServer(config).build_server()
    assert captured['address'] == ('127.0.0.1', 8000)
    assert isinstance(server, FakeHTTPServer)


def test_req_4_initialize_creates_all_required_tables(tmp_path):
    '''REQ-4: startup creates members, expenses, expense participants and settlements tables.'''
    db = Database(tmp_path / 'fresh.db')
    db.connect()
    db.initialize()
    try:
        tables = {
            row['name']
            for row in db.query("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        assert {'members', 'expenses', 'expense_participants', 'settlements'} <= tables
        db.initialize()
    finally:
        db.close()


def test_req_5_first_start_seeds_four_to_six_unique_non_empty_members(tmp_path):
    '''REQ-5: the first start seeds 4-6 members with unique non-empty names.'''
    db = Database(tmp_path / 'members.db')
    db.connect()
    db.initialize()
    try:
        repo = MemberRepository(db)
        seeded = repo.seed_members()
        assert 4 <= len(seeded) <= 6
        names = [member['name'] for member in seeded]
        assert len(names) == len(set(names))
        assert all(name.strip() for name in names)
        assert repo.seed_members() == seeded
    finally:
        db.close()


def test_req_5_member_names_are_enforced_unique_and_non_empty(tmp_path):
    '''REQ-5: the database rejects duplicate or blank member names.'''
    db = Database(tmp_path / 'members-unique.db')
    db.connect()
    db.initialize()
    try:
        seeded = MemberRepository(db).seed_members()
        with pytest.raises(sqlite3.IntegrityError):
            db.execute('INSERT INTO members (name) VALUES (?)', (seeded[0]['name'],))
        with pytest.raises(sqlite3.IntegrityError):
            db.execute('INSERT INTO members (name) VALUES (?)', ('   ',))
    finally:
        db.close()


def test_req_3_data_survives_reopening_the_sqlite_file(tmp_path):
    '''REQ-3: data persisted in the configured SQLite file survives a restart.'''
    db_path = tmp_path / 'persistent.db'
    first = Database(db_path)
    first.connect()
    first.initialize()
    seeded = MemberRepository(first).seed_members()
    payer = seeded[0]
    ExpenseRepository(first).insert_expense(
        payer['id'], 1000, 'Pizza', '2024-01-01', {payer['id']: 1000}
    )
    first.close()

    second = Database(db_path)
    second.connect()
    second.initialize()
    try:
        assert [m['name'] for m in MemberRepository(second).list_members()] == [
            m['name'] for m in seeded
        ]
        expenses = ExpenseRepository(second).list_expenses()
        assert len(expenses) == 1
    finally:
        second.close()


@pytest.mark.parametrize(
    'value,rappen',
    [('12.50', 1250), (12.5, 1250), ('0.01', 1), (1, 100), ('1.20', 120)],
)
def test_req_10_convert_chf_to_integer_rappen(value, rappen):
    '''REQ-10: amounts are handled as integer Rappen.'''
    assert Money().to_rappen(value) == rappen


@pytest.mark.parametrize('value', ['12.50', 12.5, '0.01', 1, '1.2'])
def test_req_19_valid_amount_is_accepted(value):
    '''REQ-19: positive CHF amounts with at most two decimals are valid.'''
    assert Money().valid_amount(value) is True


@pytest.mark.parametrize('value', [0, -1, 'abc', True, None, '1.234', '  '])
def test_req_19_invalid_amount_is_rejected(value):
    '''REQ-19: zero, negative and over-precise amounts are invalid.'''
    assert Money().valid_amount(value) is False


@pytest.mark.parametrize('value', ['abc', True, None, '  '])
def test_req_19_to_rappen_rejects_non_numeric_values(value):
    '''REQ-19: non-numeric amounts cannot be converted to Rappen.'''
    with pytest.raises(ApiError) as exc:
        Money().to_rappen(value)
    assert exc.value.status == 400


def test_req_10_split_is_equal_and_uses_alphabetical_remainder():
    '''REQ-10: remainder Rappen go one at a time in alphabetical member order.'''
    participants = [
        {'id': 3, 'name': 'Chiara'},
        {'id': 1, 'name': 'Anna'},
        {'id': 2, 'name': 'Ben'},
    ]
    shares = Money().split(10000, participants)
    assert shares == {1: 3334, 2: 3333, 3: 3333}
    assert sum(shares.values()) == 10000


def test_req_10_split_small_amount_sums_exactly():
    '''REQ-10: shares always sum exactly to the expense amount.'''
    participants = [
        {'id': 1, 'name': 'Anna'},
        {'id': 2, 'name': 'Ben'},
        {'id': 3, 'name': 'Chiara'},
    ]
    shares = Money().split(1, participants)
    assert shares == {1: 1, 2: 0, 3: 0}
    assert sum(shares.values()) == 1


def test_req_10_split_even_amount_has_no_remainder():
    '''REQ-10: an evenly divisible amount gives every participant an equal share.'''
    participants = [
        {'id': 1, 'name': 'Anna'},
        {'id': 2, 'name': 'Ben'},
        {'id': 3, 'name': 'Chiara'},
        {'id': 4, 'name': 'David'},
    ]
    assert Money().split(10000, participants) == {1: 2500, 2: 2500, 3: 2500, 4: 2500}


def test_req_10_split_with_no_participants_returns_empty():
    '''REQ-10: splitting without participants produces no shares.'''
    assert Money().split(100, []) == {}


def test_req_18_app_server_wires_a_settlement_calculator(tmp_path):
    '''REQ-18: the server wires its own SettlementCalculator into the balance service.'''
    server = AppServer(Config(host='127.0.0.1', port=8000, db_path=tmp_path / 'wiring.db'))
    calculator = server.router.balance_service.calculator
    assert isinstance(calculator, SettlementCalculator)


def test_req_27_guarded_connection_handles_concurrent_writes(tmp_path):
    '''REQ-27: concurrent requests do not corrupt data or produce inconsistent balances.'''
    db = Database(tmp_path / 'concurrent.db')
    db.connect()
    db.initialize()
    try:
        members = MemberRepository(db)
        seeded = members.seed_members()
        member_ids = [member['id'] for member in seeded]
        expenses = ExpenseRepository(db)
        service = ExpenseService(expenses, members, Money())

        def create(index):
            return service.create_expense({
                'payer': member_ids[index % len(member_ids)],
                'amount': '1.00',
                'description': f'Concurrent {index}',
                'date': '2024-01-01',
                'participants': member_ids,
            })

        with ThreadPoolExecutor(max_workers=8) as pool:
            created = list(pool.map(create, range(40)))

        assert len(created) == 40
        listed = expenses.list_expenses()
        assert len(listed) == 40
        assert len({expense['id'] for expense in listed}) == 40
        balances = BalanceService(
            members, expenses, SettlementRepository(db), SettlementCalculator()
        ).balances()
        assert sum(balance['balance_rappen'] for balance in balances) == 0
    finally:
        db.close()
