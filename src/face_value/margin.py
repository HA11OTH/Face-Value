"""Turn bookmaker odds into probabilities by taking the bookmaker's margin out.

Quoted decimal odds `o` give inverse odds `1/o` that add up to more than one. The excess is the
overround, the bookmaker's margin. Three ways of removing it are here, because the choice
matters for how a market is scored:

* proportional: divide each inverse odd by their sum. Simple, and it spreads the margin evenly
  although bookmakers load more of it on long shots.
* power: raise the inverse odds to a power k so that they add up to one. Takes more off long
  shots than proportional does.
* Shin: model the margin as protection against insiders who know the result (Shin 1992,
  Strumbelj 2014) and solve for the insider share z. Also takes more off long shots, and is the
  usual choice for football closing prices.

All three return rows that add up to one. When the inverse odds add up to one or less there is no
margin to take out and they are only scaled to add up to one.
"""

from __future__ import annotations

import numpy as np
from scipy.optimize import brentq

METHODS = ("proportional", "power", "shin")


def implied(odds) -> np.ndarray:
    """Inverse odds, which add up to more than one when there is a margin."""
    return 1.0 / np.asarray(odds, dtype=float)


def overround(odds) -> np.ndarray:
    """The margin: how far the inverse odds add up past one (0.05 is five per cent)."""
    return implied(odds).sum(axis=-1) - 1.0


def proportional(odds) -> np.ndarray:
    pi = implied(odds)
    return pi / pi.sum(axis=-1, keepdims=True)


def _power_row(pi: np.ndarray) -> np.ndarray:
    total = pi.sum()
    if total <= 1.0 + 1e-12:
        return pi / total
    k = brentq(lambda k: float((pi**k).sum() - 1.0), 1.0, 200.0)
    return pi**k


def power(odds) -> np.ndarray:
    pi = np.atleast_2d(implied(odds))
    out = np.vstack([_power_row(row) for row in pi])
    return out[0] if np.ndim(odds) == 1 else out


def _shin_row(pi: np.ndarray) -> np.ndarray:
    total = pi.sum()
    if total <= 1.0 + 1e-12:
        return pi / total

    def excess(z: float) -> float:
        root = np.sqrt(z * z + 4.0 * (1.0 - z) * pi * pi / total)
        return float(((root - z) / (2.0 * (1.0 - z))).sum() - 1.0)

    z = brentq(excess, 0.0, 0.999)
    root = np.sqrt(z * z + 4.0 * (1.0 - z) * pi * pi / total)
    p = (root - z) / (2.0 * (1.0 - z))
    return p / p.sum()


def shin(odds) -> np.ndarray:
    pi = np.atleast_2d(implied(odds))
    out = np.vstack([_shin_row(row) for row in pi])
    return out[0] if np.ndim(odds) == 1 else out


def remove_margin(odds, method: str = "shin") -> np.ndarray:
    """Fair probabilities from odds, by `method` (one of METHODS)."""
    if method == "proportional":
        return proportional(odds)
    if method == "power":
        return power(odds)
    if method == "shin":
        return shin(odds)
    raise ValueError(f"unknown margin method {method!r}; choose from {', '.join(METHODS)}")
