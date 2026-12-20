# Analysis plan for the first real run

This is written and committed before any real result exists. It fixes the settings, says what is expected, and says what would and would not count as a real edge, so that none of that can be decided after seeing a number. The settings themselves are in [analysis_plan.toml](analysis_plan.toml). A run with `--plan` takes every setting from that file, refuses a setting typed on the command line, and wants exactly the fifty files the plan lists. How to download and check the files is in [real_data.md](real_data.md).

## The question

Does any of the three models, which learn only from past results and never see a price, forecast the home, draw and away result of a football match better than the closing line of the sharpest bookmaker in the files? It is asked over seven seasons of five leagues, on matches played after the data each model was fitted on. Better means a lower Brier score and a lower log loss, on the same matches.

## Settings and why

| Setting | Value | Why |
| :--- | :--- | :--- |
| Leagues | England, Germany, Spain, Italy and France (`E0`, `D1`, `SP1`, `I1`, `F1`) | Five leagues, named before any result was seen, and not changed after. |
| Seasons | 2016/17 to 2025/26 | Ten seasons of files. |
| Scored window | 2019-08-01 to 2026-06-30 | The seven seasons from 2019/20 to 2025/26. The three seasons before teach the models and give every league more earlier matches than the warm up before its first scored match. 2026/27 is held back. |
| Benchmark | Pinnacle closing price | One bookmaker's price throughout, so a run never mixes bookmakers row by row. Pinnacle's closing price is the usual benchmark for football forecasts, because Pinnacle is known for sharp prices. It is a benchmark and not the truth. |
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

1. Pooled over the five leagues and seven seasons, the whole 95% interval of the model's score minus the closing line's score is below zero on both Brier score and log loss. This is the report's own verdict of beating the line.
2. The model is below the line on both scores in at least five of the seven seasons, from the by season table in the report.
3. The result stays when the benchmark changes. Criterion 1 holds again, with every setting as in the plan apart from the one named, against the market average closing price, against Bet365's closing price, and with the margin removed by the proportional method and by the power method. These four runs use typed settings, which a plan run does not allow, so they are made only if criteria 1 and 2 hold:

```
uv run face-value run data/raw/*.csv --out results/average --price-source average --bootstrap 10000 --score-from 2019-08-01 --score-to 2026-06-30
uv run face-value run data/raw/*.csv --out results/bet365 --price-source bet365 --bootstrap 10000 --score-from 2019-08-01 --score-to 2026-06-30
uv run face-value run data/raw/*.csv --out results/proportional --margin proportional --bootstrap 10000 --score-from 2019-08-01 --score-to 2026-06-30
uv run face-value run data/raw/*.csv --out results/power --margin power --bootstrap 10000 --score-from 2019-08-01 --score-to 2026-06-30
```

4. The leak audit in the report has passed.
5. It replicates on 2026/27. When that season is over, its files are downloaded by hand and run under a second plan file that has the same settings and the scoring window 2026-08-01 to 2027-06-30. That file is committed before the files are downloaded. Criterion 1 must hold again on that season alone.

Beating Pinnacle's closing line with a model that has never seen a price would be very surprising, so a pass on criterion 1 is first treated as a bug in the code or the data and looked for there. Until all five hold, the README says that no model beats the closing line. A result that passes some of them is reported as a candidate, with the ones it fails named.

## What does not count

- A profit in one cell of the profit grid. The grid is exploratory and has many cells, so one will look good by luck.
- A single league or a single season.
- A model that is better on one of the two scores and not the other.
- Closing line value. It is a diagnostic shown beside the scores, and a move that is too small to count under the floors in `clv.py` is not a move.
- Anything found by looking at the result and then changing a setting.

The by league, by season, calibration, margin method, profit grid and closing line value parts of the report are read for context. Only the by season table is used by a criterion above.

## How the run is made

1. Check only, on the ten Premier League files. Nothing is scored.
2. Check all fifty files. Nothing is scored. A note that `F1_1920.csv` is not a full season is expected, because Ligue 1 was ended early that year, and it is not an error.
3. One scored run, from a clean checkout of the merged main branch, so that `run.json` records the commit and a clean working tree, and the report records the hash of the plan file.

There is one scored run so that there is one result to read. The report is published whatever it says, with the plan and the run record named beside it. A null result is published as it is.

## After the run

- A bug found in the code or the data is fixed in a commit and the run is made again. Both reports are kept, with a line that says why there are two.
- A changed setting, or a model or a season added, is a new plan in a new file with its own name. Runs made under it are exploratory until the result replicates on later data. This plan is not edited after the run.
- If no model beats the line, the numbers become the baseline. The later modelling steps in the README roadmap are each tested against the same line, each with a plan file committed before its run.

## Changes to this plan

None.
