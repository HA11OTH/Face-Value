"""Does the rule that decides still hold when a forecast error lasts from week to week?

Makes many sets of simulated leagues of the size of the planned first real run, pooled by
calendar week, in which the market and the forecaster both read every team's strength wrongly,
and keep reading it wrongly for a while. The forecaster is as good as the market, so the right
answer is no difference, and a call is a false alarm. For each way an error can last it counts
how often the rule the report uses says beats, worse or mixed with the interval of whole weeks,
with the interval that links a team's matches, and where both make the same call.

    uv run python scripts/lasting_errors.py --out docs/results_lasting_errors.md \
        --records /tmp/l.json

The sets are made from their index and the seed alone, so the numbers do not depend on how many
workers share the job, or on whether the sets are run in one go or in parts. `--records` keeps
every set's result, `--first` starts at a later set so that a long job can be run in parts, and
`--from-records` makes the report from one kept file, or from several that follow on from each
other, without running the simulation.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from face_value.report import lasting_errors_report
from face_value.simulate import (
    REAL_LEAGUE_TEAMS,
    REAL_SEASONS,
    LastingCell,
    LastingReplicate,
    LastingResult,
    is_planned_size,
    lasting_replicate,
    pool_matches,
    summarise_lasting,
)

SIZES = (0.05, 0.12)  # the market's error: about 2 and about 10 thousandths of Brier score
PERSISTENCE = (0.0, 0.9, 0.98, 0.998)  # the share of an error that carries on to the next round
POWER_SIZES = (0.12, 0.11, 0.10, 0.09, 0.08, 0.06, 0.0)  # the forecaster's error, as it falls


def the_cells() -> list[LastingCell]:
    """Equal skill at the small size. At the large size the forecaster's error falls as well."""
    return [
        (size, persistence, (size,) if size == SIZES[0] else POWER_SIZES)
        for size in SIZES
        for persistence in PERSISTENCE
    ]


def _one(job: tuple) -> list[list[LastingReplicate]]:
    index, cells, draws, seed, teams, seasons = job
    return lasting_replicate(index, cells, draws, seed, teams, seasons)


def collect(
    cells: list[LastingCell],
    sets: int,
    draws: int,
    seed: int,
    teams: tuple[int, ...],
    seasons: int,
    workers: int,
    first: int = 0,
) -> list[list[list[LastingReplicate]]]:
    """The result of every set, in the order of the sets, for every cell and forecaster.

    The sets are numbered from `first`, and a set's result does not depend on the others.
    """
    jobs = [(i, cells, draws, seed, teams, seasons) for i in range(first, first + sets)]
    started = time.time()
    records = []
    with ProcessPoolExecutor(max_workers=workers) as pool:
        found_in_order = pool.map(_one, jobs, chunksize=2) if workers > 1 else map(_one, jobs)
        for done, found in enumerate(found_in_order, start=1):
            records.append(found)
            if done % 10 == 0 or done == sets:
                print(f"{done} of {sets} sets, {time.time() - started:.0f}s", flush=True)
    return records


def results_of(
    records: list[list[list[LastingReplicate]]], cells: list[LastingCell], matches: int
) -> list[list[LastingResult]]:
    """For each cell, a result for each of its forecasters."""
    return [
        [
            summarise_lasting(size, persistence, noise, [r[c][k] for r in records], matches)
            for k, noise in enumerate(noises)
        ]
        for c, (size, persistence, noises) in enumerate(cells)
    ]


def _dump(records: list[list[list[LastingReplicate]]]) -> list:
    return [[[dataclasses.asdict(f) for f in cell] for cell in one] for one in records]


def _load(raw: list) -> list[list[list[LastingReplicate]]]:
    return [
        [
            [
                LastingReplicate(
                    tuple(d["verdicts"]),
                    tuple(d["team_verdicts"]),
                    tuple(d["differences"]),
                    d["half_width"],
                    d["team_half_width"],
                    d["market_excess"],
                    d["excess"],
                )
                for d in cell
            ]
            for cell in one
        ]
        for one in raw
    ]


def _joined(parts: list[dict]) -> tuple[tuple[int, ...], int, int]:
    """The size of the sets in kept files that were run as one job, after checking that they were.

    They must have been made in the same way, and each must start where the one before it ended,
    so that no set is counted twice and none is missing.
    """
    head = parts[0]
    for part in parts:
        for key in ("teams", "seasons", "draws", "seed"):
            if part[key] != head[key]:
                raise SystemExit(f"the kept files were not made with the same {key}")
    ends = [part["first"] + len(part["records"]) for part in parts]
    starts = [part["first"] for part in parts]
    if starts[1:] != ends[:-1]:
        raise SystemExit("the kept files do not follow on from each other, set for set")
    return tuple(head["teams"]), head["seasons"], head["draws"]


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--sets", type=int, default=600)
    parser.add_argument("--first", type=int, default=0, help="number of the first set to run")
    parser.add_argument("--draws", type=int, default=10_000)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--workers", type=int, default=os.cpu_count() or 1)
    parser.add_argument("--seasons", type=int, default=REAL_SEASONS)
    parser.add_argument(
        "--teams",
        type=int,
        nargs="+",
        default=list(REAL_LEAGUE_TEAMS),
        help="teams in each simulated league, one number per league",
    )
    parser.add_argument("--out", type=Path, default=Path("docs/results_lasting_errors.md"))
    parser.add_argument("--records", type=Path, help="keep every set's result in this file")
    parser.add_argument(
        "--from-records",
        type=Path,
        nargs="+",
        help="make the report from a kept file, or from several that follow on from each other",
    )
    args = parser.parse_args(argv)

    cells = the_cells()
    if args.from_records:
        kept_parts = [json.loads(path.read_text(encoding="utf-8")) for path in args.from_records]
        teams, seasons, draws = _joined(kept_parts)
        records = [one for part in kept_parts for one in _load(part["records"])]
    else:
        teams, seasons, draws = tuple(args.teams), args.seasons, args.draws
        records = collect(
            cells, args.sets, draws, args.seed, teams, seasons, args.workers, args.first
        )
        if args.records:
            kept = {
                "teams": list(teams),
                "seasons": seasons,
                "draws": draws,
                "seed": args.seed,
                "first": args.first,
                "records": _dump(records),
            }
            args.records.parent.mkdir(parents=True, exist_ok=True)
            args.records.write_text(json.dumps(kept), encoding="utf-8")

    results = results_of(records, cells, pool_matches(teams, seasons))
    settings = {
        "teams": teams,
        "seasons": seasons,
        "draws": draws,
        "planned": is_planned_size(teams, seasons),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    text = lasting_errors_report(results, settings)
    args.out.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {args.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
