import datetime as dt

import numpy as np
import pytest

from face_value import plots
from face_value.analysis import analyse
from face_value.backtest import walk_forward
from face_value.calibration import reliability
from face_value.edges import profit_path
from face_value.models import default_models
from face_value.simulate import SimConfig, simulate_league

PNG = b"\x89PNG\r\n\x1a\n"


@pytest.fixture(scope="module")
def analysis():
    league = simulate_league(seed=9, config=SimConfig(teams=10, seasons=4, market_noise=0.4))
    bt = walk_forward(league.matches, default_models(), warmup=180, margin_method="proportional")
    return analyse(bt, draws=150, seed=0)


def png(path):
    data = path.read_bytes()
    assert data[:8] == PNG and len(data) > 5_000
    return data


def test_the_skill_picture_is_written(tmp_path, analysis):
    plots.skill_plot(analysis.comparisons, tmp_path / "a" / "skill.png", "title")
    png(tmp_path / "a" / "skill.png")


def test_the_skill_picture_works_for_one_model(tmp_path, analysis):
    one = [c for c in analysis.comparisons if c.model == "poisson"]
    plots.skill_plot(one, tmp_path / "skill.png", "title")
    png(tmp_path / "skill.png")


def test_the_reliability_picture_works_for_one_panel_and_for_four(tmp_path, analysis):
    plots.reliability_plot(analysis.calibration, tmp_path / "four.png", "title")
    plots.reliability_plot(analysis.calibration[:1], tmp_path / "one.png", "title")
    plots.reliability_plot(analysis.calibration[:3], tmp_path / "three.png", "title")
    for name in ("four", "one", "three"):
        png(tmp_path / f"{name}.png")


def test_the_profit_picture_copes_with_a_model_that_placed_no_bets(tmp_path, analysis):
    paths = {m: profit_path(analysis.bt, m, 0.05, 0.02) for m in analysis.models}
    paths["never bets"] = ([], np.array([]))
    plots.profit_plot(paths, tmp_path / "profit.png", "title", "units")
    png(tmp_path / "profit.png")


def test_the_profit_picture_works_with_a_single_model_and_with_none(tmp_path):
    day = dt.date(2024, 1, 6)
    one = {"elo": ([day, day + dt.timedelta(days=7)], np.array([1.0, -0.5]))}
    plots.profit_plot(one, tmp_path / "one.png", "title", "units")
    plots.profit_plot({}, tmp_path / "none.png", "title", "units")
    png(tmp_path / "one.png")
    png(tmp_path / "none.png")


def test_the_power_picture_is_written(tmp_path):
    plots.power_plot([0.0, 0.002, 0.004], [0.04, 0.2, 0.6], 0.025, tmp_path / "power.png", "t")
    png(tmp_path / "power.png")


def test_each_model_keeps_its_colour_and_the_market_is_grey():
    colours = {plots.colour_for(n) for n in ("base rate", "elo", "poisson")}
    assert len(colours) == 3 and plots.colour_for("closing line") == plots.MARKET
    assert plots.colour_for("unknown") == plots.MARKET


def test_a_reliability_table_for_the_picture_comes_from_the_same_numbers(analysis):
    again = reliability("poisson", analysis.bt.models["poisson"], analysis.bt.outcomes)
    held = next(t for t in analysis.calibration if t.name == "poisson")
    assert again == held


def test_the_skill_picture_copes_with_a_model_that_has_no_row_for_one_score(tmp_path, analysis):
    some = [c for c in analysis.comparisons if not (c.model == "elo" and c.metric == "brier")]
    plots.skill_plot(some, tmp_path / "skill.png", "title")
    png(tmp_path / "skill.png")
