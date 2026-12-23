"""The command line.

    face-value check data/raw/*.csv  look at the files you downloaded, and score nothing
    face-value run data/raw/*.csv    score models against the closing line, on those files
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
from .backtest import LeakError, stale_pinnacle, walk_forward
from .check import check_files, render
from .data import PRICE_SOURCES, LoadReport, load_many
from .edges import bet_rows, profit_path
from .margin import METHODS
from .models import default_models
from .plan import Plan, PlanError, Settings, load_plan, parse_day
from .plots import power_plot, profit_plot, reliability_plot, skill_plot
from .provenance import (
    file_records,
    fingerprint,
    plan_reference,
    run_record,
    sha256_text,
    write_run_json,
)
from .report import controls_report, run_report
from .scoring import BEATS
from .simulate import DEMOS, run_controls, run_demo, run_power_curve

MODEL_KEYS = {"base": "base rate", "elo": "elo", "poisson": "poisson"}
SOURCE_COLUMNS = {
    "pinnacle": "PSCH, PSCD and PSCA (Pinnacle closing)",
    "average": "AvgCH, AvgCD and AvgCA (market average closing)",
    "bet365": "B365CH, B365CD and B365CA (Bet365 closing)",
    "exchange": "BFECH, BFECD and BFECA (Betfair Exchange closing)",
    "best": "PSCH/PSCD/PSCA, else AvgCH/AvgCD/AvgCA, else B365CH/B365CD/B365CA",
}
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
    match_rows: bool = True,
    fingerprint: str | None = None,
    plan: dict | None = None,
) -> list[Path]:
    """Write the report, the three pictures and the table of flagged edges. Returns the paths.

    `subject` is put in front of every picture's title, so that a picture of a simulated league
    says so wherever it ends up. `edges` leaves out edges.csv, which can be large, and
    `match_rows` leaves every match (date, teams, price) out of the report, so it holds totals only.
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
        run_report(
            a,
            load=load,
            images=names,
            command=command,
            edges_file=edges,
            match_rows=match_rows,
            fingerprint=fingerprint,
            plan=plan,
        ),
        encoding="utf-8",
        newline="\n",  # the same bytes on every system, so the recorded hash is the file's own
    )
    return [report_path, *(folder / n for n in names.values()), *written]


PLAN_OPTIONS = (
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
)


def _on_command_line(ctx: typer.Context, name: str) -> bool:
    """Whether an option was typed, and not left at its default (or set by the environment)."""
    source = ctx.get_parameter_source(name)
    return source is not None and source.name == "COMMANDLINE"


def _settings(
    ctx: typer.Context, plan_path: Path | None, **options
) -> tuple[Settings, Plan | None]:
    """The settings from the options, or all of them from a plan, which refuses any option."""
    if plan_path is None:
        try:
            options["score_from"] = parse_day(options.get("score_from"), "--score-from")
            options["score_to"] = parse_day(options.get("score_to"), "--score-to")
        except PlanError as err:
            raise _fail(str(err)) from err
        return Settings(**options), None
    typed = sorted(name for name in options if _on_command_line(ctx, name))
    if typed:
        flags = ", ".join("--" + name.replace("_", "-") for name in typed)
        raise _fail(
            f"the plan fixes {flags}, so it cannot also be given on the command line. Remove "
            "it, or change the plan and commit the change first."
        )
    try:
        plan = load_plan(plan_path)
    except PlanError as err:
        raise _fail(str(err)) from err
    return plan.settings, plan


@app.command()
def run(
    ctx: typer.Context,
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
    plan: Annotated[
        Path | None,
        typer.Option(
            help="Take every setting from this plan file, which should be committed before the "
            "run. Then no other setting may be given, and the files must be exactly the plan's.",
            exists=True,
            dir_okay=False,
        ),
    ] = None,
    margin: Annotated[
        str, typer.Option(help=f"How to take the margin out of the price: {', '.join(METHODS)}.")
    ] = "shin",
    price_source: Annotated[
        str,
        typer.Option(
            help=f"Which closing price is the benchmark: {', '.join(PRICE_SOURCES)}. 'best' takes "
            "the first source a row has, so it can mix sources within one run."
        ),
    ] = "pinnacle",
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
    score_from: Annotated[
        str | None, typer.Option(help="First day to score, as 2019-08-01. Earlier matches teach.")
    ] = None,
    score_to: Annotated[str | None, typer.Option(help="Last day to score, as 2026-06-30.")] = None,
    include_earlier: Annotated[
        bool,
        typer.Option(
            help="Also accept prices from before the close, labelled as such in the report."
        ),
    ] = False,
    match_rows: Annotated[
        bool,
        typer.Option(
            help="Also write every flagged bet (date, teams, price) to edges.csv and list the "
            "largest in the report. Off by default, so that a report can be published without "
            "republishing the source data."
        ),
    ] = False,
) -> None:
    """Score models against the closing line on match files with prices, and say who wins."""
    settings, the_plan = _settings(
        ctx,
        plan,
        margin=margin,
        price_source=price_source,
        include_earlier=include_earlier,
        models=models,
        warmup=warmup,
        refit_days=refit_days,
        edge_threshold=edge_threshold,
        commission=commission,
        bootstrap=bootstrap,
        seed=seed,
        score_from=score_from,
        score_to=score_to,
    )
    if settings.margin not in METHODS:
        raise _fail(f"unknown margin method '{settings.margin}'. Choose from {', '.join(METHODS)}.")
    if settings.price_source not in PRICE_SOURCES:
        raise _fail(
            f"unknown price source '{settings.price_source}'. Choose from "
            f"{', '.join(PRICE_SOURCES)}."
        )
    factories = _pick_models(settings.models)
    if the_plan:
        missing, extra = the_plan.missing(files), the_plan.unexpected(files)
        if missing or extra:
            raise _fail(
                "the files are not the plan's files. "
                + (f"Missing: {', '.join(missing)}. " if missing else "")
                + (f"Not in the plan: {', '.join(extra)}. " if extra else "")
                + "A run with a plan needs exactly its files."
            )
        checked = check_files(
            files,
            price_source=settings.price_source,
            include_earlier=settings.include_earlier,
            warmup=settings.warmup,
            score_from=settings.score_from,
            score_to=settings.score_to,
            plan=the_plan,
        )
        if not checked.ok:
            raise _fail(
                "the files have problems (face-value check shows them all):\n  "
                + "\n  ".join(checked.all_problems)
            )
    matches, load = load_many(
        files, include_earlier=settings.include_earlier, price_source=settings.price_source
    )
    load.stale = stale_pinnacle(
        matches,
        warmup=settings.warmup,
        score_from=settings.score_from,
        score_to=settings.score_to,
    )
    for line in load.lines():
        typer.echo(line)
    if load.overlaps:
        raise _fail(
            f"{load.duplicated} match(es) are listed more than once (see 'duplicated' above). "
            "Remove the extra copy of the file, and run again."
        )
    if not load.priced:
        raise _fail(
            f"none of these rows has a closing price from the {settings.price_source} source. "
            f"Files need {SOURCE_COLUMNS[settings.price_source]}. Choose another source with "
            "--price-source, or use --include-earlier to accept prices from before the close."
        )
    try:
        bt = walk_forward(
            matches,
            factories,
            warmup=settings.warmup,
            refit_days=settings.refit_days,
            margin_method=settings.margin,
            score_from=settings.score_from,
            score_to=settings.score_to,
        )
    except ValueError as err:
        raise _fail(str(err)) from err
    except LeakError as err:
        raise _fail(f"the leak audit failed, so nothing is reported: {err}") from err
    typer.echo(
        f"scoring {bt.n:,} matches from {bt.dates[0]} to {bt.dates[-1]} "
        f"in {len(bt.runs)} league(s) ..."
    )
    a = analyse(
        bt,
        draws=settings.bootstrap,
        seed=settings.seed,
        threshold=settings.edge_threshold,
        commission=settings.commission,
        breakdown=True,
    )
    records = file_records(list(files), load)
    plan_ref = plan_reference(the_plan) if the_plan else None
    command = (
        f"face-value {__version__} run --plan {plan.as_posix()}"
        if the_plan
        else f"face-value {__version__} run {settings.command()}"
    )
    written = write_outputs(
        a,
        out,
        load=load,
        command=command,
        edges=match_rows,
        match_rows=match_rows,
        fingerprint=fingerprint(records),
        plan=plan_ref,
    )
    record = run_record(
        settings=settings,
        plan=plan_ref,
        files=records,
        load=load,
        bt=bt,
        verdicts={m: a.verdict(m) for m in a.models},
        team_checks={m: a.team_note(m) for m in a.models},
        report_sha256=sha256_text((out / "report.md").read_text(encoding="utf-8")),
    )
    written.append(write_run_json(out, record))
    typer.echo("")
    for model in a.models:
        typer.echo(a.headline(model))
    typer.echo(
        f"A Brier score gap smaller than about {a.smallest_visible_gap():.4f} could not be "
        "seen in this sample."
    )
    typer.echo("")
    typer.echo(f"wrote {', '.join(p.name for p in written)} to {out}")


@app.command()
def check(
    ctx: typer.Context,
    files: Annotated[
        list[Path] | None,
        typer.Argument(
            help="Match files you downloaded by hand. Nothing is scored.",
            exists=True,
            dir_okay=False,
            readable=True,
        ),
    ] = None,
    plan: Annotated[
        Path | None,
        typer.Option(
            help="Also say which of this plan's files are still missing.",
            exists=True,
            dir_okay=False,
        ),
    ] = None,
    price_source: Annotated[
        str, typer.Option(help=f"Which closing price: {', '.join(PRICE_SOURCES)}.")
    ] = "pinnacle",
    warmup: Annotated[
        int, typer.Option(min=0, help="Earlier matches a match needs behind it to be scored.")
    ] = 760,
    score_from: Annotated[
        str | None, typer.Option(help="First day to score, as 2019-08-01.")
    ] = None,
    score_to: Annotated[str | None, typer.Option(help="Last day to score, as 2026-06-30.")] = None,
    include_earlier: Annotated[
        bool, typer.Option(help="Also accept prices from before the close.")
    ] = False,
) -> None:
    """Look at downloaded match files and say what is wrong with them. Nothing is scored."""
    settings, the_plan = _settings(
        ctx,
        plan,
        price_source=price_source,
        include_earlier=include_earlier,
        warmup=warmup,
        score_from=score_from,
        score_to=score_to,
    )
    if settings.price_source not in PRICE_SOURCES:
        raise _fail(
            f"unknown price source '{settings.price_source}'. Choose from "
            f"{', '.join(PRICE_SOURCES)}."
        )
    if not files and not the_plan:
        raise _fail("give the match files to check, or a plan to see which files it needs")
    result = check_files(
        list(files or []),
        price_source=settings.price_source,
        include_earlier=settings.include_earlier,
        warmup=settings.warmup,
        score_from=settings.score_from,
        score_to=settings.score_to,
        plan=the_plan,
    )
    for line in render(result, settings.warmup):
        typer.echo(line)
    if not result.ok:
        raise typer.Exit(code=2)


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
    text = controls_report(controls, power, demos, settings)
    path.write_text(text, encoding="utf-8", newline="\n")
    typer.echo(f"wrote {path}")
    for result in demos:
        typer.echo(f"{result.demo.name}: {'as expected' if result.holds else 'NOT as expected'}")


if __name__ == "__main__":  # pragma: no cover
    app()
