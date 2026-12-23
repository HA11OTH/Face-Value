"""The converter for the site's season workbooks, on workbooks made up here."""

import datetime as dt
import importlib.util
from pathlib import Path
from types import SimpleNamespace

import openpyxl
import pytest
import xlrd

from face_value.data import load_csv

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "workbook_to_csv.py"
LEAGUES = ("E0", "D1", "SP1", "I1", "F1")
HEADER = ["Div", "Date", "Time", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "FTR"]
HEADER += ["PSCH", "PSCD", "PSCA", None]  # a column with no name, as some sheets end with
FIRST = [dt.datetime(2019, 8, 9), dt.time(20, 0), "Alder", "Birch", 4, 1, "H", 1.15, 9.5, 19.0]
SECOND = [dt.datetime(2019, 8, 10), dt.time(12, 30), "Cedar", "Oak", 0, 0.0, "D", 2.0, 3.5, 3.75]


@pytest.fixture(scope="module")
def script():
    spec = importlib.util.spec_from_file_location("workbook_to_csv_script", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def workbook(path: Path) -> Path:
    book = openpyxl.Workbook()
    book.remove(book.active)
    for league in LEAGUES:
        sheet = book.create_sheet(league)
        sheet.append(HEADER)
        sheet.append([league, *FIRST, None])
        sheet.append([league, *SECOND, None])
        sheet.append([None] * len(HEADER))
    book.create_sheet("E1").append(HEADER)
    book.save(path)
    return path


def test_a_workbook_becomes_one_csv_per_league_that_the_loader_reads(script, tmp_path, capsys):
    workbook(tmp_path / "all-euro-data-2019-2020.xlsx")
    out = tmp_path / "raw"
    script.main([str(tmp_path / "all-euro-data-*.xlsx"), "--out", str(out)])
    assert sorted(p.name for p in out.iterdir()) == sorted(f"{d}_1920.csv" for d in LEAGUES)
    assert "SP1_1920.csv: 2 matches" in capsys.readouterr().out
    lines = (out / "I1_1920.csv").read_text(encoding="utf-8").splitlines()
    assert lines == [
        "Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,FTR,PSCH,PSCD,PSCA",
        "I1,09/08/2019,20:00,Alder,Birch,4,1,H,1.15,9.5,19",
        "I1,10/08/2019,12:30,Cedar,Oak,0,0,D,2,3.5,3.75",
    ]
    matches, report = load_csv(out / "I1_1920.csv")
    assert report.kept == report.priced == 2
    assert matches[0].date == dt.date(2019, 8, 9)
    assert matches[0].odds.as_tuple() == (1.15, 9.5, 19.0)


def test_a_file_that_is_already_there_is_left_alone(script, tmp_path, capsys):
    out = tmp_path / "raw"
    out.mkdir()
    (out / "E0_1920.csv").write_text("downloaded from the site\n")
    script.main([str(workbook(tmp_path / "all-euro-data-2019-2020.xlsx")), "--out", str(out)])
    assert (out / "E0_1920.csv").read_text() == "downloaded from the site\n"
    assert "E0_1920.csv: already there, left alone" in capsys.readouterr().out
    assert len(list(out.iterdir())) == 5


def test_a_season_that_is_not_in_the_plan_is_not_written(script, tmp_path, capsys):
    out = tmp_path / "raw"
    script.main([str(workbook(tmp_path / "all-euro-data-2015-2016.xlsx")), "--out", str(out)])
    assert list(out.iterdir()) == []
    assert "1516: not a season of the plan" in capsys.readouterr().out


def test_the_season_comes_from_the_name_the_site_gave(script):
    assert script.season_code(Path("a1b2-all-euro-data-2019-2020.xlsx")) == "1920"
    assert script.season_code(Path("all-euro-data-1999-2000.xls")) == "9900"
    for name in ("all-euro-data.xlsx", "all-euro-data-2019-2021.xlsx"):
        with pytest.raises(ValueError, match="no season"):
            script.season_code(Path(name))


def test_a_date_that_also_holds_a_time_is_refused_and_not_cut(script):
    with pytest.raises(ValueError, match="time of day"):
        script.cell_text(dt.datetime(2019, 8, 9, 20, 0))


def test_the_older_xls_layout_is_read_the_same_way(script, tmp_path, monkeypatch):
    def cell(kind, value):
        return SimpleNamespace(ctype=kind, value=value)

    text = lambda value: cell(xlrd.XL_CELL_TEXT, value)  # noqa: E731
    number = lambda value: cell(xlrd.XL_CELL_NUMBER, value)  # noqa: E731
    header = [text(name) for name in ("Div", "Date", "Time", "HomeTeam", "FTHG", "PSCH")]
    row = [
        text("E0"),
        cell(xlrd.XL_CELL_DATE, 43686.0),  # 9 August 2019
        cell(xlrd.XL_CELL_DATE, 0.8333333333333334),  # 20:00
        text("Alder"),
        number(4.0),
        cell(xlrd.XL_CELL_ERROR, 42),
    ]
    sheet = SimpleNamespace(get_rows=lambda: [header, row])
    book = SimpleNamespace(datemode=0, sheet_by_name=lambda name: sheet)
    monkeypatch.setattr(xlrd, "open_workbook", lambda path: book)
    out = tmp_path / "raw"
    script.main([str(tmp_path / "all-euro-data-2016-2017.xls"), "--out", str(out)])
    assert (out / "E0_1617.csv").read_text(encoding="utf-8").splitlines() == [
        "Div,Date,Time,HomeTeam,FTHG,PSCH",
        "E0,09/08/2019,20:00,Alder,4,",
    ]
