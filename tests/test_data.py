"""Reading match files. The rows are invented; they only copy the layout of the real files."""

import datetime as dt

import pytest

from face_value.data import (
    AWAY,
    DRAW,
    HOME,
    PINNACLE_STALE_FROM,
    LoadReport,
    Match,
    load_csv,
    load_many,
    parse_csv,
    parse_date,
    parse_file_name,
    result_mismatches,
    stale_line,
)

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
        dt.date(2023, 8, 12),
        "Aldermoor",
        "Brackley Town",
        2,
        1,
        first.odds,
        "E0",
        earlier=first.earlier,
    )
    assert first.result == HOME
    assert (matches[1].result, matches[2].result) == (DRAW, AWAY)
    assert report.rows == 7 and report.kept == 5


def test_the_earlier_price_is_kept_beside_the_closing_price_of_the_same_bookmaker():
    matches, report = parse_csv(TEXT)
    early = matches[0].earlier
    assert early.as_tuple() == (2.10, 3.40, 3.60)
    assert early.source == "Pinnacle, taken before closing" and not early.closing
    assert matches[0].odds.closing
    assert [m.earlier for m in matches[1:]] == [None, None, None, None]
    assert report.earlier == 1
    assert "1 of those also have the same source's earlier price" in report.lines()


def test_an_earlier_price_is_never_taken_from_another_bookmaker_or_set_beside_an_earlier_price():
    # the second row's closing price is the market average, whose own earlier columns are absent,
    # and Pinnacle's earlier price is on the row, but it is another bookmaker's
    matches, _ = parse_csv(TEXT, price_source="best")
    assert matches[1].odds.source == "market average closing" and matches[1].earlier is None
    assert matches[0].earlier.source == "Pinnacle, taken before closing"
    # a price that is itself an earlier price has nothing earlier to be compared with
    matches, _ = parse_csv(TEXT, include_earlier=True)
    assert not matches[3].odds.closing and matches[3].earlier is None


def test_each_bookmakers_own_earlier_columns_pair_with_its_own_closing_columns():
    text = (
        "Div,Date,HomeTeam,AwayTeam,FTHG,FTAG,AvgH,AvgD,AvgA,AvgCH,AvgCD,AvgCA,B365H,B365D,B365A,"
        "B365CH,B365CD,B365CA\n"
        "E0,12/08/23,Aldermoor,Brackley Town,2,1,2.2,3.3,3.5,2.1,3.4,3.7,2.3,3.2,3.4,2.15,3.3,3.6\n"
    )
    (average,), _ = parse_csv(text, price_source="average")
    assert average.odds.as_tuple() == (2.1, 3.4, 3.7)
    assert average.earlier.as_tuple() == (2.2, 3.3, 3.5)
    assert average.earlier.source == "market average, taken before closing"
    (bet365,), _ = parse_csv(text, price_source="bet365")
    assert bet365.earlier.as_tuple() == (2.3, 3.2, 3.4)
    (pinnacle,), report = parse_csv(text)
    assert pinnacle.odds is None and pinnacle.earlier is None and report.earlier == 0


def test_the_pinnacle_closing_price_comes_first():
    (first, *_), _ = parse_csv(TEXT)
    assert first.odds.as_tuple() == (2.05, 3.50, 3.70)
    assert first.odds.source == "Pinnacle closing" and first.odds.closing


def test_other_closing_prices_are_used_when_pinnacle_is_missing_and_best_is_asked_for():
    matches, report = parse_csv(TEXT, price_source="best")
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


def test_a_file_with_every_usual_quirk_at_once_reads_the_same_as_a_clean_one(tmp_path):
    # a byte order mark, Windows line ends, two digit years, a trailing comma on every line and
    # blank rows at the end: what a file saved on another system can look like
    quirky = [HEADER + ",", *(row + ",," for row in ROWS), "," * 21, "," * 21]
    text = "\r\n".join(quirky).replace("/2023,", "/23,") + "\r\n"
    (tmp_path / "messy").mkdir()
    (tmp_path / "clean").mkdir()
    messy = tmp_path / "messy" / "E0_2324.csv"
    messy.write_bytes(b"\xef\xbb\xbf" + text.encode("utf-8"))
    clean = tmp_path / "clean" / "E0_2324.csv"
    clean.write_text(TEXT)
    messy_matches, messy_report = load_csv(messy)
    clean_matches, clean_report = load_csv(clean)
    assert messy_matches == clean_matches and len(clean_matches) == 5
    assert (messy_report.rows, messy_report.kept, messy_report.priced) == (
        clean_report.rows,
        clean_report.kept,
        clean_report.priced,
    )
    assert messy_report.skipped == clean_report.skipped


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


def test_a_date_with_text_where_a_number_should_be_is_unreadable_and_is_not_a_crash():
    assert parse_date("aa/bb/cc") is None
    assert parse_date("12/08") is None
    assert parse_date("31/02/2023") is None


def test_a_score_that_is_not_a_number_is_a_skipped_row_and_not_a_crash():
    text = "Div,Date,HomeTeam,AwayTeam,FTHG,FTAG\nE0,12/08/23,A,B,x,1\nE0,12/08/23,A,C,2,-1\n"
    matches, report = parse_csv(text)
    assert matches == [] and report.skipped["without a full-time score"] == 2


def test_a_row_without_both_team_names_is_counted_and_left_out():
    text = "Div,Date,HomeTeam,AwayTeam,FTHG,FTAG\nE0,12/08/23,,B,1,0\nE0,12/08/23,A,,1,0\n"
    matches, report = parse_csv(text)
    assert matches == [] and report.skipped["without both team names"] == 2
    assert "left out: 2 without both team names" in "\n".join(report.lines())


def test_one_source_is_used_by_default_and_a_row_without_it_has_no_price():
    matches, report = parse_csv(TEXT)
    assert [m.odds.source if m.odds else None for m in matches] == [
        "Pinnacle closing",
        None,
        None,
        None,
        None,
    ]
    assert report.priced == 1 and report.sources == {"Pinnacle closing": 1}


def test_each_named_source_reads_its_own_columns_and_ignores_the_others():
    average, _ = parse_csv(TEXT, price_source="average")
    assert [m.odds.as_tuple() if m.odds else None for m in average] == [
        None,
        (2.60, 3.25, 2.80),
        None,
        None,
        None,
    ]
    bet365, _ = parse_csv(TEXT, price_source="bet365")
    assert [bool(m.odds) for m in bet365] == [False, False, True, False, False]


def test_an_earlier_price_is_taken_only_from_the_source_that_was_asked_for():
    matches, _ = parse_csv(TEXT, price_source="average", include_earlier=True)
    assert all(m.odds is None or m.odds.source == "market average closing" for m in matches)


def test_an_unknown_price_source_is_refused_by_name():
    with pytest.raises(ValueError, match="magic"):
        parse_csv(TEXT, price_source="magic")


@pytest.mark.parametrize(
    "name, expected",
    [
        ("E0_1920.csv", ("E0", "2019/20")),
        ("data/raw/SP1_2526.csv", ("SP1", "2025/26")),
        ("d1_9900.CSV", ("D1", "1999/00")),
        ("E0_1921.csv", None),
        ("E0_1920 (1).csv", None),
        ("sim.csv", None),
        ("E0.csv", None),
    ],
)
def test_the_division_and_season_come_from_a_name_like_e0_1920(name, expected):
    assert parse_file_name(name) == expected


def test_a_file_name_supplies_the_league_and_season_the_rows_do_not_carry(tmp_path):
    text = "Date,HomeTeam,AwayTeam,FTHG,FTAG\n12/08/2023,A,B,1,0\n"
    path = tmp_path / "I1_2324.csv"
    path.write_text(text)
    (match,), _ = load_csv(path)
    assert (match.league, match.season) == ("I1", "2023/24")
    other = tmp_path / "notes.csv"
    other.write_text(text)
    (plain,), _ = load_csv(other)
    assert (plain.league, plain.season) == ("", "")


def test_a_division_written_in_the_rows_wins_over_the_one_in_the_name(tmp_path):
    path = tmp_path / "E0_2324.csv"
    path.write_text("Div,Date,HomeTeam,AwayTeam,FTHG,FTAG\nE1,12/08/2023,A,B,1,0\n")
    (match,), _ = load_csv(path)
    assert match.league == "E1"


def test_the_same_match_in_two_files_is_counted_and_named_not_dropped(tmp_path):
    text = "Div,Date,HomeTeam,AwayTeam,FTHG,FTAG\nE0,12/08/2023,A,B,1,0\nE0,13/08/2023,B,A,0,0\n"
    one, two = tmp_path / "E0_2324.csv", tmp_path / "E0_2324 (1).csv"
    one.write_text(text)
    two.write_text(text)
    matches, report = load_many([one, two])
    assert len(matches) == 4
    assert report.overlaps == {"E0_2324.csv and E0_2324 (1).csv": 2} and report.duplicated == 2
    assert any(
        "duplicated: 2 match(es) in E0_2324.csv and E0_2324 (1).csv" in x for x in report.lines()
    )


def test_a_match_listed_twice_in_one_file_is_counted(tmp_path):
    path = tmp_path / "E0_2324.csv"
    path.write_text(
        "Div,Date,HomeTeam,AwayTeam,FTHG,FTAG\nE0,12/08/2023,A,B,1,0\nE0,12/08/2023,A,B,1,0\n"
    )
    _, report = load_many([path])
    assert report.overlaps == {"E0_2324.csv, listed twice": 1}


def test_the_same_teams_in_different_leagues_or_on_different_days_are_not_duplicates(tmp_path):
    one, two = tmp_path / "E0_2324.csv", tmp_path / "SC0_2324.csv"
    one.write_text(
        "Div,Date,HomeTeam,AwayTeam,FTHG,FTAG\nE0,12/08/2023,A,B,1,0\nE0,19/08/2023,A,B,1,0\n"
    )
    two.write_text("Div,Date,HomeTeam,AwayTeam,FTHG,FTAG\nSC0,12/08/2023,A,B,1,0\n")
    _, report = load_many([one, two])
    assert report.duplicated == 0


def test_the_day_pinnacle_prices_went_stale_is_the_day_the_site_gives():
    assert dt.date(2025, 7, 23) == PINNACLE_STALE_FROM


def test_the_warning_about_stale_prices_names_the_count_the_day_and_the_site():
    line = stale_line(1234)
    assert "1,234 matches to be scored have a Pinnacle price dated 2025-07-23 or later" in line
    assert "football-data.co.uk says Pinnacle's prices are out of date" in line
    assert "not a closing line" in line


def test_a_load_report_prints_the_warning_only_when_there_are_stale_prices():
    quiet = LoadReport(files=1, rows=10, kept=10, priced=10)
    assert not any("warning" in line for line in quiet.lines())
    loud = LoadReport(files=1, rows=10, kept=10, priced=10, stale=3)
    assert loud.lines()[-1] == "warning: " + stale_line(3)


@pytest.mark.parametrize("cell", ["inf", "-inf", "nan", "1e999", "two", "-1"])
def test_a_score_that_is_not_a_count_of_goals_leaves_the_row_out(cell):
    row = f"E0,12/08/23,15:00,Aldermoor,Brackley Town,{cell},1,H,,,,2.05,3.50,3.70,,,,,,"
    matches, report = parse_csv(f"{HEADER}\n{row}\n")
    assert matches == [] and report.skipped == {"without a full-time score": 1}


def test_a_space_around_a_column_name_does_not_hide_the_column():
    spaced = ",".join(f" {name} " for name in HEADER.split(","))
    assert parse_csv("\n".join([spaced, *ROWS]) + "\n") == parse_csv(TEXT)


def test_a_result_letter_that_disagrees_with_the_score_is_found():
    assert result_mismatches(TEXT) == []
    wrong = TEXT.replace("Brackley Town,2,1,H", "Brackley Town,2,1,A")
    assert result_mismatches(wrong) == ["12/08/23 Aldermoor v Brackley Town, 2-1 marked A"]


def test_a_missing_or_unknown_result_letter_is_not_a_disagreement():
    for letter in ("", "?", "h"):
        assert result_mismatches(TEXT.replace("2,1,H", f"2,1,{letter}")) == []
    assert result_mismatches("") == []


def test_the_exchange_is_its_own_source_with_its_own_earlier_price():
    header = "Div,Date,HomeTeam,AwayTeam,FTHG,FTAG,BFEH,BFED,BFEA,BFECH,BFECD,BFECA"
    row = "E0,17/08/2024,Aldermoor,Dunmere,1,0,2.10,3.55,3.80,2.04,3.60,3.95"
    text = f"{header}\n{row}\n"
    matches, report = parse_csv(text, price_source="exchange")
    assert matches[0].odds.as_tuple() == (2.04, 3.60, 3.95)
    assert matches[0].odds.source == "Betfair Exchange closing" and matches[0].odds.closing
    assert matches[0].earlier.as_tuple() == (2.10, 3.55, 3.80)
    assert matches[0].earlier.source == "Betfair Exchange, taken before closing"
    assert report.priced == report.earlier == 1


def test_best_reads_the_bookmakers_and_never_the_exchange():
    header = "Div,Date,HomeTeam,AwayTeam,FTHG,FTAG,BFECH,BFECD,BFECA"
    text = f"{header}\nE0,17/08/2024,Aldermoor,Dunmere,1,0,2.04,3.60,3.95\n"
    for source in ("best", "pinnacle", "average", "bet365"):
        matches, _ = parse_csv(text, price_source=source, include_earlier=True)
        assert matches[0].odds is None, source
