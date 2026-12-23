import dataclasses
import datetime as dt

import numpy as np
import pytest

from face_value.analysis import analyse
from face_value.backtest import season_from_date, walk_forward
from face_value.data import LoadReport
from face_value.models import default_models
from face_value.report import (
    _lasts,
    controls_report,
    lasting_errors_report,
    percent,
    plain,
    real_size_report,
    run_report,
    signed,
    span,
    table,
    thousandths,
)
from face_value.scoring import BEATS, NEITHER, WORSE, Comparison, brier
from face_value.simulate import (
    DEMOS,
    REAL_LEAGUE_TEAMS,
    REAL_SEASONS,
    SCENARIOS,
    LastingReplicate,
    PoolReplicate,
    SimConfig,
    pool_matches,
    run_controls,
    run_demo,
    run_power_curve,
    simulate_league,
    summarise_lasting,
    summarise_pool,
)

from .conftest import market_with_earlier_prices

DASHES = tuple(chr(code) for code in (0x2014, 0x2013, 0x2212))
NAN = float("nan")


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
        for model in result.analysis.models:
            assert f"\n- {result.analysis.headline(model)}\n" in text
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


def _claim(analysis, week, team):
    """The analysis with elo's two headline comparisons set to a verdict and a team interval.

    `week` is the verdict of the interval of whole weeks on each score, `team` the interval of the
    team check on each, as (low, high).
    """
    place = {"brier": 0, "log loss": 1}
    changed = [
        dataclasses.replace(
            c,
            verdict=week[place[c.metric]],
            team_low=team[place[c.metric]][0],
            team_high=team[place[c.metric]][1],
        )
        if c.model == "elo" and c.metric in place
        else c
        for c in analysis.comparisons
    ]
    return dataclasses.replace(analysis, comparisons=changed)


BELOW, ACROSS = (-0.02, -0.01), (-0.02, 0.01)
AGREES = "The interval that links a team's matches agrees: it is below zero on both scores too."
DISAGREES = (
    "The interval that links a team's matches does not agree: it is not below zero on both "
    "scores, so this is not a confirmed result."
)
UNMADE = (
    "The interval that links a team's matches could not be made for this sample, because its "
    "variance estimate was not above zero, so this is not a confirmed result."
)


def test_a_claim_of_beating_the_line_is_checked_by_the_interval_that_links_a_teams_matches(
    analysis,
):
    for team, note in (
        ((BELOW, BELOW), AGREES),
        ((BELOW, ACROSS), DISAGREES),
        ((ACROSS, ACROSS), DISAGREES),
        ((BELOW, (0.01, 0.02)), DISAGREES),
        ((BELOW, (NAN, NAN)), UNMADE),
        (((NAN, NAN), (NAN, NAN)), UNMADE),
    ):
        claim = _claim(analysis, (BEATS, BEATS), team)
        assert claim.team_note("elo") == note
        assert claim.headline("elo") == f"{claim.verdict('elo')}. {note}"
        assert claim.verdict("elo").startswith("elo beats the closing line")


def test_the_team_interval_has_nothing_to_say_about_a_verdict_that_is_not_beats(analysis):
    for week in ((WORSE, WORSE), (NEITHER, NEITHER), (BEATS, NEITHER), (BEATS, WORSE)):
        claim = _claim(analysis, week, (BELOW, BELOW))
        assert claim.team_note("elo") == ""
        assert claim.headline("elo") == f"{claim.verdict('elo')}."


def test_the_result_says_for_each_claim_of_beating_whether_the_team_interval_agrees(analysis):
    for team, note in (((BELOW, BELOW), AGREES), ((BELOW, ACROSS), DISAGREES)):
        text = run_report(_claim(analysis, (BEATS, BEATS), team))
        result = text.split("## Result")[1].split("##")[0]
        assert f"- elo beats the closing line on Brier score and on log loss. {note}\n" in result
        assert result.count("The interval that links") == 1  # for the one model that beats
    quiet = run_report(_claim(analysis, (NEITHER, NEITHER), (BELOW, BELOW)))
    assert "The interval that links" not in quiet.split("## Result")[1].split("##")[0]


def test_the_comparison_table_gives_the_team_interval_beside_the_week_interval(analysis):
    claim = _claim(analysis, (BEATS, BEATS), ((-0.0234, -0.0123), (NAN, NAN)))
    section = run_report(claim).split("## Against the closing line")[1].split("\n## ")[0]
    header = (
        "| model | score | difference | 95% interval | team interval | draws better | verdict |"
    )
    assert header in section and "| :--- | :--- | ---: | ---: | ---: | ---: | :--- |" in section
    brier = next(c for c in claim.comparisons if c.model == "elo" and c.metric == "brier")
    row = (
        f"| elo | Brier score | {signed(brier.difference)} | {span(brier.low, brier.high)} "
        f"| -0.0234 to -0.0123 | {percent(brier.p_better, 0)} | beats the closing line |"
    )
    assert row in section
    loss = next(c for c in claim.comparisons if c.model == "elo" and c.metric == "log loss")
    assert f"| {span(loss.low, loss.high)} | n/a | " in section  # no team interval, no number
    assert "A verdict of beats is confirmed only where this interval is below zero" in section
    other = next(c for c in analysis.comparisons if c.model == "poisson" and c.metric == "brier")
    assert span(other.team_low, other.team_high) in section


def test_the_report_warns_when_scored_matches_have_stale_pinnacle_prices(analysis):
    quiet = run_report(analysis, load=LoadReport(files=2, rows=100, kept=97, priced=90))
    assert "Warning" not in quiet
    load = LoadReport(files=2, rows=100, kept=97, priced=90, stale=12)
    text = run_report(analysis, load=load)
    sentence = "12 matches to be scored have a Pinnacle price dated 2025-07-23 or later."
    assert f"- Warning: {sentence}" in text and "not a closing line" in text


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


def _sets(*groups):
    """Records of simulated sets, from (how many, verdicts, differences) groups."""
    return [
        PoolReplicate(verdicts, differences, 0.003)
        for how_many, verdicts, differences in groups
        for _ in range(how_many)
    ]


def _real_size_text(teams=REAL_LEAGUE_TEAMS, seasons=REAL_SEASONS, planned=True):
    equal = summarise_pool(
        0.10,
        0.10,
        _sets(
            (1, (BEATS, BEATS), (-0.004, -0.008)),
            (1, (WORSE, WORSE), (0.004, 0.008)),
            (1, (BEATS, NEITHER), (-0.002, 0.0)),
            (7, (NEITHER, NEITHER), (0.0, 0.0)),
        ),
        matches=pool_matches(),
    )
    flat = _sets((4, (NEITHER, NEITHER), (0.001, 0.002)))
    clear = _sets((3, (BEATS, BEATS), (-0.010, -0.015)), (1, (BEATS, NEITHER), (-0.006, -0.002)))
    clear = [dataclasses.replace(r, half_width=0.004) for r in clear]
    flat = [dataclasses.replace(r, half_width=0.004) for r in flat]
    power = [
        summarise_pool(0.25, 0.25, flat, pool_matches()),
        summarise_pool(0.0, 0.25, clear, pool_matches()),
    ]
    settings = {"teams": teams, "seasons": seasons, "draws": 10_000, "planned": planned}
    return real_size_report(equal, power, settings)


def test_a_difference_in_score_is_shown_in_thousandths_with_no_sign_on_nothing():
    assert thousandths(0.0094) == "+9.40" and thousandths(-0.0021) == "-2.10"
    assert thousandths(0.0000003) == "0.00" and thousandths(-0.0000003) == "0.00"
    assert thousandths(0.01175, 1) == "+11.8" and thousandths(float("nan")) == "n/a"


def test_the_real_size_report_counts_each_score_and_the_rule_across_both():
    text = _real_size_text()
    assert "| score | says beats | says no difference | says worse | says mixed |" in text
    assert "| Brier score | 20.0% | 70.0% | 10.0% | n/a |" in text
    assert "| Log loss | 10.0% | 80.0% | 10.0% | n/a |" in text
    assert "| Both scores, the rule that decides | 10.0% | 70.0% | 10.0% | 10.0% |" in text
    assert "It called a difference in 2 of 10 sets (20.0%, 95% range 5.7% to 51.0%)" in text
    assert "beats the line, which is the call that would claim an edge, in 1 (10.0%" in text
    assert "95% range 1.8% to 40.4%)" in text
    assert "The first check runs 10 sets and the second 4." in text


def test_the_real_size_report_gives_the_lead_and_how_often_it_was_found():
    text = _real_size_text()
    assert "| forecaster noise | Brier lead | log loss lead |" in text
    assert "| 0.250 | -1.00 | -2.00 | 0% | 0% | 0% | 0% |" in text
    assert "| 0.000 | +9.00 | +11.75 | 100% | 75% | 75% | 25% |" in text
    assert "In the last row the forecaster is off by 0.000, which is a Brier lead of +9.0" in text
    assert "The rule finds it in 75% of sets." in text
    assert "In these sets half the width of the Brier interval averaged 4.0 thousandths" in text
    assert "averaged 3.0 thousandths here" in text


def test_the_real_size_report_describes_a_set_in_plain_words():
    full = _real_size_text()
    assert (
        f"A set is 5 leagues played over the same {REAL_SEASONS} seasons: "
        "3 leagues of 20 teams and 2 of 18, "
    ) in full
    assert f"{pool_matches():,} matches in all, the size of the planned first run. " in full
    other = _real_size_text(planned=False)
    assert "the size of the planned first run" not in other
    assert "matches in all. Team strengths drift" in other
    assert "1 league of 4 teams" in _real_size_text(teams=(4,), seasons=1)
    assert "over the same 1 season: 1 league of 4 teams," in _real_size_text(teams=(4,), seasons=1)
    assert "1 league of 20 teams, 1 of 18 and 1 of 16," in _real_size_text(teams=(20, 18, 16))
    assert "2 leagues of 20 teams, " in _real_size_text(teams=(20, 20))


def test_the_real_size_report_says_what_the_sets_cannot_show_and_has_no_dashes():
    text = _real_size_text()
    assert "keeps rating it wrongly for weeks" in text
    assert "when that link is absent. The same check with errors that last is in" in text
    assert (
        "docs/results_lasting_errors.md, and it shows how much worse the real run could do" in text
    )
    assert "no difference means that and not that there is none" in text
    for dash in DASHES:
        assert dash not in text


def _lasting_cell(size, persistence, forecasters, shape, excess=0.002):
    """Results for one cell: ten sets for each forecaster, from (verdicts, gap) groups.

    A forecaster of the market's size is `excess` from the truth in Brier, and the market is
    half as far again from it.
    """
    out = []
    for noise in forecasters:
        records = [
            LastingReplicate(
                (week,) * 2,
                (team,) * 2,
                (gap, 2 * gap),
                half,
                team_half,
                market_excess=1.5 * excess,
                excess=excess if noise == size else 0.0,
            )
            for how_many, week, team, gap, half, team_half in shape(noise)
            for _ in range(how_many)
        ]
        out.append(summarise_lasting(size, persistence, noise, records, matches=pool_matches()))
    return out


def _lasting_text(teams=REAL_LEAGUE_TEAMS, seasons=REAL_SEASONS, planned=True):
    """A report on hand made sets, with a different story in each cell so that none is a tie."""

    def of(noise_groups):
        return lambda noise: noise_groups[noise]

    # (how many sets, week verdict, team verdict, Brier gap, half width of week and team intervals)
    small_calm = of(
        {0.05: [(2, BEATS, BEATS, -0.004, 0.002, 0.004), (8, NEITHER, NEITHER, 0.0, 0.002, 0.004)]}
    )
    small_lasting = of(
        {
            0.05: [
                (1, BEATS, BEATS, -0.004, 0.004, 0.008),
                (2, BEATS, NEITHER, -0.003, 0.004, 0.008),
                (1, WORSE, WORSE, 0.004, 0.004, 0.008),
                (1, WORSE, NEITHER, 0.003, 0.004, 0.008),
                (5, NEITHER, NEITHER, 0.0, 0.004, 0.008),
            ]
        }
    )
    quiet = [(10, NEITHER, NEITHER, 0.0, 0.003, 0.006)]
    found_calm = [
        (6, BEATS, BEATS, -0.009, 0.003, 0.006),
        (2, BEATS, NEITHER, -0.009, 0.003, 0.006),
        (2, NEITHER, NEITHER, 0.0, 0.003, NAN),  # two sets whose team interval could not be made
    ]
    found_lasting = [
        (4, BEATS, BEATS, -0.010, 0.003, 0.006),
        (3, BEATS, NEITHER, -0.010, 0.003, 0.006),
        (3, NEITHER, NEITHER, 0.0, 0.003, 0.006),
    ]
    results = [
        _lasting_cell(0.05, 0.0, (0.05,), small_calm, excess=0.0018),
        _lasting_cell(0.05, 0.998, (0.05,), small_lasting, excess=0.0022),
        _lasting_cell(0.12, 0.0, (0.12, 0.0), of({0.12: quiet, 0.0: found_calm}), excess=0.0100),
        _lasting_cell(
            0.12, 0.998, (0.12, 0.0), of({0.12: quiet, 0.0: found_lasting}), excess=0.0120
        ),
    ]
    settings = {"teams": teams, "seasons": seasons, "draws": 10_000, "planned": planned}
    return lasting_errors_report(results, settings)


def test_how_long_an_error_lasts_is_told_in_weeks_from_the_share_that_carries_on():
    assert _lasts(0.0) == "new every week" and _lasts(0.9) == "about 10 weeks"
    assert _lasts(0.98) == "about 50 weeks" and _lasts(0.998) == "the whole run"
    assert _lasts(1.0) == "the whole run"  # nothing carries on more than all of it
    assert _lasts(0.3) == "new every week"  # a week and a bit is not "about 1 weeks"
    assert _lasts(0.4) == "about 2 weeks" and _lasts(0.995) == "about 200 weeks"


def test_the_lasting_report_tables_the_spread_and_what_each_interval_implies():
    text = _lasting_text()
    assert (
        "| error | it lasts | real spread | week interval implies | team interval implies | "
        "week rule: beats (any call) | both rules: beats (any call) |"
    ) in text
    calm = 1000.0 * np.std([-0.004, -0.004, *[0.0] * 8], ddof=1)
    lasting = 1000.0 * np.std([-0.004, -0.003, -0.003, 0.004, 0.003, *[0.0] * 5], ddof=1)
    assert (
        f"| 0.05 | new every week | {calm:.2f} | 1.02 | 2.04 | 20.0% (20.0%) | 20.0% (20.0%) |"
        in text
    )
    assert (
        f"| 0.05 | the whole run | {lasting:.2f} | 2.04 | 4.08 | 30.0% (50.0%) | 10.0% (20.0%) |"
        in text
    )
    assert "| 0.12 | new every week | 0.00 | 1.53 | 3.06 | 0.0% (0.0%) | 0.0% (0.0%) |" in text
    assert "| 0.12 | the whole run | 0.00 | 1.53 | 3.06 | 0.0% (0.0%) | 0.0% (0.0%) |" in text
    assert "| 0.12 | about 10 weeks |" not in text


def test_the_lasting_report_says_so_when_a_team_interval_cannot_be_made():
    def no_team_interval(noise):
        return [(10, NEITHER, NEITHER, 0.0, 0.002, float("nan"))]

    results = [_lasting_cell(0.05, 0.0, (0.05,), no_team_interval)]
    settings = {"teams": (4, 4), "seasons": 1, "draws": 100, "planned": False}
    text = lasting_errors_report(results, settings)
    assert "| 0.05 | new every week | 0.00 | 1.02 | n/a | 0.0% (0.0%) | 0.0% (0.0%) |" in text


def test_the_lasting_report_says_what_an_error_of_each_size_costs_in_brier_score():
    text = _lasting_text()
    assert (
        "On average, an error of 0.05 puts a forecast's Brier score 2.0 thousandths above the "
        "truth's, and one of 0.12, 11.0 above."
    ) in text


def test_the_lasting_report_names_the_cells_with_the_most_false_alarms():
    text = _lasting_text()
    assert (
        "said beats in at most 3 of 10 sets (30.0%, 95% range 10.8% to 60.3%), for errors of "
        "0.05 that last the whole run, and called a difference in at most 5 (50.0%), for errors "
        "of 0.05 that last the whole run."
    ) in text
    assert (
        "the largest share that said beats was 20.0%, for errors of 0.05 that last new every week."
    ) in text


def test_the_lasting_report_says_how_often_the_team_interval_could_not_be_made():
    text = _lasting_text()
    assert (
        "The interval that links a team's matches could not be made in 2 of 60 judgements of a "
        "forecaster against the market, because its variance estimate was not above zero. In one "
        "cell it could not be made in 2 of 10 sets, for market errors of 0.12 that last new "
        "every week and a forecaster's of 0.00. A set without it counts as no call by that "
        "interval, so it is never a false alarm for the rule that needs both, and it costs that "
        "rule some power."
    ) in text
    results = [
        _lasting_cell(0.05, 0.0, (0.05,), lambda noise: [(10, NEITHER, NEITHER, 0.0, 0.002, 0.004)])
    ]
    settings = {"teams": (4, 4), "seasons": 1, "draws": 100, "planned": False}
    every = lasting_errors_report(results, settings)
    assert "could be made in all 10 judgements of a forecaster against the market." in every
    assert "could not be made in" not in every


def test_the_lasting_report_gives_the_lead_and_how_often_it_was_found_where_errors_last():
    text = _lasting_text()
    assert (
        "| forecaster error | Brier lead | new every week: week rule | "
        "new every week: both rules | the whole run: week rule | the whole run: both rules |\n"
        "| ---: | ---: | ---: | ---: | ---: | ---: |"
    ) in text
    assert "| 0.12 | 0.00 | 0% | 0% | 0% | 0% |" in text
    assert "| 0.00 | +7.10 | 80% | 60% | 70% | 40% |" in text
    assert (
        "The market's error is 0.12, which puts its Brier score about 16.5 thousandths above "
        "the truth's, and the forecaster's error falls."
    ) in text
    assert "A forecaster with no error leads by the whole of the market's cost." in text
    assert text.count("The market's error is ") == 1  # none for the size with no forecasters


def test_the_lasting_report_describes_a_set_in_plain_words_and_has_no_dashes():
    full = _lasting_text()
    assert (
        f"A set is 5 leagues played over the same {REAL_SEASONS} seasons: "
        "3 leagues of 20 teams and 2 of 18, "
    ) in full
    assert f"{pool_matches():,} matches in all, the size of the planned first run. " in full
    assert "Each check runs 10 sets, with 10,000 bootstrap draws." in full
    assert "each read every team's attack and defence with an error of their own, made" in full
    assert "the size of the planned first run" not in _lasting_text(planned=False)
    assert "The interval that links a team's matches is a second look" in full
    for dash in DASHES:
        assert dash not in full
