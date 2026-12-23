"""The README quotes the generated results word for word, and the repository holds no data."""

import ast
import hashlib
import json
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


REAL = ROOT / "docs" / "real"
MODELS = ["base rate", "elo", "poisson"]


def _real_report() -> str:
    return (REAL / "report.md").read_text(encoding="utf-8")


def _real_record() -> dict:
    return json.loads((REAL / "run.json").read_text(encoding="utf-8"))


def _by_name(heading: str, rows: int) -> dict[str, list[str]]:
    """The first rows of the table under a heading of the real report, by their first cell."""
    return {r[0]: r for r in _table_rows(_real_report(), heading)[:rows]}


def test_the_real_report_is_the_one_the_run_wrote_from_the_plan_as_it_stands():
    record = _real_record()
    plan = (ROOT / "docs" / "analysis_plan.toml").read_text(encoding="utf-8")
    assert hashlib.sha256(_real_report().encode()).hexdigest() == record["report_sha256"]
    assert hashlib.sha256(plan.encode()).hexdigest() == record["plan"]["sha256"]
    assert record["tool"]["dirty"] is False
    assert record["leak_audit"]["passed"] is True
    assert record["scored"]["matches"] == 10707


def test_the_real_result_folder_holds_totals_only():
    names = sorted(p.name for p in REAL.iterdir())
    assert names == ["profit.png", "reliability.png", "report.md", "run.json", "skill.png"]
    assert all((REAL / name).stat().st_size > 0 for name in names)
    assert "Match rows: none are in this report or its pictures" in _real_report()


def test_the_readme_gives_the_real_result_as_the_report_does():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    section = readme.split("## The first real result")[1].split("\n## ")[0]
    record = _real_record()
    assert "No model beats the closing line." in section
    assert sorted(record["verdicts"].values()) == sorted(
        f"{model} is worse than the closing line on Brier score and on log loss" for model in MODELS
    )
    assert "All three are worse than it, on Brier score and on log loss." in section

    against = {(r[0], r[1]): r for r in _table_rows(_real_report(), "## Against the closing line")}
    table = _table_rows(readme, "## The first real result")
    assert [row[0] for row in table] == MODELS
    for model, brier, brier_range, loss, loss_range, _ in table:
        assert [brier, brier_range] == against[(model, "Brier score")][2:4]
        assert [loss, loss_range] == against[(model, "Log loss")][2:4]

    scores = _by_name("## Scores", 4)
    line, best = scores["closing line"], scores["poisson"]
    assert f"scored {line[1]} on Brier score and {line[2]} on log loss" in section
    assert f"Poisson, {best[1]} and {best[2]}." in section
    assert "smaller than about 0.0023" in _real_report() and "about 0.0023" in section
    profit = _by_name("## Edges and simulated profit", 3)
    for model in MODELS:
        assert f"{profit[model][3]} for {model}" in section
    calibration = _by_name("## Calibration", 4)
    for name in ["closing line", *MODELS]:
        assert calibration[name][1] in section
    assert f"commit `{record['tool']['commit'][:7]}`" in section


def test_what_the_readme_says_about_seasons_leagues_and_the_market_holds_in_the_report():
    for heading, count in (("## By season", 18), ("## By league", 15)):
        rows = [r for r in _table_rows(_real_report(), heading) if r[2] in MODELS]
        assert len(rows) == count
        for row in rows:
            assert float(row[4].split(" to ")[0]) > 0 and float(row[6].split(" to ")[0]) > 0
    moved = _by_name("### Did the market move toward the bets?", 3)
    assert [moved[m][7] for m in MODELS] == ["moved away from the bets"] * 3


def test_the_expected_ranges_beside_the_result_are_the_plans():
    plan = (ROOT / "docs" / "analysis_plan.md").read_text(encoding="utf-8")
    assert "0.005 to 0.03 in Brier score, and the base rate by roughly 0.05 to 0.09" in plan
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for row in _table_rows(readme, "## The first real result"):
        low, high = (float(x) for x in row[5].split(" to "))
        assert low <= float(row[1]) <= high
    assert "uv run face-value run data/raw/*.csv" in readme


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
