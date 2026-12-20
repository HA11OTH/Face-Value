# Running Face-Value on real match files

Face-Value has been proved on simulated leagues and has not been run on real match files yet. This is the order to do it in, and what to expect at each step. The rules for reading the result are in [analysis_plan.md](analysis_plan.md), which is committed before any real result exists.

## Download by hand

The match files come from football-data.co.uk. Its terms rule out automated downloading, so every file is downloaded by hand, in a browser, after reading the terms. Face-Value has no downloader and will not get one: a test fails if the package imports anything that can open a connection. The files go in `data/raw/`, which git ignores. Do not commit them and do not publish them.

Save each file under the name `DIV_SSYY.csv`: the division, an underscore, then the two years of the season. `E0_1920.csv` is the English Premier League for 2019/20. Keep each file as it was downloaded, because opening and re-saving it in a spreadsheet can change how dates are written.

## What the plan needs

Fifty files, which is ten seasons of five leagues.

| Division | League |
| :--- | :--- |
| E0 | England, Premier League |
| D1 | Germany, Bundesliga |
| SP1 | Spain, La Liga |
| I1 | Italy, Serie A |
| F1 | France, Ligue 1 |

The seasons are 2016/17 to 2025/26, which are `1617`, `1718`, `1819`, `1920`, `2021`, `2122`, `2223`, `2324`, `2425` and `2526` in the names.

Every file needs the columns `Div`, `Date`, `HomeTeam`, `AwayTeam`, `FTHG` and `FTAG`. The seasons that are scored, 2019/20 to 2025/26, also need Pinnacle's closing prices, `PSCH`, `PSCD` and `PSCA`. The three seasons before them, 2016/17 to 2018/19, are history. They teach the models and give each league its warm up, and they are never scored, so they need results and teams but not closing prices. Pinnacle's earlier prices, `PSH`, `PSD` and `PSA`, are optional. With them the report adds its closing line value section, and without them it leaves that section out.

The 2026/27 season is not in the plan and should not be in `data/raw/`. It is held back on purpose, as the test of whether anything found in the seven scored seasons carries on to matches that nobody had seen when the plan was written. Keep only the plan's fifty files in `data/raw/` when you run the plan. The run refuses any other file, so that a stray one cannot slip into a result.

## Step A: one league, check only

Download the ten `E0` files and run:

```
uv run face-value check --plan docs/analysis_plan.toml data/raw/*.csv
```

This reads the files and prints what is in them. It fits nothing and scores nothing, so it is safe to run as often as you like. Expect a table with ten rows, each with 20 teams and `yes` under `full`. A complete download then gives this line, which says what a run would score:

```
E0: 3800 matches loaded, 2660 in the window, 2660 with a price, 0 without
```

After that comes a note that 40 of the plan's 50 files are not here yet, the list of those files, and "No problems found. Not everything in the plan is here yet." A line that starts with `PROBLEM` names a file and says what is wrong with it. Fix that before going on, by downloading the file again by hand or by correcting its name, and run the check again.

## Step B: the other four leagues

Download the 40 files for `D1`, `SP1`, `I1` and `F1` and run the same command. Expect 50 rows and "No problems found." The check works out for itself whether each season is complete, from the number of teams in the file, so it needs no table of leagues. These notes are fine and are not errors:

- `F1_1920.csv` is not a full season, because Ligue 1 was ended early that year.
- A few matches have no usable price. The run counts them and the report shows how many.

A `PROBLEM` line is not fine, and a run refuses until it is fixed.

Do not run `face-value run` on part of the files. The plan fixes one scored run over all fifty, so that there is one result to read, and a run with the plan refuses anything else. Scoring part of the data first and then the whole would be two looks at a result, with a chance to change something in between.

## Step C: the scored run

Run it from a clean checkout of the merged main branch, so that `run.json` records the commit and a clean working tree:

```
uv run face-value run --plan docs/analysis_plan.toml data/raw/*.csv --out results/real
```

It writes five files into `results/real`, which git ignores: `report.md`, `skill.png`, `reliability.png`, `profit.png` and `run.json`. A rehearsal on made up files of the same size took about ten seconds. The report holds totals only, with no date, team or price of any match, so it can be published without republishing the source data. `run.json` lists each input file's name and hash, the settings and the code version, so the run can be repeated and checked.

Read the report in the order the plan gives. Do not change a setting after seeing it. A changed setting is a different run, and it has to be called an exploratory one. The README gets the real result in a change of its own, after the report has been read.

## If something goes wrong

- A run that stops on the leak audit has found a bug in the code, and the number it would have printed means nothing. Fix the bug in a commit, run again, and keep both reports with a line that says why there are two.
- A run that says it was given the wrong files was given a file that is not in the plan, or was not given one that is. The message names them.
