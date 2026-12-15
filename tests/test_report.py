import pytest

from face_value.analysis import analyse
from face_value.backtest import walk_forward
from face_value.models import default_models
from face_value.report import controls_report, percent, plain, run_report, signed, table
from face_value.scoring import BEATS, NEITHER, WORSE
from face_value.simulate import (
    DEMOS,
    SCENARIOS,
    SimConfig,
    run_controls,
    run_demo,
    run_power_curve,
    simulate_league,
)

DASHES = tuple(chr(code) for code in (0x2014, 0x2013, 0x2212))


@pytest.fixture(scope="module")
def analysis():
    league = simulate_league(seed=8, config=SimConfig(teams=10, seasons=4, market_noise=0.4))
    bt = walk_forward(league.matches, default_models(), warmup=180, margin_method="proportional")
    return analyse(bt, draws=200, seed=1)


def test_numbers_are_written_the_same_way_everywhere():
    assert signed(0.01234) == "+0.0123" and signed(-0.5, 2) == "-0.50"
    assert plain(0.5) == "0.5000" and percent(0.0512, 1) == "5.1%" and percent(0.05, 0) == "5%"
    assert percent(0.031, 1, sign=True) == "+3.1%" and percent(-0.02, 0, sign=True) == "-2%"
    assert signed(float("nan")) == plain(float("nan")) == percent(float("nan")) == "n/a"


def test_a_table_aligns_the_first_columns_left_and_the_rest_right():
    text = table(["a", "b", "c"], [["x", "1", "2"]], left=2)
    assert text.splitlines()[1] == "| :--- | :--- | ---: |"
    assert text.splitlines()[2] == "| x | 1 | 2 |"


def test_a_table_can_name_the_columns_that_align_left():
    text = table(["a", "b", "c"], [["x", "1", "y"]], left=(0, 2))
    assert text.splitlines()[1] == "| :--- | ---: | :--- |"


def test_the_verdict_sentences_are_what_the_numbers_say(analysis):
    for model in analysis.models:
        sentence = analysis.verdict(model)
        said = {m: analysis.comparison(model, m).verdict for m in ("brier", "log loss")}
        assert sentence.startswith(model)
        if set(said.values()) == {BEATS}:
            assert "beats the closing line" in sentence
        elif set(said.values()) == {WORSE}:
            assert "worse than the closing line" in sentence
        elif set(said.values()) == {NEITHER}:
            assert "cannot be told apart" in sentence
        else:
            assert "mixed" in sentence


def test_the_report_has_every_section_and_every_model(analysis):
    text = run_report(
        analysis, images={"skill": "skill.png", "reliability": "r.png", "profit": "p.png"}
    )
    for heading in (
        "## Result",
        "## Data",
        "## Scores",
        "## Against the closing line",
        "## How much the margin method matters",
        "## Calibration",
        "## Edges and simulated profit",
        "## Largest flagged edges",
        "## Limits",
    ):
        assert heading in text, heading
    for model in analysis.models:
        assert f"| {model} |" in text and analysis.verdict(model) in text
    assert "![Model score minus closing line score](skill.png)" in text
    assert text.endswith("\n") and not text.endswith("\n\n")


def test_the_report_has_no_long_dashes_and_does_not_name_who_wrote_it(analysis):
    text = run_report(analysis, command="face-value 0.1.0 run")
    for dash in DASHES:
        assert dash not in text
    assert "Produced by `face-value 0.1.0 run`" in text


def test_the_result_says_how_small_a_gap_the_run_could_see(analysis):
    text = run_report(analysis)
    gap = f"{analysis.smallest_visible_gap():.4f}"
    assert (
        f"smaller than about {gap}" in text and "could not see one, not that there is none" in text
    )


def test_the_report_is_the_same_every_time(analysis):
    assert run_report(analysis) == run_report(analysis)


def test_the_headline_cell_of_the_profit_table_is_the_one_chosen_beforehand(analysis):
    text = run_report(analysis)
    assert "if above 5%" in text and "takes 2% commission" in text
    for model in analysis.models:
        cell = analysis.headline_pnl(model)
        assert (cell.threshold, cell.commission) == (0.05, 0.02)
        assert f"| {model} | {cell.bets:,} |" in text


def test_a_model_that_beats_the_closing_line_is_told_to_check_further():
    league = simulate_league(seed=3, config=SimConfig(seasons=6, market_noise=0.7))
    bt = walk_forward(league.matches, default_models(), warmup=400, margin_method="proportional")
    a = analyse(bt, draws=200, seed=0)
    assert a.any_beats()
    assert "needs more than one run" in run_report(a)


def test_the_controls_report_reads_the_results_and_the_demos():
    controls = run_controls(leagues=4, seasons=1, draws=100, seed=0)
    power = run_power_curve(leagues=4, seasons=1, draws=100, seed=0, noises=(0.15, 0.0))
    demos = [run_demo(d, seed=0, draws=100) for d in DEMOS]
    text = controls_report(
        controls,
        power,
        demos,
        {"leagues": 4, "power_leagues": 4, "seasons": 1, "draws": 100, "power_image": "power.png"},
    )
    for scenario in SCENARIOS:
        assert scenario.name in text
    for result in demos:
        assert f"### {result.demo.name}" in text
        assert f"demo/{result.demo.folder}/report.md" in text
    assert (
        "known gap (Brier)" in text and "![How often a real advantage is found](power.png)" in text
    )
    for dash in DASHES:
        assert dash not in text
