"""A run writes down what produced it, and nothing from the match files themselves."""

import hashlib
import json
import re
from importlib import metadata
from pathlib import Path

from face_value import __version__, provenance
from face_value.data import LoadReport
from face_value.plan import load_plan
from face_value.provenance import (
    code_state,
    file_records,
    fingerprint,
    libraries,
    plan_reference,
    sha256_of,
    sha256_text,
)

from .test_plan import write

ROOT = Path(__file__).resolve().parents[1]


def test_a_files_hash_is_its_sha256_whatever_its_size(tmp_path):
    path = tmp_path / "big.csv"
    path.write_bytes(b"x" * (3 * (1 << 20) + 17))
    assert sha256_of(path) == hashlib.sha256(path.read_bytes()).hexdigest()
    assert sha256_text("abc") == hashlib.sha256(b"abc").hexdigest()


def test_the_records_hold_names_hashes_and_counts_in_name_order(tmp_path):
    b, a = tmp_path / "E0_1920.csv", tmp_path / "D1_1920.csv"
    b.write_bytes(b"one\n")
    a.write_bytes(b"two\n")
    load = LoadReport()
    load.parts = [("E0_1920.csv", LoadReport(rows=5, kept=4, priced=3, earlier=2))]
    records = file_records([b, a], load)
    assert [r["name"] for r in records] == ["D1_1920.csv", "E0_1920.csv"]
    assert records[1]["rows"] == 5 and records[1]["kept"] == 4 and records[1]["priced"] == 3
    assert records[1]["earlier_price"] == 2 and records[0]["earlier_price"] is None
    assert records[0]["rows"] is None  # no count was given for it
    assert records[1]["division"] == "E0" and records[1]["season"] == "2019/20"
    assert records[1]["sha256"] == hashlib.sha256(b"one\n").hexdigest()
    assert "path" not in records[0] and str(tmp_path) not in json.dumps(records)


def test_the_fingerprint_changes_when_any_file_changes_and_not_with_the_order(tmp_path):
    a, b = tmp_path / "E0_1920.csv", tmp_path / "E0_2021.csv"
    a.write_text("1\n")
    b.write_text("2\n")
    load = LoadReport()
    first = fingerprint(file_records([a, b], load))
    assert first == fingerprint(file_records([b, a], load)) and len(first) == 16
    b.write_text("3\n")
    assert fingerprint(file_records([a, b], load)) != first


def test_the_libraries_are_named_with_their_versions():
    found = libraries()
    assert re.fullmatch(r"\d+\.\d+\.\d+", found["python"])
    assert found["numpy"] and found["scipy"]


def test_the_code_state_is_the_commit_when_run_from_a_checkout_and_unknown_otherwise(tmp_path):
    state = code_state()
    if (ROOT / ".git").exists():
        assert re.fullmatch(r"[0-9a-f]{40}", state["commit"])
        assert isinstance(state["dirty"], bool)
    assert code_state(tmp_path) == {"commit": None, "dirty": None}
    assert __version__


def test_a_plan_that_is_not_in_git_has_no_commit_and_keeps_its_hash(tmp_path):
    plan = load_plan(write(tmp_path))
    ref = plan_reference(plan)
    assert ref["commit"] is None and ref["sha256"] == plan.sha256
    assert ref["path"].endswith("plan.toml")


def test_a_machine_without_git_gives_no_commit_and_a_missing_library_gives_no_version(
    tmp_path, monkeypatch
):
    def no_git(*args, **kwargs):
        raise OSError("git is not installed")

    monkeypatch.setattr(provenance.subprocess, "run", no_git)
    assert provenance._git("rev-parse", "HEAD", cwd=tmp_path) is None
    assert code_state() == {"commit": None, "dirty": None}

    def not_installed(name):
        raise metadata.PackageNotFoundError(name)

    monkeypatch.setattr(provenance.metadata, "version", not_installed)
    found = libraries()
    assert found["numpy"] is None and found["python"]
