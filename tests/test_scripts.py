import importlib.util
import json
import multiprocessing
import sys
from pathlib import Path

import pytest

from face_value.scoring import NEITHER
from face_value.simulate import REAL_LEAGUE_TEAMS, REAL_SEASONS, pool_matches, run_pool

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
