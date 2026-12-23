"""Markdown for a run on real files and for the simulated checks of the scorer."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Sequence

from .analysis import MARKET, Analysis
from .calibration import Reliability, wilson
from .clv import MIN_MOVE, MIN_VALUE, Clv
from .data import LoadReport, stale_line
from .edges import bet_rows
from .scoring import BEATS, HEADLINE, METRICS, MIXED, NEITHER, WORSE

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


def _data_section(
    a: Analysis,
    load: LoadReport | None,
    margin: str,
    fingerprint: str | None = None,
    plan: dict | None = None,
    match_rows: bool = True,
) -> str:
    bt = a.bt
    many = len(bt.runs) > 1
    lines = ["## Data", ""]
    if load is not None:
        lines += [
            f"- Files read: {load.files}; rows read: {load.rows:,}; matches kept: {load.kept:,}; "
            f"with a usable price: {load.priced:,}",
        ]
        if load.skipped:
            why = "; ".join(f"{n:,} {reason}" for reason, n in load.skipped.most_common())
            lines.append(f"- Rows left out: {why}")
        if load.stale:
            lines.append(f"- Warning: {stale_line(load.stale)}")
    warm = (
        "each league after its own warm up of earlier matches, in the table below"
        if many
        else f"after a warm up of {bt.history_at_start:,} earlier matches"
    )
    lines += [
        f"- Scored: {bt.n:,} matches from {bt.dates[0].isoformat()} to {bt.dates[-1].isoformat()}, "
        f"each forecast by models that had seen only earlier matches, {warm}",
        f"- Models refitted {bt.refits:,} times, each on matches from strictly before the window"
        + (", every league on its own matches only" if many else ""),
        f"- Margin removed from the closing price by the {margin} method "
        "(the other two are shown below)",
        *_sources(load, a),
    ]
    if bt.has_early:
        have = int(bt.early_rows().sum())
        lines.append(
            f"- Earlier price of the same bookmaker, for closing line value: {have:,} of "
            f"{bt.n:,} scored matches"
        )
    if load is not None:
        low, high = bt.window
        start = f"from {low.isoformat()}" if low else "from the first match with enough history"
        stop = f"to {high.isoformat()}" if high else "to the last priced match"
        lines.append(f"- Scoring window: {start} {stop}")
        audit = bt.audit()
        if audit.recorded and audit.passed:
            lines.append(
                f"- Leak audit: passed. The newest match any model had seen was at least "
                f"{audit.min_gap_days} day(s) before the match it forecast, for all "
                f"{audit.forecasts:,} forecasts"
            )
        elif audit.recorded:
            lines.append(
                f"- Leak audit: FAILED. {audit.violations:,} of {audit.forecasts:,} forecasts "
                "were made by a model that had seen the match or a later one"
            )
        if fingerprint:
            lines.append(
                f"- Input fingerprint: {fingerprint} (run.json lists each file's name and hash)"
            )
        if plan:
            where = (
                f", last changed in commit {plan['commit']}"
                if plan.get("commit")
                else ", not committed, so no commit is recorded"
            )
            lines.append(
                f"- Analysis plan: {plan['path']}, sha256 {plan['sha256'][:16]}{where}. "
                "The settings of this run are the plan's"
            )
        if not match_rows:
            lines.append(
                "- Match rows: none are in this report or its pictures, only totals, so that no "
                "source data is republished"
            )
    if load is not None and many:
        rows = [
            [
                r.league or "(none)",
                f"{r.matches:,}",
                f"{r.in_window:,}",
                f"{r.scored:,}",
                f"{r.unpriced:,}",
                r.first.isoformat() if r.first else "n/a",
                r.last.isoformat() if r.last else "n/a",
            ]
            for r in bt.runs
        ]
        lines += [
            "",
            table(
                [
                    "league",
                    "matches loaded",
                    "in the window",
                    "scored",
                    "no usable price",
                    "first scored",
                    "last scored",
                ],
                rows,
            ),
        ]
        silent = [r.league or "(none)" for r in bt.runs if not r.scored]
        if silent:
            lines += ["", f"Nothing was scored in {', '.join(silent)}."]
    return "\n".join(lines)


def _result_section(a: Analysis) -> str:
    lines = ["## Result", ""]
    lines += [f"- {a.headline(m)}" for m in a.models]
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
                    "n/a" if c.team_low != c.team_low else span(c.team_low, c.team_high),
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
            "The team interval is for the same difference. It lets any two matches that share a "
            "team be linked, whenever they were played, which resampling whole weeks does not "
            "allow for, and it needs many teams to be right. A verdict of beats is confirmed "
            "only where this interval is below zero on both scores too, and the result above "
            "says whether it is.",
            "",
            table(
                [
                    "model",
                    "score",
                    "difference",
                    "95% interval",
                    "team interval",
                    "draws better",
                    "verdict",
                ],
                rows,
                left=(0, 1, 6),
            ),
        ]
    )


def _breakdown_section(a: Analysis) -> str:
    out: list[str] = []
    for title, noun, groups, labels in (
        ("By season", "season", a.by_season, a.bt.season_labels()),
        ("By league", "league", a.by_league, a.bt.league_labels()),
    ):
        if not groups:
            continue
        counts = Counter(labels)
        rows = []
        for group, comparisons in groups.items():
            for model in a.models:
                brier = next(c for c in comparisons if c.model == model and c.metric == "brier")
                loss = next(c for c in comparisons if c.model == model and c.metric == "log loss")
                rows.append(
                    [
                        group or "(none)",
                        f"{counts[group]:,}",
                        model,
                        signed(brier.difference),
                        span(brier.low, brier.high),
                        signed(loss.difference),
                        span(loss.low, loss.high),
                    ]
                )
        tally = []
        for model in a.models:
            better, total = a.groups_where_better(model, groups)
            tally.append(
                f"- {model}: below the closing line on both scores in {better} of {total} {noun}s"
            )
        out += [
            f"## {title}",
            "",
            f"The same comparison as above, made inside each {noun}: model score minus the "
            "closing line's, so below zero means the model did better. One "
            f"{noun} is a small sample and its interval is wide, so the signs across the "
            f"{noun}s say more than any single row. The list under the table counts the "
            f"{noun}s in which each model's average was below the closing line's on both "
            "scores. That counts signs and is not a test.",
            "",
            table(
                [
                    noun,
                    "matches",
                    "model",
                    "Brier",
                    "95% interval",
                    "log loss",
                    "95% interval",
                ],
                rows,
                left=(0, 2),
            ),
            "",
            *tally,
            "",
        ]
    return "\n".join(out).rstrip()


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


def points(x: float, places: int = 2) -> str:
    """A change in probability, as percentage points. A change too small to show has no sign."""
    if x != x:
        return "n/a"
    shown = f"{100.0 * x:+.{places}f}"
    return f"{0:.{places}f}" if float(shown) == 0.0 else shown


def thousandths(x: float, places: int = 2) -> str:
    """A difference in score as thousandths. One too small to show has no sign."""
    if x != x:
        return "n/a"
    shown = f"{1000.0 * x:+.{places}f}"
    return f"{0:.{places}f}" if float(shown) == 0.0 else shown


def share(x: float) -> str:
    """A return per unit staked as a signed percentage. One too small to show has no sign."""
    if x != x:
        return "n/a"
    shown = f"{100.0 * x:+.1f}"
    return "0.0%" if float(shown) == 0.0 else f"{shown}%"


def _clv_interval(low: float, high: float, shown) -> str:
    return "n/a" if low != low else f"{shown(low)} to {shown(high)}"


def _clv_section(a: Analysis) -> str:
    first = next(iter(a.clv.values()))[a.bt.margin_method]
    have, total = first.matches, first.scored
    move_rows, worth_rows = [], []
    for model in a.models:
        r: Clv = a.headline_clv(model)
        move_rows.append(
            [
                model,
                f"{r.bets:,}",
                " / ".join(f"{n:,}" for n in r.by_side),
                points(r.movement),
                points(r.movement_baseline),
                points(r.movement_excess),
                _clv_interval(r.movement_low, r.movement_high, points),
                r.verdict,
            ]
        )
        worth_rows.append(
            [
                model,
                share(r.value),
                share(r.value_baseline),
                share(r.value_excess),
                _clv_interval(r.value_low, r.value_high, share),
                r.value_verdict,
            ]
        )
    other = []
    for model in a.models:
        for method, r in a.clv[model].items():
            other.append(
                [
                    model,
                    method,
                    points(r.movement_excess),
                    _clv_interval(r.movement_low, r.movement_high, points),
                    share(r.value_excess),
                    _clv_interval(r.value_low, r.value_high, share),
                ]
            )
    return "\n".join(
        [
            "## Closing line value",
            "",
            "Profit over a few thousand bets is mostly luck, because it depends on who won. This "
            "section asks something that does not: did the market come round to the model's bets "
            "before the close? Each bet is chosen from the earlier price by the rule used above "
            f"(the largest edge in the match, if above {percent(a.threshold, 0)}), and is then "
            "judged against the closing price whatever the result was. The earlier price is the "
            "same bookmaker's price from the files' earlier columns, taken some time before the "
            "closing price; the files do not say exactly when. "
            f"It is present for {have:,} of the {total:,} scored matches, and only those are used "
            "here.",
            "",
            "A model that learns only from past results cannot see the odds, so how far it "
            "disagrees with the earlier price is not tied to the news that arrives before the "
            "close. If the market moves toward its bets by more than it moves toward other sides "
            "that started at similar probabilities, the model knew something the earlier price "
            "did not.",
            "",
            "### Did the market move toward the bets?",
            "",
            "Movement is the rise in the fair probability of the backed side from the earlier "
            f"price to the close, in percentage points, with the margin taken out of both prices "
            f"by the {a.bt.margin_method} method. Sides are home, draw and away.",
            "",
            table(
                [
                    "model",
                    "bets",
                    "sides",
                    "moved",
                    "similar sides",
                    "difference",
                    "95% interval",
                    "verdict",
                ],
                move_rows,
                left=[0, 2, 7],
            ),
            "",
            "### What the bets were worth at the earlier price",
            "",
            "Worth is the return per unit staked at the earlier odds, after "
            f"{percent(a.commission, 0)} commission on winnings, if the closing fair probability "
            "is the true one. It includes the margin in the earlier price, and so does the "
            "average for similar sides.",
            "",
            table(
                ["model", "worth", "similar sides", "difference", "95% interval", "verdict"],
                worth_rows,
                left=[0, 5],
            ),
            "",
            "Similar sides are every side of every match, bet or not, whose earlier probability "
            "was in the same band of ten points. A price from before the close carries noise "
            "that the close does not, so how far a side moves depends on where it started, "
            "whatever any model thinks, and a big disagreement tends to sit at an extreme price. "
            "A model that mostly backed such sides would collect that drift with no skill, so "
            "the difference from the average of similar sides is what counts, and the interval "
            "is for that difference. It comes from resampling whole weeks. A move counts only "
            f"if the whole interval is beyond {100 * MIN_MOVE:g} percentage points, and a "
            f"difference in worth only if it is beyond {100 * MIN_VALUE:g}% of the stake, "
            "because anything smaller is lost in the margin and the commission.",
            "",
            "This is a diagnostic and not a result. The earlier price is a quote in a file, not "
            "a price anyone was sure to get, and the closing price is only an estimate of the "
            "truth. A model can also move the market toward its bets and still lose money.",
            "",
            "<details><summary>Every margin method (exploratory)</summary>",
            "",
            table(
                [
                    "model",
                    "margin method",
                    "moved, difference",
                    "95% interval",
                    "worth, difference",
                    "95% interval",
                ],
                other,
                left=2,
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
    match_rows: bool = True,
    fingerprint: str | None = None,
    plan: dict | None = None,
) -> str:
    """The whole report for one analysis, as markdown.

    With `match_rows` false the report holds totals only: no date, team or price of any match.
    """
    images = images or {}
    margin = margin or a.bt.margin_method
    parts = ["# Face-Value: does the model beat the closing line?", ""]
    if command:
        parts += [f"Produced by `{command}`.", ""]
    parts += [_result_section(a), ""]
    if "skill" in images:
        parts += [f"![Model score minus closing line score]({images['skill']})", ""]
    parts += [_data_section(a, load, margin, fingerprint, plan, match_rows), ""]
    parts += [_scores_section(a), "", _against_section(a), ""]
    if a.by_season or a.by_league:
        parts += [_breakdown_section(a), ""]
    parts += [_margin_section(a), ""]
    parts += [_calibration_section(a.calibration), ""]
    if "reliability" in images:
        parts += [f"![Reliability]({images['reliability']})", ""]
    parts += [_profit_section(a), ""]
    if "profit" in images:
        parts += [f"![Running profit]({images['profit']})", ""]
    if a.clv:
        parts += [_clv_section(a), ""]
    if match_rows:
        parts += [_edges_section(a, edges_file), ""]
    parts += [LIMITS]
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
            *[f"- {analysis.headline(m)}" for m in analysis.models],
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


def _count(n: int, noun: str) -> str:
    return f"{n} {noun}" if n == 1 else f"{n} {noun}s"


def _and(parts: list[str]) -> str:
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def real_size_report(equal, power: list, settings: dict) -> str:
    """The report on the rule that decides, made at the size of the planned first real run.

    `equal` is the PoolResult for a forecaster and a market that are equally far from the truth,
    `power` is a list of them as the forecaster's error falls, and `settings` holds the sizes and
    whether they are the size of the planned run.
    """
    teams, seasons, draws = settings["teams"], settings["seasons"], settings["draws"]
    sets, power_sets = equal.replicates, power[0].replicates
    leagues = len(teams)
    planned = ", the size of the planned first run" if settings["planned"] else ""
    sizes = sorted(Counter(teams).items(), reverse=True)
    made_of = _and(
        [
            f"{_count(n, 'league')} of {size} teams" if i == 0 else f"{n} of {size}"
            for i, (size, n) in enumerate(sizes)
        ]
    )
    out = [
        "# Face-Value: does the rule that decides say the right thing at the size of the real run?",
        "",
        "Every number here comes from simulated leagues, where the right answer is known because "
        "it was set. They test the scorer at the size of the planned first real run. They say "
        "nothing about any real league or market.",
        "",
        f"A set is {_count(leagues, 'league')} played over the same {_count(seasons, 'season')}: "
        f"{made_of}, {equal.matches:,} matches in all{planned}. Team strengths drift, "
        "goals are drawn from a Poisson model, and the market is the true probability with noise "
        "in its logs, a 5% margin and odds rounded to two places. The forecaster is the true "
        "probability with noise of its own. Each interval resamples whole calendar weeks across "
        f"the leagues, with {draws:,} draws. The first check runs {sets} sets and the "
        f"second {power_sets}.",
        "",
        "The rule is the one the report uses. A forecaster beats the closing line only when the "
        "whole interval is below zero on both Brier score and log loss, and is worse only when "
        "it is above zero on both. If the two scores disagree the answer is mixed.",
        "",
        "## How often does it call a difference when there is none?",
        "",
        f"The forecaster and the market are both off by {equal.market_noise:.2f}, so they are "
        "equally good and the right answer is no difference.",
        "",
    ]
    rows = []
    for metric in HEADLINE:
        rows.append(
            [
                METRIC_TITLES[metric],
                *(percent(equal.share(v, metric), 1) for v in (BEATS, NEITHER, WORSE)),
                "n/a",
            ]
        )
    rows.append(
        [
            "Both scores, the rule that decides",
            *(percent(equal.share(v), 1) for v in (BEATS, NEITHER, WORSE, MIXED)),
        ]
    )
    low, high = wilson(equal.calls, sets)
    edge_low, edge_high = wilson(equal.overall[BEATS], sets)
    out += [
        table(
            ["score", "says beats", "says no difference", "says worse", "says mixed"],
            rows,
            left=1,
        ),
        "",
        "A 95% interval on one score should be wrong in about 5% of sets, half in each "
        "direction. The rule needs both scores to agree, so it should be wrong less often than "
        f"that. It called a difference in {equal.calls} of {sets} sets "
        f"({percent(equal.calls / sets, 1)}, 95% range {percent(low, 1)} to {percent(high, 1)}). "
        f"It said the forecaster beats the line, which is the call that would claim an edge, in "
        f"{equal.overall[BEATS]} ({percent(equal.overall[BEATS] / sets, 1)}, 95% range "
        f"{percent(edge_low, 1)} to {percent(edge_high, 1)}). Half the width of the Brier "
        f"interval averaged {1000.0 * equal.mean_half_width:.1f} thousandths here.",
        "",
        "## How big a gap can it find?",
        "",
    ]
    first, last = power[0], power[-1]
    small = 1000.0 * first.mean_half_width
    out += [
        f"The market is off by {first.market_noise:.2f} and the forecaster is off by less and "
        "less. The first row has no advantage at all, so its share is a false alarm rate. A "
        "lead is the forecaster's score below the market's, in thousandths, and a minus sign "
        "is a deficit. In these sets half the width of the Brier interval averaged "
        f"{small:.1f} thousandths, which is the size of gap a run of this size could see. A lead "
        "well under that is mostly missed, and a lead well over it is mostly found. The real "
        "run's own report states the figure for its sample.",
        "",
    ]
    rows = [
        [
            f"{c.candidate_noise:.3f}",
            thousandths(-c.mean_difference["brier"]),
            thousandths(-c.mean_difference["log loss"]),
            percent(c.share(BEATS, "brier"), 0),
            percent(c.share(BEATS, "log loss"), 0),
            percent(c.share(BEATS), 0),
            percent(c.share(MIXED), 0),
        ]
        for c in power
    ]
    out += [
        table(
            [
                "forecaster noise",
                "Brier lead",
                "log loss lead",
                "Brier says beats",
                "log loss says beats",
                "rule says beats",
                "rule says mixed",
            ],
            rows,
            left=0,
        ),
        "",
        f"In the last row the forecaster is off by {last.candidate_noise:.3f}, which is a Brier "
        f"lead of {thousandths(-last.mean_difference['brier'], 1)} thousandths. The rule finds "
        f"it in {percent(last.share(BEATS), 0)} of sets.",
        "",
        "## What this says about the real run",
        "",
        "These leagues are made up, and they are kinder than real ones in one way that matters. "
        "The forecaster's error and the market's are fresh for every match. A real model that "
        "rates a team wrongly keeps rating it wrongly for weeks, so its score differences are "
        "linked from one week to the next, and an interval that resamples single weeks does not "
        "allow for that. The false alarm rates here are what the scorer does when that link is "
        "absent. The same check with errors that last is in docs/results_lasting_errors.md, and "
        "it shows how much worse the real run could do. Nothing here says what any real model "
        "or market would show.",
        "",
        "It does fix how to read the real result. A gap smaller than the interval's half width "
        "could not be seen, so no difference means that and not that there is none. Needing both "
        "scores to agree keeps the false alarm rate down and costs some power, which is the "
        "mixed column.",
        "",
    ]
    return "\n".join(out)


def _lasts(persistence: float) -> str:
    """How long an error lasts, from the share of it that carries on to the next round."""
    if persistence >= 1.0:
        return "the whole run"
    weeks = 1.0 / (1.0 - persistence)
    if weeks < 1.5:
        return "new every week"
    return "the whole run" if weeks > 200 else f"about {weeks:.0f} weeks"


def _beats_and_calls(result, rule: str) -> str:
    calls = percent(result.calls(rule) / result.replicates, 1)
    return f"{percent(result.share(BEATS, rule), 1)} ({calls})"


def _team_interval_made(results: list) -> str:
    """How often the interval that links a team's matches could not be made."""
    every = [r for cell in results for r in cell]
    missing = sum(r.without_team_interval for r in every)
    judged = sum(r.replicates for r in every)
    if not missing:
        return (
            "The interval that links a team's matches could be made in all "
            f"{judged:,} judgements of a forecaster against the market."
        )
    worst = max(every, key=lambda r: r.without_team_interval)
    return (
        f"The interval that links a team's matches could not be made in {missing:,} of "
        f"{judged:,} judgements of a forecaster against the market, because its variance "
        "estimate was not above zero. In one cell it could not be made in "
        f"{worst.without_team_interval} of {worst.replicates} sets, for market errors of "
        f"{worst.size:.2f} that last {_lasts(worst.persistence)} and a forecaster's of "
        f"{worst.forecaster_size:.2f}. A set without it counts as no call by that interval, so "
        "it is never a false alarm for the rule that needs both, and it costs that rule some "
        "power."
    )


def lasting_errors_report(results: list, settings: dict) -> str:
    """The report on the rule that decides when a forecast error lasts from week to week.

    `results` has a list for each cell, the market's error and how long errors last, and in it a
    result for each forecaster, the first being as good as the market. `settings` holds the sizes
    and whether they are the size of the planned run.
    """
    teams, seasons, draws = settings["teams"], settings["seasons"], settings["draws"]
    first = results[0][0]
    sets = first.replicates
    sizes = sorted(Counter(teams).items(), reverse=True)
    made_of = _and(
        [
            f"{_count(n, 'league')} of {size} teams" if i == 0 else f"{n} of {size}"
            for i, (size, n) in enumerate(sizes)
        ]
    )
    planned = ", the size of the planned first run" if settings["planned"] else ""
    equal = [cell[0] for cell in results]
    (first_size, first_cost), *more = [
        (
            size,
            sum(r.excess for r in equal if r.size == size) / sum(r.size == size for r in equal),
        )
        for size in sorted({r.size for r in equal})
    ]
    costs = (
        f"On average, an error of {first_size:.2f} puts a forecast's Brier score "
        f"{1000.0 * first_cost:.1f} thousandths above the truth's"
        + "".join(f", and one of {size:.2f}, {1000.0 * cost:.1f} above" for size, cost in more)
        + "."
    )
    out = [
        "# Face-Value: does the rule that decides still hold when a forecast error lasts?",
        "",
        "Every number here comes from simulated leagues, where the right answer is known because "
        "it was set. They test the scorer at the size of the planned first real run. They say "
        "nothing about any real league or market.",
        "",
        f"A set is {_count(len(teams), 'league')} played over the same "
        f"{_count(seasons, 'season')}: {made_of}, {first.matches:,} matches in all{planned}. "
        "Team strengths drift and goals are drawn from a Poisson model. The market and the "
        "forecaster each read every team's attack and defence with an error of their own, made "
        "independently of the other's, and the error carries on from one round to the next. "
        "It is new every week, or it lasts for about ten weeks, or about fifty, or for the whole "
        "run. A forecaster that rates a team wrongly is then wrong about it in every match the "
        "team plays until the error fades, which is how a real model errs. The market's quote has "
        "a 5% margin and odds rounded to two places. Each check runs "
        f"{sets} sets, with {draws:,} bootstrap draws.",
        "",
        "Two intervals are compared. The first resamples whole calendar weeks across the leagues. "
        "It is the one the report's rule uses, and it allows for matches played together. It does "
        "not allow for a team's matches being linked from week to week. The second lets any two "
        "matches that share a team be linked, whenever they were played. The rule is the one the "
        "report uses: a forecaster beats the closing line only when the whole interval is below "
        "zero on both Brier score and log loss, and is worse only when it is above zero on both. "
        "Where both intervals are asked, a call counts only when the two make the same one.",
        "",
        "## How often do they call a difference when there is none?",
        "",
        "The forecaster and the market make errors of the same size that last equally long, so "
        "they are equally good and the right answer is no difference. A call is a false alarm. "
        "The size of an error is its spread in the log of a team's goal rate. "
        f"{costs} Spreads are in thousandths of Brier score. "
        "The real spread is how much the forecaster's score minus the "
        f"market's varies from set to set, over {sets} sets, and an interval that is right is "
        "about 1.96 times it in half width. What each interval implies is its half width over "
        "1.96, averaged over the sets. Each share is the share of sets in which the rule says "
        "beats, and the share that it called any difference, in either direction, is in "
        "brackets.",
        "",
    ]
    rows = [
        [
            f"{r.size:.2f}",
            _lasts(r.persistence),
            f"{1000.0 * r.spread:.2f}",
            f"{1000.0 * r.week_error:.2f}",
            "n/a" if r.team_error != r.team_error else f"{1000.0 * r.team_error:.2f}",
            _beats_and_calls(r, "week"),
            _beats_and_calls(r, "both"),
        ]
        for r in equal
    ]
    out += [
        table(
            [
                "error",
                "it lasts",
                "real spread",
                "week interval implies",
                "team interval implies",
                "week rule: beats (any call)",
                "both rules: beats (any call)",
            ],
            rows,
            left=2,
        ),
        "",
    ]
    worst = max(equal, key=lambda r: r.share(BEATS, "week"))
    widest = max(equal, key=lambda r: r.calls("week"))
    sure = max(equal, key=lambda r: r.share(BEATS, "both"))
    low, high = wilson(worst.week[BEATS], sets)
    out += [
        "A 95% interval on one score should be wrong in about 5% of sets, half in each "
        "direction, and the rule needs both scores to agree, so it should call a difference in "
        "fewer than 5% of sets and say beats in fewer than 2.5%. "
        f"The rule as it stands said beats in at most {worst.week[BEATS]} of {sets} sets "
        f"({percent(worst.share(BEATS, 'week'), 1)}, 95% range {percent(low, 1)} to "
        f"{percent(high, 1)}), for errors of {worst.size:.2f} that last "
        f"{_lasts(worst.persistence)}, and called a difference in at most {widest.calls('week')} "
        f"({percent(widest.calls('week') / sets, 1)}), for errors of {widest.size:.2f} that "
        f"last {_lasts(widest.persistence)}. Where both intervals have to make the call, the "
        f"largest share that said beats was {percent(sure.share(BEATS, 'both'), 1)}, for errors "
        f"of {sure.size:.2f} that last {_lasts(sure.persistence)}.",
        "",
        _team_interval_made(results),
        "",
        "## How big a gap can it find?",
        "",
    ]
    power = [cell for cell in results if len(cell) > 1]
    for size in sorted({cell[0].size for cell in power}):
        cells = sorted((c for c in power if c[0].size == size), key=lambda c: c[0].persistence)
        short, long = cells[0], cells[-1]
        mean_lead = [
            -sum(c[k].mean_difference["brier"] for c in cells) / len(cells)
            for k in range(len(short))
        ]
        market_cost = sum(c[0].market_excess for c in cells) / len(cells)
        out += [
            f"The market's error is {size:.2f}, which puts its Brier score about "
            f"{1000.0 * market_cost:.1f} thousandths above the truth's, and the forecaster's "
            "error falls. A lead is the forecaster's Brier score below the market's, in "
            "thousandths, averaged over every way an error can last, and a minus sign is a "
            "deficit. A forecaster with no error leads by the whole of the market's cost. The "
            "first row has no advantage at all, so its shares are false alarm rates. The shares "
            f"are those that say beats, where errors are {_lasts(short[0].persistence)} and "
            f"where they last {_lasts(long[0].persistence)}.",
            "",
        ]
        rows = [
            [
                f"{a.forecaster_size:.2f}",
                thousandths(lead),
                percent(a.share(BEATS, "week"), 0),
                percent(a.share(BEATS, "both"), 0),
                percent(b.share(BEATS, "week"), 0),
                percent(b.share(BEATS, "both"), 0),
            ]
            for lead, a, b in zip(mean_lead, short, long, strict=True)
        ]
        out += [
            table(
                [
                    "forecaster error",
                    "Brier lead",
                    f"{_lasts(short[0].persistence)}: week rule",
                    f"{_lasts(short[0].persistence)}: both rules",
                    f"{_lasts(long[0].persistence)}: week rule",
                    f"{_lasts(long[0].persistence)}: both rules",
                ],
                rows,
                left=0,
            ),
            "",
        ]
    out += [
        "## What this says about the real run",
        "",
        "These leagues are made up, and the errors in them are of one kind: a wrong reading of "
        "a team's strength that fades at a set rate. Real models and markets err in other ways "
        "as well, and nobody knows how long a real model's errors last. The checks show what "
        "the interval of whole weeks allows for and what it does not. They do not say what any "
        "real model or market would show.",
        "",
        "The interval that links a team's matches is a second look and not a replacement. It "
        "asks for many teams, and the planned run has about a hundred. Where it and the interval "
        "of whole weeks disagree, the run has not shown that the model beats the closing line.",
        "",
    ]
    return "\n".join(out)
