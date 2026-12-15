import datetime as dt

import numpy as np
import pytest

from face_value import edges
from face_value.backtest import Backtest
from face_value.margin import METHODS, remove_margin
from face_value.simulate import SimConfig, backtest_of, simulate_league


def small(model, odds, outcomes):
    n = len(outcomes)
    odds = np.array(odds, dtype=float)
    return Backtest(
        dates=[dt.date(2024, 1, 6) + dt.timedelta(days=7 * i) for i in range(n)],
        home=["A"] * n,
        away=["B"] * n,
        outcomes=np.array(outcomes),
        odds=odds,
        market={m: remove_margin(odds, m) for m in METHODS},
        models={"m": np.array(model, dtype=float)},
    )


# Four matches worked by hand. The edge on a side is probability * odds - 1.
#   0: home edge 0.20, home wins          1: away edge 0.60, it is a draw
#   2: away edge 0.44, away wins          3: away edge 0.12, home wins
BT = small(
    [[0.60, 0.25, 0.15], [0.30, 0.30, 0.40], [0.62, 0.20, 0.18], [0.66, 0.20, 0.14]],
    [[2.0, 3.5, 4.0], [2.0, 3.5, 4.0], [1.5, 4.0, 8.0], [1.5, 4.0, 8.0]],
    [0, 1, 2, 0],
)


def test_the_edge_is_probability_times_odds_minus_one():
    table = edges.edges(BT, "m")
    assert table[0] == pytest.approx([0.20, -0.125, -0.40])
    assert table[2] == pytest.approx([-0.07, -0.20, 0.44])


def test_the_biggest_edge_in_a_match_is_backed_if_it_clears_the_threshold():
    bets = edges.flag(BT, "m", 0.05)
    assert bets.rows.tolist() == [0, 1, 2, 3]
    assert bets.side.tolist() == [0, 2, 2, 2]
    assert bets.edge == pytest.approx([0.20, 0.60, 0.44, 0.12])
    assert bets.won.tolist() == [True, False, True, False]
    assert edges.flag(BT, "m", 0.30).rows.tolist() == [1, 2]
    assert edges.flag(BT, "m", 5.0).rows.tolist() == []


def test_two_positive_edges_in_one_match_still_make_only_one_bet():
    both = small([[0.40, 0.40, 0.20]], [[3.0, 3.0, 3.0]], [0])
    assert edges.flag(both, "m", 0.0).rows.tolist() == [0]


def test_a_win_pays_the_odds_less_commission_on_the_winnings_and_a_loss_costs_the_stake():
    bets = edges.flag(BT, "m", 0.05)
    assert edges.profits(bets, 0.0) == pytest.approx([1.0, -1.0, 7.0, -1.0])
    assert edges.profits(bets, 0.05) == pytest.approx([0.95, -1.0, 6.65, -1.0])


def test_the_summary_of_the_bets_is_worked_by_hand():
    result = edges.simulate_pnl(BT, "m", 0.05, 0.0)
    assert result.bets == 4 and result.profit == pytest.approx(6.0)
    assert result.roi == pytest.approx(1.5) and result.hit_rate == pytest.approx(0.5)
    assert result.mean_edge == pytest.approx(0.34)
    assert result.max_drawdown == pytest.approx(1.0)
    assert edges.simulate_pnl(BT, "m", 0.05, 0.05).profit == pytest.approx(5.6)


def test_no_bets_gives_an_empty_summary_and_never_a_detected_profit():
    result = edges.simulate_pnl(BT, "m", 5.0, 0.02)
    assert result.bets == 0 and np.isnan(result.roi) and not result.profit_detected


def test_the_grid_covers_every_threshold_and_commission():
    rows = edges.pnl_grid(BT, "m")
    assert len(rows) == len(edges.THRESHOLDS) * len(edges.COMMISSIONS)
    assert rows[0].threshold == edges.THRESHOLDS[0] and rows[0].commission == edges.COMMISSIONS[0]


def test_a_forecaster_that_knows_the_truth_finds_nothing_to_bet_on_in_a_market_that_does_too():
    league = simulate_league(seed=2, config=SimConfig(seasons=2, market_noise=0.0, margin=0.05))
    bt = backtest_of(league, {"truth": league.truth})
    assert edges.flag(bt, "truth", 0.0).rows.size == 0


def test_the_same_forecaster_finds_a_profit_in_a_market_that_is_often_wrong():
    league = simulate_league(seed=2, config=SimConfig(seasons=3, market_noise=0.25, margin=0.05))
    bt = backtest_of(league, {"truth": league.truth})
    result = edges.simulate_pnl(bt, "truth", 0.05, 0.0)
    assert result.bets > 100 and result.roi > 0.1 and result.profit_detected
    assert result.mean_edge > result.roi * 0.5
