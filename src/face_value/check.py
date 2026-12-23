"""Look at downloaded match files before anything is scored: what is in them, and what is wrong.

Nothing is fitted and no score is computed, so this is safe to run as often as needed while the
files are being downloaded. The checks need no table of what a season should hold. A league of
n teams that all play each other at home and away has n * (n - 1) matches, and every team has
n - 1 home matches and n - 1 away ones, so a missing match shows up as a count that does not
fit. A season that was cut short, or has a team's name written two ways, shows up the same way.

A problem is something that makes a run unsafe or wrong, and the run refuses on it. A note is
worth knowing and does not stop anything.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from .backtest import LeagueRun, plan_runs, stale_pinnacle
from .data import (
    CLOSING_SOURCES,
    EARLIER_SOURCES,
    LoadReport,
    Match,
    combine,
    parse_csv,
    parse_file_name,
    price_families,
    read_text,
    result_mismatches,
    stale_line,
)
from .margin import overround
from .plan import Plan

MOSTLY_PRICED = 0.98  # below this share of priced matches, a season in the window gets a note
WIDEST_MARGIN = 0.20  # one bookmaker's three prices imply between 100% and 120% in all
EXCHANGE_SHORTFALL = 0.02  # an exchange's can dip this far under 100%, as they move on their own


@dataclass
class FileCheck:
    name: str
    division: str
    season: str
    rows: int = 0
    kept: int = 0
    priced: int = 0
    first: dt.date | None = None
    last: dt.date | None = None
    teams: int = 0
    complete: bool = False
    closing_columns: bool = False
    earlier_columns: bool = False
    problems: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


@dataclass
class CheckResult:
    files: list[FileCheck]
    load: LoadReport
    runs: list[LeagueRun]
    problems: list[str]  # about the set of files
    notes: list[str]
    missing: list[str]  # files the plan lists that are not here yet

    @property
    def all_problems(self) -> list[str]:
        return [*self.problems, *(f"{f.name}: {p}" for f in self.files for p in f.problems)]

    @property
    def ok(self) -> bool:
        return not self.all_problems


def _columns(text: str) -> set[str]:
    first = next(csv.reader(io.StringIO(text)), [])
    return {c.strip() for c in first}


def _has(columns: set[str], prefixes: list[tuple[str, str]], which: list[int]) -> bool:
    return any(all(f"{prefixes[i][0]}{side}" in columns for side in "HDA") for i in which)


def _season_dates(season: str) -> tuple[dt.date, dt.date]:
    """The widest dates a season's matches can have: July of its first year to August of its end."""
    start = int(season[:4])
    return dt.date(start, 7, 1), dt.date(start + 1, 8, 31)


def _shape(matches: list[Match]) -> tuple[int, bool]:
    """The number of teams, and whether every pair played once at each ground."""
    home, away = Counter(m.home for m in matches), Counter(m.away for m in matches)
    teams = set(home) | set(away)
    n = len(teams)
    ok = len(matches) == n * (n - 1) and all(home[t] == n - 1 and away[t] == n - 1 for t in teams)
    return n, ok


def _odd_prices(matches: list[Match]) -> list[str]:
    """Sets of prices that no one source would put up, so that one of them may be mistyped."""
    out = []
    for m in matches:
        for odds in (m.odds, m.earlier):
            if not odds:
                continue
            lowest = -EXCHANGE_SHORTFALL if "Exchange" in odds.source else -1e-9
            if not lowest <= float(overround(odds.as_tuple())) <= WIDEST_MARGIN:
                prices = ", ".join(f"{x:g}" for x in odds.as_tuple())
                out.append(f"{m.date} {m.home} v {m.away}, {prices} ({odds.source})")
    return out


def check_file(
    path: Path,
    *,
    price_source: str,
    include_earlier: bool,
    window: tuple[dt.date | None, dt.date | None],
    strict_window: bool,
) -> tuple[FileCheck, list[Match], LoadReport]:
    """Read one file and say what is wrong with it.

    With `strict_window`, a season inside the window that has no price is a problem, not a note.
    """
    named = parse_file_name(path)
    division, season = named if named else ("", "")
    text = read_text(path)
    matches, report = parse_csv(
        text,
        include_earlier=include_earlier,
        league=division,
        season=season,
        price_source=price_source,
    )
    families = price_families(price_source)
    columns = _columns(text)
    out = FileCheck(
        name=path.name,
        division=division,
        season=season,
        rows=report.rows,
        kept=report.kept,
        priced=report.priced,
        closing_columns=_has(columns, list(CLOSING_SOURCES), families),
        earlier_columns=_has(columns, list(EARLIER_SOURCES), families),
    )
    if matches:
        out.first, out.last = min(m.date for m in matches), max(m.date for m in matches)
        out.teams, out.complete = _shape(matches)
    else:
        out.problems.append("no usable rows")
    if not named:
        out.notes.append("the name is not like E0_1920.csv, so its league and season are unknown")
    found = sorted({m.league for m in matches})
    if division and found and found != [division]:
        out.problems.append(
            f"the name says division {division} but the rows say {', '.join(found)}"
        )
    elif found and not division:
        out.division = ", ".join(found)
    if season and out.first and out.last:
        low, high = _season_dates(season)
        if out.first < low or out.last > high:
            out.problems.append(
                f"the dates run from {out.first} to {out.last}, which is not season {season}"
            )
    if report.skipped:
        why = ", ".join(f"{n} {reason}" for reason, n in report.skipped.items())
        out.notes.append(f"rows left out: {why}")
    odd = _odd_prices(matches)
    if odd:
        out.notes.append(
            f"{len(odd)} set(s) of prices imply less than 100% or more than "
            f"{1 + WIDEST_MARGIN:.0%} in all, so one may be wrong: {odd[0]}"
        )
    wrong = result_mismatches(text)
    if wrong:
        out.notes.append(f"{len(wrong)} result letter(s) disagree with the score: {wrong[0]}")
    if out.kept and not out.complete:
        expected = out.teams * (out.teams - 1)
        out.notes.append(
            f"not a full season: {out.kept} matches from {out.teams} team names, where {expected} "
            "are expected (a season cut short, a missing row, or a team spelled two ways)"
        )
    low_day, high_day = window
    in_window = bool(out.first and out.last) and (
        (high_day is None or out.first <= high_day) and (low_day is None or out.last >= low_day)
    )
    if in_window and out.kept and (low_day or high_day):
        if not out.closing_columns:
            line = (
                f"no closing price columns for the {price_source} source in a season that is scored"
            )
            (out.problems if strict_window else out.notes).append(line)
        elif not out.priced:
            line = "no row has a usable price in a season that is scored"
            (out.problems if strict_window else out.notes).append(line)
        elif out.priced < MOSTLY_PRICED * out.kept:
            out.notes.append(f"only {out.priced} of {out.kept} matches have a usable price")
    elif out.kept and not out.closing_columns:
        out.notes.append("no closing price columns: these matches are history only, never scored")
    return out, matches, report


def check_files(
    files: list[Path],
    *,
    price_source: str = "pinnacle",
    include_earlier: bool = False,
    warmup: int = 760,
    score_from: dt.date | None = None,
    score_to: dt.date | None = None,
    plan: Plan | None = None,
) -> CheckResult:
    ordered = sorted(files, key=lambda p: p.name)
    checks, loaded = [], []
    for path in ordered:
        check, matches, report = check_file(
            path,
            price_source=price_source,
            include_earlier=include_earlier,
            window=(score_from, score_to),
            strict_window=plan is not None,
        )
        checks.append(check)
        loaded.append((path.name, matches, report))
    merged, load = combine(loaded)
    problems: list[str] = []
    notes: list[str] = []
    for where, n in load.overlaps.items():
        problems.append(f"{n} match(es) are listed more than once: {where}")
    missing: list[str] = []
    if plan:
        missing = plan.missing(ordered)
        for name in plan.unexpected(ordered):
            problems.append(f"{name} is not one of the plan's files")
    runs = plan_runs(merged, warmup=warmup, score_from=score_from, score_to=score_to)
    if ordered and not load.priced:
        problems.append(f"no row in these files has a closing price from the {price_source} source")
    stale = stale_pinnacle(merged, warmup=warmup, score_from=score_from, score_to=score_to)
    if stale:
        line = stale_line(stale) + " End the window before that day, or use another price source."
        (problems if plan else notes).append(line)
    wanted = set(plan.leagues) if plan else set()
    for run in runs:
        if run.scored == 0 and run.matches and (run.league in wanted or not plan):
            line = f"nothing in league {run.league or '(none)'} would be scored"
            (problems if plan else notes).append(line)
    if missing:
        notes.append(
            f"{len(missing)} of the plan's {len(plan.expected()) if plan else 0} files are "
            "not here yet"
        )
    return CheckResult(checks, load, runs, problems, notes, missing)


def render(result: CheckResult, warmup: int) -> list[str]:
    """The result as plain text for the terminal."""
    heads = [
        "file",
        "league",
        "season",
        "rows",
        "kept",
        "priced",
        "first",
        "last",
        "teams",
        "full",
        "closing",
        "earlier",
    ]
    rows = [
        [
            f.name,
            f.division or "?",
            f.season or "?",
            str(f.rows),
            str(f.kept),
            str(f.priced),
            f.first.isoformat() if f.first else "-",
            f.last.isoformat() if f.last else "-",
            str(f.teams),
            "yes" if f.complete else "no",
            "yes" if f.closing_columns else "no",
            "yes" if f.earlier_columns else "no",
        ]
        for f in result.files
    ]
    widths = [
        max(len(h), *(len(r[i]) for r in rows)) if rows else len(h) for i, h in enumerate(heads)
    ]

    def line(cells: list[str]) -> str:
        return "  ".join(c.ljust(w) for c, w in zip(cells, widths, strict=True)).rstrip()

    out = [line(heads), line(["-" * w for w in widths]), *(line(r) for r in rows), ""]
    if result.runs:
        out.append(f"What a run would score (warm up {warmup} earlier matches in each league):")
        for r in result.runs:
            out.append(
                f"  {r.league or '(none)'}: {r.matches} matches loaded, {r.in_window} in the "
                f"window, {r.scored} with a price, {r.unpriced} without"
            )
        out.append("")
    for f in result.files:
        for note in f.notes:
            out.append(f"note    {f.name}: {note}")
    for note in result.notes:
        out.append(f"note    {note}")
    if result.missing:
        out.append("still to download: " + ", ".join(result.missing))
    for problem in result.all_problems:
        out.append(f"PROBLEM {problem}")
    out.append("")
    if result.ok:
        out.append(
            "No problems found."
            + (" Not everything in the plan is here yet." if result.missing else "")
        )
    else:
        out.append(
            f"{len(result.all_problems)} problem(s) found. A run will refuse until they are fixed."
        )
    return out
