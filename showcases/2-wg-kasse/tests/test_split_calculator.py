"""Tests for SplitCalculator.

REQ-8  split equally among exactly the selected sharers
REQ-9  amounts are integer Rappen, no floating point rounding error
REQ-10 remainder of 1 Rappen goes to the earliest sharers, sum is exact
"""

import pytest

from app.calculators import SplitCalculator


def test_req_8_split_equally_among_exactly_the_selected_sharers():
    """REQ-8: each sharer's share is the expense amount divided by the number of sharers."""
    calculator = SplitCalculator()
    ordered = calculator.order_sharers([3, 1, 2])
    shares = calculator.split(900, ordered)
    assert shares == {1: 300, 2: 300, 3: 300}
    # a flatmate that was not selected as sharer must not receive a share
    assert 4 not in shares
    assert sum(shares.values()) == 900


def test_req_8_only_selected_sharers_receive_a_share():
    """REQ-8: exactly the flatmates selected as sharers are part of the split."""
    calculator = SplitCalculator()
    shares = calculator.split(1000, calculator.order_sharers([2, 5]))
    assert set(shares) == {2, 5}
    assert shares[2] == 500
    assert shares[5] == 500


def test_req_9_shares_are_integers_in_rappen():
    """REQ-9: monetary amounts are stored as integer Rappen, never as floats."""
    calculator = SplitCalculator()
    shares = calculator.split(10000, calculator.order_sharers([1, 3, 4]))
    assert all(isinstance(share, int) and not isinstance(share, bool) for share in shares.values())
    assert sum(shares.values()) == 10000


@pytest.mark.parametrize(
    "amount_rappen,sharer_ids,expected",
    [
        (1000, [1, 2, 3], {1: 334, 2: 333, 3: 333}),
        (10, [1, 2, 3, 4], {1: 3, 2: 3, 3: 2, 4: 2}),
        (100, [1, 2, 3, 4, 5, 6], {1: 17, 2: 17, 3: 17, 4: 17, 5: 16, 6: 16}),
        (7, [2, 4, 6], {2: 3, 4: 2, 6: 2}),
        (1, [5, 2, 9], {2: 1, 5: 0, 9: 0}),
    ],
)
def test_req_10_remainder_rappen_goes_to_the_earliest_sharers(amount_rappen, sharer_ids, expected):
    """REQ-10: distribute the remainder of 1 Rappen to the earliest sharers in the order."""
    calculator = SplitCalculator()
    shares = calculator.split(amount_rappen, calculator.order_sharers(sharer_ids))
    assert shares == expected
    assert sum(shares.values()) == amount_rappen


def test_req_10_ordering_is_ascending_by_flatmate_id_and_deduplicated():
    """REQ-10: the flattened sharer ordering is ascending by flatmate id."""
    calculator = SplitCalculator()
    assert calculator.order_sharers([9, 4, 7, 4]) == [4, 7, 9]
    assert calculator.order_sharers([2]) == [2]


@pytest.mark.parametrize("amount_rappen", list(range(1, 60)))
def test_req_10_shares_always_sum_to_the_amount(amount_rappen):
    """REQ-10: the sum of all shares always equals the expense amount exactly."""
    calculator = SplitCalculator()
    for count in range(1, 8):
        sharer_ids = list(range(2, 2 + count))
        shares = calculator.split(amount_rappen, calculator.order_sharers(sharer_ids))
        assert sum(shares.values()) == amount_rappen
        # nothing may deviate by more than one Rappen from an equal split
        assert max(shares.values()) - min(shares.values()) <= 1


def test_req_8_split_requires_at_least_one_sharer():
    """REQ-8: an empty sharer list cannot be split."""
    calculator = SplitCalculator()
    with pytest.raises(ValueError):
        calculator.split(1000, [])
