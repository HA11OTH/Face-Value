import numpy as np
import pytest

from face_value import margin

ODDS = np.array([1.50, 4.20, 7.00])  # a favourite and two long shots, with a margin


@pytest.mark.parametrize("method", margin.METHODS)
def test_fair_probabilities_add_up_to_one(method):
    p = margin.remove_margin(ODDS, method)
    assert p.sum() == pytest.approx(1.0)
    assert (p > 0).all()


@pytest.mark.parametrize("method", margin.METHODS)
def test_odds_with_no_margin_are_left_alone(method):
    p = margin.remove_margin([2.0, 4.0, 4.0], method)
    assert p == pytest.approx([0.5, 0.25, 0.25])


def test_the_overround_is_how_far_inverse_odds_pass_one():
    assert margin.overround([2.0, 4.0, 4.0]) == pytest.approx(0.0)
    assert margin.overround(ODDS) == pytest.approx(1 / 1.5 + 1 / 4.2 + 1 / 7.0 - 1)


def test_proportional_divides_by_the_sum():
    pi = 1 / ODDS
    assert margin.proportional(ODDS) == pytest.approx(pi / pi.sum())


def test_power_recovers_probabilities_that_were_raised_to_a_power():
    truth = np.array([0.55, 0.28, 0.17])
    quoted_odds = 1.0 / truth ** (1 / 1.08)  # inverse odds are truth to the power 1/1.08
    assert margin.power(quoted_odds) == pytest.approx(truth, abs=1e-8)


def test_shin_and_power_take_more_off_the_long_shots_than_proportional():
    prop = margin.proportional(ODDS)
    for method in (margin.power, margin.shin):
        p = method(ODDS)
        assert p[0] > prop[0]
        assert p[2] < prop[2]


def test_rows_are_handled_together_and_agree_with_one_at_a_time():
    table = np.array([[1.50, 4.20, 7.00], [2.30, 3.30, 3.30], [4.50, 3.60, 1.85]])
    for method in margin.METHODS:
        together = margin.remove_margin(table, method)
        assert together.shape == (3, 3)
        for row, odds in zip(together, table, strict=True):
            assert row == pytest.approx(margin.remove_margin(odds, method))


def test_an_unknown_method_is_an_error_that_lists_the_choices():
    with pytest.raises(ValueError, match="proportional, power, shin"):
        margin.remove_margin(ODDS, "guess")
