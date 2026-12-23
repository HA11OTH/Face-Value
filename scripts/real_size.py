"""How often is the rule that decides wrong, and how small a gap can it find, at the real size?

Makes many sets of simulated leagues of the size of the planned first real run (`REAL_LEAGUE_TEAMS`
and `REAL_SEASONS` in simulate.py), pooled by calendar week, where the right answer is known. In
some the forecaster and the market are equally far from the truth. In others the forecaster is
closer by a known amount. It counts how often the rule the report uses (the whole interval below
zero on both Brier score and log loss) says beats, worse or mixed.

    uv run python scripts/real_size.py --out docs/results_real_size.md --records /tmp/sets.json

The sets are made from their index and the seed alone, so the numbers do not depend on how many
workers share the job. `--records` keeps every set's result, and `--from-records` makes the
report again from them without running the simulation.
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

from face_value.report import real_size_report
from face_value.simulate import (
    REAL_LEAGUE_TEAMS,
    REAL_SEASONS,
    PoolReplicate,
    PoolResult,
    is_planned_size,
    pool_matches,
    pool_replicate,
    summarise_pool,
)

EQUAL_NOISE = 0.10  # forecaster and market both this far from the truth
POWER_MARKET_NOISE = 0.25
POWER_NOISES = (0.25, 0.245, 0.24, 0.23, 0.22, 0.21, 0.20, 0.15, 0.0)


def _one(job: tuple) -> list:
    index, market_noise, noises, draws, seed, teams, seasons = job
    return pool_replicate(index, market_noise, noises, draws, seed, teams, seasons)


def collect(
    market_noise: float,
    noises: tuple[float, ...],
    sets: int,
    draws: int,
    seed: int,
    teams: tuple[int, ...],
    seasons: int,
    workers: int,
    label: str,
) -> list[list[PoolReplicate]]:
    """The result of every set, in the order of the sets, for every forecaster noise."""
    jobs = [(i, market_noise, noises, draws, seed, teams, seasons) for i in range(sets)]
    started = time.time()
    records = []
    with ProcessPoolExecutor(max_workers=workers) as pool:
        found_in_order = pool.map(_one, jobs, chunksize=2) if workers > 1 else map(_one, jobs)
        for done, found in enumerate(found_in_order, start=1):
            records.append(found)
            if done % 25 == 0 or done == sets:
                spent = time.time() - started
                print(f"{label}: {done} of {sets} sets, {spent:.0f}s", flush=True)
    return records


def results_of(
    records: list[list[PoolReplicate]],
    market_noise: float,
    noises: tuple[float, ...],
    matches: int,
) -> list[PoolResult]:
    return [
        summarise_pool(noise, market_noise, [r[k] for r in records], matches)
        for k, noise in enumerate(noises)
    ]


def _dump(records: list[list[PoolReplicate]]) -> list[list[dict]]:
    return [[dataclasses.asdict(found) for found in one] for one in records]


def _load(raw: list[list[dict]]) -> list[list[PoolReplicate]]:
    return [
        [PoolReplicate(tuple(d["verdicts"]), tuple(d["differences"]), d["half_width"]) for d in one]
        for one in raw
    ]


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--equal-sets", type=int, default=600)
    parser.add_argument("--power-sets", type=int, default=300)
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
    parser.add_argument("--out", type=Path, default=Path("docs/results_real_size.md"))
    parser.add_argument("--records", type=Path, help="keep every set's result in this file")
    parser.add_argument("--from-records", type=Path, help="make the report from a kept file")
    args = parser.parse_args(argv)

    if args.from_records:
        kept = json.loads(args.from_records.read_text(encoding="utf-8"))
        teams, seasons, draws = tuple(kept["teams"]), kept["seasons"], kept["draws"]
        equal_records, power_records = _load(kept["equal"]), _load(kept["power"])
    else:
        teams, seasons, draws = tuple(args.teams), args.seasons, args.draws
        equal_records = collect(
            EQUAL_NOISE, (EQUAL_NOISE,), args.equal_sets, draws, args.seed, teams, seasons,
            args.workers, "equal skill",
        )  # fmt: skip
        power_records = collect(
            POWER_MARKET_NOISE, POWER_NOISES, args.power_sets, draws, args.seed, teams, seasons,
            args.workers, "power",
        )  # fmt: skip
        if args.records:
            kept = {
                "teams": list(teams),
                "seasons": seasons,
                "draws": draws,
                "seed": args.seed,
                "equal": _dump(equal_records),
                "power": _dump(power_records),
            }
            args.records.parent.mkdir(parents=True, exist_ok=True)
            args.records.write_text(json.dumps(kept), encoding="utf-8")

    matches = pool_matches(teams, seasons)
    equal = results_of(equal_records, EQUAL_NOISE, (EQUAL_NOISE,), matches)[0]
    power = results_of(power_records, POWER_MARKET_NOISE, POWER_NOISES, matches)
    settings = {
        "teams": teams,
        "seasons": seasons,
        "draws": draws,
        "planned": is_planned_size(teams, seasons),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    text = real_size_report(equal, power, settings)
    args.out.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {args.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
