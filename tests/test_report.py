import dataclasses
import datetime as dt

import numpy as np
import pytest

from face_value.analysis import analyse
from face_value.backtest import season_from_date, walk_forward
from face_value.data import LoadReport
from face_value.models import default_models
from face_value.report import controls_report, percent, plain, run_report, signed, table
from face_value.scoring import BEATS, NEITHER, WORSE, Comparison, brier
from face_value.simulate import (
    DEMOS,
    SCENARIOS,
    SimConfig,
    run_controls,
    run_demo,
    run_power_curve,
    simulate_league,
)

from .conftest import market_with_earlier_prices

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


def test_a_verdict_that_differs_between_the_two_scores_says_which_went_which_way(analysis):
    swapped = [
        dataclasses.replace(c, verdict=BEATS if c.metric == "brier" else NEITHER)
        if c.model == "elo"
        else c
        for c in analysis.comparisons
    ]
    mixed = dataclasses.replace(analysis, comparisons=swapped)
    assert mixed.verdict("elo") == (
        "elo is mixed against the closing line: Brier score beats it, log loss is not different"
    )


def test_the_report_names_the_rows_that_were_left_out(analysis):
    load = LoadReport(files=2, rows=100, kept=97, priced=90)
    load.skipped["with an unreadable date"] = 3
    text = run_report(analysis, load=load)
    assert "Rows left out: 3 with an unreadable date" in text


def test_a_run_that_flags_no_edge_says_so_in_place_of_a_table(analysis):
    quiet = analyse(analysis.bt, draws=100, seed=0, threshold=5.0)
    text = run_report(quiet)
    assert "flagged no edge above 500%" in text


def test_the_controls_report_can_leave_out_the_picture_and_the_demos():
    controls = run_controls(leagues=4, seasons=1, draws=100, seed=0)
    power = run_power_curve(leagues=4, seasons=1, draws=100, seed=0, noises=(0.15, 0.0))
    settings = {"leagues": 4, "power_leagues": 4, "seasons": 1, "draws": 100}
    text = controls_report(controls, power, [], settings)
    assert "## Whole pipeline on simulated leagues" in text and "![" not in text
    assert "### " not in text


@pytest.fixture(scope="module")
def two_leagues():
    matches = []
    for league, seed in (("AAA", 11), ("BBB", 12)):
        sim = simulate_league(seed=seed, config=SimConfig(seasons=4, teams=10, market_noise=0.4))
        matches += [
            dataclasses.replace(m, league=league, season=season_from_date(m.date))
            for m in sim.matches
        ]
    matches.sort(key=lambda m: (m.date, m.home, m.away))
    bt = walk_forward(matches, default_models(), warmup=100, margin_method="proportional")
    return analyse(bt, draws=150, seed=0, breakdown=True)


def test_a_report_on_several_leagues_has_a_table_of_leagues_and_the_season_comparisons(two_leagues):
    text = run_report(two_leagues, load=LoadReport(files=2, rows=1, kept=1, priced=1))
    assert "| league | matches loaded | in the window | scored | no usable price |" in text
    assert "| AAA | 360 |" in text and "| BBB | 360 |" in text
    assert "## By season" in text and "## By league" in text
    assert "| 2019/20 | " in text and "| AAA | " in text
    for model in two_leagues.models:
        assert f"- {model}: below the closing line on both scores in " in text
    assert "each league after its own warm up" in text and "every league on its own" in text


def test_the_comparison_inside_each_group_is_made_on_that_groups_matches(two_leagues):
    assert set(two_leagues.by_league) == {"AAA", "BBB"}
    assert len(two_leagues.by_season) >= 3
    for group, comparisons in two_leagues.by_league.items():
        keep = np.array([label == group for label in two_leagues.bt.league_labels()])
        part = two_leagues.bt.subset(keep)
        assert {c.model for c in comparisons} == set(two_leagues.models)
        mine = next(c for c in comparisons if c.model == "elo" and c.metric == "brier")
        assert mine.model_score == pytest.approx(brier(part.models["elo"], part.outcomes).mean())


def test_signs_across_groups_are_counted_and_nothing_more_is_claimed(analysis):
    def pair(model, brier, loss):
        return [
            Comparison(model, "brier", 0.5, 0.5 - brier, brier, -1.0, 1.0, 0.5, NEITHER),
            Comparison(model, "log loss", 0.5, 0.5 - loss, loss, -1.0, 1.0, 0.5, NEITHER),
        ]

    groups = {
        "a": pair("m", -0.1, -0.2),
        "b": pair("m", -0.1, +0.1),
        "c": pair("m", +0.1, +0.1),
        "d": pair("m", -0.3, -0.3),
    }
    assert analysis.groups_where_better("m", groups) == (2, 4)
    assert analysis.groups_where_better("other", groups) == (0, 4)


def test_one_group_gives_no_breakdown(analysis):
    league = simulate_league(seed=2, config=SimConfig(seasons=2, teams=10))
    first_day = league.matches[0].date
    bt = walk_forward(
        league.matches,
        default_models(),
        warmup=50,
        score_from=dt.date(first_day.year + 1, 8, 1),
        score_to=dt.date(first_day.year + 1, 12, 31),
    )
    a = analyse(bt, draws=100, seed=0, breakdown=True)
    assert a.by_season == {} and a.by_league == {}
    assert "## By season" not in run_report(a)


def test_a_report_without_match_rows_holds_no_team_and_no_largest_edges_section(two_leagues):
    safe = run_report(two_leagues, load=LoadReport(files=1), match_rows=False)
    assert "## Largest flagged edges" not in safe
    assert not any(team in safe for team in set(two_leagues.bt.home))
    assert "Match rows: none" in safe
    full = run_report(two_leagues, load=LoadReport(files=1), match_rows=True)
    assert "## Largest flagged edges" in full and "Match rows: none" not in full


def test_a_league_in_which_nothing_was_scored_is_named(two_leagues):
    quiet = [
        dataclasses.replace(m, odds=None) if m.league == "BBB" else m
        for m in simulate_league_matches()
    ]
    bt = walk_forward(quiet, default_models(), warmup=100, margin_method="proportional")
    text = run_report(analyse(bt, draws=100, seed=0), load=LoadReport(files=1))
    assert "Nothing was scored in BBB." in text


def simulate_league_matches():
    matches = []
    for league, seed in (("AAA", 11), ("BBB", 12)):
        sim = simulate_league(seed=seed, config=SimConfig(seasons=2, teams=10))
        matches += [dataclasses.replace(m, league=league) for m in sim.matches]
    return sorted(matches, key=lambda m: (m.date, m.home, m.away))


def test_the_audit_line_says_failed_when_a_forecast_saw_its_own_match(two_leagues):
    bt = two_leagues.bt
    bad = bt.fitted_through.copy()
    bad[0] = bt.dates[0].toordinal()
    broken = dataclasses.replace(two_leagues, bt=dataclasses.replace(bt, fitted_through=bad))
    text = run_report(broken, load=LoadReport(files=1))
    assert "Leak audit: FAILED. 1 of " in text
    assert "Leak audit: passed" in run_report(two_leagues, load=LoadReport(files=1))


@pytest.fixture(scope="module")
def clv_analysis():
    return analyse(market_with_earlier_prices(n=1500), draws=200, seed=0)


def clv_section(text):
    return text[text.index("## Closing line value") : text.index("## Limits")]


def test_the_closing_line_value_section_appears_only_when_earlier_prices_exist(
    clv_analysis, analysis
):
    text = run_report(clv_analysis, load=LoadReport(files=1))
    assert "## Closing line value" in text
    assert "for closing line value: 1,500 of 1,500 scored matches" in text
    assert "It is present for 1,500 of the 1,500 scored matches" in text
    assert "## Closing line value" not in run_report(analysis)
    assert "for closing line value" not in run_report(analysis, load=LoadReport(files=1))


def test_the_section_says_for_every_model_whether_the_market_moved_to_its_bets(clv_analysis):
    section = clv_section(run_report(clv_analysis))

    def said(model, words):
        return any(
            words in line for line in section.splitlines() if line.startswith(f"| {model} |")
        )

    assert said("oracle", "moved toward the bets") and said(
        "oracle", "worth more than similar bets"
    )
    assert said("anti", "moved away from the bets") and said("anti", "worth less than similar bets")
    assert said("echo", "no detectable move") and said("echo", "no detectable difference")
    assert "Every margin method (exploratory)" in section
    for method in ("proportional", "power", "shin"):
        assert f"| {method} |" in section
    assert "a diagnostic and not a result" in section
    assert "A move counts only if the whole interval is beyond 0.1 percentage points" in section
    assert "beyond 0.5% of the stake" in section
    assert not any(ch in section for ch in DASHES)


def test_a_model_with_no_bets_shows_n_a_and_says_so():
    a = analyse(market_with_earlier_prices(n=600), draws=100, seed=0, threshold=5.0)
    section = clv_section(run_report(a))
    assert "| oracle | 0 | 0 / 0 / 0 | n/a | n/a | n/a | n/a | no bets |" in section


def test_only_the_matches_that_have_an_earlier_price_are_counted_and_the_report_says_how_many():
    bt = market_with_earlier_prices(n=1000)
    early = bt.early.copy()
    early[::2] = np.nan
    table_of = {method: t.copy() for method, t in bt.early_market.items()}
    for t in table_of.values():
        t[::2] = np.nan
    half = dataclasses.replace(bt, early=early, early_market=table_of)
    a = analyse(half, draws=100, seed=0)
    assert a.headline_clv("oracle").matches == 500
    assert "It is present for 500 of the 1,000 scored matches" in run_report(a)


def test_the_plan_line_names_the_commit_that_last_changed_the_plan_when_there_is_one(two_leagues):
    plan = {"path": "docs/analysis_plan.toml", "sha256": "ab" * 32, "commit": "c0ffee"}
    text = run_report(two_leagues, load=LoadReport(files=2), plan=plan)
    assert (
        "Analysis plan: docs/analysis_plan.toml, sha256 abababababababab, last changed in commit c0ffee."
        in text
    )
    plan["commit"] = None
    text = run_report(two_leagues, load=LoadReport(files=2), plan=plan)
    assert "not committed, so no commit is recorded." in text
