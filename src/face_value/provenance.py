"""What a run records about itself, so a result can be traced to code, settings and files.

`run.json` is written next to the report. It holds no match: only file names and hashes, counts,
the settings, the version of the code and of the main libraries, and the verdict sentences. Two
runs with the same code, settings and files write the same file, which is why it holds no time.
"""

from __future__ import annotations

import hashlib
import json
import platform
import subprocess
from importlib import metadata
from pathlib import Path

from . import __version__
from .backtest import Backtest
from .data import LoadReport, parse_file_name
from .plan import Plan, Settings

LIBRARIES = ("numpy", "scipy", "matplotlib", "typer")


def sha256_of(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _git(*args: str, cwd: Path) -> str | None:
    try:
        done = subprocess.run(
            ["git", *args], cwd=cwd, capture_output=True, text=True, timeout=10, check=False
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def code_state(package_dir: Path | None = None) -> dict:
    """The commit the code is at, and whether anything is changed or new, when it is a checkout.

    The package must sit at `<repository>/src/face_value`. Run from an installed copy, or from a
    checkout of something else, both answers are None and not a guess.
    """
    here = (package_dir or Path(__file__).resolve().parent).resolve()
    top = _git("rev-parse", "--show-toplevel", cwd=here)
    if not top or Path(top).resolve() != here.parent.parent:
        return {"commit": None, "dirty": None}
    status = _git("status", "--porcelain", cwd=here)
    return {
        "commit": _git("rev-parse", "HEAD", cwd=here),
        "dirty": None if status is None else bool(status),
    }


def libraries() -> dict:
    out = {"python": platform.python_version()}
    for name in LIBRARIES:
        try:
            out[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            out[name] = None
    return out


def plan_reference(plan: Plan) -> dict:
    """Which plan, which bytes of it, and the commit that last changed it (None if untracked)."""
    folder = plan.path.resolve().parent
    commit = _git("log", "-1", "--format=%H", "--", plan.path.name, cwd=folder)
    return {"path": plan.path.as_posix(), "sha256": plan.sha256, "commit": commit or None}


def file_records(files: list[Path], load: LoadReport) -> list[dict]:
    """A name, a hash and the counts for every input file, in name order."""
    counts = {name: part for name, part in load.parts}
    out = []
    for path in files:
        part = counts.get(path.name)
        named = parse_file_name(path)
        out.append(
            {
                "name": path.name,
                "sha256": sha256_of(path),
                "bytes": path.stat().st_size,
                "division": named[0] if named else None,
                "season": named[1] if named else None,
                "rows": part.rows if part else None,
                "kept": part.kept if part else None,
                "priced": part.priced if part else None,
                "earlier_price": part.earlier if part else None,
            }
        )
    return sorted(out, key=lambda r: r["name"])


def fingerprint(records: list[dict]) -> str:
    """One short hash of every file's name and content, in name order."""
    return sha256_text("\n".join(f"{r['name']}:{r['sha256']}" for r in records))[:16]


def run_record(
    *,
    settings: Settings,
    plan: dict | None,
    files: list[dict],
    load: LoadReport,
    bt: Backtest,
    verdicts: dict[str, str],
    team_checks: dict[str, str],
    report_sha256: str,
) -> dict:
    audit = bt.audit()
    return {
        "tool": {"name": "face-value", "version": __version__, **code_state()},
        "libraries": libraries(),
        "settings": settings.as_dict(),
        "plan": plan,
        "inputs": {"fingerprint": fingerprint(files), "files": files},
        "load": {
            "files": load.files,
            "rows": load.rows,
            "kept": load.kept,
            "priced": load.priced,
            "earlier_price": load.earlier,
            "skipped": dict(load.skipped),
            "price_columns_used": dict(load.sources),
        },
        "scored": {
            "matches": bt.n,
            "first": bt.dates[0].isoformat(),
            "last": bt.dates[-1].isoformat(),
            "price_columns_used": dict(bt.sources),
            "earlier_price": int(bt.early_rows().sum()),
            "leagues": [
                {
                    "league": r.league,
                    "loaded": r.matches,
                    "in_window": r.in_window,
                    "scored": r.scored,
                    "history": r.history,
                    "refits": r.refits,
                }
                for r in bt.runs
            ],
        },
        "leak_audit": {
            "forecasts": audit.forecasts,
            "min_gap_days": audit.min_gap_days,
            "violations": audit.violations,
            "passed": audit.passed,
        },
        "verdicts": verdicts,
        "team_checks": team_checks,
        "report_sha256": report_sha256,
    }


def write_run_json(folder: Path, record: dict) -> Path:
    path = folder / "run.json"
    text = json.dumps(record, indent=2, sort_keys=True) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")
    return path
