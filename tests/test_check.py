"""The check looks at downloaded files and scores nothing."""

import datetime as dt

import pytest
from typer.testing import CliRunner

from face_value.check import check_files, render
from face_value.cli import app
from face_value.plan import load_plan
from face_value.simulate import SimConfig

from .conftest import season_files, simulate_league, two_division_files
from .test_plan import GOOD, LATE, write

runner = CliRunner()


@pytest.fixture
def files(tmp_path):
    return two_division_files(tmp_path)


def by_name(result):
    return {f.name: f for f in result.files}


def test_a_clean_set_of_files_has_no_problems_and_every_season_is_full(files):
    result = check_files(files, warmup=90)
    assert result.ok and result.all_problems == []
    for f in result.files:
        assert (f.rows, f.kept, f.priced, f.teams) == (90, 90, 90, 10)
        assert f.complete and f.closing_columns and not f.earlier_columns
        assert f.first.year == int(f.season[:4])
    assert [(r.league, r.matches) for r in result.runs] == [("D1", 360), ("E0", 360)]


def test_what_a_run_would_score_is_counted_without_fitting_anything(files):
    result = check_files(files, warmup=90, score_from=dt.date(2019, 8, 1))
    for run in result.runs:
        assert run.scored == run.in_window == 270 and run.unpriced == 0
        assert run.first >= dt.date(2019, 8, 1)


def test_a_missing_match_is_a_note_about_a_season_that_is_not_full_and_not_a_problem(files):
    target = next(p for p in files if p.name == "E0_2021.csv")
    lines = target.read_text().splitlines()
    target.write_text("\n".join(lines[:-1]) + "\n")
    result = check_files(files, warmup=90)
    f = by_name(result)["E0_2021.csv"]
    assert f.kept == 89 and not f.complete and result.ok
    assert any("not a full season: 89 matches from 10 team names" in n for n in f.notes)


def test_a_file_whose_rows_name_another_division_is_a_problem(files):
    target = next(p for p in files if p.name == "E0_1920.csv")
    target.write_text(target.read_text().replace("E0,", "D1,"))
    result = check_files(files, warmup=90)
    assert not result.ok
    assert any("name says division E0 but the rows say D1" in p for p in result.all_problems)


def test_a_file_named_for_a_season_it_does_not_hold_is_a_problem(tmp_path):
    league = simulate_league(seed=3)
    paths = season_files(tmp_path, league)
    wrong = tmp_path / "E0_2526.csv"
    wrong.write_text(paths[0].read_text())
    result = check_files([wrong], warmup=10)
    assert any("is not season 2025/26" in p for p in result.all_problems)


def test_the_same_season_downloaded_twice_is_a_problem_and_names_both_files(files, tmp_path):
    copy = tmp_path / "E0_1920 (1).csv"
    copy.write_text(next(p for p in files if p.name == "E0_1920.csv").read_text())
    result = check_files([*files, copy], warmup=90)
    assert any("90 match(es) are listed more than once" in p for p in result.problems)
    assert any("E0_1920 (1).csv" in p for p in result.problems)


def test_a_file_with_no_closing_prices_is_history_only_and_a_note_outside_a_plan(tmp_path):
    league = simulate_league(seed=4)
    (path,) = season_files(tmp_path, league, columns=())[:1]
    result = check_files([path], warmup=10)
    (f,) = result.files
    assert not f.closing_columns and f.priced == 0
    assert any("history only" in n for n in f.notes)
    assert any("no row in these files has a closing price" in p for p in result.problems)


def test_a_season_the_plan_scores_that_has_no_prices_is_a_problem(files, tmp_path):
    plan = load_plan(write(tmp_path, GOOD.replace("2019-08-01", "2018-08-01")))
    bare = next(p for p in files if p.name == "E0_1920.csv")
    text = bare.read_text().splitlines()
    head = ",".join(text[0].split(",")[:7])
    bare.write_text("\n".join([head, *(",".join(r.split(",")[:7]) for r in text[1:])]) + "\n")
    result = check_files(files, warmup=90, plan=plan, score_from=plan.settings.score_from)
    assert any("E0_1920.csv: no closing price columns" in p for p in result.all_problems)
    loose = check_files(files, warmup=90, score_from=dt.date(2018, 8, 1))
    assert any("no closing price columns" in n for f in loose.files for n in f.notes)
    assert loose.ok


def test_with_a_plan_extra_files_are_problems_and_the_files_still_to_download_are_listed(
    files, tmp_path
):
    plan = load_plan(write(tmp_path))
    full = check_files(files, warmup=90, plan=plan)
    assert full.missing == []
    extras = ["D1_1819.csv", "D1_2122.csv", "E0_1819.csv", "E0_2122.csv"]
    for name in extras:
        assert any(f"{name} is not one of the plan's files" in p for p in full.problems)
    assert not any(line.startswith("still to download:") for line in render(full, 90))

    (gone,) = [p for p in files if p.name == "E0_2021.csv"]
    gone.unlink()
    short = check_files([p for p in files if p.exists()], warmup=90, plan=plan)
    assert short.missing == ["E0_2021.csv"]
    assert "still to download: E0_2021.csv" in render(short, 90)


def test_the_report_in_plain_text_has_a_row_per_file_and_a_verdict_line(files):
    lines = render(check_files(files, warmup=90), 90)
    text = "\n".join(lines)
    assert lines[0].split()[:3] == ["file", "league", "season"]
    assert text.count(".csv") >= len(files)
    assert "No problems found." in text and "What a run would score" in text


def test_the_command_exits_with_two_on_a_problem_and_zero_otherwise(files, tmp_path):
    ok = runner.invoke(app, ["check", *map(str, files), "--warmup", "90"])
    assert ok.exit_code == 0, ok.output
    assert "No problems found." in ok.output
    target = next(p for p in files if p.name == "E0_1920.csv")
    target.write_text(target.read_text().replace("E0,", "D1,"))
    bad = runner.invoke(app, ["check", *map(str, files), "--warmup", "90"])
    assert bad.exit_code == 2 and "PROBLEM" in bad.output


def test_the_command_needs_files_or_a_plan_and_with_a_plan_alone_lists_every_file(tmp_path):
    nothing = runner.invoke(app, ["check"])
    assert nothing.exit_code == 2 and "give the match files" in nothing.output
    plan = write(tmp_path)
    listed = runner.invoke(app, ["check", "--plan", str(plan)])
    assert listed.exit_code == 0, listed.output
    assert "still to download: D1_1920.csv, D1_2021.csv, E0_1920.csv, E0_2021.csv" in listed.output


def test_a_plan_cannot_be_combined_with_a_setting_typed_on_the_command_line(tmp_path):
    result = runner.invoke(app, ["check", "--plan", str(write(tmp_path)), "--warmup", "10"])
    assert result.exit_code == 2
    assert "the plan fixes --warmup" in result.output


def blank_prices(path, keep=0):
    """Blank the closing price on every row after the first `keep` rows."""
    lines = path.read_text().splitlines()
    out = [lines[0]]
    for number, line in enumerate(lines[1:]):
        fields = line.split(",")
        out.append(line if number < keep else ",".join([*fields[:7], "", "", ""]))
    path.write_text("\n".join(out) + "\n")


def test_a_season_that_is_scored_but_has_no_price_in_any_row_is_a_problem_only_under_a_plan(
    files, tmp_path
):
    plan = load_plan(write(tmp_path))
    target = next(p for p in files if p.name == "E0_1920.csv")
    blank_prices(target)
    strict = check_files(files, warmup=90, plan=plan, score_from=plan.settings.score_from)
    assert any(
        "E0_1920.csv: no row has a usable price in a season that is scored" in p
        for p in strict.all_problems
    )
    loose = check_files(files, warmup=90, score_from=dt.date(2019, 8, 1))
    assert loose.ok
    assert any("no row has a usable price" in n for f in loose.files for n in f.notes)


def test_a_season_that_is_mostly_unpriced_is_a_note_with_the_counts(files):
    target = next(p for p in files if p.name == "E0_2021.csv")
    blank_prices(target, keep=20)
    result = check_files(files, warmup=90, score_from=dt.date(2019, 8, 1))
    f = by_name(result)["E0_2021.csv"]
    assert (f.kept, f.priced) == (90, 20) and result.ok
    assert "only 20 of 90 matches have a usable price" in f.notes
    assert "note    E0_2021.csv: only 20 of 90 matches have a usable price" in render(result, 90)


def test_rows_that_cannot_be_used_are_counted_by_reason_and_a_file_of_none_is_a_problem(
    files, tmp_path
):
    target = next(p for p in files if p.name == "E0_1920.csv")
    lines = target.read_text().splitlines()
    fields = lines[5].split(",")
    fields[4] = ""
    lines[5] = ",".join(fields)
    target.write_text("\n".join(lines) + "\n")
    result = check_files(files, warmup=90)
    f = by_name(result)["E0_1920.csv"]
    assert f.kept == 89 and "rows left out: 1 without a full-time score" in f.notes

    empty = tmp_path / "E0_2223.csv"
    empty.write_text("Div,Date,HomeTeam,AwayTeam,FTHG,FTAG,PSCH,PSCD,PSCA\n")
    nothing = check_files([empty], warmup=10)
    assert not nothing.ok and any("E0_2223.csv: no usable rows" in p for p in nothing.all_problems)


STALE = "80 matches to be scored have a Pinnacle price dated 2025-07-23 or later"


def test_a_plan_refuses_files_it_would_score_against_pinnacle_prices_from_after_its_feed_went_stale(
    late_files, tmp_path
):
    plan = load_plan(write(tmp_path, LATE))
    window = {"score_from": plan.settings.score_from, "score_to": plan.settings.score_to}
    result = check_files(late_files, warmup=10, plan=plan, **window)
    assert not result.ok
    (line,) = [p for p in result.problems if "Pinnacle price dated" in p]
    assert line.startswith(STALE) and line.endswith(
        "End the window before that day, or use another price source."
    )
    assert "football-data.co.uk says Pinnacle's prices are out of date" in line


def test_without_a_plan_stale_pinnacle_prices_are_a_note_and_the_check_still_passes(late_files):
    result = check_files(late_files, warmup=10, score_from=dt.date(2025, 8, 1))
    assert result.ok and any(STALE in n for n in result.notes)
    assert any(line.startswith("note    " + STALE) for line in render(result, 10))


def test_a_window_that_ends_before_the_feed_went_stale_has_nothing_to_say_about_it(late_files):
    result = check_files(late_files, warmup=10, score_to=dt.date(2025, 7, 22))
    assert not any("Pinnacle price dated" in line for line in [*result.notes, *result.all_problems])


def test_other_price_sources_are_not_held_to_the_day_pinnacle_went_stale(tmp_path):
    config = SimConfig(teams=10, seasons=1, market_noise=0.4, start=dt.date(2025, 8, 9))
    columns = ("AvgCH", "AvgCD", "AvgCA")
    files = season_files(tmp_path, simulate_league(seed=5, config=config), columns=columns)
    result = check_files(files, warmup=10, price_source="average", score_from=dt.date(2025, 8, 1))
    assert result.ok
    assert not any("Pinnacle price dated" in line for line in [*result.notes, *result.all_problems])


def _change_cell(path, row, column, value):
    lines = path.read_text().splitlines()
    cells = lines[row].split(",")
    cells[lines[0].split(",").index(column)] = value
    lines[row] = ",".join(cells)
    path.write_text("\n".join(lines) + "\n")


@pytest.mark.parametrize("price", ["1.01", "900"])
def test_prices_no_bookmaker_would_put_up_are_a_note_and_not_a_problem(files, price):
    target = next(p for p in files if p.name == "E0_2021.csv")
    assert not any("imply" in n for f in check_files(files, warmup=90).files for n in f.notes)
    _change_cell(target, 1, "PSCH", price)
    _change_cell(target, 1, "PSCD", price)
    result = check_files(files, warmup=90)
    notes = by_name(result)["E0_2021.csv"].notes
    assert result.ok
    assert any(n.startswith("1 set(s) of prices imply less than 100% or more than 120%")
               and "Pinnacle closing" in n for n in notes)  # fmt: skip


def test_an_earlier_price_that_is_wrong_is_noted_too(tmp_path):
    files = two_division_files(tmp_path, earlier=1.04)
    target = next(p for p in files if p.name == "E0_2021.csv")
    _change_cell(target, 1, "PSH", "900")
    _change_cell(target, 1, "PSD", "900")
    notes = by_name(check_files(files, warmup=90, include_earlier=False))["E0_2021.csv"].notes
    assert any("taken before closing" in n for n in notes)


def test_a_result_letter_against_the_score_is_a_note(files):
    target = next(p for p in files if p.name == "E0_2021.csv")
    letter = target.read_text().splitlines()[1].split(",")[6]
    _change_cell(target, 1, "FTR", "A" if letter != "A" else "H")
    result = check_files(files, warmup=90)
    assert result.ok
    assert any(n.startswith("1 result letter(s) disagree with the score: ")
               for n in by_name(result)["E0_2021.csv"].notes)  # fmt: skip


@pytest.mark.parametrize(
    ("source", "columns", "home", "noted"),
    [
        ("exchange", "BFEC", "3.02", False),  # a shade under 100% in all, which an exchange can be
        ("exchange", "BFEC", "3.6", True),  # well under it
        ("pinnacle", "PSC", "3.02", True),  # a bookmaker is never under it
    ],
)
def test_how_far_under_the_whole_a_set_of_prices_may_be(tmp_path, source, columns, home, noted):
    heads = ",".join(columns + side for side in "HDA")
    path = tmp_path / "E0_2425.csv"
    path.write_text(
        f"Div,Date,HomeTeam,AwayTeam,FTHG,FTAG,{heads}\n"
        f"E0,17/08/2024,Aldermoor,Dunmere,1,0,{home},3.0,3.0\n"
    )
    result = check_files([path], price_source=source, warmup=0)
    assert any("imply less than 100%" in n for n in result.files[0].notes) is noted
