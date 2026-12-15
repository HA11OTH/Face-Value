"""Read match results and closing odds from the CSV layout used by football-data.co.uk.

The files are not part of this repository and nothing here downloads them. The site offers its
data to private individuals for research on match prediction, and asks that it is not used for
commercial products or fetched by bots or scrapers. Download the files by hand and keep them
on your own computer (the `data/` folder is ignored by git).

What is read: the date, the two teams, the full-time goals, and the three-way decimal odds. The
market used for scoring is a genuine closing price, taken in this order: Pinnacle closing
(`PSCH`, `PSCD`, `PSCA`), the market average closing price (`AvgCH` ...), Bet365 closing
(`B365CH` ...). Older files have only prices taken days before the match. Those are not closing
prices, so they are used only when asked for, and each price records which column it came from.
A match without a usable price is still kept, because models may learn from its result.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import math
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

HOME, DRAW, AWAY = 0, 1, 2
OUTCOMES = ("home", "draw", "away")

CLOSING_SOURCES = (
    ("PSC", "Pinnacle closing"),
    ("AvgC", "market average closing"),
    ("B365C", "Bet365 closing"),
)
EARLIER_SOURCES = (
    ("PS", "Pinnacle, taken before closing"),
    ("Avg", "market average, taken before closing"),
    ("B365", "Bet365, taken before closing"),
)


@dataclass(frozen=True)
class Odds:
    """Decimal odds for a home win, a draw and an away win, with the column they came from."""

    home: float
    draw: float
    away: float
    source: str
    closing: bool

    def as_tuple(self) -> tuple[float, float, float]:
        return (self.home, self.draw, self.away)


@dataclass(frozen=True)
class Match:
    date: dt.date
    home: str
    away: str
    home_goals: int
    away_goals: int
    odds: Odds | None = None
    league: str = ""

    @property
    def result(self) -> int:
        """0 for a home win, 1 for a draw, 2 for an away win."""
        if self.home_goals > self.away_goals:
            return HOME
        if self.home_goals == self.away_goals:
            return DRAW
        return AWAY


@dataclass
class LoadReport:
    """What was read, and what was left out, so a quiet loss of rows cannot go unnoticed."""

    files: int = 0
    rows: int = 0
    kept: int = 0
    skipped: Counter = field(default_factory=Counter)  # reason -> rows
    priced: int = 0  # kept rows that have usable odds
    sources: Counter = field(default_factory=Counter)  # source label -> rows

    def merge(self, other: LoadReport) -> None:
        self.files += other.files
        self.rows += other.rows
        self.kept += other.kept
        self.priced += other.priced
        self.skipped.update(other.skipped)
        self.sources.update(other.sources)

    def lines(self) -> list[str]:
        out = [f"{self.kept} of {self.rows} rows kept from {self.files} file(s)"]
        if self.skipped:
            out.append("left out: " + ", ".join(f"{n} {why}" for why, n in self.skipped.items()))
        out.append(f"{self.priced} have a usable price")
        for source, n in self.sources.most_common():
            out.append(f"  {n} from {source}")
        return out


def parse_date(text: str) -> dt.date | None:
    """A date as dd/mm/yy or dd/mm/yyyy (day first), or as year-month-day."""
    text = text.strip()
    if "-" in text:
        try:
            return dt.date.fromisoformat(text[:10])
        except ValueError:
            return None
    parts = text.split("/")
    if len(parts) != 3:
        return None
    try:
        day, month, year = (int(p) for p in parts)
    except ValueError:
        return None
    if year < 100:
        year += 1900 if year >= 70 else 2000
    try:
        return dt.date(year, month, day)
    except ValueError:
        return None


def _price(row: dict, prefix: str, label: str, closing: bool) -> Odds | None:
    try:
        values = [float(row[f"{prefix}{side}"]) for side in "HDA"]
    except (KeyError, TypeError, ValueError):
        return None
    if not all(math.isfinite(v) and v > 1.0 for v in values):
        return None
    return Odds(values[0], values[1], values[2], label, closing)


def _best_price(row: dict, include_earlier: bool) -> Odds | None:
    for prefix, label in CLOSING_SOURCES:
        found = _price(row, prefix, label, True)
        if found:
            return found
    if include_earlier:
        for prefix, label in EARLIER_SOURCES:
            found = _price(row, prefix, label, False)
            if found:
                return found
    return None


def _goals(row: dict, *names: str) -> int | None:
    for name in names:
        text = (row.get(name) or "").strip()
        if text:
            try:
                value = int(float(text))
            except ValueError:
                return None
            return value if value >= 0 else None
    return None


def parse_csv(
    text: str, *, include_earlier: bool = False, league: str = ""
) -> tuple[list[Match], LoadReport]:
    """Matches from the text of one file, in the order they appear."""
    report = LoadReport(files=1)
    matches: list[Match] = []
    for row in csv.DictReader(io.StringIO(text)):
        if not any((value or "").strip() for value in row.values() if isinstance(value, str)):
            continue  # the blank rows these files end with
        report.rows += 1
        home = (row.get("HomeTeam") or "").strip()
        away = (row.get("AwayTeam") or "").strip()
        date = parse_date(row.get("Date") or "")
        home_goals = _goals(row, "FTHG", "HG")
        away_goals = _goals(row, "FTAG", "AG")
        if not home or not away:
            report.skipped["without both team names"] += 1
        elif date is None:
            report.skipped["with an unreadable date"] += 1
        elif home_goals is None or away_goals is None:
            report.skipped["without a full-time score"] += 1
        else:
            odds = _best_price(row, include_earlier)
            matches.append(
                Match(date, home, away, home_goals, away_goals, odds, (row.get("Div") or league))
            )
            report.kept += 1
            if odds:
                report.priced += 1
                report.sources[odds.source] += 1
    return matches, report


def read_text(path: Path) -> str:
    raw = path.read_bytes()
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def load_csv(path: str | Path, **options) -> tuple[list[Match], LoadReport]:
    return parse_csv(read_text(Path(path)), **options)


def load_many(paths: Iterable[str | Path], **options) -> tuple[list[Match], LoadReport]:
    """Every file, merged and put in date order (ties keep a fixed order, so reruns agree)."""
    matches: list[Match] = []
    report = LoadReport()
    for path in paths:
        found, part = load_csv(path, **options)
        matches.extend(found)
        report.merge(part)
    matches.sort(key=lambda m: (m.date, m.home, m.away))
    return matches, report
