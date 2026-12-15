import socket

import pytest
from typer.testing import CliRunner

from face_value import __version__
from face_value.cli import app

from .conftest import football_data_csv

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
    for name in ("report.md", "skill.png", "reliability.png", "profit.png", "edges.csv"):
        assert (out / name).stat().st_size > 0, name
    report = (out / "report.md").read_text()
    assert "## Result" in report and "## Limits" in report and "![" in report
    assert (out / "skill.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_the_run_is_repeatable(tmp_path, csv_path):
    first, second = tmp_path / "one", tmp_path / "two"
    for out in (first, second):
        assert runner.invoke(app, ["run", str(csv_path), "--out", str(out), *FAST]).exit_code == 0
    assert (first / "report.md").read_text() == (second / "report.md").read_text()
    assert (first / "edges.csv").read_text() == (second / "edges.csv").read_text()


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
