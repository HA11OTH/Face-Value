"""The pictures: whether a model beats the closing line, how well calibrated it is, and profit.

One palette throughout. Each model keeps its own colour wherever it appears, the closing line is
always drawn in neutral grey, and a dashed grey line marks the thing a mark is measured against.
The three colours are the first three of a set checked to stay apart for colour-blind readers; the
numbers behind every picture are in the markdown report beside it, so nothing is carried by colour
alone.
"""

from __future__ import annotations

import math
from itertools import pairwise
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import datetime as dt

import matplotlib.pyplot as plt
import numpy as np

from .calibration import Reliability
from .scoring import BEATS, METRICS, NEITHER, WORSE, Comparison

SURFACE = "#ffffff"
INK = "#191919"
INK_2 = "#666666"
GRID = "#e7e7e7"
AXIS = "#c2c2c2"
MARKET = INK_2
COLOURS = {"base rate": "#257de0", "elo": "#f47230", "poisson": "#00b894"}
FIRST = "#257de0"
DASH = (0, (6, 4))

METRIC_NAMES = {"brier": "Brier score", "log loss": "log loss", "rps": "ranked probability score"}
SHORT = {BEATS: "better", WORSE: "worse", NEITHER: "no difference"}

RC = {
    "figure.facecolor": SURFACE,
    "axes.facecolor": SURFACE,
    "savefig.facecolor": SURFACE,
    "axes.edgecolor": AXIS,
    "axes.linewidth": 0.8,
    "axes.labelcolor": INK_2,
    "axes.titlecolor": INK,
    "axes.unicode_minus": False,
    "axes.titlesize": 10,
    "axes.titleweight": "bold",
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "axes.axisbelow": True,
    "grid.color": GRID,
    "grid.linewidth": 0.8,
    "xtick.color": INK_2,
    "ytick.color": INK_2,
    "xtick.major.size": 0,
    "ytick.major.size": 0,
    "text.color": INK,
    "font.size": 9,
    "figure.dpi": 100,
    "savefig.dpi": 160,
}


def colour_for(name: str) -> str:
    """A model's colour, the same in every picture, and grey for the market."""
    if name in COLOURS:
        return COLOURS[name]
    return MARKET


def _signed(x: float, places: int = 4) -> str:
    return f"{x:+.{places}f}"


def _save(fig, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path)
    plt.close(fig)


def skill_plot(comparisons: list[Comparison], path: Path, title: str) -> None:
    """Each model's score minus the closing line's, with a 95% interval, one panel per score."""
    models = list(dict.fromkeys(c.model for c in comparisons))
    metrics = [m for m in METRICS if any(c.metric == m for c in comparisons)]
    found = {(c.model, c.metric): c for c in comparisons}
    with plt.rc_context(RC):
        fig, axes = plt.subplots(
            1,
            len(metrics),
            figsize=(3.1 * len(metrics) + 1.0, 1.35 + 0.52 * len(models)),
            sharey=True,
            squeeze=False,
        )
        for ax, metric in zip(axes[0], metrics, strict=True):
            rows = [found[m, metric] for m in models if (m, metric) in found]
            reach = max((max(abs(c.low), abs(c.high)) for c in rows), default=0.0) * 1.45
            reach = reach or 1e-3
            ax.set_xlim(-reach, reach)
            ax.set_ylim(len(models) - 0.45, -1.0)
            ax.axvline(0.0, color=INK_2, lw=0.9, ls=DASH, zorder=1)
            ax.text(
                0.0,
                -0.8,
                "closing line",
                ha="center",
                va="bottom",
                fontsize=8,
                color=INK_2,
                bbox={"facecolor": SURFACE, "edgecolor": "none", "pad": 1.5},
                zorder=2,
            )
            for y, model in enumerate(models):
                c = found.get((model, metric))
                if c is None:
                    continue
                colour = colour_for(model)
                ax.plot(
                    [c.low, c.high], [y, y], color=colour, lw=1.8, solid_capstyle="round", zorder=2
                )
                ax.plot(
                    c.difference,
                    y,
                    "o",
                    ms=7,
                    mfc=colour,
                    mec=SURFACE,
                    mew=1.5,
                    zorder=3,
                )
                ax.text(
                    c.difference,
                    y - 0.3,
                    f"{_signed(c.difference)}, {SHORT[c.verdict]}",
                    ha="center",
                    va="bottom",
                    fontsize=7.5,
                    color=INK_2,
                )
            ax.set_title(METRIC_NAMES[metric], loc="left")
            ax.set_xlabel("model minus closing line (below zero is better)", fontsize=8)
            ax.set_yticks(range(len(models)), models)
            ax.grid(axis="y", visible=False)
            ax.tick_params(axis="x", labelsize=8)
        fig.suptitle(title, x=0.01, ha="left", fontsize=10, color=INK)
        fig.tight_layout(rect=(0, 0, 1, 0.94))
        _save(fig, path)


def reliability_plot(tables: list[Reliability], path: Path, title: str) -> None:
    """Forecast against frequency, in bins of equal size, with 95% intervals."""
    highest = max((max(b.high, b.forecast) for t in tables for b in t.bins), default=1.0)
    reach = min(1.0, math.ceil(highest * 10) / 10)
    cols = 2 if len(tables) > 1 else 1
    rows = math.ceil(len(tables) / cols)
    with plt.rc_context(RC):
        fig, axes = plt.subplots(
            rows, cols, figsize=(3.7 * cols + 0.5, 3.55 * rows + 0.6), squeeze=False
        )
        for ax, table in zip(axes.flat, tables, strict=False):
            colour = colour_for(table.name)
            ax.plot([0, reach], [0, reach], color=INK_2, lw=0.9, ls=DASH, zorder=1)
            for b in table.bins:
                ax.plot(
                    [b.forecast, b.forecast],
                    [b.low, b.high],
                    color=colour,
                    lw=1.5,
                    solid_capstyle="round",
                    zorder=2,
                )
            ax.plot(
                [b.forecast for b in table.bins],
                [b.frequency for b in table.bins],
                "o",
                ms=6,
                mfc=colour,
                mec=SURFACE,
                mew=1.5,
                zorder=3,
            )
            ax.set_xlim(0, reach)
            ax.set_ylim(0, reach)
            ax.set_aspect("equal")
            ax.set_title(f"{table.name}, calibration error {table.error:.3f}", loc="left")
        for ax in list(axes.flat)[len(tables) :]:
            ax.set_visible(False)
        first = axes.flat[0]
        first.text(
            reach * 0.98,
            reach * 0.90,
            "perfect",
            ha="right",
            va="top",
            fontsize=8,
            color=INK_2,
            rotation=0,
        )
        fig.supxlabel("forecast probability", fontsize=9, color=INK_2)
        fig.supylabel("how often it happened", fontsize=9, color=INK_2)
        fig.suptitle(title, x=0.01, ha="left", fontsize=10, color=INK)
        fig.tight_layout(rect=(0.02, 0.02, 1, 0.95))
        _save(fig, path)


def profit_plot(
    paths: dict[str, tuple[list[dt.date], np.ndarray]], path: Path, title: str, ylabel: str
) -> None:
    """Running profit from backing every flagged edge with one unit, after commission."""
    with plt.rc_context(RC):
        fig, ax = plt.subplots(figsize=(7.4, 3.9))
        ax.axhline(0.0, color=AXIS, lw=1.0, zorder=1)
        ends = []
        for model, (dates, running) in paths.items():
            if not len(dates):
                continue
            colour = colour_for(model)
            ax.plot(
                dates, running, color=colour, lw=1.6, solid_capstyle="round", zorder=2, label=model
            )
            ax.plot(dates[-1], running[-1], "o", ms=6, mfc=colour, mec=SURFACE, mew=1.5, zorder=3)
            ends.append((model, dates[-1], float(running[-1])))
        if len(ends) > 1:
            ax.legend(frameon=False, loc="upper left", fontsize=8, labelcolor=INK_2)
        span = ax.get_ylim()[1] - ax.get_ylim()[0]
        values = sorted(v for _, _, v in ends)
        apart = all(b - a > 0.07 * span for a, b in pairwise(values))
        if apart:
            for _, date, value in ends:
                ax.annotate(
                    f"{value:+.1f}",
                    (date, value),
                    xytext=(6, 0),
                    textcoords="offset points",
                    va="center",
                    fontsize=8,
                    color=INK_2,
                )
        ax.set_ylabel(ylabel, fontsize=8.5)
        ax.set_title(title, loc="left")
        ax.margins(x=0.06)
        fig.autofmt_xdate(rotation=0, ha="center")
        fig.tight_layout()
        _save(fig, path)


def power_plot(
    gaps: list[float], shares: list[float], false_alarm: float, path: Path, title: str
) -> None:
    """How often the scorer says "beats the closing line" as the forecaster really gets better."""
    with plt.rc_context(RC):
        fig, ax = plt.subplots(figsize=(7.0, 3.8))
        x = [1000.0 * g for g in gaps]
        y = [100.0 * s for s in shares]
        ax.axhline(100.0 * false_alarm, color=INK_2, lw=0.9, ls=DASH, zorder=1)
        ax.text(
            max(x),
            100.0 * false_alarm + 2.0,
            f"{100.0 * false_alarm:.1f}%: false alarms expected by chance",
            ha="right",
            va="bottom",
            fontsize=8,
            color=INK_2,
        )
        ax.plot(
            x,
            y,
            color=FIRST,
            lw=1.6,
            solid_capstyle="round",
            zorder=2,
            marker="o",
            ms=6,
            mfc=FIRST,
            mec=SURFACE,
            mew=1.5,
        )
        for xi, yi in ((x[0], y[0]), (x[-1], y[-1])):
            ax.annotate(
                f"{yi:.0f}%",
                (xi, yi),
                xytext=(0, 9),
                textcoords="offset points",
                ha="center",
                fontsize=8,
                color=INK_2,
            )
        ax.set_ylim(0, 105)
        ax.set_xlabel("how much better the forecaster really is (Brier score, thousandths)")
        ax.set_ylabel("leagues where the scorer says it beats\nthe closing line (%)", fontsize=8.5)
        ax.set_title(title, loc="left")
        fig.tight_layout()
        _save(fig, path)
