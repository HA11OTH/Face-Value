"""A walk-forward back test: forecast each match using only what was known before it.

Matches are taken in date order, one league at a time. At the first match to be scored, every
model is rebuilt from scratch and shown only the matches of that league played on earlier dates.
It then forecasts every scored match in the next `refit_days` days, and the cycle repeats.
Results from the same day or later are never in a model's history, however close the match is to
the refit. The leagues are scored apart, because a model that has seen one league's results has
no business in another's, and then put side by side in one table of forecasts.

All matches go into the history, priced or not, so a model can learn from seasons that have no
closing price. Only matches that have a closing price (and enough history before them, and a date
inside the scoring window, if one is given) are scored, because the market is the benchmark.

A scored match that also has the same bookmaker's earlier price keeps it next to the closing one,
for the closing line value in clv.py. The earlier price takes no part in the forecasts or the
scores.

Every scored forecast records the date of the newest match its model had seen. `Backtest.audit`
checks that each of those dates is before the match, so a leak shows up in the run itself and not
only in a test.
"""

from __future__ import annotations

import datetime as dt
from bisect import bisect_left
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from functools import cached_property
from itertools import pairwise

import numpy as np

from .data import CLOSING_SOURCES, EARLIER_SOURCES, PINNACLE_STALE_FROM, Match
from .margin import METHODS, remove_margin
from .models import Model


class LeakError(RuntimeError):
    """A model had seen a match from the day of the match it forecast, or from later."""


def season_from_date(day: dt.date) -> str:
    """ "2019/20" for a date in that season, if seasons start in August. For files with no name."""
    start = day.year if day.month >= 8 else day.year - 1
    return f"{start}/{(start + 1) % 100:02d}"


@dataclass(frozen=True)
class LeagueRun:
    """What happened to one league's matches in a run."""

    league: str
    matches: int  # every match of the league that was loaded
    in_window: int  # of those, matches with enough history behind them and a date in the window
    scored: int  # of those, matches with a usable price, which are the ones forecast
    history: int  # matches before the first scored one
    refits: int
    first: dt.date | None
    last: dt.date | None

    @property
    def unpriced(self) -> int:
        return self.in_window - self.scored


@dataclass(frozen=True)
class Audit:
    """The result of checking that no model had seen the match it forecast."""

    forecasts: int
    min_gap_days: int | None  # days from the newest match a model had seen to the match it forecast
    violations: int

    @property
    def recorded(self) -> bool:
        return self.min_gap_days is not None

    @property
    def passed(self) -> bool:
        return self.recorded and self.violations == 0


@dataclass
class Backtest:
    """Everything scored: outcomes, the market's prices and each model's forecasts."""

    dates: list[dt.date]
    home: list[str]
    away: list[str]
    outcomes: np.ndarray  # (n,) 0 home, 1 draw, 2 away
    odds: np.ndarray  # (n, 3) decimal odds of the market, margin included
    market: dict[str, np.ndarray]  # margin method -> (n, 3) fair probabilities
    models: dict[str, np.ndarray]  # model name -> (n, 3) forecasts
    margin_method: str = "shin"
    history_at_start: int = 0  # matches before the first scored one, summed over leagues
    refits: int = 0
    sources: Counter = field(default_factory=Counter)  # which price column was used, by match
    leagues: list[str] = field(default_factory=list)  # the league of each scored match
    seasons: list[str] = field(default_factory=list)  # the season of each, when the files said
    fitted_through: np.ndarray | None = None  # date ordinal of the newest match each model saw
    runs: list[LeagueRun] = field(default_factory=list)
    window: tuple[dt.date | None, dt.date | None] = (None, None)
    early: np.ndarray | None = None  # (n, 3) the same bookmaker's odds before the close, else NaN
    early_market: dict[str, np.ndarray] = field(default_factory=dict)  # fair probabilities of them

    @property
    def n(self) -> int:
        return len(self.outcomes)

    def early_rows(self) -> np.ndarray:
        """True for each scored match that has an earlier price."""
        if self.early is None:
            return np.zeros(self.n, dtype=bool)
        return ~np.isnan(self.early).any(axis=1)

    @property
    def has_early(self) -> bool:
        return bool(self.early_rows().any())

    @property
    def market_probs(self) -> np.ndarray:
        return self.market[self.margin_method]

    def weeks(self) -> np.ndarray:
        """A calendar week number for each match, used to resample matches in whole weeks."""
        return np.array([(d.toordinal() - 1) // 7 for d in self.dates])

    @cached_property
    def team_ids(self) -> tuple[np.ndarray, np.ndarray]:
        """A number for the home team and for the away team of each match.

        A team is its name within its league, so two leagues that use one name keep two teams.
        """
        league = self.league_labels()
        seen: dict[tuple[str, str], int] = {}

        def number(i: int, name: str) -> int:
            return seen.setdefault((league[i], name), len(seen))

        home = [number(i, name) for i, name in enumerate(self.home)]
        away = [number(i, name) for i, name in enumerate(self.away)]
        return np.array(home, dtype=int), np.array(away, dtype=int)

    def league_labels(self) -> list[str]:
        return list(self.leagues) if len(self.leagues) == self.n else [""] * self.n

    def season_labels(self) -> list[str]:
        """The season of each match: from the file name where it said, else from the date."""
        named = list(self.seasons) if len(self.seasons) == self.n else [""] * self.n
        return [s or season_from_date(d) for s, d in zip(named, self.dates, strict=True)]

    def audit(self) -> Audit:
        """Check that the newest match each model had seen is before the match it forecast."""
        if self.fitted_through is None or len(self.fitted_through) != self.n:
            return Audit(0, None, 0)
        ordinals = np.array([d.toordinal() for d in self.dates], dtype=int)
        gap = ordinals - self.fitted_through
        return Audit(
            forecasts=self.n,
            min_gap_days=int(gap.min()) if self.n else None,
            violations=int((gap < 1).sum()),
        )

    def subset(self, keep: np.ndarray) -> Backtest:
        """The same back test restricted to the rows where `keep` is true."""
        rows = np.flatnonzero(keep)

        def pick(values: list) -> list:
            return [values[i] for i in rows] if len(values) == self.n else []

        return Backtest(
            dates=[self.dates[i] for i in rows],
            home=[self.home[i] for i in rows],
            away=[self.away[i] for i in rows],
            outcomes=self.outcomes[rows],
            odds=self.odds[rows],
            market={k: v[rows] for k, v in self.market.items()},
            models={k: v[rows] for k, v in self.models.items()},
            margin_method=self.margin_method,
            history_at_start=self.history_at_start,
            refits=self.refits,
            sources=Counter(),
            leagues=pick(self.leagues),
            seasons=pick(self.seasons),
            fitted_through=None if self.fitted_through is None else self.fitted_through[rows],
            runs=self.runs,
            window=self.window,
            early=None if self.early is None else self.early[rows],
            early_market={k: v[rows] for k, v in self.early_market.items()},
        )


def _early_tables(early: np.ndarray) -> dict[str, np.ndarray]:
    """Fair probabilities of the earlier odds by every margin method, NaN where there are none."""
    have = ~np.isnan(early).any(axis=1)
    tables = {}
    for method in METHODS:
        table = np.full(early.shape, np.nan)
        if have.any():
            table[have] = remove_margin(early[have], method)
        tables[method] = table
    return tables


def _select(
    matches: Sequence[Match], warmup: int, score_from: dt.date | None, score_to: dt.date | None
) -> tuple[list[int], list[int]]:
    """Which of one league's matches a run would score.

    Returns the positions of the matches that are in the window and have `warmup` earlier matches
    behind them, and then, of those, the positions that also have a usable price.
    """
    dates = [m.date for m in matches]
    inside = [
        i
        for i, m in enumerate(matches)
        if bisect_left(dates, m.date) >= warmup
        and (score_from is None or m.date >= score_from)
        and (score_to is None or m.date <= score_to)
    ]
    return inside, [i for i in inside if matches[i].odds is not None]


def stale_pinnacle(
    matches: Sequence[Match],
    *,
    warmup: int = 760,
    score_from: dt.date | None = None,
    score_to: dt.date | None = None,
) -> int:
    """How many matches a run would score against a Pinnacle price from after its feed went stale.

    Only a price that came from Pinnacle counts, so a `best` run that took another source for a
    row is not caught on that row. `matches` are in date order.
    """
    pinnacle = {CLOSING_SOURCES[0][1], EARLIER_SOURCES[0][1]}
    groups: dict[str, list[Match]] = {}
    for m in matches:
        groups.setdefault(m.league, []).append(m)
    total = 0
    for group in groups.values():
        _, scored = _select(group, warmup, score_from, score_to)
        total += sum(
            1
            for i in scored
            if group[i].odds.source in pinnacle and group[i].date >= PINNACLE_STALE_FROM
        )
    return total


def plan_runs(
    matches: Sequence[Match],
    *,
    warmup: int = 760,
    score_from: dt.date | None = None,
    score_to: dt.date | None = None,
) -> list[LeagueRun]:
    """What a run would score, league by league, without fitting anything."""
    groups: dict[str, list[Match]] = {}
    for m in matches:
        groups.setdefault(m.league, []).append(m)
    runs = []
    for league in sorted(groups):
        group = groups[league]
        inside, scored = _select(group, warmup, score_from, score_to)
        dates = [m.date for m in group]
        first = group[scored[0]].date if scored else None
        runs.append(
            LeagueRun(
                league,
                len(group),
                len(inside),
                len(scored),
                bisect_left(dates, first) if first else 0,
                0,
                first,
                group[scored[-1]].date if scored else None,
            )
        )
    return runs


def _walk_league(
    league: str,
    matches: Sequence[Match],
    factories: dict[str, Callable[[], Model]],
    warmup: int,
    refit_days: int,
    margin_method: str,
    score_from: dt.date | None,
    score_to: dt.date | None,
) -> tuple[Backtest | None, LeagueRun]:
    """One league's walk-forward. None, with the counts, when nothing in it can be scored."""
    dates = [m.date for m in matches]
    inside, scored = _select(matches, warmup, score_from, score_to)
    if not scored:
        return None, LeagueRun(league, len(matches), len(inside), 0, 0, 0, None, None)
    forecasts: dict[str, list[np.ndarray]] = {name: [] for name in factories}
    fitted_through: list[int] = []
    refits = 0
    position = 0
    while position < len(scored):
        start = matches[scored[position]].date
        end = start + dt.timedelta(days=refit_days)
        stop = position
        while stop < len(scored) and matches[scored[stop]].date < end:
            stop += 1
        history = matches[: bisect_left(dates, start)]
        newest = history[-1].date.toordinal() if history else 0
        fitted = {name: make() for name, make in factories.items()}
        for model in fitted.values():
            model.fit(history)
        for i in scored[position:stop]:
            for name, model in fitted.items():
                forecasts[name].append(model.predict(matches[i].home, matches[i].away))
            fitted_through.append(newest)
        refits += 1
        position = stop
    chosen = [matches[i] for i in scored]
    ordinals = np.array([m.date.toordinal() for m in chosen], dtype=int)
    through = np.array(fitted_through, dtype=int)
    if (through >= ordinals).any():
        raise LeakError(
            f"a model for league '{league}' had seen a match from the day of the match it "
            "forecast, or later"
        )
    odds = np.array([m.odds.as_tuple() for m in chosen if m.odds is not None], dtype=float)
    earlier = np.array(
        [m.earlier.as_tuple() if m.earlier else (np.nan,) * 3 for m in chosen], dtype=float
    )
    kept_early = bool((~np.isnan(earlier).any(axis=1)).any())
    history_at_start = bisect_left(dates, chosen[0].date)
    bt = Backtest(
        dates=[m.date for m in chosen],
        home=[m.home for m in chosen],
        away=[m.away for m in chosen],
        outcomes=np.array([m.result for m in chosen], dtype=int),
        odds=odds,
        market={method: remove_margin(odds, method) for method in METHODS},
        models={name: np.array(rows) for name, rows in forecasts.items()},
        margin_method=margin_method,
        history_at_start=history_at_start,
        refits=refits,
        sources=Counter(m.odds.source for m in chosen if m.odds is not None),
        leagues=[m.league for m in chosen],
        seasons=[m.season for m in chosen],
        fitted_through=through,
        early=earlier if kept_early else None,
        early_market=_early_tables(earlier) if kept_early else {},
    )
    run = LeagueRun(
        league,
        len(matches),
        len(inside),
        len(scored),
        history_at_start,
        refits,
        chosen[0].date,
        chosen[-1].date,
    )
    return bt, run


def _nan_if_none(table: np.ndarray | None, n: int) -> np.ndarray:
    return np.full((n, 3), np.nan) if table is None else table


def _merge(parts: list[Backtest]) -> Backtest:
    """Several leagues' back tests as one, in date order (ties by league and team names)."""
    dates = [d for p in parts for d in p.dates]
    leagues = [x for p in parts for x in p.leagues]
    home = [x for p in parts for x in p.home]
    away = [x for p in parts for x in p.away]
    seasons = [x for p in parts for x in p.seasons]
    order = sorted(range(len(dates)), key=lambda i: (dates[i], leagues[i], home[i], away[i]))
    pick = np.array(order, dtype=int)

    def stack(arrays: list[np.ndarray]) -> np.ndarray:
        return np.concatenate(arrays)[pick]

    first = parts[0]
    early = None
    early_market: dict[str, np.ndarray] = {}
    if any(part.early is not None for part in parts):
        early = stack([_nan_if_none(part.early, part.n) for part in parts])
        early_market = {
            method: stack([_nan_if_none(part.early_market.get(method), part.n) for part in parts])
            for method in METHODS
        }
    return Backtest(
        dates=[dates[i] for i in order],
        home=[home[i] for i in order],
        away=[away[i] for i in order],
        outcomes=stack([p.outcomes for p in parts]),
        odds=stack([p.odds for p in parts]),
        market={m: stack([p.market[m] for p in parts]) for m in first.market},
        models={n: stack([p.models[n] for p in parts]) for n in first.models},
        margin_method=first.margin_method,
        history_at_start=sum(p.history_at_start for p in parts),
        refits=sum(p.refits for p in parts),
        sources=sum((p.sources for p in parts), Counter()),
        leagues=[leagues[i] for i in order],
        seasons=[seasons[i] for i in order],
        fitted_through=stack([p.fitted_through for p in parts]),
        early=early,
        early_market=early_market,
    )


def walk_forward(
    matches: Sequence[Match],
    factories: dict[str, Callable[[], Model]],
    *,
    warmup: int = 760,
    refit_days: int = 14,
    margin_method: str = "shin",
    score_from: dt.date | None = None,
    score_to: dt.date | None = None,
) -> Backtest:
    """Forecast every priced match that has at least `warmup` earlier matches of its league.

    `matches` must be in date order. `factories` maps a name to a function that returns a new,
    unfitted model; a new model is made at every refit. Matches are grouped by their `league`,
    and each league is walked on its own. `score_from` and `score_to` bound the dates that are
    scored (both ends included); matches before `score_from` still go into every history.
    """
    dates = [m.date for m in matches]
    if any(b < a for a, b in pairwise(dates)):
        raise ValueError("matches must be in date order")
    if refit_days < 1:
        raise ValueError("refit_days must be at least 1")
    if score_from and score_to and score_to < score_from:
        raise ValueError("the scoring window ends before it starts")
    groups: dict[str, list[Match]] = {}
    for m in matches:
        groups.setdefault(m.league, []).append(m)
    parts: list[Backtest] = []
    runs: list[LeagueRun] = []
    for league in sorted(groups):
        part, run = _walk_league(
            league,
            groups[league],
            factories,
            warmup,
            refit_days,
            margin_method,
            score_from,
            score_to,
        )
        runs.append(run)
        if part is not None:
            parts.append(part)
    if not parts:
        where = ""
        if score_from or score_to:
            where = f" and a date from {score_from or 'the start'} to {score_to or 'the end'}"
        raise ValueError(
            f"no priced match has {warmup} earlier matches behind it{where}; lower the warm-up "
            "or load more seasons"
        )
    bt = parts[0] if len(parts) == 1 else _merge(parts)
    bt.runs = runs
    bt.window = (score_from, score_to)
    return bt
