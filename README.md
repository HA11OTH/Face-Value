# Face-Value

Does a probability model beat the market's closing price? Face-Value back tests football match models against bookmaker closing odds, scores the models and the market on matches the models have not seen, and says plainly whether a model wins.

Most of the time the honest answer is no. A write-up that reports "no edge after fees" and shows how it knows is worth more than a claimed profit, so the scorer is built to say no clearly, and I checked that it can say yes when yes is true.

**Result.** No model beats the closing line, which is the bookmaker's last odds before kick-off. Over 10,707 matches from five European leagues and six seasons, all three models forecast worse than Pinnacle's closing price. That is what I expected, and wrote down before the run in [docs/analysis_plan.md](docs/analysis_plan.md). The figures are in [The first real result](#the-first-real-result).

![Each model's score minus the closing line's, on 10,707 real matches](docs/real/skill.png)

*The first real run. Each dot is a model's score minus the closing line's on the same matches, so a dot to the right of the dashed line is worse than the market.*

## The first real result

The run was made once, on 23 December 2026, with the settings and criteria of [the plan](docs/analysis_plan.md): England, Germany, Spain, Italy and France, 2019/20 to 2024/25, against Pinnacle's closing price, on results and prices from [football-data.co.uk](https://www.football-data.co.uk/). Three earlier seasons teach the models and are not scored.

No model beats the closing line. All three are worse than it, on Brier score and on log loss. Both scores measure how far forecast probabilities are from what happened, so lower is better. Each figure below is the model's score minus the closing line's, so above zero is worse than the market. The last column is what the plan expected.

| model | Brier score | 95% interval | log loss | 95% interval | expected (Brier) |
| :--- | ---: | ---: | ---: | ---: | ---: |
| base rate | +0.0754 | +0.0704 to +0.0802 | +0.1064 | +0.0992 to +0.1135 | 0.05 to 0.09 |
| elo | +0.0172 | +0.0146 to +0.0199 | +0.0254 | +0.0215 to +0.0292 | 0.005 to 0.03 |
| poisson | +0.0148 | +0.0126 to +0.0172 | +0.0219 | +0.0185 to +0.0254 | 0.005 to 0.03 |

The closing line itself scored 0.5757 on Brier score and 0.9690 on log loss, and the closest model, Poisson, 0.5906 and 0.9909. A Brier score gap smaller than about 0.0023 could not be seen in this sample, and the closest model is more than six times that far behind.

- **Seasons and leagues.** No model was below the line in any of the six seasons or any of the five leagues, and every one of those intervals is above zero too.
- **Profit.** At the cell chosen in advance, which backs an edge above 5% and takes 2% commission, the simulated return per unit staked was -8.9% for base rate, -7.0% for elo and -7.0% for poisson. Each interval is below zero. Nothing was staked.
- **Closing line value.** The market did not move toward any model's bets. It moved away from them: the backed sides lost about 0.2 percentage points of probability by the close, while similar sides hardly moved. I expected no move toward the bets. I did not expect a move away.
- **Calibration.** The closing line's calibration error was 0.0038, Poisson's 0.0077, the base rate's 0.0142 and Elo's 0.0213. Elo is overconfident at both ends.
- **The criteria.** The first of [the plan's five criteria](docs/analysis_plan.md) for a real edge fails for all three models, so the extra runs that the third asks for were not made. The leak audit passed.

![Each forecast against how often it happened, for the closing line and the three models](docs/real/reliability.png)

*Can the percentages be trusted? A dot on the dashed line means that what was forecast at 30% happened 30% of the time.*

The [full report](docs/real/report.md) and the [run record](docs/real/run.json) are as the run wrote them, with totals only and no match rows. The run was made from commit `c1c079f` of the private repository where the work was done, and the commit IDs in the report and the run record come from there. That commit added only a script that reads the site's Excel files, its test with the two libraries the test needs, and notes, so the scoring code and the plan's settings are the ones you see here.

This says that three small models which learn from results alone do not beat the line. It says nothing about a model that knows more than results.

## What it does

1. Reads match files with results and closing prices, from one bookmaker per run.
2. Turns the closing price into probabilities by taking the bookmaker's margin out. Three methods are implemented and all three are shown.
3. Fits three small models with a walk-forward back test, so every forecast uses only earlier matches: a base rate, Elo ratings, and a Poisson attack and defence model. Each league is walked on its own. Every forecast records the newest result its model had seen, and the run stops if any of them is not before the match.
4. Scores the models and the closing line on the same matches with Brier score, log loss and ranked probability score. The gap between them gets a 95% interval from resampling whole weeks, and a claim of beating the line is checked with a second interval that links matches sharing a team.
5. States in one sentence per model whether it beats the closing line, and how small a gap the sample could have seen.
6. Flags the edges each model would have taken, simulates the profit after commission, and draws a reliability plot.
7. When the files also hold the same bookmaker's price from before the close, checks whether the market moved toward each model's bets by the close. That does not depend on who won.

Nothing is staked, no account is opened, and the program makes no network calls.

## Does the scorer say the right thing?

I checked this before trusting any run on real data. In a simulated league the right answer is set by construction. A league here is three seasons of twenty teams, 1,140 matches. The market is the true probability with noise in its logs and a 5% margin. The forecaster is the true probability with noise of its own. Equal noise means equal skill.

<!-- from docs/results_simulated.md -->

| scenario | score | forecaster v market noise | right answer | says beats | says no difference | says worse |
| :--- | :--- | :--- | :--- | ---: | ---: | ---: |
| Equal skill | Brier score | 0.10 v 0.10 | no detectable difference | 4% | 94% | 2% |
| Equal skill | Log loss | 0.10 v 0.10 | no detectable difference | 4% | 94% | 2% |
| Far better than the market | Brier score | 0.00 v 0.25 | beats the closing line | 88% | 12% | 0% |
| Far better than the market | Log loss | 0.00 v 0.25 | beats the closing line | 90% | 10% | 0% |
| Far worse than the market | Brier score | 0.25 v 0.00 | worse than the closing line | 0% | 16% | 84% |
| Far worse than the market | Log loss | 0.25 v 0.00 | worse than the closing line | 0% | 14% | 86% |

With equal skill it says no difference in 94% of leagues. It calls a winner in the other 6%, which is about what a 95% interval should do. A larger check, 1,000 fresh equal skill leagues (`scripts/false_alarm.py`), called a difference in 5.6% of them, with a 95% range of 4.3% to 7.2%. When one side is clearly closer to the truth it says so in about nine leagues in ten, and in 200 leagues it never said the opposite.

The other side of that is what it cannot see. Here the market is off by 0.25 and the forecaster gets closer and closer to the truth:

<!-- from docs/results_simulated.md -->

| forecaster noise | Brier advantage (thousandths) | Brier says beats | log loss says beats |
| ---: | ---: | ---: | ---: |
| 0.25 | 0.05 | 6% | 6% |
| 0.20 | 4.15 | 17% | 19% |
| 0.15 | 7.37 | 36% | 43% |
| 0.10 | 9.66 | 66% | 70% |
| 0.05 | 11.01 | 82% | 84% |
| 0.00 | 11.40 | 87% | 89% |

![How often a real advantage is found](docs/power.png)

A forecaster that knows the truth is ahead by 11.4 thousandths of Brier score and is found in 87% of leagues. A lead of 4.2 thousandths is found in 17%. So in three seasons of one league a modest real edge is usually missed. That is why a verdict of no difference means that this run could not see one, and not that there is none. Every report states the smallest gap its own sample could have seen. Four times the matches halve the interval.

### At the size of the first real run

The leagues above are three seasons of one league. The first real run is five leagues over six seasons, a little over 10,000 matches, and the verdict on a model comes from a stricter rule: it beats the closing line only when the whole interval is below zero on both Brier score and log loss, and is worse only when the whole interval is above zero on both. If the two scores do not give the same answer, the result is mixed. I made 600 sets of five simulated leagues of that size with equal skill, and 300 more where the forecaster is closer to the truth by a known amount. The full results are in [docs/results_real_size.md](docs/results_real_size.md).

<!-- from docs/results_real_size.md -->

| score | says beats | says no difference | says worse | says mixed |
| :--- | ---: | ---: | ---: | ---: |
| Brier score | 2.5% | 95.3% | 2.2% | n/a |
| Log loss | 2.8% | 94.7% | 2.5% | n/a |
| Both scores, the rule that decides | 2.2% | 94.2% | 2.0% | 1.7% |

With equal skill the rule called a difference in 25 of 600 sets (4.2%, 95% range 2.8% to 6.1%). It said the forecaster beats the line, which is the call that would claim an edge, in 13 (2.2%, 95% range 1.3% to 3.7%). Needing both scores to agree keeps the false alarm rate under the 5% that one score alone gives.

How big a gap can it find? The market is off by 0.25 and the forecaster gets closer to the truth. A lead is the forecaster's Brier score below the market's, in thousandths:

<!-- from docs/results_real_size.md -->

| forecaster noise | Brier lead | log loss lead | Brier says beats | log loss says beats | rule says beats | rule says mixed |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.250 | +0.08 | +0.12 | 3% | 3% | 3% | 2% |
| 0.230 | +1.77 | +2.85 | 18% | 20% | 17% | 3% |
| 0.220 | +2.74 | +4.41 | 42% | 45% | 39% | 9% |
| 0.210 | +3.49 | +5.61 | 61% | 62% | 58% | 8% |
| 0.200 | +4.24 | +6.77 | 78% | 82% | 77% | 6% |
| 0.150 | +7.59 | +12.11 | 100% | 100% | 100% | 0% |

A lead of under two thousandths is mostly missed, one of about three and a half is found more often than not, and one of seven or more is found every time. So a real edge worth a few thousandths of Brier score would usually show, a smaller one would not, and no difference would still not mean that there is none.

These sets have one kindness. The forecaster's error and the market's are new for every match, and a real model's are not. The next section makes them last. Nothing here says what any real model or market would show.

### When a forecast error lasts

A real model that rates a team too high keeps doing so for weeks, so its score differences are linked from one week to the next, and an interval that resamples whole weeks does not allow for that. So I made the errors last. In each of 600 sets of the same size, five leagues over six seasons with equal skill, the forecaster and the market each misread every team's attack and defence, and the misreading carries on from one round to the next. It is new every week, or lasts about ten weeks, or about fifty, or never fades. With equal skill every call is a false alarm. The full results are in [docs/results_lasting_errors.md](docs/results_lasting_errors.md).

The spreads are in thousandths of Brier score. The real spread is how much the forecaster's score minus the market's varies from set to set, and a 95% interval should be about 1.96 times it in half width, so the two columns after it, the spread each interval implies, should match it. The last two columns give the share of sets in which the rule says the forecaster beats the line, with the share with any call in brackets.

<!-- from docs/results_lasting_errors.md -->

| error | it lasts | real spread | week interval implies | team interval implies | week rule: beats (any call) | both rules: beats (any call) |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| 0.05 | new every week | 0.71 | 0.72 | 0.71 | 1.5% (3.3%) | 1.0% (2.5%) |
| 0.05 | about 10 weeks | 0.75 | 0.72 | 0.71 | 3.8% (5.5%) | 2.8% (4.0%) |
| 0.05 | about 50 weeks | 0.74 | 0.72 | 0.72 | 1.7% (4.2%) | 1.0% (2.7%) |
| 0.05 | the whole run | 0.83 | 0.71 | 0.77 | 3.8% (6.8%) | 2.3% (4.5%) |
| 0.12 | new every week | 1.71 | 1.71 | 1.66 | 2.0% (3.7%) | 1.7% (2.8%) |
| 0.12 | about 10 weeks | 1.82 | 1.72 | 1.72 | 3.0% (4.3%) | 2.3% (3.2%) |
| 0.12 | about 50 weeks | 1.91 | 1.71 | 1.91 | 2.8% (7.0%) | 1.8% (4.5%) |
| 0.12 | the whole run | 2.64 | 1.71 | 2.45 | 10.8% (19.7%) | 4.0% (6.0%) |

The interval of whole weeks was close where errors were new every week or lasted about ten weeks. Where they lasted longer it was too narrow, by about 10% for large errors that lasted about fifty weeks and by about a third for large errors that never fade, where the real spread is 2.64 and the interval implies 1.71. There the rule said the forecaster beats the line, which is the call that would claim an edge, in 65 of 600 sets (10.8%, 95% range 8.6% to 13.6%), where it is built for 2.5%. A second interval, which lets any two matches that share a team be linked whenever they were played, implies 2.45 there. The report now gives it beside the first, the sentence after a verdict of beats says whether it agrees, and the plan's first criterion needs both. Where both have to make the call, beats was 4.0% in that worst case and at most 2.8% in every other.

The price is power. The market is off by 0.12 and the forecaster gets closer to the truth. A lead is the forecaster's Brier score below the market's, in thousandths:

<!-- from docs/results_lasting_errors.md -->

| forecaster error | Brier lead | new every week: week rule | new every week: both rules | the whole run: week rule | the whole run: both rules |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0.12 | +0.03 | 2% | 2% | 11% | 4% |
| 0.11 | +1.73 | 16% | 14% | 23% | 9% |
| 0.10 | +3.30 | 49% | 46% | 53% | 32% |
| 0.09 | +4.66 | 87% | 84% | 75% | 57% |
| 0.08 | +6.00 | 98% | 97% | 93% | 82% |
| 0.06 | +8.10 | 100% | 100% | 100% | 99% |
| 0.00 | +10.84 | 100% | 100% | 100% | 100% |

Where errors never fade, a lead of 3.3 thousandths that the interval of whole weeks finds in 53% of sets is found in 32% when the team interval has to agree too, and one of 4.7 in 57% instead of 75%. Where errors are new every week the second interval costs at most 3 points. Nothing here says how long a real model's errors last, or whether they are of this kind, so the real false alarm rate is still not known.

### Profit

The same forecaster backs its largest edge in every match, when it is above 5%, one unit at the closing odds, with 2% commission on winnings:

<!-- from docs/results_simulated.md -->

| scenario | return per unit | leagues with a profit above zero |
| :--- | ---: | ---: |
| Equal skill | +3.4% | 11 of 200 |
| Far better than the market | +24.0% | 185 of 200 |
| Far worse than the market | -5.5% | 0 of 200 |

Where the market is exactly right the forecaster loses about the margin plus commission, which is what having no edge looks like. In the equal skill case it makes a small profit anyway, because the two make independent errors, so where they disagree most the truth tends to lie between them. That belongs to this simulated world. In real data a profit without a better score is the pattern to check twice.

### The whole pipeline, with the real models

The same code that runs on real files, with the real models, on one simulated league of 3,040 matches: 760 for warm up and 2,280 scored. The expectation for each is set in `simulate.py` and the run checks it. The known gap is how far each model's Brier score should sit from the closing line's, worked out from the true probabilities. The measured gap is what the one sample showed, so the two differ by luck, and a 95% interval misses the known value one time in twenty.

**Sharp market** (off by 0.05). Expected: no model beats the closing line. It did not.

<!-- from docs/results_simulated.md -->

| model | known gap (Brier) | measured gap | 95% interval | verdict |
| :--- | ---: | ---: | ---: | :--- |
| base rate | +0.0446 | +0.0401 | +0.0312 to +0.0495 | worse than the closing line |
| elo | +0.0148 | +0.0191 | +0.0128 to +0.0251 | worse than the closing line |
| poisson | +0.0088 | +0.0126 | +0.0080 to +0.0170 | worse than the closing line |

**Weak market** (off by 0.50). Expected: at least one model beats the closing line. Two did.

<!-- from docs/results_simulated.md -->

| model | known gap (Brier) | measured gap | 95% interval | verdict |
| :--- | ---: | ---: | ---: | :--- |
| base rate | +0.0020 | +0.0074 | -0.0054 to +0.0199 | no detectable difference |
| elo | -0.0278 | -0.0137 | -0.0253 to -0.0025 | beats the closing line |
| poisson | -0.0338 | -0.0202 | -0.0306 to -0.0099 | beats the closing line |

Each of these has a full report with the scores, calibration, margin method check and profit tables in [docs/demo](docs/demo), and the whole set of simulated results is in [docs/results_simulated.md](docs/results_simulated.md). The design is in [docs/design.md](docs/design.md).

## Run it

You need Python 3.11 or newer and [uv](https://docs.astral.sh/uv/).

```
uv sync
uv run pytest
uv run face-value simulate     # rebuilds docs/, about five minutes, needs no data
```

### Run it on real match files

The match files are in the layout used by football-data.co.uk: date, teams, full time goals, and bookmakers' prices. Name each file for its division and season, like `E0_1920.csv` for the 2019/20 Premier League, and put them in `data/raw/`. The name is how the program knows what a file should hold. The site also has each season as one Excel workbook, and `scripts/workbook_to_csv.py` writes the plan's files from those. A file needs closing prices, which are `PSCH PSCD PSCA` (Pinnacle), `AvgCH AvgCD AvgCA` (market average), `B365CH B365CD B365CA` (Bet365) or `BFECH BFECD BFECA` (Betfair Exchange, where a file has them). The benchmark is one of them, Pinnacle unless you say otherwise, and a run never mixes them row by row. The earlier columns of the same bookmaker (`PSH PSD PSA`) are used only for closing line value. Check a file's header before using it. [docs/real_data.md](docs/real_data.md) says which files to download for the first real run.

Look at the files before scoring anything:

```
uv run face-value check data/raw/*.csv
```

It scores nothing. For each file it says the division and season from the name, the rows read and kept, the dates, the number of teams, whether the season is complete (twenty teams must give 380 matches), and whether closing and earlier prices are there. It reports a problem, and a run will refuse to go on, if a file's rows are for another division than its name says, if its dates are not in the season its name says, if a match is listed twice, or if no row has a closing price. A season that was cut short is only a note, and so are prices that imply less than 100% or more than 120% in all, or a result letter that disagrees with the score.

Then run:

```
uv run face-value run data/raw/*.csv --out results/
```

It prints one sentence per model, for example "poisson is worse than the closing line on Brier score and on log loss", then writes `report.md`, three pictures and `run.json` to `results/`. By default the report holds totals only, with no date, team or price of any match, so that publishing it does not republish the source data. `run.json` records what made the run: the code version, the library versions, every setting, the hash of every input file, what was scored, and the result of the leak audit. It holds no match data and no path on this computer.

| option | default | what it does |
| :--- | :--- | :--- |
| `--margin` | `shin` | how the margin is taken out: `shin`, `power`, `proportional` |
| `--price-source` | `pinnacle` | whose closing price is the benchmark: `pinnacle`, `average`, `bet365`, `exchange` (Betfair Exchange, before commission), or `best`, which takes the first of `pinnacle`, `average` and `bet365` that a row has and so can mix |
| `--models` | `base,elo,poisson` | which models to compare |
| `--warmup` | `760` | earlier matches of the same league a match needs behind it to be scored |
| `--refit-days` | `14` | days between model refits |
| `--score-from`, `--score-to` | none | first and last day to score, both included. Earlier matches still teach the models |
| `--edge-threshold` | `0.05` | smallest edge to back in the headline profit cell |
| `--commission` | `0.02` | commission on net winnings in the headline profit cell |
| `--bootstrap` | `2000` | bootstrap draws for the intervals |
| `--seed` | `0` | seed for the bootstrap draws |
| `--include-earlier` | off | also accept prices from before the close as the benchmark, labelled as such |
| `--match-rows` | off | also write `edges.csv`, every flagged bet with its date, teams and price, and list the largest in the report |
| `--plan` | none | take every setting from a plan file and refuse any typed here |

Two things are fixed before a run and not after: Brier score and log loss decide the verdict, and the headline profit cell is the 5% threshold with 2% commission. The grid of other thresholds is printed as exploratory.

### The plan for the first real run

A back test is easy to fool yourself with, because every setting can be nudged after seeing a result. So the first real run is written down first. `docs/analysis_plan.toml` fixes every setting, the leagues and the seasons, and [docs/analysis_plan.md](docs/analysis_plan.md) says in words what I expect and what would count as a real edge. `face-value run --plan docs/analysis_plan.toml data/raw/*.csv` takes every setting from the file, refuses a setting typed on the command line, wants exactly the files the plan lists, and puts the plan's hash and the commit that last changed it in the report and in `run.json`. A run with other settings is a different run and is labelled exploratory. That run has been made, and [its result](#the-first-real-result) is above.

### About the data

The site says its data is for private individuals only, and not for commercial or data training products. So this repository holds no data and no downloader, `data/` is git-ignored, and there is no command that fetches anything. The files are downloaded by hand, in a browser, after reading the site's terms, and are never committed or published. The numbers here come from simulated leagues, apart from the real run in `docs/real` and the section about it, which hold totals only.

## What I expected, and what came out

I expected no. A liquid bookmaker's closing price holds a great deal of information, and the three models here are small on purpose, so that the result is about the scorer and the benchmark and not about a clever model. I expected each to come out worse than the closing line, and each did. The [running profit](docs/real/profit.png) from the run shows how the simulated bets went over the six seasons.

## Limits

- The closing price is a benchmark and not a price anyone can trade at. Limits, delays and the price moving when you bet are not modelled, so profit here is generous.
- Exchange commission, liquidity and prices differ from the bookmaker odds in the files. The odds used are the quoted ones, margin included.
- Staking is one flat unit. There is no bankroll and no sizing.
- The profit grid has many cells. Only the cell chosen in advance counts as a result.
- How the margin is taken out changes the benchmark a little. The three methods are shown.
- The Poisson model treats the two sides' goals as independent and has no low score correction. A team new to the data starts at the average.
- Resampling whole weeks handles matches played together. It does not handle dependence between teams across weeks. For a claim of beating the line, the team interval is the check on that, and it needs many teams.
- A past season is one sample. Nothing here says what the next one will do.
- Closing line value compares the closing price with an earlier quote whose time the files do not give. It says that the market moved toward a bet, not how much a trader could have gained.
- Simulated leagues test the scorer. A model beating a simulated market says nothing about a real one.

## What I would do differently

- **Work out the known answer before writing the expectation.** My first weak market was off by 0.30 and nothing beat it, because the Poisson model's own error was bigger than the market's. I only saw why by working out the known gap, so I added it to the demos and moved the weak market to 0.50.
- **Measure error rates on enough samples.** My first false alarm check, 600 leagues, gave about 7% where 5% is the target, and I nearly wrote that the intervals run narrow. A fresh 1,000 leagues gave 5.6%, which fits. The first sample was unlucky, which is the same lesson the scorer is there to teach about football.
- **Expect surprises in the profit check.** Two forecasters that are equally good, with independent errors, still show a profit when one backs its disagreements with the other. I had expected zero or a loss. The closing price already holds the public information, so independence is the thing to doubt.
- **Benchmark against an exchange as well.** The price that could be traded at is an exchange's closing price after commission, and the first run is against a bookmaker's. `--price-source exchange` can score against Betfair Exchange's closing price where a file has it, before commission, but it has not been tried on a real file.
- **Add the low score correction.** Dixon and Coles correct the Poisson model for the way it mishandles low scores and draws. I left it out to keep the model plain.

## Roadmap

1. **Paper trading.** Poll delayed prices from a licensed exchange, read only, into local storage. Log each flagged edge and its outcome, and place no orders. As of December 2026, Betfair's free delayed key gives prices delayed by 1 to 180 seconds with no traded volume, which is enough to log edges and not enough to judge execution.
2. **Better models.** Bayesian or state space ratings, a low score and draw correction, ensembles, and in-play probabilities. Each has to beat the plain models in this same back test.
3. **A better skill measure.** Closing line value is measured from the earlier price in the files. The next step is the same measure against prices logged at known times, which is what paper trading would give.
4. **Sizing and risk.** Fractional Kelly with drawdown caps, simulated first on recorded data.
5. **Engineering.** Asynchronous ingestion, replay of recorded price streams, and a latency budget.
6. **Real money only if the paper results hold up statistically,** with a hard small loss cap and a written record. A clean write-up of no edge is a fine place to stop.

## Layout

```
src/face_value/
  data.py         match file loader, closing price choice, counts of rows left out
  check.py        the check command: what is wrong with downloaded files
  plan.py         the analysis plan file and the settings of a run
  provenance.py   run.json: code, libraries, settings and input hashes
  margin.py       proportional, power and Shin margin removal
  models.py       base rate, Elo, Poisson
  backtest.py     walk-forward back test, one league at a time, with a leak audit
  scoring.py      Brier, log loss, ranked probability score, week bootstrap, team interval, verdicts
  edges.py        edges and simulated profit after commission
  clv.py          closing line value from the earlier price
  calibration.py  reliability bins with Wilson intervals
  analysis.py     everything computed from one back test
  plots.py        the pictures
  report.py       the markdown reports
  simulate.py     simulated leagues, controls, power curve, pipeline demos, lasting forecast errors
  cli.py          face-value run, check and simulate
tests/            tests for every module, including no peeking and no network
docs/             design notes, the analysis plan, a guide to the real files, simulated and real results
scripts/          the larger checks of the scorer, and workbook_to_csv.py for the site's season workbooks
```

## Licence

The code is under the [MIT licence](LICENSE). The match files are not part of this repository, and the licence does not cover them.
