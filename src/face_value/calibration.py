"""Do forecast probabilities match how often things happened?

Every match gives three forecasts, one for each outcome, and each either happened or did not.
The forecasts are pooled and cut into bins with the same number in each, so every bin has enough
in it to say something. In each bin the average forecast is set against the share that happened,
with a Wilson 95% interval on that share. A calibrated forecaster sits on the diagonal.

The expected calibration error is the gap between the two, averaged over bins and weighted by
how many forecasts each holds. It is a summary of the picture and not a score: a forecast can be
well calibrated and useless (always the base rates), so it is read beside Brier score and log
loss, never in place of them.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

Z95 = 1.959963984540054


@dataclass(frozen=True)
class Bin:
    count: int  # forecasts in the bin
    forecast: float  # their average
    frequency: float  # the share that happened
    low: float  # Wilson 95% interval on that share
    high: float


@dataclass(frozen=True)
class Reliability:
    name: str
    bins: list[Bin]
    error: float  # expected calibration error

    @property
    def n(self) -> int:
        return sum(b.count for b in self.bins)


def wilson(hits: float, trials: int, z: float = Z95) -> tuple[float, float]:
    """The Wilson score interval for a share, which stays inside 0 and 1."""
    if trials <= 0:
        return float("nan"), float("nan")
    share = hits / trials
    scale = 1.0 + z * z / trials
    centre = (share + z * z / (2 * trials)) / scale
    half = z * np.sqrt(share * (1.0 - share) / trials + z * z / (4 * trials * trials)) / scale
    return float(max(centre - half, 0.0)), float(min(centre + half, 1.0))


def reliability(name: str, p: np.ndarray, y: np.ndarray, bins: int = 10) -> Reliability:
    """Pool the three forecasts of every match, cut them into equal-count bins and compare."""
    forecasts = np.asarray(p, dtype=float).ravel()
    happened = np.zeros_like(p, dtype=float)
    happened[np.arange(len(y)), y] = 1.0
    happened = happened.ravel()
    order = np.argsort(forecasts, kind="stable")
    out = []
    for part in np.array_split(order, bins):
        if not len(part):
            continue
        hits = float(happened[part].sum())
        low, high = wilson(hits, len(part))
        out.append(Bin(len(part), float(forecasts[part].mean()), hits / len(part), low, high))
    total = sum(b.count for b in out)
    error = sum(b.count * abs(b.frequency - b.forecast) for b in out) / total
    return Reliability(name, out, float(error))
