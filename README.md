# Face-Value

Does a probability model beat the market's closing price? Face-Value back tests football match models against bookmaker closing odds, scores the models and the market on matches the models have not seen, and says plainly whether a model wins.

Most of the time the honest answer is no. A write-up that reports "no edge after fees" and shows how it knows is worth more than a claimed profit, so the scorer is built to say no clearly, and I checked that it can say yes when yes is true.

**Status.** The scorer is finished and tested on simulated leagues, where the right answer is known. I have not run it on real match files yet. That is one command once the files are downloaded by hand (see [Run it on real match files](#run-it-on-real-match-files)), and the result goes here when I have it.

![Each model's score minus the closing line's, on a simulated league with a weak market](docs/demo/weak-market/skill.png)

*A simulated league with a weak market, so the models win. This is a test of the scorer, not a result about any real market.*

## What it does

1. Reads match files with results and closing prices.
2. Turns the closing price into probabilities by taking the bookmaker's margin out. Three methods are implemented and all three are shown.
3. Fits three small models with a walk-forward back test, so every forecast uses only earlier matches: a base rate, Elo ratings, and a Poisson attack and defence model.
4. Scores the models and the closing line on the same matches with Brier score, log loss and ranked probability score. The gap between them gets a 95% interval from resampling whole weeks.
5. States in one sentence per model whether it beats the closing line, and how small a gap the sample could have seen.
6. Flags the edges each model would have taken, simulates the profit after commission, and draws a reliability plot.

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

The match files are in the layout used by football-data.co.uk: date, teams, full time goals, and bookmakers' prices. A file needs closing prices, which are `PSCH PSCD PSCA` (Pinnacle), `AvgCH AvgCD AvgCA` (market average) or `B365CH B365CD B365CA` (Bet365), taken in that order of preference. Check a file's header before using it.

Download the files by hand, put them in `data/raw/`, and run:

```
uv run face-value run data/raw/*.csv --out results/
```

It prints one sentence per model, for example "poisson is worse than the closing line on Brier score and on log loss", then writes `report.md`, three pictures and `edges.csv`, the table of every flagged edge, to `results/`.

| option | default | what it does |
| :--- | :--- | :--- |
| `--margin` | `shin` | how the margin is taken out: `shin`, `power`, `proportional` |
| `--models` | `base,elo,poisson` | which models to compare |
| `--warmup` | `760` | earlier matches a match needs behind it to be scored |
| `--refit-days` | `14` | days between model refits |
| `--edge-threshold` | `0.05` | smallest edge to back in the headline profit cell |
| `--commission` | `0.02` | commission on net winnings in the headline profit cell |
| `--bootstrap` | `2000` | bootstrap draws for the intervals |
| `--include-earlier` | off | also accept prices from before the close, labelled as such |

Two things are fixed before a run and not after: Brier score and log loss decide the verdict, and the headline profit cell is the 5% threshold with 2% commission. The grid of other thresholds is printed as exploratory.

### About the data

The site says its data is for private individuals only, and not for commercial or data training products. So this repository holds no data and no downloader, `data/` is git-ignored, and there is no command that fetches anything. The files are downloaded by hand, in a browser, after reading the site's terms, and stay on the computer they were downloaded to. Everything in this repository that shows numbers comes from simulated leagues.

## What I expect on real data

No. A liquid bookmaker's closing price holds a great deal of information, and the three models here are small on purpose, so that the result is about the scorer and the benchmark and not about a clever model. I expect each to come out worse than the closing line, and I will publish that if it is what comes out. The reliability plot and the profit table are there to show why.

## Limits

- The closing price is a benchmark and not a price anyone can trade at. Limits, delays and the price moving when you bet are not modelled, so profit here is generous.
- Exchange commission, liquidity and prices differ from the bookmaker odds in the files. The odds used are the quoted ones, margin included.
- Staking is one flat unit. There is no bankroll and no sizing.
- The profit grid has many cells. Only the cell chosen in advance counts as a result.
- How the margin is taken out changes the benchmark a little. The three methods are shown.
- The Poisson model treats the two sides' goals as independent and has no low score correction. A team new to the data starts at the average.
- Resampling whole weeks handles matches played together. It does not handle dependence between teams across weeks.
- A past season is one sample. Nothing here says what the next one will do.
- Simulated leagues test the scorer. A model beating a simulated market says nothing about a real one.

## What I would do differently

- **Work out the known answer before writing the expectation.** My first weak market was off by 0.30 and nothing beat it, because the Poisson model's own error was bigger than the market's. I only saw why by working out the known gap, so I added it to the demos and moved the weak market to 0.50.
- **Measure error rates on enough samples.** My first false alarm check, 600 leagues, gave about 7% where 5% is the target, and I nearly wrote that the intervals run narrow. A fresh 1,000 leagues gave 5.6%, which fits. The first sample was unlucky, which is the same lesson the scorer is there to teach about football.
- **Expect surprises in the profit check.** Two forecasters that are equally good, with independent errors, still show a profit when one backs its disagreements with the other. I had expected zero or a loss. The closing price already holds the public information, so independence is the thing to doubt.
- **Benchmark against an exchange as well.** The price that could be traded at is an exchange's closing price after commission. A bookmaker's closing price is the easier file to get, so it comes first.
- **Add the low score correction.** Dixon and Coles correct the Poisson model for the way it mishandles low scores and draws. I left it out to keep the model plain.

## Roadmap

1. **Paper trading.** Poll delayed prices from a licensed exchange, read only, into local storage. Log each flagged edge and its outcome, and place no orders. As of December 2026, Betfair's free delayed key gives prices delayed by 1 to 180 seconds with no traded volume, which is enough to log edges and not enough to judge execution.
2. **Better models.** Bayesian or state space ratings, a low score and draw correction, ensembles, and in-play probabilities. Each has to beat the plain models in this same back test.
3. **A better skill measure.** Closing line value, and profit after fees with confidence intervals, alongside the proper scores.
4. **Sizing and risk.** Fractional Kelly with drawdown caps, simulated first on recorded data.
5. **Engineering.** Asynchronous ingestion, replay of recorded price streams, and a latency budget.
6. **Real money only if the paper results hold up statistically,** with a hard small loss cap and a written record. A clean write-up of no edge is a fine place to stop.

## Layout

```
src/face_value/
  data.py         match file loader, closing price choice, counts of rows left out
  margin.py       proportional, power and Shin margin removal
  models.py       base rate, Elo, Poisson
  backtest.py     walk-forward back test, where a model never sees its own result
  scoring.py      Brier, log loss, ranked probability score, week bootstrap, verdicts
  edges.py        edges and simulated profit after commission
  calibration.py  reliability bins with Wilson intervals
  analysis.py     everything computed from one back test
  plots.py        the pictures
  report.py       the markdown reports
  simulate.py     simulated leagues, controls, power curve, pipeline demos
  cli.py          face-value run and face-value simulate
tests/            tests for every module, including no peeking and no network
docs/             design notes and the simulated results
scripts/          false_alarm.py, the larger false alarm check
```
