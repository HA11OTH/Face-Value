import hashlib
import json
import socket

import pytest
from typer.testing import CliRunner

from face_value import __version__
from face_value.analysis import Analysis
from face_value.backtest import LeakError
from face_value.cli import app

from .conftest import football_data_csv, two_division_files
from .test_plan import GOOD, LATE

runner = CliRunner()
FAST = ["--warmup", "180", "--bootstrap", "120", "--refit-days", "28"]


def test_the_version_is_printed():
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0 and __version__ in result.output


def test_running_on_a_file_writes_the_report_and_says_plainly_what_it_found(tmp_path, csv_path):
    out = tmp_path / "out"
    result = runner.invoke(app, ["run", str(csv_path), "--out", str(out), *FAST])
    assert result.exit_code == 0, result.output
    for model in ("base rate", "elo", "poisson"):
        assert any(
            line.startswith(model) and "closing line" in line for line in result.output.splitlines()
        )
    for name in ("report.md", "skill.png", "reliability.png", "profit.png", "run.json"):
        assert (out / name).stat().st_size > 0, name
    assert not (out / "edges.csv").exists()
    report = (out / "report.md").read_text()
    assert "## Result" in report and "## Limits" in report and "![" in report
    assert (out / "skill.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_a_claim_of_beating_the_line_is_printed_and_recorded_with_what_the_team_check_said(
    tmp_path, csv_path, monkeypatch
):
    monkeypatch.setattr(Analysis, "team_note", lambda self, model: f"Team note for {model}.")
    out = tmp_path / "out"
    result = runner.invoke(app, ["run", str(csv_path), "--out", str(out), *FAST])
    assert result.exit_code == 0, result.output
    lines = result.output.splitlines()
    for model in ("base rate", "elo", "poisson"):
        (line,) = [line for line in lines if line.startswith(model) and "closing line" in line]
        assert line.endswith(f" Team note for {model}.")
    record = json.loads((out / "run.json").read_text())
    assert record["team_checks"] == {m: f"Team note for {m}." for m in record["verdicts"]}
    assert "Team note for elo." in (out / "report.md").read_text()


def test_the_run_is_repeatable(tmp_path, csv_path):
    first, second = tmp_path / "one", tmp_path / "two"
    for out in (first, second):
        args = ["run", str(csv_path), "--out", str(out), "--match-rows", *FAST]
        assert runner.invoke(app, args).exit_code == 0
    for name in ("report.md", "edges.csv", "run.json"):
        assert (first / name).read_text() == (second / name).read_text(), name


def test_a_model_can_be_left_out_and_a_margin_method_chosen(tmp_path, csv_path):
    out = tmp_path / "out"
    args = ["--models", "poisson", "--margin", "power"]
    result = runner.invoke(app, ["run", str(csv_path), "--out", str(out), *args, *FAST])
    assert result.exit_code == 0, result.output
    report = (out / "report.md").read_text()
    assert "| poisson |" in report and "| elo |" not in report
    assert "power method" in report


def test_a_file_with_no_closing_prices_is_refused_with_the_columns_it_wanted(
    tmp_path, small_league
):
    path = tmp_path / "bare.csv"
    path.write_text(football_data_csv(small_league, columns=()))
    result = runner.invoke(app, ["run", str(path), "--out", str(tmp_path / "out")])
    assert result.exit_code == 2
    assert "PSCH" in result.output and "closing price" in result.output


def test_earlier_prices_are_used_only_when_asked_for(tmp_path, small_league):
    path = tmp_path / "opening.csv"
    path.write_text(football_data_csv(small_league, columns=("PSH", "PSD", "PSA")))
    refused = runner.invoke(app, ["run", str(path), "--out", str(tmp_path / "a")])
    assert refused.exit_code == 2
    allowed = runner.invoke(
        app, ["run", str(path), "--out", str(tmp_path / "b"), "--include-earlier", *FAST]
    )
    assert allowed.exit_code == 0, allowed.output
    assert "taken before closing" in (tmp_path / "b" / "report.md").read_text()


@pytest.mark.parametrize(
    "extra, word",
    [(["--margin", "magic"], "magic"), (["--models", "oracle"], "oracle")],
)
def test_bad_options_are_refused_by_name(tmp_path, csv_path, extra, word):
    result = runner.invoke(app, ["run", str(csv_path), "--out", str(tmp_path / "o"), *extra])
    assert result.exit_code == 2 and word in result.output


def test_a_warm_up_longer_than_the_data_is_an_error_and_not_a_crash(tmp_path, csv_path):
    result = runner.invoke(
        app, ["run", str(csv_path), "--out", str(tmp_path / "o"), "--warmup", "9999"]
    )
    assert result.exit_code == 2 and "earlier matches behind it" in result.output


def test_a_missing_file_is_refused_before_anything_runs(tmp_path):
    result = runner.invoke(app, ["run", str(tmp_path / "nope.csv")])
    assert result.exit_code != 0


def test_running_makes_no_network_connection(tmp_path, csv_path, monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("the program tried to open a network connection")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    result = runner.invoke(app, ["run", str(csv_path), "--out", str(tmp_path / "o"), *FAST])
    assert result.exit_code == 0, result.output


def test_simulate_writes_the_results_and_the_demos(tmp_path):
    out = tmp_path / "docs"
    args = ["--leagues", "4", "--power-leagues", "4", "--seasons", "1", "--bootstrap", "100"]
    args += ["--demo-bootstrap", "100"]
    result = runner.invoke(app, ["simulate", "--out", str(out), *args])
    assert result.exit_code == 0, result.output
    text = (out / "results_simulated.md").read_text()
    assert "Does it say the right thing?" in text and "How big a gap can it see?" in text
    assert "Sharp market" in text and "Weak market" in text and "known gap" in text
    for name in ("power.png", "demo/sharp-market/report.md", "demo/weak-market/skill.png"):
        assert (out / name).stat().st_size > 0, name
    assert not (out / "demo" / "weak-market" / "edges.csv").exists()
    assert "edges.csv" not in (out / "demo" / "weak-market" / "report.md").read_text()


def test_a_model_list_with_no_models_in_it_is_refused(tmp_path, csv_path):
    args = ["run", str(csv_path), "--out", str(tmp_path / "o"), "--models", ","]
    result = runner.invoke(app, args)
    assert result.exit_code == 2 and "no models chosen" in result.output


def test_the_price_source_is_pinned_and_a_file_with_only_another_source_is_refused(
    tmp_path, small_league
):
    path = tmp_path / "average.csv"
    path.write_text(football_data_csv(small_league, columns=("AvgCH", "AvgCD", "AvgCA")))
    refused = runner.invoke(app, ["run", str(path), "--out", str(tmp_path / "a")])
    assert refused.exit_code == 2 and "pinnacle source" in refused.output
    assert "--price-source" in refused.output
    allowed = runner.invoke(
        app, ["run", str(path), "--out", str(tmp_path / "b"), "--price-source", "average", *FAST]
    )
    assert allowed.exit_code == 0, allowed.output
    assert "market average closing" in (tmp_path / "b" / "report.md").read_text()


def test_an_unknown_price_source_is_refused_by_name(tmp_path, csv_path):
    args = ["run", str(csv_path), "--out", str(tmp_path / "o"), "--price-source", "magic"]
    result = runner.invoke(app, args)
    assert result.exit_code == 2 and "magic" in result.output


def test_a_season_given_twice_is_refused_and_nothing_is_written(tmp_path, small_league):
    one, two = tmp_path / "E0_2324.csv", tmp_path / "E0_2324 (1).csv"
    for path in (one, two):
        path.write_text(football_data_csv(small_league))
    out = tmp_path / "out"
    result = runner.invoke(app, ["run", str(one), str(two), "--out", str(out), *FAST])
    assert result.exit_code == 2 and "listed more than once" in result.output
    assert not out.exists()


def test_the_default_report_holds_totals_only_and_match_rows_have_to_be_asked_for(
    tmp_path, csv_path, small_league
):
    names = {m.home for m in small_league.matches} | {m.away for m in small_league.matches}
    plain, rows = tmp_path / "plain", tmp_path / "rows"
    assert runner.invoke(app, ["run", str(csv_path), "--out", str(plain), *FAST]).exit_code == 0
    args = ["run", str(csv_path), "--out", str(rows), "--match-rows", *FAST]
    assert runner.invoke(app, args).exit_code == 0
    safe = (plain / "report.md").read_text()
    assert not any(name in safe for name in names)
    assert "## Largest flagged edges" not in safe and "Match rows: none" in safe
    assert "## Largest flagged edges" in (rows / "report.md").read_text()
    assert (rows / "edges.csv").stat().st_size > 0 and not (plain / "edges.csv").exists()


def test_the_scoring_window_is_applied_and_printed(tmp_path, csv_path, small_league):
    out = tmp_path / "out"
    start = small_league.matches[len(small_league.matches) // 2].date
    args = ["--score-from", start.isoformat(), "--score-to", "2099-01-01"]
    result = runner.invoke(app, ["run", str(csv_path), "--out", str(out), *args, *FAST])
    assert result.exit_code == 0, result.output
    report = (out / "report.md").read_text()
    assert f"Scoring window: from {start.isoformat()} to 2099-01-01" in report
    record = json.loads((out / "run.json").read_text())
    assert record["scored"]["first"] >= start.isoformat()
    assert record["settings"]["score_from"] == start.isoformat()


def test_a_window_that_is_not_a_date_or_holds_nothing_is_refused(tmp_path, csv_path):
    out = str(tmp_path / "o")
    bad = runner.invoke(app, ["run", str(csv_path), "--out", out, "--score-from", "August"])
    assert bad.exit_code == 2 and "--score-from must be a date" in bad.output
    empty = runner.invoke(app, ["run", str(csv_path), "--out", out, "--score-from", "2090-01-01"])
    assert empty.exit_code == 2 and "earlier matches behind it" in empty.output


def test_the_run_writes_down_what_made_it_and_nothing_from_the_files(tmp_path, csv_path):
    out = tmp_path / "out"
    assert runner.invoke(app, ["run", str(csv_path), "--out", str(out), *FAST]).exit_code == 0
    record = json.loads((out / "run.json").read_text())
    assert record["tool"]["version"] == __version__
    assert record["settings"]["price_source"] == "pinnacle" and record["plan"] is None
    (entry,) = record["inputs"]["files"]
    assert (
        entry["name"] == "sim.csv"
        and entry["sha256"] == hashlib.sha256(csv_path.read_bytes()).hexdigest()
    )
    assert record["leak_audit"]["passed"] and record["leak_audit"]["min_gap_days"] >= 1
    assert record["scored"]["price_columns_used"] == {
        "Pinnacle closing": record["scored"]["matches"]
    }
    assert record["report_sha256"] == hashlib.sha256((out / "report.md").read_bytes()).hexdigest()
    assert set(record["team_checks"]) == set(record["verdicts"]) == {"base rate", "elo", "poisson"}
    assert all(
        note.startswith("The interval that links") or not note
        for note in record["team_checks"].values()
    )
    text = (out / "run.json").read_text()
    assert str(tmp_path) not in text and "Team" not in text
    report = (out / "report.md").read_text()
    assert f"Input fingerprint: {record['inputs']['fingerprint']}" in report
    assert "Leak audit: passed" in report


def test_a_plan_run_takes_every_setting_from_the_plan_and_needs_exactly_its_files(tmp_path):
    files = two_division_files(tmp_path)
    plan = tmp_path / "plan.toml"
    plan.write_text(
        GOOD.replace("warmup = 760", "warmup = 90")
        .replace("bootstrap = 10000", "bootstrap = 200")
        .replace("refit_days = 14", "refit_days = 28")
        .replace("2026-06-30", "2022-06-30")
        .replace('leagues = ["E0", "d1"]', 'leagues = ["E0", "D1"]')
        .replace('seasons = ["1920", "2021"]', 'seasons = ["1819", "1920", "2021", "2122"]'),
        newline="\n",
    )
    out = tmp_path / "out"
    wanted = [str(p) for p in files]
    typed = runner.invoke(app, ["run", *wanted, "--plan", str(plan), "--warmup", "100"])
    assert typed.exit_code == 2 and "the plan fixes --warmup" in typed.output
    short = runner.invoke(app, ["run", *wanted[1:], "--plan", str(plan), "--out", str(out)])
    assert short.exit_code == 2 and "Missing: D1_1819.csv" in short.output
    extra = tmp_path / "notes.csv"
    extra.write_text("a\n")
    more = runner.invoke(app, ["run", *wanted, str(extra), "--plan", str(plan)])
    assert more.exit_code == 2 and "Not in the plan: notes.csv" in more.output
    ok = runner.invoke(app, ["run", *wanted, "--plan", str(plan), "--out", str(out)])
    assert ok.exit_code == 0, ok.output
    record = json.loads((out / "run.json").read_text())
    assert record["plan"]["sha256"] == hashlib.sha256(plan.read_bytes()).hexdigest()
    assert record["settings"]["warmup"] == 90 and record["settings"]["bootstrap"] == 200
    assert {r["league"] for r in record["scored"]["leagues"]} == {"D1", "E0"}
    report = (out / "report.md").read_text()
    assert "Analysis plan: " in report and "## By season" in report and "## By league" in report
    assert "not committed, so no commit is recorded" in report  # tmp_path is not a repository
    assert f"--plan {plan.as_posix()}" in report
    for name in ("report.md", "run.json"):  # the same bytes on every system
        assert b"\r" not in (out / name).read_bytes()
    assert "| D1 |" in report and "| E0 |" in report


def test_a_plan_run_stops_on_a_problem_in_the_files_and_says_what(tmp_path):
    files = two_division_files(tmp_path)
    plan = tmp_path / "plan.toml"
    plan.write_text(
        GOOD.replace("warmup = 760", "warmup = 90")
        .replace('leagues = ["E0", "d1"]', 'leagues = ["E0", "D1"]')
        .replace('seasons = ["1920", "2021"]', 'seasons = ["1819", "1920", "2021", "2122"]')
        .replace("2026-06-30", "2022-06-30")
    )
    target = next(p for p in files if p.name == "E0_1920.csv")
    target.write_text(target.read_text().replace("E0,", "D1,"))
    result = runner.invoke(
        app, ["run", *map(str, files), "--plan", str(plan), "--out", str(tmp_path / "o")]
    )
    assert result.exit_code == 2 and "name says division E0 but the rows say D1" in result.output
    assert not (tmp_path / "o").exists()


def test_a_plan_with_a_mistake_in_it_stops_both_commands_and_says_what_to_change(
    tmp_path, csv_path
):
    plan = tmp_path / "plan.toml"
    plan.write_text(GOOD + "extra = 1\n")
    out = tmp_path / "out"
    for command in (["run", "--out", str(out)], ["check"]):
        result = runner.invoke(app, [command[0], str(csv_path), "--plan", str(plan), *command[1:]])
        assert result.exit_code == 2, command
        assert "the plan has settings that are not known: extra" in result.output
    assert not out.exists()


def test_an_unknown_price_source_is_refused_by_both_commands(tmp_path, csv_path):
    for command in ("run", "check"):
        result = runner.invoke(app, [command, str(csv_path), "--price-source", "nonsense"])
        assert result.exit_code == 2, command
        assert "unknown price source 'nonsense'" in result.output


def test_a_failed_leak_audit_stops_the_run_and_nothing_is_written(tmp_path, csv_path, monkeypatch):
    def leaky(*args, **kwargs):
        raise LeakError("a forecast was made by a model that had seen its own match")

    monkeypatch.setattr("face_value.cli.walk_forward", leaky)
    out = tmp_path / "out"
    result = runner.invoke(app, ["run", str(csv_path), "--out", str(out), *FAST])
    assert result.exit_code == 2
    assert "the leak audit failed, so nothing is reported" in result.output
    assert not out.exists()


def test_a_file_with_earlier_prices_gives_closing_line_value_in_the_report_and_the_record(
    tmp_path, csv_path_with_earlier, csv_path
):
    out = tmp_path / "out"
    result = runner.invoke(app, ["run", str(csv_path_with_earlier), "--out", str(out), *FAST])
    assert result.exit_code == 0, result.output
    report = (out / "report.md").read_text()
    assert "## Closing line value" in report
    record = json.loads((out / "run.json").read_text())
    assert record["scored"]["earlier_price"] == record["scored"]["matches"] > 0
    assert record["load"]["earlier_price"] > 0
    assert record["inputs"]["files"][0]["earlier_price"] == record["load"]["earlier_price"]
    bare = tmp_path / "bare"
    assert runner.invoke(app, ["run", str(csv_path), "--out", str(bare), *FAST]).exit_code == 0
    assert "## Closing line value" not in (bare / "report.md").read_text()
    assert json.loads((bare / "run.json").read_text())["scored"]["earlier_price"] == 0


def test_a_run_on_matches_with_stale_pinnacle_prices_warns_in_the_terminal_and_in_the_report(
    tmp_path, late_files
):
    out = tmp_path / "out"
    small = ["--warmup", "10", "--bootstrap", "120", "--refit-days", "28"]
    result = runner.invoke(app, ["run", *map(str, late_files), "--out", str(out), *small])
    assert result.exit_code == 0, result.output
    sentence = "matches to be scored have a Pinnacle price dated 2025-07-23 or later"
    assert f"warning: 80 {sentence}" in result.output
    assert f"- Warning: 80 {sentence}" in (out / "report.md").read_text()


def test_a_run_before_the_feed_went_stale_has_no_warning(tmp_path, csv_path):
    out = tmp_path / "out"
    result = runner.invoke(app, ["run", str(csv_path), "--out", str(out), *FAST])
    assert result.exit_code == 0, result.output
    assert "warning" not in result.output and "Warning" not in (out / "report.md").read_text()


def test_a_plan_run_refuses_stale_pinnacle_prices_and_writes_nothing(tmp_path, late_files):
    plan = tmp_path / "late_plan.toml"
    plan.write_text(LATE)
    out = tmp_path / "out"
    result = runner.invoke(
        app, ["run", *map(str, late_files), "--plan", str(plan), "--out", str(out)]
    )
    assert result.exit_code == 2
    assert "have a Pinnacle price dated 2025-07-23 or later" in result.output
    assert not out.exists()
    checked = runner.invoke(app, ["check", *map(str, late_files), "--plan", str(plan)])
    assert checked.exit_code == 2 and "PROBLEM" in checked.output


def test_the_exchange_can_be_the_benchmark(tmp_path, small_league):
    path = tmp_path / "exchange.csv"
    path.write_text(football_data_csv(small_league, columns=("BFECH", "BFECD", "BFECA")))
    refused = runner.invoke(app, ["run", str(path), "--out", str(tmp_path / "a")])
    assert refused.exit_code == 2 and "pinnacle source" in refused.output
    checked = runner.invoke(app, ["check", str(path), "--price-source", "exchange"])
    assert checked.exit_code == 0, checked.output
    ran = runner.invoke(
        app, ["run", str(path), "--out", str(tmp_path / "b"), "--price-source", "exchange", *FAST]
    )
    assert ran.exit_code == 0, ran.output
    assert "Betfair Exchange closing" in (tmp_path / "b" / "report.md").read_text()


def test_a_file_without_exchange_prices_says_which_columns_the_exchange_needs(tmp_path, csv_path):
    args = ["run", str(csv_path), "--out", str(tmp_path / "o"), "--price-source", "exchange"]
    result = runner.invoke(app, args)
    assert result.exit_code == 2 and "BFECH, BFECD and BFECA" in result.output
