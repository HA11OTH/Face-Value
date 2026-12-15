"""Reading match files. The rows are invented; they only copy the layout of the real files."""

import datetime as dt

import pytest

from face_value.data import AWAY, DRAW, HOME, Match, load_csv, load_many, parse_csv, parse_date

HEADER = (
    "Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,FTR,PSH,PSD,PSA,PSCH,PSCD,PSCA,"
    "AvgCH,AvgCD,AvgCA,B365CH,B365CD,B365CA"
)
ROWS = [
    "E0,12/08/23,15:00,Aldermoor,Brackley Town,2,1,H,2.10,3.40,3.60,2.05,3.50,3.70,,,,,,",
    "E0,19/08/2023,15:00,Cobham Rovers,Aldermoor,0,0,D,2.50,3.20,2.90,,,,2.60,3.25,2.80,,,",
    "E0,19/08/2023,17:30,Brackley Town,Dunmere,1,3,A,1.90,3.60,4.20,,,,,,,1.85,3.70,4.40",
    "E0,26/08/2023,15:00,Dunmere,Cobham Rovers,2,2,D,2.20,3.30,3.40,,,,,,,,,",
    "E0,26/08/2023,15:00,Aldermoor,Dunmere,1,0,H,0.95,3.30,3.40,0.95,3.30,3.40,,,,,,",
    "E0,02/09/2023,15:00,Aldermoor,Cobham Rovers,,,,2.10,3.40,3.60,2.05,3.50,3.70,,,,,,",
    "E0,not a date,15:00,Aldermoor,Cobham Rovers,1,1,D,2.10,3.40,3.60,2.05,3.50,3.70,,,,,,",
    ",,,,,,,,,,,,,,,,,,,",
]
TEXT = "\n".join([HEADER, *ROWS]) + "\n"


def test_a_row_is_read_with_its_teams_score_and_date():
    matches, report = parse_csv(TEXT)
    first = matches[0]
    assert first == Match(
        dt.date(2023, 8, 12), "Aldermoor", "Brackley Town", 2, 1, first.odds, "E0"
    )
    assert first.result == HOME
    assert (matches[1].result, matches[2].result) == (DRAW, AWAY)
    assert report.rows == 7 and report.kept == 5


def test_the_pinnacle_closing_price_comes_first():
    (first, *_), _ = parse_csv(TEXT)
    assert first.odds.as_tuple() == (2.05, 3.50, 3.70)
    assert first.odds.source == "Pinnacle closing" and first.odds.closing


def test_other_closing_prices_are_used_when_pinnacle_is_missing():
    matches, report = parse_csv(TEXT)
    assert matches[1].odds.source == "market average closing"
    assert matches[1].odds.as_tuple() == (2.60, 3.25, 2.80)
    assert matches[2].odds.source == "Bet365 closing"
    assert report.sources["Pinnacle closing"] == 1


def test_a_price_taken_before_closing_is_not_a_closing_price_unless_asked_for():
    matches, _ = parse_csv(TEXT)
    assert matches[3].odds is None
    matches, report = parse_csv(TEXT, include_earlier=True)
    assert matches[3].odds.source == "Pinnacle, taken before closing"
    assert not matches[3].odds.closing
    assert report.priced == 5 - 1  # the row with odds below 1 still has none


def test_odds_that_cannot_be_prices_are_dropped_but_the_match_is_kept():
    matches, _ = parse_csv(TEXT, include_earlier=True)
    assert matches[4].odds is None
    assert (matches[4].home, matches[4].result) == ("Aldermoor", HOME)


def test_rows_that_cannot_be_used_are_counted_and_named():
    _, report = parse_csv(TEXT)
    assert dict(report.skipped) == {
        "without a full-time score": 1,
        "with an unreadable date": 1,
    }
    assert "left out" in "\n".join(report.lines())


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("12/08/23", dt.date(2023, 8, 12)),
        ("12/08/2023", dt.date(2023, 8, 12)),
        ("14/08/93", dt.date(1993, 8, 14)),
        ("2023-08-12", dt.date(2023, 8, 12)),
        ("31/02/2023", None),
        ("", None),
        ("12-08", None),
    ],
)
def test_dates_are_read_day_first(text, expected):
    assert parse_date(text) == expected


def test_a_file_with_a_byte_order_mark_or_old_encoding_is_read(tmp_path):
    plain = tmp_path / "a.csv"
    plain.write_bytes(b"\xef\xbb\xbf" + TEXT.encode("utf-8"))
    old = tmp_path / "b.csv"
    old.write_bytes(TEXT.replace("Dunmere", "Dunm\xe9re").encode("latin-1"))
    assert len(load_csv(plain)[0]) == 5
    assert any("Dunm\xe9re" in (m.home, m.away) for m in load_csv(old)[0])


def test_old_column_names_for_the_score_are_understood():
    text = "Div,Date,HomeTeam,AwayTeam,HG,AG,Res\nE0,14/08/93,Aldermoor,Dunmere,3,1,H\n"
    (match,), _ = parse_csv(text)
    assert (match.home_goals, match.away_goals, match.date.year) == (3, 1, 1993)


def test_several_files_are_merged_in_date_order(tmp_path):
    later = tmp_path / "later.csv"
    earlier = tmp_path / "earlier.csv"
    later.write_text(HEADER + "\n" + ROWS[3] + "\n", encoding="utf-8")
    earlier.write_text(HEADER + "\n" + ROWS[0] + "\n", encoding="utf-8")
    matches, report = load_many([later, earlier])
    assert [m.date for m in matches] == [dt.date(2023, 8, 12), dt.date(2023, 8, 26)]
    assert report.files == 2 and report.kept == 2
