"""How often does the scorer call a difference when there is none?

Runs many simulated leagues in which the forecaster and the market are equally far from the
truth, and counts how often the 95% interval leaves out zero. For an exact interval that would
be 5% of leagues, half in each direction.

    uv run python scripts/false_alarm.py --leagues 1000
"""

from __future__ import annotations

import argparse

from face_value.calibration import wilson
from face_value.scoring import BEATS, NEITHER, WORSE
from face_value.simulate import SCENARIOS, run_control


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--leagues", type=int, default=1000)
    parser.add_argument("--seasons", type=int, default=3)
    parser.add_argument("--draws", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=9)
    args = parser.parse_args()

    equal = SCENARIOS[0]
    result = run_control(equal, args.leagues, args.seasons, args.draws, args.seed)
    print(f"{args.leagues} leagues of {args.seasons} seasons, {equal.name.lower()}")
    print(f"{'score':<10} {'beats':>8} {'no diff':>8} {'worse':>8} {'false alarms':>14}  95% range")
    for metric, said in result.verdicts.items():
        n = args.leagues
        wrong = said[BEATS] + said[WORSE]
        low, high = wilson(wrong, n)
        print(
            f"{metric:<10} {said[BEATS] / n:>8.1%} {said[NEITHER] / n:>8.1%} "
            f"{said[WORSE] / n:>8.1%} {wrong / n:>14.1%}  {low:.1%} to {high:.1%}"
        )


if __name__ == "__main__":
    main()
