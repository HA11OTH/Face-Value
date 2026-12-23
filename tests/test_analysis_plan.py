"""The committed plan, the document that explains it and the commands it quotes must agree.

The plan is fixed before the first real run. If a default changes, or the plan file is edited and
the document is not, a reader would be told one thing while the run did another. These tests make
that a failure instead of a surprise.
"""

import dataclasses
import datetime as dt
import inspect
import re
import shlex
from pathlib import Path

import typer.main

from face_value import cli
from face_value.data import PINNACLE_STALE_FROM
from face_value.plan import Settings, load_plan, parse_day
from face_value.simulate import REAL_LEAGUE_TEAMS, REAL_SEASONS

DOCS = Path(__file__).resolve().parent.parent / "docs"
PLAN = load_plan(DOCS / "analysis_plan.toml")
REPLICATION = load_plan(DOCS / "analysis_plan_replication.toml")
TEXT = (DOCS / "analysis_plan.md").read_text(encoding="utf-8")
GUIDE = (DOCS / "real_data.md").read_text(encoding="utf-8")
FIELDS = [f.name for f in dataclasses.fields(Settings)]


def test_the_committed_plan_loads_and_asks_for_exactly_forty_five_named_files():
    assert PLAN.leagues == ("E0", "D1", "SP1", "I1", "F1")
    assert PLAN.seasons[0] == "1617" and PLAN.seasons[-1] == "2425" and len(PLAN.seasons) == 9
    names = set(PLAN.expected().values())
    assert len(names) == 45
    assert "E0_1920.csv" in names and "F1_2425.csv" in names and "D1_1617.csv" in names
    assert str(PLAN.settings.score_from) == "2019-08-01"
    assert str(PLAN.settings.score_to) == "2025-06-30"


def test_the_plan_scores_nothing_from_the_day_pinnacle_prices_went_stale():
    # football-data.co.uk says Pinnacle's prices are out of date from this day, so the window
    # has to end before it, and no season after the window is among the plan's files
    assert PLAN.settings.score_to < PINNACLE_STALE_FROM and PLAN.settings.price_source == "pinnacle"
    assert not any(season in PLAN.seasons for season in ("2526", "2627"))


def test_no_plan_scores_a_pinnacle_price_from_the_day_its_feed_went_stale():
    plans = sorted(DOCS.glob("analysis_plan*.toml"))
    assert {path.name for path in plans} >= {
        "analysis_plan.toml",
        "analysis_plan_replication.toml",
    }
    for path in plans:
        plan = load_plan(path)
        if plan.settings.price_source == "pinnacle":
            assert plan.settings.score_to < PINNACLE_STALE_FROM, path.name


def test_the_replication_plan_differs_from_the_plan_only_in_the_benchmark_and_the_window():
    first, second = PLAN.settings.as_dict(), REPLICATION.settings.as_dict()
    assert {name for name in first if first[name] != second[name]} == {
        "price_source",
        "score_from",
        "score_to",
    }
    assert REPLICATION.leagues == PLAN.leagues
    assert REPLICATION.seasons == (*PLAN.seasons, "2526", "2627")


def test_the_replication_plan_scores_the_two_held_back_seasons_against_the_market_average():
    settings = REPLICATION.settings
    assert settings.price_source == "average"
    assert (settings.score_from, settings.score_to) == (dt.date(2025, 8, 1), dt.date(2027, 6, 30))
    assert settings.score_from > PLAN.settings.score_to
    names = set(REPLICATION.expected().values())
    assert len(names) == 55 and {"E0_2526.csv", "F1_2627.csv"} <= names
    assert set(PLAN.expected().values()) < names


def test_every_default_of_the_run_and_check_commands_is_the_default_of_the_settings():
    for command in (cli.run, cli.check):
        signature = inspect.signature(command).parameters
        shared = [name for name in FIELDS if name in signature]
        assert {"warmup", "price_source"} <= set(shared), command.__name__
        for name in shared:
            assert signature[name].default == getattr(Settings(), name), (command.__name__, name)
    assert set(inspect.signature(cli.run).parameters) >= set(FIELDS)


def test_the_plan_departs_from_the_defaults_only_in_the_bootstrap_and_the_window():
    # The plan document's four checks type these three settings and rely on the defaults for the
    # rest, so a plan that differed anywhere else would make those checks a different run.
    changed = {n for n in FIELDS if getattr(PLAN.settings, n) != getattr(Settings(), n)}
    assert changed == {"bootstrap", "score_from", "score_to"}


def commands(text):
    return [
        line
        for line in text.splitlines()
        if line.startswith("uv run face-value run data/raw/*.csv ")
    ]


def settings_of(line, a_file):
    words = shlex.split(line)
    assert words[:4] == ["uv", "run", "face-value", "run"], line
    args = [str(a_file) if word == "data/raw/*.csv" else word for word in words[4:]]
    command = typer.main.get_command(cli.app).commands["run"]
    values = command.make_context("run", args).params
    chosen = {name: values[name] for name in FIELDS}
    for name in ("score_from", "score_to"):
        chosen[name] = parse_day(chosen[name], name)
    return Settings(**chosen)


def test_each_check_in_the_plan_document_changes_exactly_one_setting(tmp_path):
    a_file = tmp_path / "E0_1920.csv"
    a_file.write_text("Div\n")
    lines = commands(TEXT)
    assert len(lines) == 4
    changes = set()
    for line in lines:
        settings = settings_of(line, a_file)
        differing = [n for n in FIELDS if getattr(settings, n) != getattr(PLAN.settings, n)]
        assert len(differing) == 1, (line, differing)
        changes.add((differing[0], getattr(settings, differing[0])))
    assert changes == {
        ("price_source", "average"),
        ("price_source", "bet365"),
        ("margin", "proportional"),
        ("margin", "power"),
    }


def test_the_plan_document_states_the_settings_that_the_file_holds():
    s = PLAN.settings
    for text in (
        f"{s.warmup} earlier matches in the same league",
        f"every {s.refit_days} days",
        f"{s.bootstrap:,} resamples of whole weeks, seed {s.seed}",
        f"above {s.edge_threshold:.0%}",
        f"{s.commission:.0%} commission on net winnings",
        f"{s.score_from} to {s.score_to}",
        "Pinnacle closing price",
        "| Margin | Shin |",
        "base rate, Elo, time decayed Poisson",
    ):
        assert text in TEXT, text
    assert (s.margin, s.price_source, s.models) == ("shin", "pinnacle", "base,elo,poisson")


def test_the_guide_and_the_plan_document_name_the_same_plan_file_and_files():
    for text in (GUIDE, TEXT):
        assert "analysis_plan.toml" in text
    for league in PLAN.leagues:
        assert re.search(rf"\b{league}\b", GUIDE), league
    assert "forty five" in GUIDE.lower() and "forty five" in TEXT.lower()
    for season in PLAN.seasons:
        assert f"`{season}`" in GUIDE, season


WORDS = {5: "five", 6: "six", 9: "nine", 45: "forty five"}


def scored_seasons():
    return [s for s in PLAN.seasons if 2000 + int(s[:2]) >= PLAN.settings.score_from.year]


def test_the_numbers_in_the_guide_follow_from_the_plan_file():
    leagues, seasons, scored = len(PLAN.leagues), len(PLAN.seasons), len(scored_seasons())
    one = (
        f"E0: {380 * seasons} matches loaded, {380 * scored} in the window, "
        f"{380 * scored} with a price, 0 without"
    )
    for text in (
        one,
        f"Download the {WORDS[seasons]} `E0` files",
        f"Expect a table with {WORDS[seasons]} rows",
        f"{(leagues - 1) * seasons} of the plan's {leagues * seasons} files are not here yet",
        f"Download the {(leagues - 1) * seasons} files for",
        f"Expect {leagues * seasons} rows",
        f"seasons of {WORDS[leagues]} leagues",
        f"{WORDS[scored]} scored seasons",
    ):
        assert text in GUIDE, text


def test_the_numbers_in_the_plan_document_follow_from_the_plan_file():
    seasons, scored = len(PLAN.seasons), len(scored_seasons())
    assert scored == 6 and seasons == 9

    def label(season):
        return f"20{season[:2]}/{season[2:]}"

    first, last = scored_seasons()[0], scored_seasons()[-1]
    for text in (
        f"over {WORDS[scored]} seasons of five leagues",
        f"| Seasons | 2016/17 to 2024/25 | {WORDS[seasons].capitalize()} seasons of files. |",
        f"in at least five of the {WORDS[scored]} seasons",
        f"the five leagues and {WORDS[scored]} seasons",
        f"on the {WORDS[seasons]} Premier League files",
        f"The {WORDS[scored]} seasons from {label(first)} to {label(last)}",
        f"| Scored window | {PLAN.settings.score_from} to {PLAN.settings.score_to} |",
    ):
        assert text in TEXT, text


def test_the_plan_document_records_why_the_window_was_changed_and_when():
    changes = TEXT.split("## Changes to this plan")[1]
    assert "2026-12-20" in changes and "before any real result existed" in changes
    assert "23 July 2025" in changes and "forty five" in changes and "fifty files" in changes
    for criterion in ("Criterion 2", "Criterion 5", "`face-value check`"):
        assert criterion in changes, criterion


def test_the_simulated_size_is_the_size_of_the_plan():
    assert len(REAL_LEAGUE_TEAMS) == len(PLAN.leagues)
    assert len(scored_seasons()) == REAL_SEASONS


def test_the_plan_document_and_the_guide_name_the_replication_plan_and_its_files():
    assert "under a second plan file, `docs/analysis_plan_replication.toml`, which has" in TEXT
    assert "so it needs fifty five files, the forty five of this plan and ten more" in TEXT
    changes = TEXT.split("## Changes to this plan")[1]
    assert "**2026-12-22, before any real file had been downloaded" in changes
    assert "is now written: `docs/analysis_plan_replication.toml`" in changes
    assert "It needs fifty five files: the forty five above and ten more" in GUIDE
    assert "(analysis_plan_replication.toml)" in GUIDE


def test_the_replication_commands_in_the_guide_are_commands_the_program_takes(
    monkeypatch, tmp_path
):
    monkeypatch.chdir(DOCS.parent)
    a_file = tmp_path / "E0_2526.csv"
    a_file.write_text("Div\n")
    group = typer.main.get_command(cli.app).commands
    lines = [
        line
        for line in GUIDE.splitlines()
        if line.startswith("uv run face-value ") and "analysis_plan_replication.toml" in line
    ]
    assert [shlex.split(line)[3] for line in lines] == ["check", "run"]
    # a run under a plan takes no other setting, so the only options are the plan and the folder
    allowed = {"check": {"--plan"}, "run": {"--plan", "--out"}}
    for line in lines:
        words = shlex.split(line)
        assert {word for word in words if word.startswith("--")} == allowed[words[3]], line
        assert "data/raw/*.csv" in words
        args = [str(a_file) if word == "data/raw/*.csv" else word for word in words[4:]]
        values = group[words[3]].make_context(words[3], args).params
        assert values["plan"] == Path("docs/analysis_plan_replication.toml")
        assert values["files"] == [a_file]
        if words[3] == "run":
            assert values["out"] == Path("results/replication")


def test_criterion_one_asks_for_the_team_check_that_the_report_makes():
    criterion = TEXT.split("\n1. Pooled over")[1].split("\n2. ")[0]
    assert "The report's team check must agree with it" in criterion
    assert "any two matches that share a team be linked whenever they were played" in criterion
    assert "below zero on both scores too" in criterion
    assert "in the sentence after the verdict" in criterion
    assert "Only the by season table and the team check are used by a criterion above." in TEXT
    assert "the sentence after the verdict says whether the team check agrees" in GUIDE


def test_the_plan_records_the_team_check_with_the_figures_the_simulation_gave():
    changes = TEXT.split("## Changes to this plan")[1]
    heading = (
        "**2026-12-22, before any real file had been downloaded and before any real result "
        "existed. The team check.**"
    )
    assert changes.count(heading) == 1
    entry = changes.split(heading)[1]
    assert "`docs/results_lasting_errors.md`" in entry
    assert "Criteria 3 and 5 say that criterion 1 holds again, so they need it as well." in entry
    results = (DOCS / "results_lasting_errors.md").read_text(encoding="utf-8")
    worst = re.search(
        r"\| 0\.12 \| the whole run \| ([\d.]+) \| ([\d.]+) \| ([\d.]+) \| ([\d.]+)% \([^)]*\) \| ([\d.]+)% ",
        results,
    )
    assert worst
    real, week, team, beats, both = worst.groups()
    assert f"the rule said the forecaster beats the closing line in {beats}% of sets" in entry
    assert f"where both intervals had to agree the share was {both}%" in entry
    assert round(1 - float(week) / float(real), 2) == 0.35 and "about a third too narrow" in entry
    assert round(1 - float(team) / float(real), 2) == 0.07 and "about 7% too narrow" in entry
    row = re.search(r"\| 0\.10 \| \+([\d.]+) \| \d+% \| \d+% \| (\d+)% \| (\d+)% \|", results)
    assert row
    lead, week_power, both_power = row.groups()
    assert f"a lead of {float(lead):.1f} thousandths of Brier score" in entry
    assert f"found in {week_power}% of sets was found in {both_power}%" in entry
