"""Simulated leagues where the right answer is known, to check the scorer itself.

A back test that says "no edge" is only worth anything if it would have said "edge" when there
was one. So the scorer is run on leagues made here, where the true probability of every result is
known and so is how good each forecaster is.

A league has teams whose attack and defence drift from week to week, a home advantage, Poisson
goals, a double round robin each season, and a market. The market's price for a match is the true
probability plus an error of a stated size, with a margin put on top and the odds rounded to two
decimals, as a bookmaker's would be. A forecaster is the true probability plus an error of its
own size. Then:

* with the same error as the market, the scorer should find no difference, and should say so
  about nineteen leagues in twenty (a 95% interval is wrong one time in twenty);
* with a smaller error it should find that the forecaster beats the market, nearly every time;
* with a larger error it should find that it is worse, nearly every time.

The leagues are made up. They test the scorer, not any model's chance in a real league.
"""

from __future__ import annotations

import datetime as dt
import math
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, replace

import numpy as np
from scipy.stats import poisson as poisson_dist

from .analysis import MARKET, Analysis, analyse
from .backtest import Backtest, walk_forward
from .data import Match, Odds
from .edges import simulate_pnl
from .margin import METHODS, remove_margin
from .models import default_models
from .scoring import BEATS, HEADLINE, NEITHER, WORSE, WeekResampler, compare, overall


@dataclass(frozen=True)
class SimConfig:
    teams: int = 20
    seasons: int = 4
    strength_sd: float = 0.25  # spread of attack and of defence across teams, on the log scale
    persistence: float = 0.998  # the share of a team's strength that carries into the next week
    base_goals: float = 1.2  # goals for an average away side
    home_advantage: float = 0.22
    market_noise: float = 0.08  # size of the market's error in its log probabilities
    margin: float = 0.05  # the bookmaker's margin, spread in proportion
    start: dt.date = dt.date(2018, 8, 11)


@dataclass
class SimLeague:
    matches: list[Match]  # in date order, each with the market's odds
    truth: np.ndarray  # (n, 3) true outcome probabilities at kick-off
    market: np.ndarray  # (n, 3) the market's probabilities before the margin goes on
    final_attack: dict[str, float]
    final_defence: dict[str, float]
    # What forecasts with lasting errors are made from, as drawn. For each match: the log of the
    # home side's and the away side's goal rates, the number of each team (different in every
    # league of a pool), and the round it was played in, counted within its league.
    log_rates: np.ndarray | None = None  # (n, 2)
    home_team: np.ndarray | None = None  # (n,)
    away_team: np.ndarray | None = None
    rounds: np.ndarray | None = None


def _rounds(teams: int) -> list[list[tuple[int, int]]]:
    """A single round robin by the circle method, alternating who is at home."""
    order = list(range(teams))
    out = []
    for r in range(teams - 1):
        pairs = []
        for i in range(teams // 2):
            a, b = order[i], order[teams - 1 - i]
            pairs.append((a, b) if (r + i) % 2 == 0 else (b, a))
        out.append(pairs)
        order = [order[0], order[-1], *order[1:-1]]
    return out


def _outcome_probabilities(rate_home: float, rate_away: float, cap: int = 14) -> np.ndarray:
    goals = np.arange(cap + 1)
    grid = np.outer(poisson_dist.pmf(goals, rate_home), poisson_dist.pmf(goals, rate_away))
    p = np.array([np.tril(grid, -1).sum(), np.trace(grid), np.triu(grid, 1).sum()])
    return p / p.sum()


def _quote(fair: np.ndarray, margin: float) -> Odds:
    """The odds a bookmaker would put up for these fair probabilities: a margin, two places."""
    quoted = np.maximum(np.round(1.0 / (fair * (1.0 + margin)), 2), 1.01)
    return Odds(*map(float, quoted), source="simulated", closing=True)


def simulate_league(seed: int, config: SimConfig | None = None) -> SimLeague:
    cfg = config or SimConfig()
    if cfg.teams % 2:
        raise ValueError("a league needs an even number of teams")
    rng = np.random.default_rng(seed)
    n = cfg.teams
    names = [f"Team {i + 1:02d}" for i in range(n)]
    attack = rng.normal(0.0, cfg.strength_sd, n)
    defence = rng.normal(0.0, cfg.strength_sd, n)
    drift = cfg.strength_sd * math.sqrt(1.0 - cfg.persistence**2)
    first = _rounds(n)
    schedule = first + [[(b, a) for a, b in pairs] for pairs in first]
    mu = math.log(cfg.base_goals)
    matches: list[Match] = []
    truths: list[np.ndarray] = []
    markets: list[np.ndarray] = []
    log_rates: list[tuple[float, float]] = []
    sides: list[tuple[int, int, int]] = []  # home team, away team, round
    played = 0
    for season in range(cfg.seasons):
        opening = cfg.start + dt.timedelta(days=364 * season)
        for week, pairs in enumerate(schedule):
            attack = cfg.persistence * attack + rng.normal(0.0, drift, n)
            defence = cfg.persistence * defence + rng.normal(0.0, drift, n)
            date = opening + dt.timedelta(days=7 * week)
            for h, a in pairs:
                log_home = mu + cfg.home_advantage + attack[h] - defence[a]
                log_away = mu + attack[a] - defence[h]
                rate_home, rate_away = math.exp(log_home), math.exp(log_away)
                truth = _outcome_probabilities(rate_home, rate_away)
                goals_home, goals_away = int(rng.poisson(rate_home)), int(rng.poisson(rate_away))
                wobble = np.log(truth) + rng.normal(0.0, cfg.market_noise, 3)
                fair = np.exp(wobble - wobble.max())
                fair /= fair.sum()
                odds = _quote(fair, cfg.margin)
                matches.append(Match(date, names[h], names[a], goals_home, goals_away, odds, "SIM"))
                truths.append(truth)
                markets.append(fair)
                log_rates.append((float(log_home), float(log_away)))
                sides.append((h, a, played))
            played += 1
    return SimLeague(
        matches=matches,
        truth=np.array(truths),
        market=np.array(markets),
        final_attack=dict(zip(names, map(float, attack), strict=True)),
        final_defence=dict(zip(names, map(float, defence), strict=True)),
        log_rates=np.array(log_rates),
        home_team=np.array([s[0] for s in sides]),
        away_team=np.array([s[1] for s in sides]),
        rounds=np.array([s[2] for s in sides]),
    )


def noisy_forecast(truth: np.ndarray, noise: float, rng: np.random.Generator) -> np.ndarray:
    """The true probabilities with an error of size `noise` in their logs, then normalised."""
    z = np.log(truth) + rng.normal(0.0, noise, truth.shape)
    p = np.exp(z - z.max(axis=1, keepdims=True))
    return p / p.sum(axis=1, keepdims=True)


def backtest_of(
    league: SimLeague, models: dict[str, np.ndarray], margin_method: str = "shin"
) -> Backtest:
    """A Backtest that scores forecasts made for every match of a simulated league."""
    odds = np.array([m.odds.as_tuple() for m in league.matches if m.odds is not None])
    return Backtest(
        dates=[m.date for m in league.matches],
        home=[m.home for m in league.matches],
        away=[m.away for m in league.matches],
        outcomes=np.array([m.result for m in league.matches], dtype=int),
        odds=odds,
        market={method: remove_margin(odds, method) for method in METHODS},
        models=models,
        margin_method=margin_method,
        history_at_start=0,
        refits=0,
        sources=Counter({"simulated": len(league.matches)}),
    )


@dataclass(frozen=True)
class Scenario:
    name: str
    description: str
    candidate_noise: float  # the forecaster's error, against the market's
    market_noise: float
    should_say: str


SCENARIOS = (
    Scenario(
        "Equal skill",
        "forecaster and market are equally far from the truth",
        0.10,
        0.10,
        NEITHER,
    ),
    Scenario(
        "Far better than the market",
        "forecaster knows the truth, the market is well off it",
        0.0,
        0.25,
        BEATS,
    ),
    Scenario(
        "Far worse than the market",
        "market knows the truth, the forecaster is well off it",
        0.25,
        0.0,
        WORSE,
    ),
)
POWER_MARKET_NOISE = 0.25
POWER_STEPS = (0.25, 0.20, 0.15, 0.10, 0.05, 0.0)  # the forecaster's error, falling to the truth
CANDIDATE = "forecaster"


@dataclass(frozen=True)
class ControlResult:
    scenario: Scenario
    leagues: int
    matches: int
    verdicts: dict[str, Counter]  # metric -> verdict -> leagues
    mean_roi: float  # over leagues that placed a bet
    profit_leagues: int  # leagues where the whole interval of the return is above zero
    betting_leagues: int
    mean_difference: float  # Brier score of the forecaster minus the market's, over leagues

    def share(self, metric: str, verdict: str) -> float:
        return self.verdicts[metric][verdict] / self.leagues


def run_control(
    scenario: Scenario,
    leagues: int = 100,
    seasons: int = 3,
    draws: int = 400,
    seed: int = 0,
    threshold: float = 0.05,
    commission: float = 0.02,
) -> ControlResult:
    """Score a forecaster against the market in many simulated leagues.

    The margin is taken out in proportion because that is how the simulator puts it on, so the
    scorer is not also asked to guess how the margin was applied.
    """
    verdicts: dict[str, Counter] = {metric: Counter() for metric in HEADLINE}
    returns: list[float] = []
    gaps: list[float] = []
    detected = 0
    size = 0
    for i in range(leagues):
        league = simulate_league(
            seed * 100_000 + i,
            SimConfig(seasons=seasons, market_noise=scenario.market_noise),
        )
        rng = np.random.default_rng([seed, 7, i])
        bt = backtest_of(
            league,
            {CANDIDATE: noisy_forecast(league.truth, scenario.candidate_noise, rng)},
            margin_method="proportional",
        )
        size = bt.n
        resampler = WeekResampler(bt.weeks(), draws=draws, seed=seed + i)
        for metric in HEADLINE:
            found = compare(bt, CANDIDATE, metric, resampler)
            verdicts[metric][found.verdict] += 1
            if metric == "brier":
                gaps.append(found.difference)
        result = simulate_pnl(bt, CANDIDATE, threshold, commission, resampler)
        if result.bets:
            returns.append(result.roi)
            detected += result.profit_detected
    return ControlResult(
        scenario=scenario,
        leagues=leagues,
        matches=size,
        verdicts=verdicts,
        mean_roi=float(np.mean(returns)) if returns else float("nan"),
        profit_leagues=detected,
        betting_leagues=len(returns),
        mean_difference=float(np.mean(gaps)),
    )


def run_controls(
    leagues: int = 100, seasons: int = 3, draws: int = 400, seed: int = 0
) -> list[ControlResult]:
    return [run_control(s, leagues, seasons, draws, seed) for s in SCENARIOS]


def run_power_curve(
    leagues: int = 100,
    seasons: int = 3,
    draws: int = 400,
    seed: int = 0,
    noises: tuple[float, ...] = POWER_STEPS,
) -> list[ControlResult]:
    """How often the scorer finds a forecaster that really is better, as the advantage grows.

    The market is wrong by a fixed amount and the forecaster's error falls step by step to zero.
    The first row has no advantage at all, so its rate of "beats" is the false alarm rate.
    """
    steps = [
        Scenario(
            f"Forecaster error {noise:.2f}",
            f"market error {POWER_MARKET_NOISE:.2f}",
            noise,
            POWER_MARKET_NOISE,
            BEATS if noise < POWER_MARKET_NOISE else NEITHER,
        )
        for noise in noises
    ]
    return [run_control(step, leagues, seasons, draws, seed) for step in steps]


REAL_LEAGUE_TEAMS = (20, 20, 20, 18, 18)  # about the sizes of the five leagues in the plan
REAL_SEASONS = 6  # the seasons that are scored


def simulate_pool(
    seed: int,
    market_noise: float,
    teams: tuple[int, ...] = REAL_LEAGUE_TEAMS,
    seasons: int = REAL_SEASONS,
) -> SimLeague:
    """Several leagues played over the same weeks, pooled in date order.

    The real run scores its five leagues together and resamples whole calendar weeks across all
    of them. The leagues made here start on the same day, so their matches share weeks in the
    same way. Their strengths and results do not depend on each other. Each league's seed is
    ten times the pool's seed plus its place, which keeps pools from sharing a league, so ten
    leagues is the most a pool may hold.
    """
    if not 1 <= len(teams) <= 10:
        raise ValueError("a pool holds from one to ten leagues")
    parts = [
        simulate_league(
            seed * 10 + i, SimConfig(teams=size, seasons=seasons, market_noise=market_noise)
        )
        for i, size in enumerate(teams)
    ]
    # a team is named and numbered by its league too, so that no two leagues share one
    first = np.concatenate([[0], np.cumsum(teams)[:-1]]).astype(int)
    matches = [
        replace(m, home=f"L{i + 1} {m.home}", away=f"L{i + 1} {m.away}")
        for i, part in enumerate(parts)
        for m in part.matches
    ]
    order = sorted(range(len(matches)), key=lambda k: matches[k].date)  # ties keep league order

    def joined(name: str, shift: bool = False) -> np.ndarray:
        arrays = [getattr(part, name) + (first[i] if shift else 0) for i, part in enumerate(parts)]
        return np.concatenate(arrays)[order]

    return SimLeague(
        matches=[matches[k] for k in order],
        truth=np.concatenate([part.truth for part in parts])[order],
        market=np.concatenate([part.market for part in parts])[order],
        final_attack={},
        final_defence={},
        log_rates=joined("log_rates"),
        home_team=joined("home_team", shift=True),
        away_team=joined("away_team", shift=True),
        rounds=joined("rounds"),
    )


@dataclass(frozen=True)
class PoolReplicate:
    """What one set of pooled leagues said about one forecaster."""

    verdicts: tuple[str, ...]  # on each headline score
    differences: tuple[float, ...]  # forecaster minus market on each, below zero is better
    half_width: float  # half the width of the Brier interval: the smallest gap it could see


def pool_replicate(
    index: int,
    market_noise: float,
    candidate_noises: tuple[float, ...],
    draws: int = 10_000,
    seed: int = 0,
    teams: tuple[int, ...] = REAL_LEAGUE_TEAMS,
    seasons: int = REAL_SEASONS,
) -> list[PoolReplicate]:
    """One set of pooled leagues, scored against the market for each forecaster's noise.

    The set is made once and every forecaster is judged on it with the same bootstrap draws, as
    the real run judges every model. The result depends only on `index` and `seed`, so sets can
    be made in any order, or on several processes, and still give the same numbers.
    """
    league = simulate_pool(seed * 100_000 + index, market_noise, teams, seasons)
    rng = np.random.default_rng([seed, 11, index])
    names = [f"forecaster {k}" for k in range(len(candidate_noises))]
    forecasts = {
        name: noisy_forecast(league.truth, noise, rng)
        for name, noise in zip(names, candidate_noises, strict=True)
    }
    bt = backtest_of(league, forecasts, margin_method="proportional")
    resampler = WeekResampler(bt.weeks(), draws=draws, seed=seed + index)
    out = []
    for name in names:
        found = {metric: compare(bt, name, metric, resampler) for metric in HEADLINE}
        brier = found["brier"]
        out.append(
            PoolReplicate(
                verdicts=tuple(found[metric].verdict for metric in HEADLINE),
                differences=tuple(found[metric].difference for metric in HEADLINE),
                half_width=(brier.high - brier.low) / 2.0,
            )
        )
    return out


@dataclass(frozen=True)
class PoolResult:
    candidate_noise: float
    market_noise: float
    replicates: int
    matches: int
    verdicts: dict[str, Counter]  # score -> verdict -> replicates
    overall: Counter  # the verdict across both scores -> replicates
    mean_difference: dict[str, float]  # score -> forecaster minus market, over replicates
    mean_half_width: float

    def share(self, verdict: str, score: str | None = None) -> float:
        """The share of replicates with this verdict on one score, or on both if none is named."""
        counts = self.overall if score is None else self.verdicts[score]
        return counts[verdict] / self.replicates

    @property
    def calls(self) -> int:
        """Replicates in which the rule called a difference, in either direction."""
        return self.overall[BEATS] + self.overall[WORSE]


def pool_matches(teams: tuple[int, ...] = REAL_LEAGUE_TEAMS, seasons: int = REAL_SEASONS) -> int:
    return sum(seasons * n * (n - 1) for n in teams)


def is_planned_size(teams: Sequence[int], seasons: int) -> bool:
    """Whether leagues of these sizes over this many seasons are the size of the planned run."""
    return tuple(teams) == REAL_LEAGUE_TEAMS and seasons == REAL_SEASONS


def summarise_pool(
    candidate_noise: float,
    market_noise: float,
    records: list[PoolReplicate],
    matches: int,
) -> PoolResult:
    verdicts = {
        metric: Counter(r.verdicts[k] for r in records) for k, metric in enumerate(HEADLINE)
    }
    return PoolResult(
        candidate_noise=candidate_noise,
        market_noise=market_noise,
        replicates=len(records),
        matches=matches,
        verdicts=verdicts,
        overall=Counter(overall(r.verdicts) for r in records),
        mean_difference={
            metric: float(np.mean([r.differences[k] for r in records]))
            for k, metric in enumerate(HEADLINE)
        },
        mean_half_width=float(np.mean([r.half_width for r in records])),
    )


def run_pool(
    market_noise: float,
    candidate_noises: tuple[float, ...],
    replicates: int = 100,
    draws: int = 10_000,
    seed: int = 0,
    teams: tuple[int, ...] = REAL_LEAGUE_TEAMS,
    seasons: int = REAL_SEASONS,
) -> list[PoolResult]:
    """Many sets of pooled leagues, one result for each forecaster noise."""
    records = [
        pool_replicate(i, market_noise, candidate_noises, draws, seed, teams, seasons)
        for i in range(replicates)
    ]
    return [
        summarise_pool(noise, market_noise, [r[k] for r in records], pool_matches(teams, seasons))
        for k, noise in enumerate(candidate_noises)
    ]


_GOALS = np.arange(15)
_HOME_WIN = _GOALS[:, None] > _GOALS[None, :]
_DRAW = _GOALS[:, None] == _GOALS[None, :]


def outcome_probabilities(rate_home: np.ndarray, rate_away: np.ndarray) -> np.ndarray:
    """What `_outcome_probabilities` gives, for many matches at once: an (n, 3) array."""
    home = poisson_dist.pmf(_GOALS[None, :], rate_home[:, None])
    away = poisson_dist.pmf(_GOALS[None, :], rate_away[:, None])
    grid = home[:, :, None] * away[:, None, :]
    p = np.stack(
        [
            (grid * _HOME_WIN).sum(axis=(1, 2)),
            (grid * _DRAW).sum(axis=(1, 2)),
            (grid * _HOME_WIN.T).sum(axis=(1, 2)),
        ],
        axis=1,
    )
    return p / p.sum(axis=1, keepdims=True)


def _lasting_errors(
    rng: np.random.Generator, teams: int, steps: int, persistence: float, size: float
) -> np.ndarray:
    """An error for each team in each round: spread `size`, and `persistence` of it carried on.

    Each team's error is a first order autoregression whose spread is `size` in every round, so
    the same amount of error is there whether it lasts or not. With a persistence of zero it is
    new every round. With one it never changes.
    """
    out = np.empty((teams, steps))
    out[:, 0] = rng.normal(0.0, size, teams)
    kick = size * math.sqrt(1.0 - persistence**2)
    for step in range(1, steps):
        out[:, step] = persistence * out[:, step - 1] + rng.normal(0.0, kick, teams)
    return out


def lasting_log_rates(
    league: SimLeague, rng: np.random.Generator, size: float, persistence: float
) -> tuple[np.ndarray, np.ndarray]:
    """The log goal rates of the home and the away side as a wrong forecaster reads them.

    Every team's attack and defence is read with an error of spread `size` in the log of its
    goal rate, and the error carries on from one round to the next by `persistence`. A forecaster
    that rates a team too high is wrong about that team in every match it plays until the error
    fades, which is how a model with a wrong rating errs. The errors of a team are the same in all
    its matches, home and away.
    """
    if league.log_rates is None or league.home_team is None or league.away_team is None:
        raise ValueError("this league did not keep the rates its forecasts are made from")
    if not 0.0 <= persistence <= 1.0:
        raise ValueError("persistence is a share, from 0 to 1")
    if size < 0.0:
        raise ValueError("an error cannot have a negative size")
    teams = int(max(league.home_team.max(), league.away_team.max())) + 1
    steps = int(league.rounds.max()) + 1
    attack = _lasting_errors(rng, teams, steps, persistence, size)
    defence = _lasting_errors(rng, teams, steps, persistence, size)
    home, away, played = league.home_team, league.away_team, league.rounds
    log_home = league.log_rates[:, 0] + attack[home, played] - defence[away, played]
    log_away = league.log_rates[:, 1] + attack[away, played] - defence[home, played]
    return log_home, log_away


def lasting_forecast(
    league: SimLeague, rng: np.random.Generator, size: float, persistence: float
) -> np.ndarray:
    """Outcome probabilities from team strengths that are wrong and stay wrong for a while."""
    log_home, log_away = lasting_log_rates(league, rng, size, persistence)
    return outcome_probabilities(np.exp(log_home), np.exp(log_away))


def with_market(league: SimLeague, fair: np.ndarray, margin: float = 0.05) -> SimLeague:
    """The same league with a different market: the odds put up for these fair probabilities."""
    matches = [replace(m, odds=_quote(fair[k], margin)) for k, m in enumerate(league.matches)]
    return replace(league, matches=matches, market=fair)


@dataclass(frozen=True)
class LastingReplicate:
    """What one set of pooled leagues said about one forecaster, by two intervals."""

    verdicts: tuple[str, ...]  # on each headline score, from the interval of whole weeks
    team_verdicts: tuple[str, ...]  # on each, from the interval that links a team's matches
    differences: tuple[float, ...]  # forecaster minus market on each, below zero is better
    half_width: float  # half the width of the Brier interval of whole weeks
    team_half_width: float  # of the Brier team interval, NaN when it has none
    market_excess: float  # how far the market's probabilities are from the true ones, in Brier
    excess: float  # the same for the forecaster: its Brier score expected above the truth's


LastingCell = tuple[float, float, tuple[float, ...]]  # market error, persistence, forecasters


def _distance(forecast: np.ndarray, truth: np.ndarray) -> float:
    """By how much a forecast's Brier score is expected to exceed the truth's, per match.

    The expected Brier score of a forecast p when the outcome is drawn from q is the score of q
    plus the squared distance from p to q, so the distance is the cost of the error, whatever
    outcomes happened to be drawn.
    """
    return float(((forecast - truth) ** 2).sum(axis=1).mean())


def lasting_replicate(
    index: int,
    cells: Sequence[LastingCell],
    draws: int = 10_000,
    seed: int = 0,
    teams: tuple[int, ...] = REAL_LEAGUE_TEAMS,
    seasons: int = REAL_SEASONS,
) -> list[list[LastingReplicate]]:
    """One set of pooled leagues, judged once for each cell, with errors that last.

    A cell is the size of the market's error, how much of an error carries on from one round to
    the next, and the size of the error of each forecaster. The market's error and every
    forecaster's are drawn separately with the cell's persistence, so a forecaster whose size is
    the market's is exactly as good as the market. The market's quote has the margin put on and
    the odds rounded as in every other league made here. The leagues and results are the same
    in every cell, and the errors are not. Each forecaster is judged by both intervals, on the
    same bootstrap draws. The result depends only on `index`, `seed` and the cells.
    """
    league = simulate_pool(seed * 100_000 + index, 0.0, teams, seasons)
    resampler = None
    out = []
    for position, (size, persistence, forecaster_sizes) in enumerate(cells):
        rng = np.random.default_rng([seed, 13, index, position])
        made = with_market(league, lasting_forecast(league, rng, size, persistence))
        names = [f"forecaster {k}" for k in range(len(forecaster_sizes))]
        forecasts = {
            name: lasting_forecast(made, rng, noise, persistence)
            for name, noise in zip(names, forecaster_sizes, strict=True)
        }
        bt = backtest_of(made, forecasts, margin_method="proportional")
        resampler = resampler or WeekResampler(bt.weeks(), draws=draws, seed=seed + index)
        found_by_forecaster = []
        for name in names:
            found = {metric: compare(bt, name, metric, resampler) for metric in HEADLINE}
            brier = found["brier"]
            found_by_forecaster.append(
                LastingReplicate(
                    verdicts=tuple(found[metric].verdict for metric in HEADLINE),
                    team_verdicts=tuple(found[metric].team_verdict for metric in HEADLINE),
                    differences=tuple(found[metric].difference for metric in HEADLINE),
                    half_width=(brier.high - brier.low) / 2.0,
                    team_half_width=(brier.team_high - brier.team_low) / 2.0,
                    market_excess=_distance(bt.market_probs, made.truth),
                    excess=_distance(bt.models[name], made.truth),
                )
            )
        out.append(found_by_forecaster)
    return out


def confirmed(week: str, team: str) -> str:
    """A call that both intervals make. Where they differ there is no call."""
    return week if week == team else NEITHER


@dataclass(frozen=True)
class LastingResult:
    size: float  # the market's error, and the error of a forecaster that is as good as it
    persistence: float
    forecaster_size: float
    replicates: int
    matches: int
    week: Counter  # the verdict across both scores by the interval of whole weeks -> replicates
    team: Counter  # the same by the team interval
    both: Counter  # a call is counted only where both make it, else no difference
    mean_difference: dict[str, float]  # score -> forecaster minus market, over replicates
    market_excess: float  # how far the market was from the truth, in Brier, over replicates
    excess: float  # the forecaster's, likewise
    spread: float  # the standard deviation of the Brier gap over replicates
    week_error: float  # the average standard error that the week interval implies
    team_error: float  # likewise for the team interval, over sets that have one
    without_team_interval: int

    def _counts(self, rule: str) -> Counter:
        return {"week": self.week, "team": self.team, "both": self.both}[rule]

    def share(self, verdict: str, rule: str = "both") -> float:
        """The share of replicates with this verdict by "week", "team" or "both" intervals."""
        return self._counts(rule)[verdict] / self.replicates

    def calls(self, rule: str = "both") -> int:
        """Replicates in which the rule called a difference, in either direction."""
        counts = self._counts(rule)
        return counts[BEATS] + counts[WORSE]


_Z = 1.959963984540054  # the multiple of a standard error in a 95% interval


def summarise_lasting(
    size: float,
    persistence: float,
    forecaster_size: float,
    records: list[LastingReplicate],
    matches: int,
) -> LastingResult:
    week = [overall(r.verdicts) for r in records]
    team = [overall(r.team_verdicts) for r in records]
    have = [r.team_half_width for r in records if not math.isnan(r.team_half_width)]
    return LastingResult(
        size=size,
        persistence=persistence,
        forecaster_size=forecaster_size,
        replicates=len(records),
        matches=matches,
        week=Counter(week),
        team=Counter(team),
        both=Counter(confirmed(w, t) for w, t in zip(week, team, strict=True)),
        mean_difference={
            metric: float(np.mean([r.differences[k] for r in records]))
            for k, metric in enumerate(HEADLINE)
        },
        market_excess=float(np.mean([r.market_excess for r in records])),
        excess=float(np.mean([r.excess for r in records])),
        spread=float(np.std([r.differences[0] for r in records], ddof=1))
        if len(records) > 1
        else math.nan,
        week_error=float(np.mean([r.half_width for r in records])) / _Z,
        team_error=float(np.mean(have)) / _Z if have else math.nan,
        without_team_interval=len(records) - len(have),
    )


@dataclass(frozen=True)
class Demo:
    """The whole pipeline on a simulated league, with the answer written down beforehand."""

    name: str
    folder: str
    description: str
    market_noise: float
    expectation: str
    expect_beats: bool

    def holds(self, analysis: Analysis) -> bool:
        return analysis.any_beats() == self.expect_beats


@dataclass
class DemoResult:
    demo: Demo
    analysis: Analysis
    # What each forecaster's Brier score is expected to be above the true probabilities' own,
    # worked out from the true probabilities. Unlike a score on outcomes it has no luck in it.
    excess: dict[str, float]

    @property
    def holds(self) -> bool:
        return self.demo.holds(self.analysis)

    def known_gap(self, model: str) -> float:
        """How much closer to the truth than the closing line a model is. Below zero is closer."""
        return self.excess[model] - self.excess[MARKET]


DEMOS = (
    Demo(
        "Sharp market",
        "sharp-market",
        "The market is almost exactly right, with noise of 0.05",
        0.05,
        "no model beats the closing line",
        False,
    ),
    Demo(
        "Weak market",
        "weak-market",
        "The market is often well off, with noise of 0.50",
        0.50,
        "at least one model beats the closing line",
        True,
    ),
)


def run_demo(
    demo: Demo, seed: int = 0, draws: int = 1000, seasons: int = 8, warmup: int = 760
) -> DemoResult:
    """Walk-forward back test of the real models on one simulated league, then the analysis."""
    league = simulate_league(seed, SimConfig(seasons=seasons, market_noise=demo.market_noise))
    bt = walk_forward(league.matches, default_models(), warmup=warmup, margin_method="proportional")
    truth = league.truth[bt.history_at_start : bt.history_at_start + bt.n]
    forecasts = {MARKET: bt.market_probs, **bt.models}
    excess = {
        name: float(((np.asarray(p) - truth) ** 2).sum(axis=1).mean())
        for name, p in forecasts.items()
    }
    return DemoResult(demo, analyse(bt, draws=draws, seed=seed), excess)
