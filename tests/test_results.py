"""The README quotes the generated results word for word, and the repository holds no data."""

import ast
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MARKER = "<!-- from docs/results_simulated.md -->"
REAL_SIZE_MARKER = "<!-- from docs/results_real_size.md -->"
FORBIDDEN = {
    "requests",
    "urllib",
    "urllib3",
    "http",
    "httpx",
    "aiohttp",
    "socket",
    "ftplib",
    "smtplib",
    "websockets",
}


def copied_tables(text: str, marker: str = MARKER) -> list[list[str]]:
    """The table that follows each marker comment."""
    lines = text.splitlines()
    found = []
    for i, line in enumerate(lines):
        if line.strip() != marker:
            continue
        rest = lines[i + 1 :]
        while rest and not rest[0].strip():
            rest = rest[1:]
        table = []
        for row in rest:
            if not row.startswith("|"):
                break
            table.append(row)
        found.append(table)
    return found


def test_every_table_the_readme_copies_is_in_the_results_exactly():
    results = (ROOT / "docs" / "results_simulated.md").read_text().splitlines()
    tables = copied_tables((ROOT / "README.md").read_text())
    assert len(tables) >= 3
    for table in tables:
        assert len(table) >= 3
        for row in table:
            assert row in results, row


def test_every_table_the_readme_copies_from_the_real_size_results_is_there_exactly():
    results = (ROOT / "docs" / "results_real_size.md").read_text().splitlines()
    tables = copied_tables((ROOT / "README.md").read_text(), REAL_SIZE_MARKER)
    assert len(tables) == 2
    for table in tables:
        assert len(table) >= 3
        for row in table:
            assert row in results, row


def test_the_readme_gives_the_real_size_figures_as_the_results_file_does():
    results = (ROOT / "docs" / "results_real_size.md").read_text()
    readme = (ROOT / "README.md").read_text()
    called = re.search(r"It called a difference in (\d+ of \d+ sets \([^)]*\))", results)
    edge = re.search(r"which is the call that would claim an edge, in (\d+ \([^)]*\))", results)
    assert called and edge
    assert f"the rule called a difference in {called.group(1)}" in readme
    assert f"which is the call that would claim an edge, in {edge.group(1)}" in readme
    row = re.search(r"^\| Both scores, the rule that decides \|[^\n]*", results, re.MULTILINE)
    assert row and row.group(0).count("%") == 4
    assert row.group(0) in readme


def test_the_committed_results_say_both_pipeline_demos_came_out_as_written_down():
    text = (ROOT / "docs" / "results_simulated.md").read_text()
    assert text.count("It came out as expected.") == 2
    assert "did not come out as expected" not in text


def test_the_committed_demo_reports_and_pictures_are_there():
    for demo in ("sharp-market", "weak-market"):
        folder = ROOT / "docs" / "demo" / demo
        for name in ("report.md", "skill.png", "reliability.png", "profit.png"):
            assert (folder / name).stat().st_size > 0, (demo, name)
    assert (ROOT / "docs" / "power.png").stat().st_size > 0


def test_the_readme_says_the_real_data_run_has_not_been_done():
    text = (ROOT / "README.md").read_text()
    assert "not run it on real match files" in text
    assert "uv run face-value run data/raw/*.csv" in text


def test_the_package_imports_nothing_that_opens_a_connection():
    for path in (ROOT / "src").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Import):
                names = {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                names = {node.module.split(".")[0]}
            else:
                continue
            assert not FORBIDDEN & names, (path.name, names)


def test_no_match_files_are_kept_in_the_repository():
    ignored = (ROOT / ".gitignore").read_text().splitlines()
    assert "data/" in ignored and "results/" in ignored
    skip = {".venv", "results", "data", ".git", "node_modules"}
    kept = [p for p in ROOT.rglob("*.csv") if not skip & set(p.relative_to(ROOT).parts)]
    assert kept == []


def test_git_tracks_no_match_file_and_nothing_from_the_data_or_results_folders():
    """The working tree check above misses a file that was added with `git add -f`."""
    try:
        done = subprocess.run(
            ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True
        )
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("not a git checkout")
    tracked = done.stdout.splitlines()
    assert tracked, "git listed no files"
    bad = [
        f for f in tracked if f.lower().endswith(".csv") or f.split("/")[0] in {"data", "results"}
    ]
    assert bad == []
