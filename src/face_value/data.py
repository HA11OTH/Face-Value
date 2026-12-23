"""Read match results and closing odds from the CSV layout used by football-data.co.uk.

The files are not part of this repository and nothing here downloads them. The site offers its
data to private individuals for research on match prediction, and asks that it is not used for
commercial products or fetched by bots or scrapers. Download the files by hand and keep them
on your own computer (the `data/` folder is ignored by git).

What is read: the date, the two teams, the full-time goals, and the three-way decimal odds. The
market used for scoring is a genuine closing price from one named source: Pinnacle closing
(`PSCH`, `PSCD`, `PSCA`), the market average closing price (`AvgCH` ...), Bet365 closing
(`B365CH` ...) or Betfair Exchange closing (`BFECH` ...), whose prices are before the exchange's
commission. The default is Pinnacle only, so a run never quietly mixes sources row by row;
`best` takes the first of the three bookmaker sources that a row has, and says so in the report.
It does not read the exchange. Older files have
only prices taken days before the match. Those are not closing prices, so they are used only when
asked for, and each price records which column it came from. A match without a usable price is
still kept, because models may learn from its result.

The earlier price of the same bookmaker (`PSH`, `PSD`, `PSA` for Pinnacle) is kept next to the
closing price when the row has both. It is not used for scoring. It is the price a bet would have
been taken at, so that the move to the close can be measured (see clv.py).

A file called like `E0_1920.csv` (division, then the two years of the season) also tells the
loader which league and season its rows belong to.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import math
import re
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
    ("BFEC", "Betfair Exchange closing"),
)
EARLIER_SOURCES = (
    ("PS", "Pinnacle, taken before closing"),
    ("Avg", "market average, taken before closing"),
    ("B365", "Bet365, taken before closing"),
    ("BFE", "Betfair Exchange, taken before closing"),
)
PRICE_SOURCES = ("pinnacle", "average", "bet365", "exchange", "best")
_FAMILY = {"pinnacle": 0, "average": 1, "bet365": 2, "exchange": 3}
_BEST = ("pinnacle", "average", "bet365")  # what `best` reads, in the order it tries them

# football-data.co.uk says that since this day Pinnacle's public feed has been out of date relative
# to other bookmakers, for the prices before the close and the closing prices alike, and that
# those prices are left out of its market averages. A Pinnacle price from then on is not a
# closing line, whatever its column is called. Other people's notes say the columns stop in
# January 2026 and are absent for 2026/27.
PINNACLE_STALE_FROM = dt.date(2025, 7, 23)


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
    season: str = ""  # like "2019/20", from the file name; empty when the name did not say
    # The same bookmaker's price from before the close. Only set when `odds` is a closing price.
    earlier: Odds | None = None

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
    earlier: int = 0  # priced rows that also have the same source's price from before the close
    sources: Counter = field(default_factory=Counter)  # source label -> rows
    overlaps: Counter = field(default_factory=Counter)  # which files list the same match -> matches
    parts: list[tuple[str, LoadReport]] = field(default_factory=list)  # each file's own report
    stale: int = 0  # matches to be scored with a Pinnacle price from after its feed went stale

    @property
    def duplicated(self) -> int:
        return sum(self.overlaps.values())

    def merge(self, other: LoadReport) -> None:
        self.files += other.files
        self.rows += other.rows
        self.kept += other.kept
        self.priced += other.priced
        self.earlier += other.earlier
        self.skipped.update(other.skipped)
        self.sources.update(other.sources)
        self.overlaps.update(other.overlaps)

    def lines(self) -> list[str]:
        out = [f"{self.kept} of {self.rows} rows kept from {self.files} file(s)"]
        if self.skipped:
            out.append("left out: " + ", ".join(f"{n} {why}" for why, n in self.skipped.items()))
        out.append(f"{self.priced} have a usable price")
        if self.earlier:
            out.append(f"{self.earlier} of those also have the same source's earlier price")
        for source, n in self.sources.most_common():
            out.append(f"  {n} from {source}")
        for where, n in self.overlaps.most_common():
            out.append(f"duplicated: {n} match(es) in {where}")
        if self.stale:
            out.append("warning: " + stale_line(self.stale))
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


_FILE_NAME = re.compile(r"^(?P<div>[A-Za-z0-9]+)_(?P<first>\d{2})(?P<second>\d{2})$")


def parse_file_name(path: str | Path) -> tuple[str, str] | None:
    """The division and season in a name like `E0_1920.csv`: ("E0", "2019/20"). None otherwise."""
    found = _FILE_NAME.match(Path(path).stem)
    if not found:
        return None
    first, second = int(found["first"]), int(found["second"])
    if (first + 1) % 100 != second:
        return None
    century = 1900 if first >= 70 else 2000
    return found["div"].upper(), f"{century + first}/{second:02d}"


def _price(row: dict, prefix: str, label: str, closing: bool) -> Odds | None:
    try:
        values = [float(row[f"{prefix}{side}"]) for side in "HDA"]
    except (KeyError, TypeError, ValueError):
        return None
    if not all(math.isfinite(v) and v > 1.0 for v in values):
        return None
    return Odds(values[0], values[1], values[2], label, closing)


def price_families(price_source: str) -> list[int]:
    """Which price sources a choice reads, as positions in the source tables."""
    if price_source == "best":
        return [_FAMILY[name] for name in _BEST]
    if price_source not in _FAMILY:
        raise ValueError(
            f"unknown price source '{price_source}'. Choose from {', '.join(PRICE_SOURCES)}."
        )
    return [_FAMILY[price_source]]


def stale_line(n: int) -> str:
    """What to say about matches that have a Pinnacle price from after its feed went stale."""
    return (
        f"{n:,} matches to be scored have a Pinnacle price dated {PINNACLE_STALE_FROM.isoformat()} "
        "or later. From that day football-data.co.uk says Pinnacle's prices are out of date "
        "against other bookmakers, so they are not a closing line."
    )


def _best_price(row: dict, include_earlier: bool, price_source: str) -> Odds | None:
    families = price_families(price_source)
    for i in families:
        prefix, label = CLOSING_SOURCES[i]
        found = _price(row, prefix, label, True)
        if found:
            return found
    if include_earlier:
        for i in families:
            prefix, label = EARLIER_SOURCES[i]
            found = _price(row, prefix, label, False)
            if found:
                return found
    return None


def _earlier_of(row: dict, odds: Odds | None) -> Odds | None:
    """The same bookmaker's price from before the close, if `odds` is a closing price.

    Another bookmaker's earlier price is never used, because the gap between two bookmakers is
    not a move of one market. A row whose `odds` is itself an earlier price has none.
    """
    if odds is None or not odds.closing:
        return None
    pairs = {
        closing_label: earlier
        for (_, closing_label), earlier in zip(CLOSING_SOURCES, EARLIER_SOURCES, strict=True)
    }
    found = pairs.get(odds.source)
    return _price(row, found[0], found[1], False) if found else None


def _goals(row: dict, *names: str) -> int | None:
    for name in names:
        text = (row.get(name) or "").strip()
        if text:
            try:
                value = int(float(text))
            except (ValueError, OverflowError):  # "inf" reads as a number that has no integer
                return None
            return value if value >= 0 else None
    return None


def _rows(text: str) -> csv.DictReader:
    """The rows of a file by column name, with any space around a name taken off."""
    reader = csv.DictReader(io.StringIO(text))
    reader.fieldnames = [name.strip() for name in reader.fieldnames or []]
    return reader


def result_mismatches(text: str) -> list[str]:
    """Rows whose result letter (FTR) says something other than their own score does."""
    out = []
    for row in _rows(text):
        said = (row.get("FTR") or "").strip().upper()
        home, away = _goals(row, "FTHG", "HG"), _goals(row, "FTAG", "AG")
        if said not in ("H", "D", "A") or home is None or away is None:
            continue
        if said != ("H" if home > away else "A" if away > home else "D"):
            teams = f"{(row.get('HomeTeam') or '').strip()} v {(row.get('AwayTeam') or '').strip()}"
            day = (row.get("Date") or "").strip()
            out.append(f"{day} {teams}, {home}-{away} marked {said}")
    return out


def parse_csv(
    text: str,
    *,
    include_earlier: bool = False,
    league: str = "",
    season: str = "",
    price_source: str = "pinnacle",
) -> tuple[list[Match], LoadReport]:
    """Matches from the text of one file, in the order they appear."""
    price_families(price_source)  # refuse an unknown source before reading anything
    report = LoadReport(files=1)
    matches: list[Match] = []
    for row in _rows(text):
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
            odds = _best_price(row, include_earlier, price_source)
            earlier = _earlier_of(row, odds)
            matches.append(
                Match(
                    date,
                    home,
                    away,
                    home_goals,
                    away_goals,
                    odds,
                    (row.get("Div") or "").strip() or league,
                    season,
                    earlier,
                )
            )
            report.kept += 1
            if odds:
                report.priced += 1
                report.sources[odds.source] += 1
            if earlier:
                report.earlier += 1
    return matches, report


def read_text(path: Path) -> str:
    raw = path.read_bytes()
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def load_csv(path: str | Path, **options) -> tuple[list[Match], LoadReport]:
    """One file. A name like `E0_1920.csv` supplies the league and season the rows lack."""
    path = Path(path)
    named = parse_file_name(path)
    if named:
        options.setdefault("league", named[0])
        options.setdefault("season", named[1])
    return parse_csv(read_text(path), **options)


def combine(
    loaded: Iterable[tuple[str, list[Match], LoadReport]],
) -> tuple[list[Match], LoadReport]:
    """Files already read, merged and put in date order (ties keep a fixed order).

    A match that appears twice (the same league, day and teams), in two files or twice in one,
    is counted in `report.overlaps` and not removed: the caller decides, and a run refuses.
    """
    matches: list[Match] = []
    report = LoadReport()
    first_seen: dict[tuple, str] = {}
    for name, found, part in loaded:
        for m in found:
            key = (m.league, m.date, m.home, m.away)
            if key not in first_seen:
                first_seen[key] = name
            elif first_seen[key] == name:
                part.overlaps[f"{name}, listed twice"] += 1
            else:
                part.overlaps[f"{first_seen[key]} and {name}"] += 1
        matches.extend(found)
        report.merge(part)
        report.parts.append((name, part))
    matches.sort(key=lambda m: (m.date, m.home, m.away))
    return matches, report


def load_many(paths: Iterable[str | Path], **options) -> tuple[list[Match], LoadReport]:
    """Every file, merged and put in date order (ties keep a fixed order, so reruns agree)."""
    return combine((Path(p).name, *load_csv(p, **options)) for p in paths)
