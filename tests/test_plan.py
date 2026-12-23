"""A plan fixes every setting before a run, and lists the files the run must be given."""

import datetime as dt
import hashlib
from dataclasses import replace

import pytest

from face_value.plan import Plan, PlanError, Settings, load_plan, parse_day

GOOD = """
name = "test plan"
margin = "shin"
price_source = "pinnacle"
models = "base,elo,poisson"
warmup = 760
refit_days = 14
edge_threshold = 0.05
commission = 0.02
bootstrap = 10000
seed = 0
score_from = 2019-08-01
score_to = 2026-06-30
leagues = ["E0", "d1"]
seasons = ["1920", "2021"]
"""

# a plan that scores the one season of the `late_files` fixture, against Pinnacle's prices
LATE = (
    GOOD.replace('leagues = ["E0", "d1"]', 'leagues = ["E0"]')
    .replace('seasons = ["1920", "2021"]', 'seasons = ["2526"]')
    .replace("2019-08-01", "2025-08-01")
    .replace("warmup = 760", "warmup = 10")
    .replace("bootstrap = 10000", "bootstrap = 200")
)


def write(tmp_path, text=GOOD):
    path = tmp_path / "plan.toml"
    path.write_text(text, newline="\n")
    return path


def test_a_plan_is_read_with_every_setting_and_the_hash_of_its_bytes(tmp_path):
    path = write(tmp_path)
    plan = load_plan(path)
    assert plan.name == "test plan"
    assert plan.settings == Settings(
        margin="shin",
        price_source="pinnacle",
        include_earlier=False,
        models="base,elo,poisson",
        warmup=760,
        refit_days=14,
        edge_threshold=0.05,
        commission=0.02,
        bootstrap=10000,
        seed=0,
        score_from=dt.date(2019, 8, 1),
        score_to=dt.date(2026, 6, 30),
    )
    assert plan.leagues == ("E0", "D1")
    assert plan.sha256 == hashlib.sha256(path.read_bytes()).hexdigest()


def test_the_plan_names_the_files_it_needs_and_finds_what_is_missing_or_extra(tmp_path):
    plan = load_plan(write(tmp_path))
    assert sorted(plan.expected().values()) == [
        "D1_1920.csv",
        "D1_2021.csv",
        "E0_1920.csv",
        "E0_2021.csv",
    ]
    here = ["e0_1920.csv", "D1_2021.csv", "notes.csv", "E0_2223.csv"]
    assert plan.missing(here) == ["D1_1920.csv", "E0_2021.csv"]
    assert plan.unexpected(here) == ["E0_2223.csv", "notes.csv"]


def test_a_changed_byte_changes_the_hash(tmp_path):
    one = load_plan(write(tmp_path)).sha256
    two = load_plan(write(tmp_path, GOOD.replace("seed = 0", "seed = 1"))).sha256
    assert one != two


@pytest.mark.parametrize(
    "edit, word",
    [
        (lambda t: t + "extra = 1\n", "extra"),
        (lambda t: t.replace('margin = "shin"\n', ""), "margin"),
        (lambda t: t.replace("warmup = 760", 'warmup = "760"'), "warmup"),
        (lambda t: t.replace("warmup = 760", "warmup = true"), "warmup"),
        (lambda t: t.replace('margin = "shin"', 'margin = "magic"'), "margin"),
        (lambda t: t.replace('"pinnacle"', '"magic"'), "price_source"),
        (lambda t: t.replace("score_to = 2026-06-30", "score_to = 2019-01-01"), "before"),
        (lambda t: t.replace("score_from = 2019-08-01", 'score_from = "soon"'), "score_from"),
        (lambda t: t.replace("score_from = 2019-08-01", "score_from = 20190801"), "score_from"),
        (
            lambda t: t.replace("score_to = 2026-06-30", "score_to = 2026-06-30T12:00:00"),
            "score_to",
        ),
        (lambda t: t.replace('seasons = ["1920", "2021"]', 'seasons = ["1921"]'), "1921"),
        (lambda t: t.replace('seasons = ["1920", "2021"]', "seasons = []"), "at least one"),
        (lambda t: t.replace('leagues = ["E0", "d1"]', 'leagues = ["E 0"]'), "E 0"),
        (lambda t: t.replace('name = "test plan"', "name ="), "TOML"),
    ],
)
def test_a_plan_with_anything_wrong_in_it_is_refused_by_name(tmp_path, edit, word):
    with pytest.raises(PlanError, match=word):
        load_plan(write(tmp_path, edit(GOOD)))


def test_a_plan_that_is_not_there_is_refused(tmp_path):
    with pytest.raises(PlanError, match="cannot read"):
        load_plan(tmp_path / "nope.toml")


def test_a_date_can_be_given_as_text_or_as_a_date_and_nothing_stays_nothing():
    assert parse_day("2019-08-01", "x") == dt.date(2019, 8, 1)
    assert parse_day(dt.date(2019, 8, 1), "x") == dt.date(2019, 8, 1)
    assert parse_day(None, "x") is None
    with pytest.raises(PlanError, match="--score-from"):
        parse_day("1 August", "--score-from")


def test_the_settings_print_as_the_options_that_would_give_them():
    settings = Settings(score_from=dt.date(2019, 8, 1), include_earlier=True)
    text = settings.command()
    assert "--margin shin" in text and "--price-source pinnacle" in text
    assert "--score-from 2019-08-01" in text and "--include-earlier" in text
    assert "--score-to" not in text
    assert settings.as_dict()["score_from"] == "2019-08-01"
    assert settings.as_dict()["score_to"] is None


def test_a_plan_built_by_hand_with_a_season_that_makes_no_file_name_is_refused(tmp_path):
    plan = Plan(
        path=tmp_path / "plan.toml",
        name="by hand",
        settings=Settings(),
        leagues=("E0",),
        seasons=("19",),
        sha256="",
    )
    with pytest.raises(PlanError, match="'E0_19' is not a division and season"):
        plan.expected()


def test_a_plan_checked_out_with_windows_line_endings_has_the_same_hash(tmp_path):
    windows = tmp_path / "windows.toml"
    windows.write_bytes(GOOD.replace("\n", "\r\n").encode("utf-8"))
    assert load_plan(windows) == replace(load_plan(write(tmp_path)), path=windows)
