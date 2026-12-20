"""Closing line value, on markets built so that the right answer is known."""

import datetime as dt
import math
from collections import defaultdict

import numpy as np
import pytest

from face_value.backtest import Backtest
from face_value.clv import (
    AWAY,
    BANDS,
    MIN_MOVE,
    MIN_VALUE,
    NO_BETS,
    NO_DIFFERENCE,
    NO_MOVE,
    TINY_DIFFERENCE,
    TINY_MOVE,
    TOWARD,
    WORTH_LESS,
    WORTH_MORE,
    Clv,
    clv,
    clv_by_margin,
)
from face_value.margin import METHODS

from .conftest import market_with_earlier_prices


@pytest.fixture(scope="module")
def world():
    return market_with_earlier_prices()


def test_a_model_that_knows_what_the_close_will_say_is_worth_more_than_similar_bets(world):
    r = clv(world, "oracle")
    assert r.verdict == TOWARD and r.value_verdict == WORTH_MORE
    assert r.movement_low > 0.03 and r.value_low > 0.10
    assert r.movement > r.movement_baseline and r.value > r.value_baseline
    assert r.bets == sum(r.by_side) and r.matches == r.scored == world.n


def test_a_model_that_leans_into_the_earlier_prices_mistakes_is_moved_away_from(world):
    r = clv(world, "anti")
    assert r.verdict == AWAY and r.value_verdict == WORTH_LESS
    assert r.movement_high < 0.0 and r.value_high < 0.0


def test_a_model_with_nothing_to_say_shows_nothing_although_the_raw_numbers_look_good(world):
    # The earlier prices are noisier than the close, so a side that starts low tends to rise by the
    # close. Models that pick sides with the most room to rise would look good without skill.
    for name in ("echo", "random"):
        r = clv(world, name)
        assert r.movement > 0.005 and r.value > 0.03, name
        assert r.verdict == NO_MOVE and r.value_verdict == NO_DIFFERENCE, name
        assert abs(r.movement_excess) < 0.004 and abs(r.value_excess) < 0.02, name


def naive(bt, model, threshold, commission, method):
    """The same numbers worked out match by match with plain loops."""
    models = bt.models[model]
    moved, worth, band = {}, {}, {}
    for i in range(bt.n):
        if any(math.isnan(x) for x in bt.early[i]):
            continue
        for s in range(3):
            e, c, o = bt.early_market[method][i][s], bt.market[method][i][s], bt.early[i][s]
            moved[i, s] = c - e
            worth[i, s] = c * (o - 1.0) * (1.0 - commission) - (1.0 - c)
            band[i, s] = sum(e >= edge for edge in BANDS)
    pooled_move, pooled_worth = defaultdict(list), defaultdict(list)
    for key, b in band.items():
        pooled_move[b].append(moved[key])
        pooled_worth[b].append(worth[key])
    bets = []
    for i in range(bt.n):
        if (i, 0) not in moved:
            continue
        edge = [models[i][s] * bt.early[i][s] - 1.0 for s in range(3)]
        s = max(range(3), key=lambda k: edge[k])
        if edge[s] > threshold:
            bets.append((i, s))
    mean = lambda xs: sum(xs) / len(xs)  # noqa: E731
    return {
        "bets": len(bets),
        "movement": mean([moved[b] for b in bets]),
        "movement_baseline": mean([mean(pooled_move[band[b]]) for b in bets]),
        "value": mean([worth[b] for b in bets]),
        "value_baseline": mean([mean(pooled_worth[band[b]]) for b in bets]),
    }


@pytest.mark.parametrize("model", ["oracle", "echo", "random"])
@pytest.mark.parametrize("method", METHODS)
def test_the_array_version_agrees_with_a_loop_written_from_the_definitions(world, model, method):
    small = world.subset(np.arange(world.n) < 700)
    got = clv(small, model, threshold=0.05, commission=0.02, margin=method)
    want = naive(small, model, 0.05, 0.02, method)
    assert got.bets == want["bets"] > 0
    for key in ("movement", "movement_baseline", "value", "value_baseline"):
        assert getattr(got, key) == pytest.approx(want[key], abs=1e-12), key


def tiny():
    """Three matches by hand. The prices carry no margin, so odds are one over probability."""
    early = np.array([[0.55, 0.28, 0.17], [0.42, 0.33, 0.25], [0.5, 0.3, 0.2]])
    close = np.array([[0.60, 0.25, 0.15], [0.40, 0.30, 0.30], [0.5, 0.3, 0.2]])
    model = np.array([[0.65, 0.20, 0.15], [0.35, 0.30, 0.35], [0.9, 0.05, 0.05]])
    shown = early.copy()
    shown[2] = np.nan  # the third match has no earlier price, so it can never be bet on
    return Backtest(
        dates=[dt.date(2020, 1, 1), dt.date(2020, 1, 20), dt.date(2020, 2, 10)],
        home=["a", "b", "c"],
        away=["d", "e", "f"],
        outcomes=np.array([0, 1, 2]),
        odds=1.0 / close,
        market={m: close for m in METHODS},
        models={"m": model},
        margin_method="proportional",
        early=1.0 / shown,
        early_market={m: shown for m in METHODS},
    )


def test_two_bets_worked_out_by_hand():
    r = clv(tiny(), "m", threshold=0.05, commission=0.02)
    # match 0 backs home at 1/0.55, match 1 backs away at 1/0.25, and match 2 has no earlier price
    assert (r.scored, r.matches, r.bets, r.by_side) == (3, 2, 2, (1, 0, 1))
    # each rose by 0.05: 0.60 - 0.55 and 0.30 - 0.25
    assert r.movement == pytest.approx(0.05)
    # in match 1 the away side's band also holds match 0's draw (0.25 - 0.28 = -0.03) and itself
    # (+0.05), so its baseline is 0.01. Match 0's home side is alone in its band, so its is +0.05
    assert r.movement_baseline == pytest.approx((0.05 + 0.01) / 2)
    assert r.movement_excess == pytest.approx(0.02)
    first = 0.60 * (1 / 0.55 - 1) * 0.98 - 0.40
    second = 0.30 * (1 / 0.25 - 1) * 0.98 - 0.70
    assert r.value == pytest.approx((first + second) / 2)
    draw = 0.25 * (1 / 0.28 - 1) * 0.98 - 0.75
    assert r.value_baseline == pytest.approx((first + (second + draw) / 2) / 2)


def test_a_match_without_an_earlier_price_is_never_a_bet_whatever_the_model_thinks():
    r = clv(tiny(), "m", threshold=-0.5)  # a threshold that flags every match that can be
    assert r.bets == 2 and r.matches == 2


def test_no_bets_gives_a_result_with_no_numbers_and_says_so():
    r = clv(tiny(), "m", threshold=5.0)
    assert r.bets == 0 and r.by_side == (0, 0, 0) and r.verdict == r.value_verdict == NO_BETS
    assert all(math.isnan(x) for x in (r.movement, r.movement_low, r.value, r.value_high))


def test_the_three_margin_methods_are_all_computed_and_the_chosen_one_agrees(world):
    every = clv_by_margin(world, "oracle")
    assert list(every) == list(METHODS)
    assert every["proportional"] == clv(world, "oracle", margin="proportional")
    assert all(r.verdict == TOWARD for r in every.values())


def test_a_back_test_with_no_earlier_prices_or_an_unknown_method_is_refused(world):
    bare = Backtest(**{**world.__dict__, "early": None, "early_market": {}})
    with pytest.raises(ValueError, match="no scored match has an earlier price"):
        clv(bare, "oracle")
    with pytest.raises(ValueError, match="unknown margin method"):
        clv(world, "oracle", margin="magic")


def fake(**changes):
    base = dict(
        model="m",
        margin="shin",
        threshold=0.05,
        commission=0.02,
        scored=10,
        matches=10,
        bets=4,
        by_side=(1, 1, 2),
        movement=0.01,
        movement_baseline=0.0,
        movement_low=-0.01,
        movement_high=0.02,
        value=0.0,
        value_baseline=0.0,
        value_low=-0.01,
        value_high=0.01,
    )
    return Clv(**{**base, **changes})


def test_a_verdict_needs_the_whole_interval_beyond_zero_and_beyond_a_small_floor():
    assert fake().verdict == NO_MOVE and fake().value_verdict == NO_DIFFERENCE
    assert fake(movement_low=0.002).verdict == TOWARD
    assert fake(movement_high=-0.002).verdict == AWAY
    assert fake(value_low=0.006).value_verdict == WORTH_MORE
    assert fake(value_high=-0.006).value_verdict == WORTH_LESS
    assert fake(bets=0).verdict == fake(bets=0).value_verdict == NO_BETS


def test_an_interval_that_clears_zero_but_not_the_floor_is_too_small_to_count():
    # a tenth of a point is the floor for a move, and half a percent of the stake for worth
    assert fake(movement_low=0.0005, movement_high=0.01).verdict == TINY_MOVE
    assert fake(movement_low=MIN_MOVE, movement_high=0.01).verdict == TINY_MOVE
    assert fake(movement_low=-0.01, movement_high=-0.0005).verdict == TINY_MOVE
    assert fake(value_low=0.001, value_high=0.02).value_verdict == TINY_DIFFERENCE
    assert fake(value_low=-0.02, value_high=-MIN_VALUE / 2).value_verdict == TINY_DIFFERENCE
    assert fake(movement_low=-0.0005, movement_high=0.0005).verdict == NO_MOVE
