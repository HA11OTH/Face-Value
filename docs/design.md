# Design notes

The question is narrow on purpose: does a probability model for football results score better than the bookmaker's closing price on matches it has not seen? Everything here serves that question, and the answer is allowed to be no.

## What counts as a result

A model beats the closing line when the whole 95% interval of its score minus the closing line's score is below zero, on both Brier score and log loss, on matches played after the data it was fitted on. Above zero is worse. An interval that includes zero is reported as no detectable difference, which means this run could not see a gap. It does not mean there is none, and the report says how small a gap the run could have seen.

Two rules are fixed before any run:

- The profit simulation has one headline cell: back the largest edge in a match when it is above 5%, one unit, at the closing odds, 2% commission on net winnings. The other thresholds and commissions are printed as an exploratory grid and are not results.
- The models' settings are numbers from the literature, written in the config classes. They are not tuned on the matches that are scored.

## Data

The loader reads the column layout of the football-data.co.uk match files: date, teams, full time goals and several bookmakers' prices. The benchmark is one named bookmaker's closing price: Pinnacle (`PSCH`, `PSCD`, `PSCA`) by default, the market average (`AvgC...`), Bet365 (`B365C...`) or Betfair Exchange (`BFEC...`, before commission) if asked, so one run never mixes sources row by row. `--price-source best` takes the first of Pinnacle, the average and Bet365 that a row has, and the report then says how many matches came from each. Prices from before the close (`PS`, `Avg`, `B365`, `BFE`) are the benchmark only with `--include-earlier`, and the report labels them as taken before closing. Rows that cannot be used are counted by reason and printed, so a quiet loss of rows cannot happen. A match listed twice, in one file or in two, is counted and a run refuses to go on.

The site these files come from says its data is for private individuals, and not for commercial or data training products, or for collection by bots and scrapers. So the repository has no data and no downloader. The match files are downloaded by hand, in a browser, after reading the site's terms, and `data/` is git-ignored. The scorer is proved on simulated leagues instead.

## Real files

A file named like `E0_1920.csv` (division, then the two years of the season) says which division and season it should hold. Each row also has its own division in the `Div` column, which wins, and `face-value check` refuses a file where the two disagree. It also refuses dates outside the season in the name, a match listed twice, and a file with no usable row.

A season is complete when n teams give n times n minus one matches, with n minus one at home and n minus one away for each team. That needs no table of teams or seasons. A season that fails it is a note, not a problem, because a season can be cut short, as the 2019/20 Ligue 1 season was. A team spelled two ways in one file shows up the same way, which is why the note names both counts.

The site says that since 23 July 2025 its Pinnacle prices are out of date against other bookmakers', and people who use the files report that the Pinnacle columns stop in January 2026. A match scored against a price like that is not scored against a closing line. So a scored match with a Pinnacle price dated on or after that day is counted. A run with a plan refuses it, and `check` calls it a problem, and without a plan the load report and the run report carry a warning. `PINNACLE_STALE_FROM` in `data.py` holds the day. This has not been checked against the files themselves, since the site's terms rule out automated access, so it rests on the site's own notice and on others' reports.

Each league is walked forward on its own and the leagues are merged by date only to be scored together. The warm up counts earlier matches of the same league. `--score-from` and `--score-to` bound the dates that are scored, and matches before the window still teach the models.

## Taking the margin out

Quoted odds add up to more than one by the bookmaker's margin. Three ways of removing it are implemented: proportional, power and Shin. The default is Shin, the usual choice for football closing prices. The other two are scored on the same matches and printed in the report, because the benchmark moves a little with the method and a result that depends on the method should be seen to.

## No peeking

`walk_forward` rebuilds each model every `--refit-days` days and hands it only matches with a date strictly before the window it will forecast. Every match teaches the models, but only matches with a price and at least `--warmup` earlier matches are scored. Tests check this directly: a model that records the newest match it was shown must never have seen a date at or after the match it forecasts, and rewriting every result after a cut-off date must leave every earlier forecast unchanged.

The run checks it too. Every scored forecast records the date of the newest match its model had seen, and `Backtest.audit` requires each of those dates to be before the match. The report prints the result as the leak audit, and a run that fails it stops and writes nothing. A leak shows up in the run itself and not only in the tests.

## Models

All three are small on purpose, so that the result is about the scorer and the benchmark and not about a clever model.

- Base rate: how often home wins, draws and away wins have happened. The floor.
- Elo: ratings with the goal difference multiplier from eloratings.net, a home advantage in rating points and an ordered logistic curve from rating gap to three probabilities, with the draw width fitted to the history.
- Poisson: each side's goals are Poisson with a rate from its attack, the other side's defence and a home advantage, fitted by weighted maximum likelihood with a half life of a year and a ridge penalty. It treats the two sides' goals as independent and has no low score correction.

## Scoring and intervals

Brier score and log loss decide the verdict. The ranked probability score is shown too, because it respects the order home, draw, away. All three are proper scores. Tests check that the true probabilities score best on each.

The two scores give one answer by one rule, `overall` in `scoring.py`, which the run report and the real size check both use. A call is made only when both scores make it: both below zero is a model that beats the closing line, both above zero is one that is worse, and both holding zero is no detectable difference. Any other pairing is mixed, which includes one score that sees a gap and one that does not.

For each match the model's score minus the closing line's gives a paired difference. The interval resamples whole calendar weeks, with the same weeks picked for every model, so matches played together stay together. The default is 2000 draws.

The report gives a second interval for the same difference, the team interval, beside it. It lets any two matches that share a team be linked, whenever they were played. The variance of the mean is the sum, over every pair of matches that share a team, of the product of their departures from the mean. That is each team's total of departures, squared and added up over the teams, less each pair of teams' total squared, because two matches between the same two teams share both of them and would be counted twice. It needs many teams. With a dozen it comes out too narrow, and on a single small league its variance estimate is often not above zero, which the report says as that it could not be made. Where the week interval says a model beats the closing line, the sentence after the verdict says whether the team interval is below zero on both scores too, and a verdict that it does not back is not confirmed.

## Edges and profit

A model's edge on an outcome is its probability times the closing decimal odds, minus one. The simulation backs the single largest edge in each match when it is above the threshold, one unit, at the closing odds, with commission taken on net winnings as an exchange does. The return per unit staked gets an interval by resampling weeks. Nothing is staked and no account is opened.

This is generous. The closing price is the best price there is and cannot be taken in size at the close, and the odds used are the bookmaker's quoted ones with the margin in them. Profit here measures whether a model's disagreements carry information. It is not a trading result.

## Closing line value

Profit over a few thousand bets depends on who won, so it is mostly luck. Whether the market later agreed with a bet does not depend on that. When a file has the same bookmaker's price from before the close (`PSH`, `PSD`, `PSA` for Pinnacle), each model's bet is chosen from that earlier price by the rule used for profit, and judged against the close in two ways. Movement is how far the fair probability of the backed side rose between the two prices. Worth is what the bet is worth at the earlier odds, after commission on winnings, if the closing fair probability is the true one. Neither looks at the result.

A model that learns only from past results cannot see the odds, so how far it disagrees with the earlier price is not tied to the news that arrives before the close. Picking its biggest disagreements does not by itself pick bets the market will go on to like, so a positive average is evidence that the model knew something the earlier price did not.

One thing does tilt the average, and it is not skill. A price from before the close carries noise that the close does not, so how far a side moves depends on where its earlier price started, whatever any model thinks, and a big disagreement tends to sit at an extreme price. A model that mostly backed long shots would collect that drift. So every bet is compared with the average over every side of every match whose earlier probability was in the same band of ten points, and the interval, from resampling whole weeks, is for the difference. A test builds a market in which the answer is known and shows both halves: a model that knows the close is found, and models with nothing to say look good on the raw numbers and show nothing after the comparison.

A verdict needs more than an interval that clears zero. With thousands of bets, an interval can sit just clear of zero for a gap that the margin and the commission would swallow. So a move counts only if the whole interval is beyond a tenth of a percentage point, and a difference in worth only if it is beyond half a percent of the stake. Anything between zero and the floor is reported as too small to count. Both floors are in `clv.py` and were set before any real run.

The earlier price is a quote at a time the files do not give, and not a price anyone was sure to get. The closing price is only an estimate of the truth. So this is a diagnostic, shown beside the scores and never in place of them, and the verdict on a model is still read from Brier score and log loss.

## The plan and the record of a run

Settings that can be changed after seeing a result are the usual way a back test fools its author. A plan file (`--plan`) fixes them: the margin method, the price source, the scoring window, the warm up, the refit interval, the model list, the profit cell, the bootstrap and the seed, and the leagues and seasons whose files the run must be given. Any key that is missing, unknown or of the wrong kind is refused by name. A run with a plan takes every setting from the file, refuses a setting typed on the command line, and wants exactly the plan's files. The plan's hash and the commit that last changed it go in the report.

Every run writes `run.json` beside the report: the code version and whether the working tree was clean, the library versions, the settings, the hash of every input file and one fingerprint of them all, what was scored in each league, and the result of the leak audit. It holds no timestamp, no path on this computer and no match data, so the same inputs and settings give the same record. By default the report holds totals only, with no date, team or price of any match, so that publishing a result does not republish the source data. `--match-rows` writes them to a local file when they are wanted.

## Calibration

Each match gives three forecasts. They are pooled and cut into ten bins of equal size, and each bin's average forecast is set against how often it happened, with a Wilson interval. A model can be well calibrated and still useless, since always forecasting the base rates is calibrated, so this is read beside the scores and never in place of them.

## Simulated leagues

A league is twenty teams in a double round robin whose attack and defence drift slowly, with goals drawn from a Poisson model. The market is the true probability with noise in its logs, a proportional margin of 5%, and odds rounded to two places. A forecaster is the true probability with its own noise.

Because the truth is known, these things can be checked that real data cannot show:

- The scorer says no difference when skill is equal, and says better or worse when one side is closer to the truth.
- How large a gap it can see in a given number of matches.
- Whole runs of the real models, with the known answer worked out from the true probabilities beside what the scorer measured.
- How often the rule that decides is wrong, and how big a gap it can find, at the size of the first real run: five leagues over six seasons, pooled by calendar week, in sets of 600 with equal skill and 300 with a known lead (`scripts/real_size.py`, results in `docs/results_real_size.md`). The sets are made from their index and the seed alone, so the numbers do not depend on how many workers share the job.
- How the same rule behaves when a forecast error lasts from week to week. The forecaster and, separately, the market misread every team's attack and defence, with an error that carries on from one round to the next. It is new every week, or lasts about ten weeks, or about fifty, or never fades. The sets are the size of the first real run, 600 with equal skill and with known leads, and each is scored by the interval of whole weeks, by the team interval and by both together (`scripts/lasting_errors.py`, results in `docs/results_lasting_errors.md`).

A model beating a simulated market says nothing about a real one. These checks are about the instrument.

## Known issues

- The false alarm rate is close to its 5% target, and not proven to equal it. On 1,000 equal skill leagues the scorer called a difference in 5.6% of them, with a 95% range of 4.3% to 7.2%. That is consistent with 5%, and it also leaves room for an excess of up to about two points. An interval that only just clears zero is marginal. `scripts/false_alarm.py` reruns the check.
- At the size of the first real run the rule that decides called a difference in 4.2% of 600 equal skill sets, with a 95% range of 2.8% to 6.1%, and said beats in 2.2%. That is what the scorer does when each match's forecast error is new. A real model that rates a team wrongly keeps doing so for weeks, so its score differences are linked from week to week, and an interval that resamples single weeks does not allow for that. With errors that last (`scripts/lasting_errors.py`, results in `docs/results_lasting_errors.md`) the rule stayed close to its target except where large errors never fade, and there it said beats in 65 of 600 equal skill sets (10.8%, 95% range 8.6% to 13.6%), against the 2.5% it is built for. The team interval brings that to 4.0% when it has to agree, and the plan asks for it, at a cost in power. That is still above 2.5%, and the simulation has one kind of error, so the real false alarm rate is not known. A "beats" verdict is a finding to be checked against the other criteria in the plan (the seasons one by one, other benchmarks and margin methods, and seasons held back), and not a conclusion on its own.
- Weeks are resampled as whole units, which handles matches played together. It does not handle a team's matches being linked from week to week. The team interval is the check for that, and it needs many teams: on a single small league it often cannot be made.
- The earlier price used for closing line value is a quote at a time the files do not state. A positive closing line value is a diagnostic and not a result.
- The closing price is a benchmark and not something that can be traded at. Exchange commission and liquidity differ from the bookmaker odds in the files.
- Staking is one flat unit. There is no bankroll and no sizing.
