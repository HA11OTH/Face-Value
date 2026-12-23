"""Turn football-data.co.uk's season workbooks into the DIV_SSYY.csv files that a run reads.

The site also offers each season as one Excel workbook with a sheet for every division, named
like all-euro-data-2019-2020.xlsx, or .xls for the older seasons. Download them by hand, keep the
names the site gave them, and then:

    uv run scripts/workbook_to_csv.py path/to/all-euro-data-*.xls* --out data/raw

Only the leagues and seasons of the plan are written. Values are written as the workbook stores
them: nothing is rounded, filled in or corrected. Dates are written as dd/mm/yyyy and kick-off
times as HH:MM. A file that is already there is left alone, so a CSV downloaded from the site is
never replaced.
"""

# /// script
# requires-python = ">=3.11"
# dependencies = ["openpyxl>=3.1", "xlrd>=2.0"]
# ///

from __future__ import annotations

import argparse
import csv
import datetime as dt
import glob
import re
import tomllib
from collections.abc import Iterable
from pathlib import Path

PLAN = Path(__file__).resolve().parents[1] / "docs" / "analysis_plan.toml"


def season_code(path: Path) -> str:
    """The season in a workbook's name, as a file name writes it: 2019-2020 is "1920"."""
    found = re.findall(r"(?<!\d)(\d{4})-(\d{4})(?!\d)", path.name)
    if not found or int(found[-1][1]) != int(found[-1][0]) + 1:
        raise ValueError(f"{path.name}: no season like 2019-2020 in the name")
    first, second = found[-1]
    return first[2:] + second[2:]


def cell_text(value: object) -> str:
    """One cell as the text a CSV holds."""
    if value is None:
        return ""
    if isinstance(value, dt.datetime):
        if value.time() != dt.time():
            raise ValueError(f"a date cell that also holds a time of day: {value}")
        return value.strftime("%d/%m/%Y")
    if isinstance(value, dt.time):
        return value.strftime("%H:%M")
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def read_xlsx(path: Path, divisions: list[str]) -> dict[str, list[list]]:
    """The cells of each wanted sheet of an .xlsx workbook."""
    import openpyxl

    book = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        return {d: [list(row) for row in book[d].iter_rows(values_only=True)] for d in divisions}
    finally:
        book.close()


def read_xls(path: Path, divisions: list[str]) -> dict[str, list[list]]:
    """The cells of each wanted sheet of an older .xls workbook."""
    import xlrd

    book = xlrd.open_workbook(path)
    empty = (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK, xlrd.XL_CELL_ERROR)

    def value(cell):
        if cell.ctype in empty:
            return None
        if cell.ctype == xlrd.XL_CELL_DATE:  # a number: days, with the time as the fraction
            moment = xlrd.xldate_as_datetime(cell.value, book.datemode)
            return moment.time() if cell.value < 1 else moment
        return cell.value

    return {
        d: [[value(cell) for cell in row] for row in book.sheet_by_name(d).get_rows()]
        for d in divisions
    }


def write_csv(rows: list[list], path: Path) -> int:
    """Write one sheet, leaving out empty rows and unnamed columns at the end. Returns matches."""
    header = [cell_text(value) for value in rows[0]]
    while header and not header[-1]:
        header.pop()
    body = [[cell_text(value) for value in row[: len(header)]] for row in rows[1:]]
    body = [row for row in body if any(row)]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(body)
    return len(body)


def expand(patterns: Iterable[str]) -> list[Path]:
    """Arguments as paths. Windows shells pass `*` through, so it is expanded here."""
    out: list[Path] = []
    for pattern in patterns:
        found = sorted(glob.glob(pattern)) if "*" in pattern else []
        out.extend(Path(name) for name in found or [pattern])
    return out


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("workbooks", nargs="+", help="all-euro-data-YYYY-YYYY.xlsx or .xls")
    parser.add_argument("--out", type=Path, default=Path("data/raw"))
    parser.add_argument("--plan", type=Path, default=PLAN, help="which leagues and seasons")
    args = parser.parse_args(argv)

    plan = tomllib.loads(args.plan.read_text(encoding="utf-8"))
    args.out.mkdir(parents=True, exist_ok=True)
    for path in sorted(expand(args.workbooks), key=season_code):
        season = season_code(path)
        if season not in plan["seasons"]:
            print(f"{season}: not a season of the plan, nothing written")
            continue
        targets = {d: args.out / f"{d}_{season}.csv" for d in plan["leagues"]}
        for target in targets.values():
            if target.exists():
                print(f"{target.name}: already there, left alone")
        wanted = [d for d, target in targets.items() if not target.exists()]
        read = read_xls if path.suffix.lower() == ".xls" else read_xlsx
        for division, rows in read(path, wanted).items():
            matches = write_csv(rows, targets[division])
            print(f"{targets[division].name}: {matches} matches")


if __name__ == "__main__":
    main()
