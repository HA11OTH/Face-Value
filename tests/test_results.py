"""The README quotes the generated results word for word, and the repository holds no data."""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARKER = "<!-- from docs/results_simulated.md -->"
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


def copied_tables(text: str) -> list[list[str]]:
    """The table that follows each marker comment."""
    lines = text.splitlines()
    found = []
    for i, line in enumerate(lines):
        if line.strip() != MARKER:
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
    assert "data/" in (ROOT / ".gitignore").read_text().splitlines()
    skip = {".venv", "results", "data", ".git", "node_modules"}
    kept = [p for p in ROOT.rglob("*.csv") if not skip & set(p.relative_to(ROOT).parts)]
    assert kept == []
