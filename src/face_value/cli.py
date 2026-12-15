"""The command line.

    face-value run data/raw/*.csv    score models against the closing line, on files you downloaded
    face-value simulate              check the scorer on simulated leagues with a known answer

There is no command that fetches data. The match files are downloaded by hand from their
source, under that site's terms, and kept on your own computer.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Annotated

import typer

from . import __version__
from .analysis import Analysis, analyse
from .backtest import walk_forward
from .data import LoadReport, load_many
from .edges import bet_rows, profit_path
from .margin import METHODS
from .models import default_models
from .plots import power_plot, profit_plot, reliability_plot, skill_plot
from .report import controls_report, run_report
from .scoring import BEATS
from .simulate import DEMOS, run_controls, run_demo, run_power_curve

MODEL_KEYS = {"base": "base rate", "elo": "elo", "poisson": "poisson"}
EDGE_FIELDS = [
    "date",
    "home",
    "away",
    "model",
    "backed",
    "model_probability",
    "market_probability",
    "closing_odds",
    "edge",
    "happened",
    "profit",
]

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="Score probability models against closing prices and say plainly who wins.",
)


def _version(show: bool) -> None:
    if show:
        typer.echo(f"face-value {__version__}")
        raise typer.Exit()


def _fail(message: str) -> typer.Exit:
    typer.echo(f"face-value: {message}", err=True)
    return typer.Exit(code=2)


@app.callback()
def main(
    version: Annotated[
        bool, typer.Option("--version", callback=_version, is_eager=True, help="Show the version.")
    ] = False,
) -> None:
    pass


def _pick_models(keys: str) -> dict:
    factories = default_models()
    chosen = {}
    for key in (k.strip().lower() for k in keys.split(",") if k.strip()):
        if key not in MODEL_KEYS:
            raise _fail(f"unknown model '{key}'. Choose from {', '.join(MODEL_KEYS)}.")
        chosen[MODEL_KEYS[key]] = factories[MODEL_KEYS[key]]
    if not chosen:
        raise _fail("no models chosen")
    return chosen


def write_outputs(
    a: Analysis,
    folder: Path,
    load: LoadReport | None = None,
    command: str | None = None,
    subject: str = "",
    edges: bool = True,
) -> list[Path]:
    """Write the report, the three pictures and the table of flagged edges. Returns the paths.

    `subject` is put in front of every picture's title, so that a picture of a simulated league
    says so wherever it ends up. `edges` leaves out edges.csv, which can be large.
    """
    folder.mkdir(parents=True, exist_ok=True)
    prefix = f"{subject}. " if subject else ""
    names = {
        "skill": "skill.png",
        "reliability": "reliability.png",
        "profit": "profit.png",
    }
    skill_plot(
        a.comparisons,
        folder / names["skill"],
        f"{prefix}Model score minus closing line score, 95% interval (weeks resampled)",
    )
    reliability_plot(
        a.calibration,
        folder / names["reliability"],
        f"{prefix}Forecast against how often it happened, bins of equal size",
    )
    profit_plot(
        {m: profit_path(a.bt, m, a.threshold, a.commission) for m in a.models},
        folder / names["profit"],
        f"{prefix}Running profit, backing edges above {a.threshold:.0%} at closing odds",
        f"units of stake, after {a.commission:.0%} commission",
    )
    written = []
    if edges:
        rows = [r for m in a.models for r in bet_rows(a.bt, m, a.threshold, a.commission)]
        edges_path = folder / "edges.csv"
        with edges_path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=EDGE_FIELDS)
            writer.writeheader()
            writer.writerows(rows)
        written.append(edges_path)
    report_path = folder / "report.md"
    report_path.write_text(
        run_report(a, load=load, images=names, command=command, edges_file=edges),
        encoding="utf-8",
    )
    return [report_path, *(folder / n for n in names.values()), *written]


@app.command()
def run(
    files: Annotated[
        list[Path],
        typer.Argument(
            help="Match files you downloaded by hand (football-data.co.uk format).",
            exists=True,
            dir_okay=False,
            readable=True,
        ),
    ],
    out: Annotated[Path, typer.Option(help="Folder for the report, pictures and tables.")] = Path(
        "results"
    ),
    margin: Annotated[
        str, typer.Option(help=f"How to take the margin out of the price: {', '.join(METHODS)}.")
    ] = "shin",
    models: Annotated[
        str, typer.Option(help="Comma separated list from base, elo, poisson.")
    ] = "base,elo,poisson",
    warmup: Annotated[
        int, typer.Option(min=0, help="Earlier matches a match needs behind it to be scored.")
    ] = 760,
    refit_days: Annotated[int, typer.Option(min=1, help="Days between model refits.")] = 14,
    edge_threshold: Annotated[
        float, typer.Option(min=0.0, help="Smallest edge to back, chosen before the run.")
    ] = 0.05,
    commission: Annotated[
        float, typer.Option(min=0.0, max=0.5, help="Commission on net winnings, chosen before.")
    ] = 0.02,
    bootstrap: Annotated[int, typer.Option(min=100, help="Bootstrap draws for intervals.")] = 2000,
    seed: Annotated[int, typer.Option(help="Seed for the bootstrap draws.")] = 0,
    include_earlier: Annotated[
        bool,
        typer.Option(
            help="Also accept prices from before the close, labelled as such in the report."
        ),
    ] = False,
) -> None:
    """Score models against the closing line on match files with prices, and say who wins."""
    if margin not in METHODS:
        raise _fail(f"unknown margin method '{margin}'. Choose from {', '.join(METHODS)}.")
    factories = _pick_models(models)
    matches, load = load_many(files, include_earlier=include_earlier)
    for line in load.lines():
        typer.echo(line)
    if not load.priced:
        raise _fail(
            "none of these rows has a closing price. Files need PSCH/PSCD/PSCA (Pinnacle), "
            "AvgCH/AvgCD/AvgCA or B365CH/B365CD/B365CA. Use --include-earlier to accept "
            "prices from before the close."
        )
    try:
        bt = walk_forward(
            matches, factories, warmup=warmup, refit_days=refit_days, margin_method=margin
        )
    except ValueError as err:
        raise _fail(str(err)) from err
    typer.echo(f"scoring {bt.n:,} matches from {bt.dates[0]} to {bt.dates[-1]} ...")
    a = analyse(bt, draws=bootstrap, seed=seed, threshold=edge_threshold, commission=commission)
    written = write_outputs(a, out, load=load, command=f"face-value {__version__} run")
    typer.echo("")
    for model in a.models:
        typer.echo(f"{a.verdict(model)}.")
    typer.echo(
        f"A Brier score gap smaller than about {a.smallest_visible_gap():.4f} could not be "
        "seen in this sample."
    )
    typer.echo("")
    typer.echo(f"wrote {', '.join(p.name for p in written)} to {out}")


@app.command()
def simulate(
    out: Annotated[Path, typer.Option(help="Folder for the simulated results.")] = Path("docs"),
    leagues: Annotated[
        int, typer.Option(min=4, help="Simulated leagues per scenario in the first check.")
    ] = 200,
    power_leagues: Annotated[
        int, typer.Option(min=4, help="Simulated leagues per step of the second check.")
    ] = 100,
    seasons: Annotated[int, typer.Option(min=1, help="Seasons in each simulated league.")] = 3,
    bootstrap: Annotated[int, typer.Option(min=100, help="Bootstrap draws per league.")] = 2000,
    demo_bootstrap: Annotated[
        int, typer.Option(min=100, help="Bootstrap draws for the full pipeline demos.")
    ] = 2000,
    seed: Annotated[int, typer.Option(help="Seed for everything.")] = 0,
) -> None:
    """Check the scorer on simulated leagues, where the right answer is known."""
    typer.echo(f"controls: {leagues} leagues of {seasons} seasons per scenario ...")
    controls = run_controls(leagues, seasons, bootstrap, seed)
    typer.echo(f"power curve: {power_leagues} leagues per step ...")
    power = run_power_curve(power_leagues, seasons, bootstrap, seed)
    out.mkdir(parents=True, exist_ok=True)
    power_plot(
        [-c.mean_difference for c in power],
        [c.share("brier", BEATS) for c in power],
        0.025,
        out / "power.png",
        f"Simulated leagues. How often a real advantage is found ({power_leagues} leagues per "
        f"point, {seasons} seasons each)",
    )
    demos = []
    for demo in DEMOS:
        typer.echo(f"demo: {demo.name} ...")
        result = run_demo(demo, seed=seed, draws=demo_bootstrap)
        write_outputs(
            result.analysis,
            out / "demo" / demo.folder,
            command=f"face-value {__version__}",
            subject=f"Simulated league, {demo.name.lower()}",
            edges=False,
        )
        demos.append(result)
    settings = {
        "leagues": leagues,
        "power_leagues": power_leagues,
        "seasons": seasons,
        "draws": bootstrap,
        "power_image": "power.png",
    }
    path = out / "results_simulated.md"
    path.write_text(controls_report(controls, power, demos, settings), encoding="utf-8")
    typer.echo(f"wrote {path}")
    for result in demos:
        typer.echo(f"{result.demo.name}: {'as expected' if result.holds else 'NOT as expected'}")


if __name__ == "__main__":  # pragma: no cover
    app()
