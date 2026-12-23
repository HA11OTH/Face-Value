# Analysis plan for the first real run

This is written and committed before any real result exists. It fixes the settings, says what is expected, and says what would and would not count as a real edge, so that none of that can be decided after seeing a number. The settings themselves are in [analysis_plan.toml](analysis_plan.toml). A run with `--plan` takes every setting from that file, refuses a setting typed on the command line, and wants exactly the forty five files the plan lists. How to download and check the files is in [real_data.md](real_data.md).

## The question

Does any of the three models, which learn only from past results and never see a price, forecast the home, draw and away result of a football match better than the closing line of the sharpest bookmaker in the files? It is asked over six seasons of five leagues, on matches played after the data each model was fitted on. Better means a lower Brier score and a lower log loss, on the same matches.

## Settings and why

| Setting | Value | Why |
| :--- | :--- | :--- |
| Leagues | England, Germany, Spain, Italy and France (`E0`, `D1`, `SP1`, `I1`, `F1`) | Five leagues, named before any result was seen, and not changed after. |
| Seasons | 2016/17 to 2024/25 | Nine seasons of files. |
| Scored window | 2019-08-01 to 2025-06-30 | The six seasons from 2019/20 to 2024/25. The three seasons before teach the models and give every league more earlier matches than the warm up before its first scored match. 2025/26 and 2026/27 are held back, and the benchmark is why (see the changes below). |
| Benchmark | Pinnacle closing price | One bookmaker's price throughout, so a run never mixes bookmakers row by row. Pinnacle's closing price is the usual benchmark for football forecasts, because Pinnacle is known for sharp prices. It is a benchmark and not the truth. The window stops before 23 July 2025, because from that day football-data.co.uk says Pinnacle's prices are out of date against other bookmakers', so a later Pinnacle price is not a closing line. |
| Margin | Shin | The usual choice for football closing prices. The other two methods are shown in the report for the closing line itself. |
| Models | base rate, Elo, time decayed Poisson | All three see only past results. The base rate is the floor. |
| Warm up | 760 earlier matches in the same league | A match is scored only with that much history behind it. |
| Refit | every 14 days | Each model is rebuilt on matches strictly before the window it forecasts. |
| Profit rule | largest edge in a match, if above 5%, one unit at the closing odds, 2% commission on net winnings | One cell, chosen here. The grid in the report is exploratory. |
| Intervals | 95%, 10,000 resamples of whole weeks, seed 0 | Resampling weeks keeps matches played together together. |

## What is expected

No model beats the closing line. All three are worse than it on both scores, and the base rate is the worst by a wide margin. Elo and Poisson are expected to be behind the line by roughly 0.005 to 0.03 in Brier score, and the base rate by roughly 0.05 to 0.09. These ranges are an expectation and not a requirement, and nothing below depends on them. Which of Elo and Poisson is closer is not predicted.

Simulated profit is expected to be negative for all three at the chosen cell, because the odds carry the bookmaker's margin and a model with less information than the line mostly backs its own errors. Closing line value is expected to show no detectable move toward the bets, because the models cannot see the odds.

An interval that includes zero is reported as no detectable difference. That says the run could not see a gap that small, and the report says how small. It does not say there is none.

## What counts as a real edge

A model has a real edge only if all five of these hold.

1. Pooled over the five leagues and six seasons, the whole 95% interval of the model's score minus the closing line's score is below zero on both Brier score and log loss. This is the report's own verdict of beating the line. The report's team check must agree with it: a second interval, which lets any two matches that share a team be linked whenever they were played, must be below zero on both scores too. The report says whether it is, in the sentence after the verdict.
2. The model is below the line on both scores in at least five of the six seasons, from the by season table in the report.
3. The result stays when the benchmark changes. Criterion 1 holds again, with every setting as in the plan apart from the one named, against the market average closing price, against Bet365's closing price, and with the margin removed by the proportional method and by the power method. These four runs use typed settings, which a plan run does not allow, so they are made only if criteria 1 and 2 hold:

```
uv run face-value run data/raw/*.csv --out results/average --price-source average --bootstrap 10000 --score-from 2019-08-01 --score-to 2025-06-30
uv run face-value run data/raw/*.csv --out results/bet365 --price-source bet365 --bootstrap 10000 --score-from 2019-08-01 --score-to 2025-06-30
uv run face-value run data/raw/*.csv --out results/proportional --margin proportional --bootstrap 10000 --score-from 2019-08-01 --score-to 2025-06-30
uv run face-value run data/raw/*.csv --out results/power --margin power --bootstrap 10000 --score-from 2019-08-01 --score-to 2025-06-30
```

4. The leak audit in the report has passed.
5. It replicates on the seasons held back. 2025/26 and 2026/27 are not in this plan. When 2026/27 is over, their files are downloaded by hand and run under a second plan file, `docs/analysis_plan_replication.toml`, which has the same settings except the benchmark, which is the market average closing price, and the scoring window 2025-08-01 to 2027-06-30. It lists the same five leagues and the eleven seasons from 2016/17 to 2026/27, so it needs fifty five files, the forty five of this plan and ten more. It was committed on 2026-12-22, before those files were downloaded and before any real result existed. Criterion 1 must hold again on those two seasons together. The benchmark changes because Pinnacle's prices from 23 July 2025 are not a closing line. The market average is expected to be a softer line than Pinnacle's, so a pass on it is weaker evidence than a pass on the main run, which is why criterion 3 asks the main result to hold against the average closing price as well.

Beating Pinnacle's closing line with a model that has never seen a price would be very surprising, so a pass on criterion 1 is first treated as a bug in the code or the data and looked for there. Until all five hold, the README says that no model beats the closing line. A result that passes some of them is reported as a candidate, with the ones it fails named.

## What does not count

- A profit in one cell of the profit grid. The grid is exploratory and has many cells, so one will look good by luck.
- A single league or a single season.
- A model that is better on one of the two scores and not the other.
- Closing line value. It is a diagnostic shown beside the scores, and a move that is too small to count under the floors in `clv.py` is not a move.
- Anything found by looking at the result and then changing a setting.

The by league, by season, calibration, margin method, profit grid and closing line value parts of the report are read for context. Only the by season table and the team check are used by a criterion above.

## How the run is made

1. Check only, on the nine Premier League files. Nothing is scored.
2. Check all forty five files. Nothing is scored. A note that `F1_1920.csv` is not a full season is expected, because Ligue 1 was ended early that year, and it is not an error.
3. One scored run, from a clean checkout of the merged main branch, so that `run.json` records the commit and a clean working tree, and the report records the hash of the plan file.

There is one scored run so that there is one result to read. The report is published whatever it says, with the plan and the run record named beside it. A null result is published as it is.

## After the run

- A bug found in the code or the data is fixed in a commit and the run is made again. Both reports are kept, with a line that says why there are two.
- A changed setting, or a model or a season added, is a new plan in a new file with its own name. Runs made under it are exploratory until the result replicates on later data. This plan is not edited after the run.
- If no model beats the line, the numbers become the baseline. The later modelling steps in the README roadmap are each tested against the same line, each with a plan file committed before its run.

## Changes to this plan

**2026-12-20, before any real file had been downloaded and before any real result existed.** The first version of this plan scored seven seasons, 2019/20 to 2025/26, from fifty files. It now scores six, 2019/20 to 2024/25, from forty five. The scored window ends on 2025-06-30 and the plan no longer lists the 2025/26 files.

The reason is the benchmark. The data page of football-data.co.uk says that since 23 July 2025 Pinnacle's prices have been out of date against other bookmakers', in the earlier prices and the closing prices alike, and that they no longer go into its market averages. People who use the files report that the Pinnacle columns stop in January 2026 and are missing from the 2026/27 files. This was not checked against the files, because the site's terms rule out automated access, so the files themselves are the check, and a plan run now refuses them. A 2025/26 season scored against those prices would be scored against a stale price for part of it and against nothing for the rest, and it would not be scored against a closing line.

Three things follow from that and nothing else changed:

- Criterion 2 asks for at least five of the six seasons. Five of seven was 71% of the seasons. Five of six is 83%, so the test is not looser than it was, which four of six (67%) would have been.
- Criterion 5 replicates on 2025/26 and 2026/27 together, against the market average closing price, under a second plan file committed first.
- `face-value check` and `face-value run --plan` now refuse any scored match whose price is Pinnacle's and dated 23 July 2025 or later, so a stray 2025/26 file cannot slip into the run.

The expectation in this plan, the models, the margin method, the warm up, the profit rule and the intervals are as they were.

**2026-12-22, before any real file had been downloaded and before any real result existed.** The second plan file that criterion 5 refers to is now written: `docs/analysis_plan_replication.toml`. The entry above said that it would be committed before the 2025/26 and 2026/27 files are downloaded. Writing it now, and not after the first result, means that its choices are made without sight of any result. Those choices are the benchmark, the window, the list of seasons and every other setting, which is the same as this plan's. Nothing in this plan changed, and a test fails if the two files differ in anything but the benchmark and the scoring window.

**2026-12-22, before any real file had been downloaded and before any real result existed. The team check.** Criterion 1 now asks for a second check, which the report calls the team check. For every comparison the report gives a second interval, which lets any two matches that share a team be linked, whenever they were played. Criterion 1 needs it to be below zero on both scores too, as well as the interval of whole weeks, which is as it was. Criteria 3 and 5 say that criterion 1 holds again, so they need it as well.

The reason is a simulation of forecast errors that last from week to week, in `docs/results_lasting_errors.md`. A real model that rates a team wrongly keeps doing so, which links its score differences from week to week, and the interval of whole weeks does not allow for that. In 600 simulated sets of five leagues over six seasons, with a forecaster as good as the market, the interval was close where errors were new every week or lasted about ten weeks. Where large errors never faded it was about a third too narrow, and the rule said the forecaster beats the closing line in 10.8% of sets, against the 2.5% it is built for. The team interval was about 7% too narrow there, and where both intervals had to agree the share was 4.0%. The price is power: a lead of 3.3 thousandths of Brier score that the interval of whole weeks found in 53% of sets was found in 32%. The share is still above 2.5% in that case, and the simulation has one kind of error, so a verdict of beats stays a finding to be checked against the other criteria.

The team interval needs many teams, and the planned run has about a hundred. Where it cannot be made for a sample, the report says so and the claim is not confirmed. Nothing else in this plan changed: the verdict of the interval of whole weeks, the models, the settings and the expectation are as they were.

**2026-12-23, after the files had been downloaded and checked, before any model had been run on them and before any real result existed. Where the files came from.** The nine England files are the site's CSV files, as downloaded. The other thirty six came from the site's season workbooks, which hold one sheet for every division. `scripts/workbook_to_csv.py` writes each sheet as a CSV file with the values as the workbook stores them. To check it, the script was also run on the England sheets, and each of the nine came out the same as the site's CSV file: the same matches and the same columns, with the same value in every cell, reading numbers as numbers and dates as dates. The plan file, the settings and the criteria are as they were. The scored run is made from the commit that adds this entry, which is main with the script, its test, two libraries that the test needs and these words about them. The package and the plan file are the same as on main.
