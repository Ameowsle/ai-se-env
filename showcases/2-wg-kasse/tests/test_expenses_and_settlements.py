# Tests for REQ-8, REQ-9, REQ-13, REQ-14, REQ-15, REQ-16, REQ-17, REQ-18, REQ-19, REQ-20, REQ-26
from datetime import date

import pytest

from app.api_router import ApiRouter
from app.database import Database
from app.errors import ApiError
from app.expense_repository import ExpenseRepository
from app.member_repository import MemberRepository
from app.money import Money
from app.services import BalanceService, ExpenseService, SettlementService
from app.settlement_calculator import SettlementCalculator
from app.settlement_repository import SettlementRepository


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
    router = ApiRouter(
        members,
        expense_service,
        settlement_service,
        balance_service,
    )
    yield {
        'db': db,
        'members': members,
        'expenses': expenses,
        'settlements': settlements,
        'money': money,
        'calculator': calculator,
        'balance_service': balance_service,
        'expense_service': expense_service,
        'settlement_service': settlement_service,
        'router': router,
    }
    db.close()


def _ids(env):
    return {member['name']: member['id'] for member in env['members'].list_members()}


def _expense_payload(
    env,
    payer='Anna',
    amount='10.00',
    description='Pizza',
    date_value='2024-05-01',
    participants=('Anna', 'Ben', 'Chiara'),
):
    ids = _ids(env)
    return {
        'payer': ids[payer],
        'amount': amount,
        'description': description,
        'date': date_value,
        'participants': [ids[name] for name in participants],
    }


def _settlement_payload(env, from_name='Ben', to_name='Anna', amount='3.50', date_value='2024-03-01'):
    ids = _ids(env)
    return {
        'from': ids[from_name],
        'to': ids[to_name],
        'amount': amount,
        'date': date_value,
    }


def _balance(id_, name, rappen):
    return {
        'id': id_,
        'name': name,
        'balance_rappen': rappen,
        'balance': rappen / 100,
    }


def _apply(transfers, balances):
    net = {entry['id']: entry['balance_rappen'] for entry in balances}
    for transfer in transfers:
        net[transfer['from']] += transfer['amount']
        net[transfer['to']] -= transfer['amount']
    return net


class _RecordingCalculator:
    def __init__(self, transfers):
        self.transfers = transfers
        self.calls = []

    def suggest_transfers(self, balances):
        self.calls.append(balances)
        return self.transfers


class _StubMembers:
    def list_members(self):
        return [{'id': 1, 'name': 'Anna'}, {'id': 2, 'name': 'Ben'}]


class _StubExpenses:
    def list_expenses(self):
        return [
            {
                'id': 1,
                'payer_id': 1,
                'amount_rappen': 1000,
                'participants': [
                    {'id': 1, 'name': 'Anna', 'share_rappen': 500},
                    {'id': 2, 'name': 'Ben', 'share_rappen': 500},
                ],
            }
        ]


class _StubSettlements:
    def list_settlements(self):
        return []


def test_req_13_create_expense_returns_201_payload_via_router(env):
    '''REQ-13: POST /api/expenses stores a valid expense and returns it with shares.'''
    status, expense = env['router'].dispatch('POST', '/api/expenses', _expense_payload(env))
    assert status == 201
    assert expense['amount_rappen'] == 1000
    assert expense['description'] == 'Pizza'
    assert expense['date'] == '2024-05-01'
    assert expense['payer']['name'] == 'Anna'
    assert {p['name']: p['share_rappen'] for p in expense['participants']} == {
        'Anna': 334,
        'Ben': 333,
        'Chiara': 333,
    }
    assert sum(p['share_rappen'] for p in expense['participants']) == 1000


def test_req_8_date_defaults_to_today(env):
    '''REQ-8: an omitted date defaults to today in ISO format.'''
    payload = _expense_payload(env)
    payload.pop('date')
    expense = env['expense_service'].create_expense(payload)
    assert expense['date'] == date.today().isoformat()


def test_req_8_description_is_stored_trimmed(env):
    '''REQ-8: the description is non-empty text and is stored trimmed.'''
    expense = env['expense_service'].create_expense(_expense_payload(env, description='  Pizza  '))
    assert expense['description'] == 'Pizza'


@pytest.mark.parametrize(
    'field,value',
    [
        ('payer', None),
        ('amount', 0),
        ('amount', '-1'),
        ('amount', '1.234'),
        ('amount', 'not-a-number'),
        ('description', ''),
        ('description', '   '),
        ('date', '2024-13-01'),
        ('date', '01.01.2024'),
        ('participants', []),
        ('participants', None),
        ('participants', 'not-a-list'),
    ],
)
def test_req_13_invalid_expense_is_rejected_with_400(env, field, value):
    '''REQ-13: invalid expense fields are rejected with HTTP 400.'''
    payload = _expense_payload(env)
    payload[field] = value
    with pytest.raises(ApiError) as exc:
        env['expense_service'].create_expense(payload)
    assert exc.value.status == 400


def test_req_13_unknown_payer_is_rejected_with_400(env):
    '''REQ-13: an unknown payer member id is rejected with HTTP 400.'''
    ids = _ids(env)
    payload = _expense_payload(env)
    payload['payer'] = 999999
    payload['participants'] = [999999, ids['Anna']]
    with pytest.raises(ApiError) as exc:
        env['expense_service'].create_expense(payload)
    assert exc.value.status == 400


def test_req_13_unknown_participant_is_rejected_with_400(env):
    '''REQ-13: an unknown participant member id is rejected with HTTP 400.'''
    ids = _ids(env)
    payload = _expense_payload(env)
    payload['participants'] = [ids['Anna'], 999999]
    with pytest.raises(ApiError) as exc:
        env['expense_service'].create_expense(payload)
    assert exc.value.status == 400


def test_req_9_payer_must_be_a_participant(env):
    '''REQ-9: the payer must be included in the participant list.'''
    ids = _ids(env)
    payload = _expense_payload(env, participants=('Ben', 'Chiara'))
    payload['payer'] = ids['Anna']
    with pytest.raises(ApiError) as exc:
        env['expense_service'].create_expense(payload)
    assert exc.value.status == 400
    assert 'payer' in exc.value.message.lower()


def test_req_14_expenses_are_newest_first_by_date_then_creation(env):
    '''REQ-14: GET /api/expenses returns newest by date, then newest creation first.'''
    service = env['expense_service']
    service.create_expense(_expense_payload(env, description='Old', date_value='2024-01-01'))
    service.create_expense(_expense_payload(env, description='Same day first', date_value='2024-02-01'))
    service.create_expense(_expense_payload(env, description='Same day second', date_value='2024-02-01'))
    status, listed = env['router'].dispatch('GET', '/api/expenses')
    assert status == 200
    assert [expense['description'] for expense in listed] == [
        'Same day second',
        'Same day first',
        'Old',
    ]
    for expense in listed:
        assert {'id', 'payer', 'amount', 'description', 'date', 'participants'} <= set(expense)
        assert sum(p['share_rappen'] for p in expense['participants']) == expense['amount_rappen']


def test_req_15_delete_expense_removes_shares_and_returns_204(env):
    '''REQ-15: DELETE /api/expenses/{id} removes the expense and its shares.'''
    expense = env['expense_service'].create_expense(_expense_payload(env))
    status, payload = env['router'].dispatch('DELETE', f"/api/expenses/{expense['id']}")
    assert status == 204
    assert payload is None
    assert env['expenses'].list_expenses() == []
    remaining = env['db'].query('SELECT COUNT(*) AS c FROM expense_participants')
    assert remaining[0]['c'] == 0
    status, payload = env['router'].dispatch('DELETE', f"/api/expenses/{expense['id']}")
    assert status == 404
    assert 'error' in payload


def test_req_16_put_and_patch_on_expenses_return_405(env):
    '''REQ-16: expenses cannot be edited; PUT and PATCH return 405.'''
    expense = env['expense_service'].create_expense(_expense_payload(env))
    for method in ('PUT', 'PATCH'):
        status, payload = env['router'].dispatch(method, f"/api/expenses/{expense['id']}", {})
        assert status == 405
        assert 'error' in payload


def test_req_17_balances_follow_paid_minus_share_plus_settlements(env):
    '''REQ-17: balances are paid minus shares plus settlements paid minus received.'''
    ids = _ids(env)
    expense_service = env['expense_service']
    expense_service.create_expense({
        'payer': ids['Anna'],
        'amount': '10.00',
        'description': 'Dinner',
        'date': '2024-01-01',
        'participants': [ids['Anna'], ids['Ben'], ids['Chiara']],
    })
    expense_service.create_expense({
        'payer': ids['Ben'],
        'amount': '6.00',
        'description': 'Taxi',
        'date': '2024-01-02',
        'participants': [ids['Ben'], ids['Chiara']],
    })
    env['settlement_service'].create_settlement({
        'from': ids['Ben'],
        'to': ids['Anna'],
        'amount': '0.33',
        'date': '2024-01-03',
    })
    balances = {b['name']: b['balance_rappen'] for b in env['balance_service'].balances()}
    assert balances == {'Anna': 633, 'Ben': 0, 'Chiara': -633, 'David': 0, 'Elena': 0}
    assert sum(balances.values()) == 0


def test_req_17_all_members_are_listed_even_with_zero_balance(env):
    '''REQ-17: every member appears in the balance overview.'''
    balances = env['balance_service'].balances()
    members = env['members'].list_members()
    assert len(balances) == len(members)
    assert {b['name'] for b in balances} == {m['name'] for m in members}
    assert all(b['balance_rappen'] == 0 for b in balances)
    assert all(b['balance'] == 0.0 for b in balances)


def test_req_18_settle_up_matches_largest_debtor_with_largest_creditor():
    '''REQ-18: greedy settle-up matches the largest debtor with the largest creditor.'''
    balances = [
        _balance(1, 'Anna', 500),
        _balance(2, 'Ben', 400),
        _balance(3, 'Chiara', -600),
        _balance(4, 'David', -300),
    ]
    transfers = SettlementCalculator().suggest_transfers(balances)
    assert [(t['from'], t['to'], t['amount']) for t in transfers] == [
        (3, 1, 500),
        (3, 2, 100),
        (4, 2, 300),
    ]
    for transfer in transfers:
        assert {'from', 'to', 'amount'} <= set(transfer)
        assert transfer['amount'] > 0
    assert all(value == 0 for value in _apply(transfers, balances).values())


def test_req_18_ties_are_broken_alphabetically():
    '''REQ-18: equal-sized debts and credits are matched alphabetically.'''
    balances = [
        _balance(4, 'David', -100),
        _balance(2, 'Ben', 100),
        _balance(3, 'Chiara', -100),
        _balance(1, 'Anna', 100),
    ]
    transfers = SettlementCalculator().suggest_transfers(balances)
    assert [(t['from'], t['to'], t['amount']) for t in transfers] == [
        (3, 1, 100),
        (4, 2, 100),
    ]


def test_req_18_no_transfers_when_balances_are_zero():
    '''REQ-18: no transfers are suggested when everyone is settled up.'''
    balances = [_balance(1, 'Anna', 0), _balance(2, 'Ben', 0)]
    assert SettlementCalculator().suggest_transfers(balances) == []


def test_req_18_settlement_calculator_returns_at_most_n_minus_one_transfers():
    '''REQ-18: at most n-1 transfers are suggested for n members with a non-zero balance.'''
    calculator = SettlementCalculator()
    cases = [
        [_balance(1, 'Anna', 1000), _balance(2, 'Ben', -1000)],
        [_balance(1, 'Anna', 700), _balance(2, 'Ben', 300), _balance(3, 'Chiara', -1000)],
        [
            _balance(1, 'Anna', 333),
            _balance(2, 'Ben', 333),
            _balance(3, 'Chiara', 334),
            _balance(4, 'David', -1000),
        ],
        [
            _balance(1, 'Anna', 700),
            _balance(2, 'Ben', 500),
            _balance(3, 'Chiara', -400),
            _balance(4, 'David', -500),
            _balance(5, 'Elena', -300),
            _balance(6, 'Fabian', 0),
        ],
    ]
    for balances in cases:
        transfers = calculator.suggest_transfers(balances)
        non_zero = [b for b in balances if b['balance_rappen'] != 0]
        assert len(transfers) <= len(non_zero) - 1
        assert all(transfer['amount'] > 0 for transfer in transfers)


def test_req_18_settlement_calculator_leaves_all_balances_zero():
    '''REQ-18: applying the suggested transfers leaves every member at zero.'''
    balances = [
        _balance(1, 'Anna', 700),
        _balance(2, 'Ben', 500),
        _balance(3, 'Chiara', -400),
        _balance(4, 'David', -500),
        _balance(5, 'Elena', -300),
    ]
    transfers = SettlementCalculator().suggest_transfers(balances)
    assert transfers, 'non-zero balances must produce transfer suggestions'
    net = _apply(transfers, balances)
    assert net == {member['id']: 0 for member in balances}


def test_req_18_balance_service_delegates_to_settlement_calculator():
    '''REQ-18: the balance service delegates settle-up computation to SettlementCalculator.'''
    expected = [{'from': 2, 'to': 1, 'amount': 500}]
    calculator = _RecordingCalculator(expected)
    service = BalanceService(
        _StubMembers(), _StubExpenses(), _StubSettlements(), calculator
    )
    assert service.suggest_transfers() == expected
    assert len(calculator.calls) == 1
    passed = {entry['name']: entry['balance_rappen'] for entry in calculator.calls[0]}
    assert passed == {'Anna': 500, 'Ben': -500}


def test_req_18_settle_up_endpoint_reflects_stored_balances(env):
    '''REQ-18: GET /api/settle-up returns transfers derived from the stored balances.'''
    ids = _ids(env)
    env['expense_service'].create_expense({
        'payer': ids['Anna'],
        'amount': '10.00',
        'description': 'Pizza',
        'date': '2024-05-01',
        'participants': [ids['Anna'], ids['Ben']],
    })
    status, transfers = env['router'].dispatch('GET', '/api/settle-up')
    assert status == 200
    assert [(t['from'], t['to'], t['amount']) for t in transfers] == [
        (ids['Ben'], ids['Anna'], 500)
    ]
    assert sum(b['balance_rappen'] for b in env['balance_service'].balances()) == 0


def test_req_19_record_settlement_and_reflect_in_balances(env):
    '''REQ-19: a settlement is stored and changes balances in the right direction.'''
    ids = _ids(env)
    settlement = env['settlement_service'].create_settlement({
        'from': ids['Ben'],
        'to': ids['Anna'],
        'amount': '3.50',
    })
    assert settlement['amount_rappen'] == 350
    assert settlement['date'] == date.today().isoformat()
    assert settlement['from']['name'] == 'Ben'
    assert settlement['to']['name'] == 'Anna'
    balances = {b['name']: b['balance_rappen'] for b in env['balance_service'].balances()}
    assert balances['Ben'] == 350
    assert balances['Anna'] == -350
    assert sum(balances.values()) == 0


@pytest.mark.parametrize(
    'field,value',
    [
        ('from', None),
        ('to', None),
        ('amount', 0),
        ('amount', '-1'),
        ('amount', '1.234'),
        ('amount', 'abc'),
        ('date', '2024-13-01'),
        ('date', '01.01.2024'),
    ],
)
def test_req_19_invalid_settlement_is_rejected_with_400(env, field, value):
    '''REQ-19: invalid settlement input is rejected with HTTP 400.'''
    payload = _settlement_payload(env)
    payload[field] = value
    with pytest.raises(ApiError) as exc:
        env['settlement_service'].create_settlement(payload)
    assert exc.value.status == 400


def test_req_19_self_payment_is_rejected(env):
    '''REQ-19: a member cannot settle a payment with themselves.'''
    ids = _ids(env)
    payload = _settlement_payload(env)
    payload['from'] = ids['Anna']
    payload['to'] = ids['Anna']
    with pytest.raises(ApiError) as exc:
        env['settlement_service'].create_settlement(payload)
    assert exc.value.status == 400


@pytest.mark.parametrize('field', ['from', 'to'])
def test_req_19_unknown_members_are_rejected(env, field):
    '''REQ-19: unknown payer or recipient member ids are rejected.'''
    payload = _settlement_payload(env)
    payload[field] = 999999
    with pytest.raises(ApiError) as exc:
        env['settlement_service'].create_settlement(payload)
    assert exc.value.status == 400


def test_req_20_settlements_are_newest_first_and_deletable(env):
    '''REQ-20: settlements are listed newest first and DELETE removes one.'''
    ids = _ids(env)
    service = env['settlement_service']
    first = service.create_settlement({
        'from': ids['Ben'],
        'to': ids['Anna'],
        'amount': '1.00',
        'date': '2024-01-01',
    })
    second = service.create_settlement({
        'from': ids['Chiara'],
        'to': ids['Anna'],
        'amount': '2.00',
        'date': '2024-02-01',
    })
    third = service.create_settlement({
        'from': ids['David'],
        'to': ids['Anna'],
        'amount': '3.00',
        'date': '2024-02-01',
    })
    status, listed = env['router'].dispatch('GET', '/api/settlements')
    assert status == 200
    assert [s['id'] for s in listed] == [third['id'], second['id'], first['id']]
    status, payload = env['router'].dispatch('DELETE', f"/api/settlements/{second['id']}")
    assert status == 204
    assert payload is None
    status, listed = env['router'].dispatch('GET', '/api/settlements')
    assert [s['id'] for s in listed] == [third['id'], first['id']]
    status, payload = env['router'].dispatch('DELETE', f"/api/settlements/{second['id']}")
    assert status == 404
    assert 'error' in payload


def test_req_20_settlements_cannot_be_edited(env):
    '''REQ-20: recorded settlements cannot be edited with PUT or PATCH.'''
    settlement = env['settlement_service'].create_settlement(_settlement_payload(env))
    for method in ('PUT', 'PATCH'):
        status, payload = env['router'].dispatch(method, f"/api/settlements/{settlement['id']}", {})
        assert status == 405
        assert 'error' in payload


def test_req_26_handles_ten_members_and_hundreds_of_records(env):
    '''REQ-26: the app remains correct with 10 members and several hundred expenses.'''
    db = env['db']
    for index in range(5):
        db.execute('INSERT INTO members (name) VALUES (?)', (f'Extra{index}',))
    members = env['members'].list_members()
    assert len(members) == 10
    member_ids = [member['id'] for member in members]
    for index in range(300):
        env['expense_service'].create_expense({
            'payer': member_ids[index % len(member_ids)],
            'amount': '1.00',
            'description': f'Expense {index}',
            'date': '2024-01-01',
            'participants': member_ids,
        })
    assert len(env['expenses'].list_expenses()) == 300
    balances = env['balance_service'].balances()
    assert len(balances) == 10
    assert sum(balance['balance_rappen'] for balance in balances) == 0
    transfers = env['balance_service'].suggest_transfers()
    assert len(transfers) <= 9
    net = {balance['id']: balance['balance_rappen'] for balance in balances}
    for transfer in transfers:
        net[transfer['from']] += transfer['amount']
        net[transfer['to']] -= transfer['amount']
    assert all(value == 0 for value in net.values())
