import importlib.util
import json
import multiprocessing
import sys
from pathlib import Path

import pytest

from face_value.scoring import NEITHER
from face_value.simulate import (
    REAL_LEAGUE_TEAMS,
    REAL_SEASONS,
    lasting_replicate,
    pool_matches,
    run_pool,
    summarise_lasting,
)

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"

TINY = ["--equal-sets", "3", "--power-sets", "3", "--draws", "100", "--seasons", "1"]
TINY += ["--teams", "4", "4"]


@pytest.fixture(scope="module")
def real_size():
    """The script as a module, entered in sys.modules so that worker processes can find it."""
    spec = importlib.util.spec_from_file_location("real_size_script", SCRIPTS / "real_size.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["real_size_script"] = module
    spec.loader.exec_module(module)
    yield module
    del sys.modules["real_size_script"]


def _run(module, tmp_path, name, *extra):
    out = tmp_path / name
    module.main([*TINY, "--out", str(out), *extra])
    return out.read_text(encoding="utf-8")


def test_the_script_counts_the_same_sets_as_the_library(real_size):
    noises = (0.25, 0.0)
    records = real_size.collect(0.25, noises, 3, 100, 0, (4, 4), 1, workers=1, label="x")
    from_script = real_size.results_of(records, 0.25, noises, pool_matches((4, 4), 1))
    assert from_script == run_pool(
        0.25, noises, replicates=3, draws=100, seed=0, teams=(4, 4), seasons=1
    )


def test_the_script_writes_a_report_and_says_where(real_size, tmp_path, capsys):
    text = _run(real_size, tmp_path, "a.md", "--workers", "1")
    assert text.startswith("# Face-Value: does the rule that decides say the right thing")
    assert "A set is 2 leagues played over the same 1 season: 2 leagues of 4 teams," in text
    assert "equal skill: 3 of 3 sets" in capsys.readouterr().out
    assert (tmp_path / "a.md").exists()


def test_the_report_is_made_again_from_the_kept_results_without_running_the_sets(
    real_size, tmp_path, monkeypatch
):
    kept = tmp_path / "sets.json"
    first = _run(real_size, tmp_path, "a.md", "--workers", "1", "--records", str(kept))
    data = json.loads(kept.read_text(encoding="utf-8"))
    assert data["teams"] == [4, 4] and data["seasons"] == 1 and data["draws"] == 100
    assert len(data["equal"]) == 3 and len(data["power"]) == 3

    def refuse(*args, **kwargs):
        raise AssertionError("the sets were run again")

    monkeypatch.setattr(real_size, "collect", refuse)
    out = tmp_path / "b.md"
    real_size.main(["--from-records", str(kept), "--out", str(out)])
    assert out.read_text(encoding="utf-8") == first


@pytest.mark.skipif(
    multiprocessing.get_start_method() != "fork", reason="the workers need to fork to find it"
)
def test_the_numbers_do_not_depend_on_how_many_workers_share_the_job(real_size, tmp_path):
    alone = _run(real_size, tmp_path, "one.md", "--workers", "1")
    shared = _run(real_size, tmp_path, "two.md", "--workers", "2")
    assert shared == alone


def test_the_report_says_so_when_the_sets_are_the_size_of_the_planned_run(real_size, tmp_path):
    one = {"verdicts": [NEITHER, NEITHER], "differences": [0.0, 0.0], "half_width": 0.002}
    kept = {
        "teams": list(REAL_LEAGUE_TEAMS),
        "seasons": REAL_SEASONS,
        "draws": 100,
        "seed": 0,
        "equal": [[one], [one]],
        "power": [[one] * len(real_size.POWER_NOISES)] * 2,
    }
    path, out = tmp_path / "planned.json", tmp_path / "planned.md"
    path.write_text(json.dumps(kept), encoding="utf-8")
    real_size.main(["--from-records", str(path), "--out", str(out)])
    planned = f"{pool_matches():,} matches in all, the size of the planned first run. "
    assert planned in out.read_text(encoding="utf-8")

    for other in ({"seasons": REAL_SEASONS + 1}, {"teams": [20, 20, 20, 18]}):
        path.write_text(json.dumps({**kept, **other}), encoding="utf-8")
        real_size.main(["--from-records", str(path), "--out", str(out)])
        assert "the size of the planned first run" not in out.read_text(encoding="utf-8")


LASTING_TINY = ["--sets", "3", "--draws", "100", "--seasons", "1", "--teams", "4", "4"]


@pytest.fixture(scope="module")
def lasting():
    """The lasting errors script as a module that worker processes can find."""
    spec = importlib.util.spec_from_file_location(
        "lasting_errors_script", SCRIPTS / "lasting_errors.py"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules["lasting_errors_script"] = module
    spec.loader.exec_module(module)
    yield module
    del sys.modules["lasting_errors_script"]


def _run_lasting(module, tmp_path, name, *extra):
    out = tmp_path / name
    module.main([*LASTING_TINY, "--out", str(out), *extra])
    return out.read_text(encoding="utf-8")


def test_the_lasting_script_counts_the_same_sets_as_the_library(lasting):
    cells = [(0.1, 0.9, (0.1,)), (0.1, 0.0, (0.1, 0.0))]
    records = lasting.collect(cells, 3, 100, 0, (4, 4), 1, workers=1)
    from_script = lasting.results_of(records, cells, pool_matches((4, 4), 1))
    direct = [lasting_replicate(i, cells, 100, 0, (4, 4), 1) for i in range(3)]
    assert from_script == [
        [
            summarise_lasting(
                size, persistence, noise, [d[c][k] for d in direct], pool_matches((4, 4), 1)
            )
            for k, noise in enumerate(noises)
        ]
        for c, (size, persistence, noises) in enumerate(cells)
    ]


def test_the_lasting_script_has_a_cell_for_each_size_and_each_way_an_error_lasts(lasting):
    cells = lasting.the_cells()
    assert [(size, persistence) for size, persistence, _ in cells] == [
        (size, persistence) for size in lasting.SIZES for persistence in lasting.PERSISTENCE
    ]
    small, large = lasting.SIZES
    assert all(noises == (small,) for size, _, noises in cells if size == small)
    assert all(noises == lasting.POWER_SIZES for size, _, noises in cells if size == large)
    assert lasting.POWER_SIZES[0] == large and lasting.POWER_SIZES[-1] == 0.0


def test_the_lasting_script_writes_a_report_and_says_how_far_it_has_got(lasting, tmp_path, capsys):
    text = _run_lasting(lasting, tmp_path, "a.md", "--workers", "1")
    assert text.startswith("# Face-Value: does the rule that decides still hold when a forecast")
    assert "A set is 2 leagues played over the same 1 season: 2 leagues of 4 teams," in text
    assert "3 of 3 sets" in capsys.readouterr().out


def test_the_lasting_report_is_made_again_from_the_kept_results(lasting, tmp_path, monkeypatch):
    kept = tmp_path / "sets.json"
    first = _run_lasting(lasting, tmp_path, "a.md", "--workers", "1", "--records", str(kept))
    data = json.loads(kept.read_text(encoding="utf-8"))
    assert data["teams"] == [4, 4] and data["seasons"] == 1 and data["draws"] == 100
    assert len(data["records"]) == 3 and len(data["records"][0]) == len(lasting.the_cells())

    def refuse(*args, **kwargs):
        raise AssertionError("the sets were run again")

    monkeypatch.setattr(lasting, "collect", refuse)
    out = tmp_path / "b.md"
    lasting.main(["--from-records", str(kept), "--out", str(out)])
    assert out.read_text(encoding="utf-8") == first


@pytest.mark.skipif(
    multiprocessing.get_start_method() != "fork", reason="the workers need to fork to find it"
)
def test_the_lasting_numbers_do_not_depend_on_how_many_workers_share_the_job(lasting, tmp_path):
    alone = _run_lasting(lasting, tmp_path, "one.md", "--workers", "1")
    shared = _run_lasting(lasting, tmp_path, "two.md", "--workers", "2")
    assert shared == alone


def test_the_lasting_report_says_so_when_the_sets_are_the_size_of_the_planned_run(
    lasting, tmp_path
):
    one = {
        "verdicts": [NEITHER, NEITHER],
        "team_verdicts": [NEITHER, NEITHER],
        "differences": [0.0, 0.0],
        "half_width": 0.002,
        "team_half_width": 0.003,
        "market_excess": 0.004,
        "excess": 0.004,
    }
    sets = [[[one] * len(noises) for _, _, noises in lasting.the_cells()]] * 2
    kept = {
        "teams": list(REAL_LEAGUE_TEAMS),
        "seasons": REAL_SEASONS,
        "draws": 100,
        "seed": 0,
        "first": 0,
        "records": sets,
    }
    path, out = tmp_path / "planned.json", tmp_path / "planned.md"
    path.write_text(json.dumps(kept), encoding="utf-8")
    lasting.main(["--from-records", str(path), "--out", str(out)])
    planned = f"{pool_matches():,} matches in all, the size of the planned first run. "
    assert planned in out.read_text(encoding="utf-8")

    for other in ({"seasons": REAL_SEASONS + 1}, {"teams": [20, 20, 20, 18]}):
        path.write_text(json.dumps({**kept, **other}), encoding="utf-8")
        lasting.main(["--from-records", str(path), "--out", str(out)])
        assert "the size of the planned first run" not in out.read_text(encoding="utf-8")


def test_a_set_has_the_same_result_whichever_set_the_job_starts_at(lasting):
    cells = [(0.1, 0.9, (0.1, 0.0))]
    args = (cells, 100, 0, (4, 4), 1, 1)
    whole = lasting.collect(*args[:1], 3, *args[1:])
    later = lasting.collect(*args[:1], 2, *args[1:], first=1)
    assert whole[1:] == later and whole[0] != whole[1]


def test_a_long_job_run_in_parts_gives_the_report_of_the_whole_job(lasting, tmp_path):
    four = ("--workers", "1", "--sets", "4")
    whole = _run_lasting(lasting, tmp_path, "whole.md", *four)
    one, two = tmp_path / "one.json", tmp_path / "two.json"
    _run_lasting(lasting, tmp_path, "a.md", *four[:2], "--sets", "2", "--records", str(one))
    _run_lasting(
        lasting, tmp_path, "b.md", *four[:2], "--sets", "2", "--first", "2", "--records", str(two)
    )
    assert json.loads(one.read_text(encoding="utf-8"))["first"] == 0
    assert json.loads(two.read_text(encoding="utf-8"))["first"] == 2
    out = tmp_path / "joined.md"
    lasting.main(["--from-records", str(one), str(two), "--out", str(out)])
    assert out.read_text(encoding="utf-8") == whole


def test_parts_of_a_job_are_joined_only_if_they_are_alike_and_follow_on_exactly(lasting, tmp_path):
    def part(first, sets, **changed):
        record = {
            "verdicts": [NEITHER] * 2,
            "team_verdicts": [NEITHER] * 2,
            "differences": [0.0] * 2,
        }
        record |= {"half_width": 0.1, "team_half_width": 0.1, "market_excess": 0.0, "excess": 0.0}
        cells = [[record] * len(noises) for _, _, noises in lasting.the_cells()]
        made = {"teams": [4, 4], "seasons": 1, "draws": 100, "seed": 0, "first": first}
        return {**made, "records": [cells] * sets, **changed}

    def join(*parts):
        paths = []
        for i, kept in enumerate(parts):
            paths.append(tmp_path / f"{i}.json")
            paths[-1].write_text(json.dumps(kept), encoding="utf-8")
        lasting.main(["--from-records", *map(str, paths), "--out", str(tmp_path / "out.md")])

    join(part(0, 2), part(2, 1))
    for odd in ({"draws": 50}, {"seed": 1}, {"seasons": 2}, {"teams": [4, 6]}):
        with pytest.raises(SystemExit, match="not made with the same"):
            join(part(0, 2), part(2, 1, **odd))
    for parts in ((part(0, 2), part(1, 2)), (part(0, 2), part(3, 1)), (part(2, 1), part(0, 2))):
        with pytest.raises(SystemExit, match="do not follow on from each other"):
            join(*parts)
