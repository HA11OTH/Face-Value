"""Markdown for a run on real files and for the simulated checks of the scorer."""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from .analysis import MARKET, Analysis
from .calibration import Reliability, wilson
from .data import LoadReport
from .edges import bet_rows
from .scoring import BEATS, HEADLINE, METRICS, NEITHER, WORSE

METRIC_TITLES = {"brier": "Brier score", "log loss": "Log loss", "rps": "Ranked probability score"}


def signed(x: float, places: int = 4) -> str:
    return "n/a" if x != x else f"{x:+.{places}f}"


def plain(x: float, places: int = 4) -> str:
    return "n/a" if x != x else f"{x:.{places}f}"


def percent(x: float, places: int = 1, sign: bool = False) -> str:
    if x != x:
        return "n/a"
    return f"{100.0 * x:+.{places}f}%" if sign else f"{100.0 * x:.{places}f}%"


def span(low: float, high: float, places: int = 4) -> str:
    return f"{signed(low, places)} to {signed(high, places)}"


def table(
    headers: Sequence[str], rows: Iterable[Sequence[str]], left: int | Sequence[int] = 1
) -> str:
    """A markdown table. `left` is how many leading columns, or which columns, align left."""
    rows = [list(r) for r in rows]
    leftmost = set(range(left)) if isinstance(left, int) else set(left)
    rule = [":---" if i in leftmost else "---:" for i in range(len(headers))]
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(rule) + " |",
        *("| " + " | ".join(r) + " |" for r in rows),
    ]
    return "\n".join(lines)


def _sources(load: LoadReport | None, a: Analysis) -> list[str]:
    counted = a.bt.sources
    lines = [f"- Closing price used for {sum(counted.values()):,} scored matches:"]
    lines += [f"  - {name}: {count:,}" for name, count in counted.most_common()]
    return lines


def _data_section(a: Analysis, load: LoadReport | None, margin: str) -> str:
    bt = a.bt
    lines = ["## Data", ""]
    if load is not None:
        lines += [
            f"- Files read: {load.files}; rows read: {load.rows:,}; matches kept: {load.kept:,}; "
            f"with a usable price: {load.priced:,}",
        ]
        if load.skipped:
            why = "; ".join(f"{n:,} {reason}" for reason, n in load.skipped.most_common())
            lines.append(f"- Rows left out: {why}")
    lines += [
        f"- Scored: {bt.n:,} matches from {bt.dates[0].isoformat()} to {bt.dates[-1].isoformat()}, "
        f"each forecast by models that had seen only earlier matches, after a warm up of "
        f"{bt.history_at_start:,} earlier matches",
        f"- Models refitted {bt.refits:,} times, each on matches from strictly before the window",
        f"- Margin removed from the closing price by the {margin} method "
        "(the other two are shown below)",
        *_sources(load, a),
    ]
    return "\n".join(lines)


def _result_section(a: Analysis) -> str:
    lines = ["## Result", ""]
    lines += [f"- {a.verdict(m)}." for m in a.models]
    gap = a.smallest_visible_gap()
    lines += [
        "",
        f"On this sample a Brier score gap smaller than about {plain(gap)} could not be told from "
        "zero, so a real but smaller edge would not show up. A verdict of no difference means "
        "that this run could not see one, not that there is none.",
    ]
    if a.any_beats():
        lines += [
            "",
            "A model that beats the closing line is a claim that needs more than one run. Check "
            "that it holds in other seasons and leagues, that it survives the choice of margin "
            "method below, and read the profit table before believing it.",
        ]
    return "\n".join(lines)


def _scores_section(a: Analysis) -> str:
    rows = []
    for name in (MARKET, *a.models):
        key = "market" if name == MARKET else name
        rows.append([name, *(plain(a.scores[key][m]) for m in METRICS)])
    out = ["## Scores", "", "Mean score per match. Lower is better.", ""]
    out.append(table(["", *(METRIC_TITLES[m] for m in METRICS)], rows))
    return "\n".join(out)


def _against_section(a: Analysis) -> str:
    rows = []
    for model in a.models:
        for metric in METRICS:
            c = a.comparison(model, metric)
            rows.append(
                [
                    model,
                    METRIC_TITLES[metric],
                    signed(c.difference),
                    span(c.low, c.high),
                    percent(c.p_better, 0),
                    c.verdict,
                ]
            )
    return "\n".join(
        [
            "## Against the closing line",
            "",
            "Model score minus the closing line's score on the same matches, so below zero means "
            "the model did better. The interval comes from resampling whole weeks "
            f"({a.draws:,} draws), and draws better is the share of those draws in which the "
            "model scored better. The verdict is read from the Brier score and log loss; the "
            "ranked probability score is shown for information.",
            "",
            table(
                ["model", "score", "difference", "95% interval", "draws better", "verdict"],
                rows,
                left=(0, 1, 5),
            ),
        ]
    )


def _margin_section(a: Analysis) -> str:
    rows = [[method, *(plain(a.by_margin[method][m]) for m in METRICS)] for method in a.by_margin]
    return "\n".join(
        [
            "## How much the margin method matters",
            "",
            "The closing line's own score under each way of taking the bookmaker's margin out of "
            "its price. The models are compared to the method named under Data.",
            "",
            table(["method", *(METRIC_TITLES[m] for m in METRICS)], rows),
        ]
    )


def _calibration_section(tables: list[Reliability]) -> str:
    rows = [[t.name, plain(t.error, 4), f"{t.n:,}"] for t in tables]
    out = [
        "## Calibration",
        "",
        "Every match gives three forecasts, one per outcome. They are pooled, cut into ten bins "
        "of equal size, and each bin's average forecast is set against how often it happened. "
        "The error is the gap averaged over bins. The bins are in the picture and in the "
        "tables below.",
        "",
        table(["", "calibration error", "forecasts"], rows),
    ]
    for t in tables:
        body = [
            [
                f"{b.forecast:.3f}",
                f"{b.frequency:.3f}",
                f"{b.low:.3f} to {b.high:.3f}",
                f"{b.count:,}",
            ]
            for b in t.bins
        ]
        out += [
            "",
            f"<details><summary>{t.name}</summary>",
            "",
            table(["forecast", "happened", "95% interval", "forecasts in bin"], body, left=0),
            "",
            "</details>",
        ]
    return "\n".join(out)


def _profit_section(a: Analysis) -> str:
    rows = []
    for model in a.models:
        p = a.headline_pnl(model)
        rows.append(
            [
                model,
                f"{p.bets:,}",
                f"{p.profit:+.1f}",
                percent(p.roi, 1, sign=True),
                "n/a"
                if p.low != p.low
                else f"{percent(p.low, 1, True)} to {percent(p.high, 1, True)}",
                percent(p.hit_rate, 1),
                percent(p.mean_edge, 1),
                f"{p.max_drawdown:.1f}",
            ]
        )
    grid_rows = []
    for model in a.models:
        for p in a.grid[model]:
            grid_rows.append(
                [
                    model,
                    percent(p.threshold, 0),
                    percent(p.commission, 0),
                    f"{p.bets:,}",
                    percent(p.roi, 1, sign=True),
                    "n/a"
                    if p.low != p.low
                    else f"{percent(p.low, 1, True)} to {percent(p.high, 1, True)}",
                ]
            )
    return "\n".join(
        [
            "## Edges and simulated profit",
            "",
            "Where a model's probability times the closing odds is above one by more than a "
            "threshold, it has a flagged edge. The simulation backs the single largest edge in "
            f"each match, if above {percent(a.threshold, 0)}, with one unit at the closing odds, "
            f"and takes {percent(a.commission, 0)} commission on net winnings. That cell was "
            "chosen before the run and is the result. Nothing is staked: no account is opened and "
            "no order is placed.",
            "",
            table(
                [
                    "model",
                    "bets",
                    "profit (units)",
                    "return per unit",
                    "95% interval",
                    "hit rate",
                    "edge it expected",
                    "worst drawdown",
                ],
                rows,
            ),
            "",
            "The interval comes from resampling whole weeks. If it includes zero, the profit "
            "cannot be told from luck. The edge a model expected is what it thought it would make "
            "per unit; a large gap between that and the return actually made is the sign of a "
            "model that is overconfident where it disagrees with the market.",
            "",
            "<details><summary>Every threshold and commission (exploratory)</summary>",
            "",
            "These cells were not chosen in advance. With this many looks, one will show a profit "
            "by luck now and then, so only the cell above counts.",
            "",
            table(
                ["model", "threshold", "commission", "bets", "return per unit", "95% interval"],
                grid_rows,
                left=1,
            ),
            "",
            "</details>",
        ]
    )


def _edges_section(a: Analysis, has_file: bool = True) -> str:
    best = a.best_model()
    rows = sorted(
        bet_rows(a.bt, best, a.threshold, a.commission), key=lambda r: r["edge"], reverse=True
    )[:10]
    body = [
        [
            r["date"],
            f"{r['home']} v {r['away']}",
            r["backed"],
            percent(r["model_probability"], 1),
            percent(r["market_probability"], 1),
            f"{r['closing_odds']:.2f}",
            percent(r["edge"], 1, sign=True),
            "yes" if r["happened"] else "no",
        ]
        for r in rows
    ]
    if not body:
        return "\n".join(
            [
                "## Largest flagged edges",
                "",
                f"{best} flagged no edge above {percent(a.threshold, 0)}.",
            ]
        )
    return "\n".join(
        [
            "## Largest flagged edges",
            "",
            f"The ten biggest of {best}'s flagged edges, which is the model with the lowest Brier "
            "score." + (" Every flagged bet for every model is in edges.csv." if has_file else ""),
            "",
            table(
                [
                    "date",
                    "match",
                    "backed",
                    "model",
                    "market",
                    "odds",
                    "edge",
                    "happened",
                ],
                body,
                left=3,
            ),
        ]
    )


LIMITS = """## Limits

- The closing price is a benchmark and not a price anyone can trade at. Limits, delays and the
  fact that the price moves when you bet are not modelled, so profit here is generous.
- Exchange commission, liquidity and the price on offer differ from the bookmaker odds in the
  files. The odds used are the quoted ones, margin included.
- Staking is one flat unit. There is no bankroll and no sizing.
- The profit grid has many cells. Only the cell chosen in advance counts as a result.
- How the margin is taken out changes the benchmark a little. The three methods are shown.
- The Poisson model treats the two sides' goals as independent and has no low score correction.
  A team new to the data starts at the average.
- A past season is one sample. Nothing here says what the next one will do.
"""


def run_report(
    a: Analysis,
    load: LoadReport | None = None,
    margin: str | None = None,
    images: dict[str, str] | None = None,
    command: str | None = None,
    edges_file: bool = True,
) -> str:
    """The whole report for one analysis, as markdown."""
    images = images or {}
    margin = margin or a.bt.margin_method
    parts = ["# Face-Value: does the model beat the closing line?", ""]
    if command:
        parts += [f"Produced by `{command}`.", ""]
    parts += [_result_section(a), ""]
    if "skill" in images:
        parts += [f"![Model score minus closing line score]({images['skill']})", ""]
    parts += [_data_section(a, load, margin), "", _scores_section(a), ""]
    parts += [_against_section(a), "", _margin_section(a), ""]
    parts += [_calibration_section(a.calibration), ""]
    if "reliability" in images:
        parts += [f"![Reliability]({images['reliability']})", ""]
    parts += [_profit_section(a), ""]
    if "profit" in images:
        parts += [f"![Running profit]({images['profit']})", ""]
    parts += [_edges_section(a, edges_file), "", LIMITS]
    return "\n".join(parts).rstrip() + "\n"


def _false_alarms(results) -> tuple[int, int]:
    """Equal skill leagues, and how many of them the Brier score called a difference."""
    equal = [c for c in results if c.scenario.should_say == NEITHER]
    total = sum(c.leagues for c in equal)
    wrong = sum(c.verdicts["brier"][BEATS] + c.verdicts["brier"][WORSE] for c in equal)
    return wrong, total


def controls_report(controls, power, demos: list, seeds: dict) -> str:
    """The report on the simulated checks.

    `controls` and `power` are lists of ControlResult, `demos` is a list of DemoResult and
    `seeds` holds the settings the numbers were produced with.
    """
    seasons, draws = seeds["seasons"], seeds["draws"]
    leagues, power_leagues = seeds["leagues"], seeds["power_leagues"]
    matches = controls[0].matches
    out = [
        "# Face-Value: does the scorer say the right thing?",
        "",
        "Every number here comes from simulated leagues, where the right answer is known because "
        "it was set. They test the scorer. They say nothing about any real league or market.",
        "",
        f"A league is {seasons} seasons of 20 teams ({matches:,} matches). Team strengths drift, "
        "goals are drawn from a Poisson model, and the market is the true probability with noise "
        "in its logs, a 5% margin and odds rounded to two places. The forecaster is the true "
        "probability with noise of its own. Noise of 0.10 means each log probability is off by "
        "about 10% of its size, typically. Each interval uses "
        f"{draws:,} bootstrap draws, resampling whole weeks. The first check runs {leagues} "
        f"leagues per scenario and the second {power_leagues}.",
        "",
        "## Does it say the right thing?",
        "",
    ]
    rows = []
    for c in controls:
        for metric in HEADLINE:
            rows.append(
                [
                    c.scenario.name,
                    METRIC_TITLES[metric],
                    f"{c.scenario.candidate_noise:.2f} v {c.scenario.market_noise:.2f}",
                    c.scenario.should_say,
                    percent(c.share(metric, BEATS), 0),
                    percent(c.share(metric, NEITHER), 0),
                    percent(c.share(metric, WORSE), 0),
                ]
            )
    wrong, total = _false_alarms([*controls, *power])
    low, high = wilson(wrong, total)
    out += [
        table(
            [
                "scenario",
                "score",
                "forecaster v market noise",
                "right answer",
                "says beats",
                "says no difference",
                "says worse",
            ],
            rows,
            left=4,
        ),
        "",
        "When the forecaster and the market are equally far from the truth the scorer should "
        "say there is no difference. When one side is clearly closer it should say so, and it "
        "should essentially never say the opposite.",
        "",
        "A 95% interval should call a difference where there is none in about 5% of leagues, half "
        f"in each direction. Counting every equal skill league in this report, {total} of them, "
        f"the Brier score called a difference in {wrong} ({percent(wrong / total, 1)}, "
        f"95% range {percent(low, 1)} to {percent(high, 1)}). "
        "The range is wide with this many leagues, so `scripts/false_alarm.py` runs a larger "
        "check.",
        "",
        "## How big a gap can it see?",
        "",
    ]
    first, middle, last = power[0], power[len(power) // 2], power[-1]
    market_noise = first.scenario.market_noise
    out += [
        f"The market is off by {market_noise:.2f} and the forecaster is off by less and less, "
        "down to knowing the truth. The first row has no advantage at all, so its share is a "
        f"false alarm rate. By the last row the forecaster is ahead by "
        f"{-1000.0 * last.mean_difference:.1f} thousandths of Brier score and is found in "
        f"{percent(last.share('brier', BEATS), 0)} of leagues. A lead of "
        f"{-1000.0 * middle.mean_difference:.1f} thousandths is found in "
        f"{percent(middle.share('brier', BEATS), 0)}.",
        "",
    ]
    rows = [
        [
            f"{c.scenario.candidate_noise:.2f}",
            f"{-1000.0 * c.mean_difference:.2f}",
            percent(c.share("brier", BEATS), 0),
            percent(c.share("log loss", BEATS), 0),
        ]
        for c in power
    ]
    out += [
        table(
            [
                "forecaster noise",
                "Brier advantage (thousandths)",
                "Brier says beats",
                "log loss says beats",
            ],
            rows,
            left=0,
        ),
        "",
    ]
    if seeds.get("power_image"):
        out += [f"![How often a real advantage is found]({seeds['power_image']})", ""]
    out += [
        "A model that is only a little better than a market shows a gap of a few thousandths. "
        f"In {matches:,} matches the scorer finds some of those and misses many. That is why a "
        "verdict of no difference means that this run could not see one, and not that there is "
        "none. Four times as many matches halve the interval, and a run that pools several "
        "leagues and seasons has many more than this.",
        "",
        "## Profit check",
        "",
        "In each scenario the same forecaster backs its largest edge in every match, when above "
        "5%, with 2% commission. Return per unit staked, averaged over the leagues that placed "
        "a bet, and how often the interval on it was wholly above zero:",
        "",
    ]
    rows = [
        [
            c.scenario.name,
            percent(c.mean_roi, 1, sign=True),
            f"{c.profit_leagues} of {c.betting_leagues}",
        ]
        for c in controls
    ]
    out += [
        table(["scenario", "return per unit", "leagues with a profit above zero"], rows),
        "",
        "Two rows need a word. Where the market is exactly right, the forecaster can only lose "
        "the margin and the commission, which is what having no edge looks like. Where the "
        "forecaster and the market are equally good but make independent errors, the truth tends "
        "to lie between them where they disagree most, so backing the forecaster pays a little. "
        "That belongs to this simulated world, where the errors are independent. In real data a "
        "profit without a better score is the pattern to check twice.",
        "",
        "## Whole pipeline on simulated leagues",
        "",
        "The same code that runs on real files, with the real models, on one simulated league.",
        "",
    ]
    if demos:
        bt = demos[0].analysis.bt
        out += [
            f"The league has {bt.history_at_start + bt.n:,} matches. The first "
            f"{bt.history_at_start:,} are the warm up and the other {bt.n:,} are scored. The "
            "market's margin is known to be proportional here, so that is how it is removed. "
            "Each expectation is set in the code and the run checks it. The known gap is how far "
            "each model's Brier score should sit from the closing line's on average, worked out "
            "from the true probabilities. The measured gap is what this one sample showed, so the "
            "two differ by luck, and a 95% interval misses the known value one time in twenty.",
            "",
        ]
    for result in demos:
        demo, analysis = result.demo, result.analysis
        outcome = "It came out as expected." if result.holds else "It did not come out as expected."
        rows = []
        for model in analysis.models:
            c = analysis.comparison(model, "brier")
            rows.append(
                [
                    model,
                    signed(result.known_gap(model)),
                    signed(c.difference),
                    span(c.low, c.high),
                    c.verdict,
                ]
            )
        out += [
            f"### {demo.name}",
            "",
            f"{demo.description}. Expected: {demo.expectation}. {outcome}",
            "",
            *[f"- {analysis.verdict(m)}" for m in analysis.models],
            "",
            table(
                ["model", "known gap (Brier)", "measured gap", "95% interval", "verdict"],
                rows,
                left=(0, 4),
            ),
            "",
            f"Full report: [demo/{demo.folder}/report.md](demo/{demo.folder}/report.md)",
            "",
        ]
    return "\n".join(out).rstrip() + "\n"
