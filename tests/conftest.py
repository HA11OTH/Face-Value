import pytest

from face_value.simulate import SimConfig, simulate_league


def football_data_csv(league, columns=("PSCH", "PSCD", "PSCA")) -> str:
    """A simulated league written the way the match files are laid out."""
    lines = ["Div,Date,HomeTeam,AwayTeam,FTHG,FTAG,FTR," + ",".join(columns)]
    for m in league.matches:
        prices = ",".join(str(x) for x in m.odds.as_tuple()) if columns else ""
        lines.append(
            ",".join(
                [
                    "SIM",
                    m.date.strftime("%d/%m/%Y"),
                    m.home,
                    m.away,
                    str(m.home_goals),
                    str(m.away_goals),
                    "HDA"[m.result],
                    prices,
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
