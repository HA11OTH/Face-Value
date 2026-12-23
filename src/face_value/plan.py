"""The settings of a run, and a fixed plan that can supply them.

An analysis plan is a small TOML file that is committed to the repository before the first run on
real data. It fixes every setting that could be tuned after looking at a result: the price source,
the margin method, the scoring window, the warm up, the model settings, the bootstrap, the seed
and the profit cell. It also lists the leagues and seasons whose files the run must be given.
`face-value run --plan FILE` takes all of these from the file and refuses a setting on the
command line, so the run that is reported is the run that was written down first.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import tomllib
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from .data import PRICE_SOURCES, parse_file_name
from .margin import METHODS


class PlanError(ValueError):
    """A plan or a setting that cannot be used. The message says what to change."""


@dataclass(frozen=True)
class Settings:
    """Every setting that changes a result."""

    margin: str = "shin"
    price_source: str = "pinnacle"
    include_earlier: bool = False
    models: str = "base,elo,poisson"
    warmup: int = 760
    refit_days: int = 14
    edge_threshold: float = 0.05
    commission: float = 0.02
    bootstrap: int = 2000
    seed: int = 0
    score_from: dt.date | None = None
    score_to: dt.date | None = None

    def as_dict(self) -> dict:
        out = dict(self.__dict__)
        for key in ("score_from", "score_to"):
            out[key] = out[key].isoformat() if out[key] else None
        return out

    def command(self) -> str:
        """The options as they would be typed, for the line at the top of a report."""
        parts = [
            f"--margin {self.margin}",
            f"--price-source {self.price_source}",
            f"--models {self.models}",
            f"--warmup {self.warmup}",
            f"--refit-days {self.refit_days}",
            f"--edge-threshold {self.edge_threshold:g}",
            f"--commission {self.commission:g}",
            f"--bootstrap {self.bootstrap}",
            f"--seed {self.seed}",
        ]
        if self.score_from:
            parts.append(f"--score-from {self.score_from.isoformat()}")
        if self.score_to:
            parts.append(f"--score-to {self.score_to.isoformat()}")
        if self.include_earlier:
            parts.append("--include-earlier")
        return " ".join(parts)


def _day(value, name: str) -> dt.date:
    """A date written as 2019-08-01 or already read as a date. A time of day is not accepted."""
    if isinstance(value, dt.date) and not isinstance(value, dt.datetime):
        return value
    if isinstance(value, str):
        try:
            return dt.date.fromisoformat(value.strip())
        except ValueError:
            pass
    raise PlanError(f"{name} must be a date like 2019-08-01, not {value!r}")


def parse_day(text: str | dt.date | None, name: str) -> dt.date | None:
    """A date given as 2019-08-01 (or already a date), or None when it was not given."""
    return None if text is None else _day(text, name)


@dataclass(frozen=True)
class Plan:
    path: Path
    name: str
    settings: Settings
    leagues: tuple[str, ...]
    seasons: tuple[str, ...]  # as written in file names, like "1920"
    sha256: str

    def expected(self) -> dict[tuple[str, str], str]:
        """The (division, season) of every file the plan needs, with the name it should have."""
        out = {}
        for league in self.leagues:
            for season in self.seasons:
                name = f"{league}_{season}.csv"
                named = parse_file_name(name)
                if named is None:  # load_plan has already refused such a season
                    raise PlanError(f"'{league}_{season}' is not a division and season")
                out[named] = name
        return out

    def missing(self, files: Iterable[str | Path]) -> list[str]:
        """Names of the plan's files that are not among `files`, in order."""
        have = {parse_file_name(f) for f in files}
        return [name for pair, name in sorted(self.expected().items()) if pair not in have]

    def unexpected(self, files: Iterable[str | Path]) -> list[str]:
        """Names among `files` that the plan does not list, or that have no season in them."""
        want = self.expected()
        return sorted(Path(f).name for f in files if parse_file_name(f) not in want)


ALLOWED = {
    "name",
    "margin",
    "price_source",
    "include_earlier",
    "models",
    "warmup",
    "refit_days",
    "edge_threshold",
    "commission",
    "bootstrap",
    "seed",
    "score_from",
    "score_to",
    "leagues",
    "seasons",
}
REQUIRED = ALLOWED - {"include_earlier"}


def _kind(value, key: str, kinds: tuple[type, ...], label: str):
    wrong_bool = isinstance(value, bool) and bool not in kinds
    if wrong_bool or not isinstance(value, kinds):
        raise PlanError(f"{key} in the plan must be {label}")
    return value


def load_plan(path: str | Path) -> Plan:
    """Read and check a plan. Any key that is missing, unknown or of the wrong kind is refused."""
    path = Path(path)
    try:
        raw = path.read_bytes()
        table = tomllib.loads(raw.decode("utf-8"))
    except OSError as err:
        raise PlanError(f"cannot read the plan {path}: {err.strerror or err}") from err
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as err:
        raise PlanError(f"the plan {path} is not valid TOML: {err}") from err
    unknown = sorted(set(table) - ALLOWED)
    if unknown:
        raise PlanError(f"the plan has settings that are not known: {', '.join(unknown)}")
    absent = sorted(REQUIRED - set(table))
    if absent:
        raise PlanError(f"the plan leaves out: {', '.join(absent)}")
    name = _kind(table["name"], "name", (str,), "text")
    margin = _kind(table["margin"], "margin", (str,), "text")
    if margin not in METHODS:
        raise PlanError(f"margin in the plan must be one of {', '.join(METHODS)}")
    source = _kind(table["price_source"], "price_source", (str,), "text")
    if source not in PRICE_SOURCES:
        raise PlanError(f"price_source in the plan must be one of {', '.join(PRICE_SOURCES)}")
    settings = Settings(
        margin=margin,
        price_source=source,
        include_earlier=_kind(
            table.get("include_earlier", False), "include_earlier", (bool,), "true or false"
        ),
        models=_kind(table["models"], "models", (str,), "text like base,elo,poisson"),
        warmup=_kind(table["warmup"], "warmup", (int,), "a whole number"),
        refit_days=_kind(table["refit_days"], "refit_days", (int,), "a whole number"),
        edge_threshold=float(
            _kind(table["edge_threshold"], "edge_threshold", (int, float), "a number")
        ),
        commission=float(_kind(table["commission"], "commission", (int, float), "a number")),
        bootstrap=_kind(table["bootstrap"], "bootstrap", (int,), "a whole number"),
        seed=_kind(table["seed"], "seed", (int,), "a whole number"),
        score_from=_day(table["score_from"], "score_from"),
        score_to=_day(table["score_to"], "score_to"),
    )
    if settings.score_to < settings.score_from:
        raise PlanError("score_to in the plan is before score_from")
    leagues = _kind(table["leagues"], "leagues", (list,), 'a list of divisions like ["E0", "D1"]')
    seasons = _kind(table["seasons"], "seasons", (list,), 'a list of seasons like ["1920", "2021"]')
    if not leagues or not seasons:
        raise PlanError("a plan needs at least one league and one season")
    for season in seasons:
        if not isinstance(season, str) or parse_file_name(f"X_{season}") is None:
            raise PlanError(f"'{season}' is not a season like 1920 (two years that follow)")
    for league in leagues:
        if not isinstance(league, str) or not league.isalnum():
            raise PlanError(f"'{league}' is not a division like E0 or SP1")
    return Plan(
        path=path,
        name=name,
        settings=settings,
        leagues=tuple(league.upper() for league in leagues),
        seasons=tuple(seasons),
        # of the file with LF line endings, so that a Windows checkout gives the same hash
        sha256=hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest(),
    )
