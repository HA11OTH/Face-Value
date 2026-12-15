# Design notes

The question is narrow on purpose: does a probability model for football results score better than the bookmaker's closing price on matches it has not seen? Everything here serves that question, and the answer is allowed to be no.

## What counts as a result

A model beats the closing line when the whole 95% interval of its score minus the closing line's score is below zero, on both Brier score and log loss, on matches played after the data it was fitted on. Above zero is worse. An interval that includes zero is reported as no detectable difference, which means this run could not see a gap. It does not mean there is none, and the report says how small a gap the run could have seen.

Two rules are fixed before any run:

- The profit simulation has one headline cell: back the largest edge in a match when it is above 5%, one unit, at the closing odds, 2% commission on net winnings. The other thresholds and commissions are printed as an exploratory grid and are not results.
- The models' settings are numbers from the literature, written in the config classes. They are not tuned on the matches that are scored.

## Data

The loader reads the column layout of the football-data.co.uk match files: date, teams, full time goals and several bookmakers' prices. It takes a closing price from the first of these that a row has: Pinnacle closing (`PSCH`, `PSCD`, `PSCA`), the market average closing (`AvgC...`), Bet365 closing (`B365C...`). Prices from before the close (`PS`, `Avg`, `B365`) are used only with `--include-earlier`, and the report labels them as taken before closing. Rows that cannot be used are counted by reason and printed, so a quiet loss of rows cannot happen.

The site these files come from says its data is for private individuals, and not for commercial or data training products, or for collection by bots and scrapers. So the repository has no data and no downloader. The match files are downloaded by hand, in a browser, after reading the site's terms, and `data/` is git-ignored. The scorer is proved on simulated leagues instead.

## Taking the margin out

Quoted odds add up to more than one by the bookmaker's margin. Three ways of removing it are implemented: proportional, power and Shin. The default is Shin, the usual choice for football closing prices. The other two are scored on the same matches and printed in the report, because the benchmark moves a little with the method and a result that depends on the method should be seen to.

## No peeking

`walk_forward` rebuilds each model every `--refit-days` days and hands it only matches with a date strictly before the window it will forecast. Every match teaches the models, but only matches with a price and at least `--warmup` earlier matches are scored. Tests check this directly: a model that records the newest match it was shown must never have seen a date at or after the match it forecasts, and rewriting every result after a cut-off date must leave every earlier forecast unchanged.

## Models

All three are small on purpose, so that the result is about the scorer and the benchmark and not about a clever model.

- Base rate: how often home wins, draws and away wins have happened. The floor.
- Elo: ratings with the goal difference multiplier from eloratings.net, a home advantage in rating points and an ordered logistic curve from rating gap to three probabilities, with the draw width fitted to the history.
- Poisson: each side's goals are Poisson with a rate from its attack, the other side's defence and a home advantage, fitted by weighted maximum likelihood with a half life of a year and a ridge penalty. It treats the two sides' goals as independent and has no low score correction.

## Scoring and intervals

Brier score and log loss decide the verdict. The ranked probability score is shown too, because it respects the order home, draw, away. All three are proper scores. Tests check that the true probabilities score best on each.

For each match the model's score minus the closing line's gives a paired difference. The interval resamples whole calendar weeks, with the same weeks picked for every model, so matches played together stay together. The default is 2000 draws.

## Edges and profit

A model's edge on an outcome is its probability times the closing decimal odds, minus one. The simulation backs the single largest edge in each match when it is above the threshold, one unit, at the closing odds, with commission taken on net winnings as an exchange does. The return per unit staked gets an interval by resampling weeks. Nothing is staked and no account is opened.

This is generous. The closing price is the best price there is and cannot be taken in size at the close, and the odds used are the bookmaker's quoted ones with the margin in them. Profit here measures whether a model's disagreements carry information. It is not a trading result.

## Calibration

Each match gives three forecasts. They are pooled and cut into ten bins of equal size, and each bin's average forecast is set against how often it happened, with a Wilson interval. A model can be well calibrated and still useless, since always forecasting the base rates is calibrated, so this is read beside the scores and never in place of them.

## Simulated leagues

A league is twenty teams in a double round robin whose attack and defence drift slowly, with goals drawn from a Poisson model. The market is the true probability with noise in its logs, a proportional margin of 5%, and odds rounded to two places. A forecaster is the true probability with its own noise.

Because the truth is known, three things can be checked that real data cannot show:

- The scorer says no difference when skill is equal, and says better or worse when one side is closer to the truth.
- How large a gap it can see in a given number of matches.
- Whole runs of the real models, with the known answer worked out from the true probabilities beside what the scorer measured.

A model beating a simulated market says nothing about a real one. These checks are about the instrument.

## Known issues

- The 95% intervals are a little narrow. On equal skill leagues the scorer calls a difference somewhat more often than 5% of the time. The size is in the README and in `scripts/false_alarm.py`, which measures it.
- Weeks are resampled as whole units, which handles matches played together. It does not handle dependence between teams across weeks, which the simulated leagues do not have and real ones may.
- The closing price is a benchmark and not something that can be traded at. Exchange commission and liquidity differ from the bookmaker odds in the files.
- Staking is one flat unit. There is no bankroll and no sizing.
