"""The README quotes the generated results word for word, and the repository holds no data."""

import ast
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MARKER = "<!-- from docs/results_simulated.md -->"
REAL_SIZE_MARKER = "<!-- from docs/results_real_size.md -->"
LASTING_MARKER = "<!-- from docs/results_lasting_errors.md -->"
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


def _table_rows(results: str, heading: str) -> list[list[str]]:
    """The rows of the table under a heading of a results page, without its header, as cells."""
    section = results.split(heading)[1].split("\n## ")[0]
    rows = [line for line in section.splitlines() if line.startswith("|")]
    return [[c.strip() for c in row.strip("|").split("|")] for row in rows[2:]]


def test_every_table_the_readme_copies_from_the_lasting_results_is_there_exactly():
    results = (ROOT / "docs" / "results_lasting_errors.md").read_text().splitlines()
    tables = copied_tables((ROOT / "README.md").read_text(), LASTING_MARKER)
    assert len(tables) == 2
    assert [len(t) for t in tables] == [10, 9]
    for table in tables:
        for row in table:
            assert row in results, row


def test_the_lasting_results_are_the_planned_size_and_the_readme_reads_them_as_they_say():
    results = (ROOT / "docs" / "results_lasting_errors.md").read_text()
    readme = (ROOT / "README.md").read_text()
    assert "Each check runs 600 sets, with 10,000 bootstrap draws." in results
    assert "10,512 matches in all, the size of the planned first run" in results
    assert "In each of 600 sets of the same size, five leagues over six seasons" in readme
    said = re.search(
        r"said beats in at most (\d+ of 600 sets \([^)]*\)), for errors of 0.12 that last the "
        r"whole run, and called a difference in at most \d+ \([^)]*\), for errors of 0.12 that last "
        r"the whole run\. Where both intervals have to make the call, the largest share that said "
        r"beats was ([\d.]+%), for errors of 0.12 that last the whole run\.",
        results,
    )
    assert said
    assert f"the line, which is the call that would claim an edge, in {said.group(1)}" in readme
    assert f"beats was {said.group(2)} in that worst case" in readme
    assert (
        f"against the 2.5% it is built for. The team interval brings that to {said.group(2)}"
        in (ROOT / "docs" / "design.md").read_text()
    )


def test_the_readme_gives_the_spreads_and_the_power_of_the_worst_case_as_the_page_does():
    results = (ROOT / "docs" / "results_lasting_errors.md").read_text()
    readme = (ROOT / "README.md").read_text()
    rows = _table_rows(results, "## How often do they call a difference when there is none?")
    assert len(rows) == 8
    worst = next(r for r in rows if r[:2] == ["0.12", "the whole run"])
    assert worst[2:5] == ["2.64", "1.71", "2.45"]
    assert "where the real spread is 2.64 and the interval implies 1.71" in readme
    assert "implies 2.45 there" in readme
    # beats by both rules is at most 2.8% in every case but the worst one
    others = [float(r[6].split("%")[0]) for r in rows if r is not worst]
    assert max(others) == 2.8 and "at most 2.8% in every other" in readme
    # a large error that is about fifty weeks long is about 10% too narrow, and the worst a third
    fifty = next(r for r in rows if r[:2] == ["0.12", "about 50 weeks"])
    assert round(1 - float(fifty[3]) / float(fifty[2]), 1) == 0.1 and "by about 10%" in readme
    assert round(1 - float(worst[3]) / float(worst[2]), 2) == 0.35 and "about a third" in readme
    power = _table_rows(results, "## How big a gap can it find?")
    row = {r[0]: r for r in power}
    assert row["0.10"][1:] == ["+3.30", "49%", "46%", "53%", "32%"]
    assert row["0.09"][1:] == ["+4.66", "87%", "84%", "75%", "57%"]
    assert (
        "a lead of 3.3 thousandths that the interval of whole weeks finds in 53% of sets" in readme
    )
    assert "is found in 32% when the team interval has to agree too" in readme
    assert "and one of 4.7 in 57% instead of 75%" in readme
    new_every_week = [int(r[2].rstrip("%")) - int(r[3].rstrip("%")) for r in power]
    assert max(new_every_week) == 3 and "costs at most 3 points" in readme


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
