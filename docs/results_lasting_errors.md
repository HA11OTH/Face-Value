# Face-Value: does the rule that decides still hold when a forecast error lasts?

Every number here comes from simulated leagues, where the right answer is known because it was set. They test the scorer at the size of the planned first real run. They say nothing about any real league or market.

A set is 5 leagues played over the same 6 seasons: 3 leagues of 20 teams and 2 of 18, 10,512 matches in all, the size of the planned first run. Team strengths drift and goals are drawn from a Poisson model. The market and the forecaster each read every team's attack and defence with an error of their own, made independently of the other's, and the error carries on from one round to the next. It is new every week, or it lasts for about ten weeks, or about fifty, or for the whole run. A forecaster that rates a team wrongly is then wrong about it in every match the team plays until the error fades, which is how a real model errs. The market's quote has a 5% margin and odds rounded to two places. Each check runs 600 sets, with 10,000 bootstrap draws.

Two intervals are compared. The first resamples whole calendar weeks across the leagues. It is the one the report's rule uses, and it allows for matches played together. It does not allow for a team's matches being linked from week to week. The second lets any two matches that share a team be linked, whenever they were played. The rule is the one the report uses: a forecaster beats the closing line only when the whole interval is below zero on both Brier score and log loss, and is worse only when it is above zero on both. Where both intervals are asked, a call counts only when the two make the same one.

## How often do they call a difference when there is none?

The forecaster and the market make errors of the same size that last equally long, so they are equally good and the right answer is no difference. A call is a false alarm. The size of an error is its spread in the log of a team's goal rate. On average, an error of 0.05 puts a forecast's Brier score 1.9 thousandths above the truth's, and one of 0.12, 10.8 above. Spreads are in thousandths of Brier score. The real spread is how much the forecaster's score minus the market's varies from set to set, over 600 sets, and an interval that is right is about 1.96 times it in half width. What each interval implies is its half width over 1.96, averaged over the sets. Each share is the share of sets in which the rule says beats, and the share that it called any difference, in either direction, is in brackets.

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

A 95% interval on one score should be wrong in about 5% of sets, half in each direction, and the rule needs both scores to agree, so it should call a difference in fewer than 5% of sets and say beats in fewer than 2.5%. The rule as it stands said beats in at most 65 of 600 sets (10.8%, 95% range 8.6% to 13.6%), for errors of 0.12 that last the whole run, and called a difference in at most 118 (19.7%), for errors of 0.12 that last the whole run. Where both intervals have to make the call, the largest share that said beats was 4.0%, for errors of 0.12 that last the whole run.

The interval that links a team's matches could be made in all 19,200 judgements of a forecaster against the market.

## How big a gap can it find?

The market's error is 0.12, which puts its Brier score about 10.8 thousandths above the truth's, and the forecaster's error falls. A lead is the forecaster's Brier score below the market's, in thousandths, averaged over every way an error can last, and a minus sign is a deficit. A forecaster with no error leads by the whole of the market's cost. The first row has no advantage at all, so its shares are false alarm rates. The shares are those that say beats, where errors are new every week and where they last the whole run.

| forecaster error | Brier lead | new every week: week rule | new every week: both rules | the whole run: week rule | the whole run: both rules |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0.12 | +0.03 | 2% | 2% | 11% | 4% |
| 0.11 | +1.73 | 16% | 14% | 23% | 9% |
| 0.10 | +3.30 | 49% | 46% | 53% | 32% |
| 0.09 | +4.66 | 87% | 84% | 75% | 57% |
| 0.08 | +6.00 | 98% | 97% | 93% | 82% |
| 0.06 | +8.10 | 100% | 100% | 100% | 99% |
| 0.00 | +10.84 | 100% | 100% | 100% | 100% |

## What this says about the real run

These leagues are made up, and the errors in them are of one kind: a wrong reading of a team's strength that fades at a set rate. Real models and markets err in other ways as well, and nobody knows how long a real model's errors last. The checks show what the interval of whole weeks allows for and what it does not. They do not say what any real model or market would show.

The interval that links a team's matches is a second look and not a replacement. It asks for many teams, and the planned run has about a hundred. Where it and the interval of whole weeks disagree, the run has not shown that the model beats the closing line.
