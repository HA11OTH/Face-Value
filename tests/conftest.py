import datetime as dt

import numpy as np
import pytest

from face_value.backtest import Backtest, season_from_date
from face_value.margin import METHODS, remove_margin
from face_value.simulate import SimConfig, simulate_league


def football_data_csv(
    league, columns=("PSCH", "PSCD", "PSCA"), division="SIM", matches=None, earlier=None
) -> str:
    """A simulated league written the way the match files are laid out.

    With `earlier` (a factor), the Pinnacle columns from before the close are added, each price
    that factor times the closing price.
    """
    extra = ("PSH", "PSD", "PSA") if earlier else ()
    lines = ["Div,Date,HomeTeam,AwayTeam,FTHG,FTAG,FTR," + ",".join([*columns, *extra])]
    for m in matches if matches is not None else league.matches:
        prices = ",".join(str(x) for x in m.odds.as_tuple()) if columns else ""
        before = ",".join(str(round(x * earlier, 3)) for x in m.odds.as_tuple()) if earlier else ""
        lines.append(
            ",".join(
                [
                    division,
                    m.date.strftime("%d/%m/%Y"),
                    m.home,
                    m.away,
                    str(m.home_goals),
                    str(m.away_goals),
                    "HDA"[m.result],
                    prices,
                    before,
                ]
            ).rstrip(",")
        )
    return "\n".join(lines) + "\n"


@pytest.fixture(scope="session")
def small_league():
    return simulate_league(seed=21, config=SimConfig(teams=10, seasons=4, market_noise=0.4))


@pytest.fixture
def csv_path(tmp_path, small_league):
    path = tmp_path / "sim.csv"
    path.write_text(football_data_csv(small_league))
    return path


@pytest.fixture
def csv_path_with_earlier(tmp_path, small_league):
    path = tmp_path / "with_earlier.csv"
    path.write_text(football_data_csv(small_league, earlier=1.04))
    return path


def season_files(folder, league, division="E0", columns=("PSCH", "PSCD", "PSCA"), earlier=None):
    """One file per season, named like the downloads (E0_1819.csv), from a simulated league."""
    seasons: dict[str, list] = {}
    for m in league.matches:
        seasons.setdefault(season_from_date(m.date), []).append(m)
    paths = []
    for label, matches in seasons.items():
        first, second = label.split("/")
        path = folder / f"{division}_{first[2:]}{second}.csv"
        text = football_data_csv(
            league, columns, division=division, matches=matches, earlier=earlier
        )
        path.write_text(text)
        paths.append(path)
    return sorted(paths)


def two_division_files(folder, columns=("PSCH", "PSCD", "PSCA"), earlier=None):
    """Files for two divisions over the same four seasons, from two simulated leagues."""
    config = SimConfig(teams=10, seasons=4, market_noise=0.4)
    paths = []
    for division, seed in (("E0", 31), ("D1", 32)):
        league = simulate_league(seed=seed, config=config)
        paths += season_files(folder, league, division=division, columns=columns, earlier=earlier)
    return sorted(paths)


@pytest.fixture
def late_files(tmp_path):
    """One season of E0 played after the day football-data.co.uk says Pinnacle's feed went stale."""
    config = SimConfig(teams=10, seasons=1, market_noise=0.4, start=dt.date(2025, 8, 9))
    return season_files(tmp_path, simulate_league(seed=5, config=config))


def normalise(p):
    return p / p.sum(axis=1, keepdims=True)


def build_with_earlier_prices(
    true, early_fair, models, outcomes, overround=0.03, method="proportional"
) -> Backtest:
    """A back test in which the close is the truth and the earlier price is the truth plus noise."""
    n = len(true)
    early_odds = 1.0 / (early_fair * (1.0 + overround))
    close_odds = 1.0 / (true * (1.0 + overround))
    start = dt.date(2020, 1, 1)
    return Backtest(
        dates=[start + dt.timedelta(days=int(i * 700 / n)) for i in range(n)],
        home=[f"H{i}" for i in range(n)],
        away=[f"A{i}" for i in range(n)],
        outcomes=outcomes,
        odds=close_odds,
        market={m: remove_margin(close_odds, m) for m in METHODS},
        models=models,
        margin_method=method,
        early=early_odds,
        early_market={m: remove_margin(early_odds, m) for m in METHODS},
    )


def market_with_earlier_prices(n=4000, seed=1) -> Backtest:
    """A market whose answer is known: `oracle` knows the close, `anti` leans the wrong way."""
    rng = np.random.default_rng(seed)
    true = rng.dirichlet([4.0, 3.0, 3.5], size=n)
    early_fair = normalise(true * np.exp(rng.normal(0.0, 0.25, true.shape)))
    outcomes = np.array([rng.choice(3, p=p) for p in true])
    models = {
        # knows the truth, with a little noise of its own
        "oracle": normalise(true * np.exp(rng.normal(0.0, 0.05, true.shape))),
        # the earlier price and noise: nothing the earlier price does not already say
        "echo": normalise(np.clip(early_fair + rng.normal(0.0, 0.03, true.shape), 0.01, None)),
        # leans into the earlier price's mistakes, so the market will move away from it
        "anti": normalise(early_fair * early_fair / true),
        "random": rng.dirichlet([4.0, 3.0, 3.5], size=n),
    }
    return build_with_earlier_prices(true, early_fair, models, outcomes)
