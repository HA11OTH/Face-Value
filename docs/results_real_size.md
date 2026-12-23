# Face-Value: does the rule that decides say the right thing at the size of the real run?

Every number here comes from simulated leagues, where the right answer is known because it was set. They test the scorer at the size of the planned first real run. They say nothing about any real league or market.

A set is 5 leagues played over the same 6 seasons: 3 leagues of 20 teams and 2 of 18, 10,512 matches in all, the size of the planned first run. Team strengths drift, goals are drawn from a Poisson model, and the market is the true probability with noise in its logs, a 5% margin and odds rounded to two places. The forecaster is the true probability with noise of its own. Each interval resamples whole calendar weeks across the leagues, with 10,000 draws. The first check runs 600 sets and the second 300.

The rule is the one the report uses. A forecaster beats the closing line only when the whole interval is below zero on both Brier score and log loss, and is worse only when it is above zero on both. If the two scores disagree the answer is mixed.

## How often does it call a difference when there is none?

The forecaster and the market are both off by 0.10, so they are equally good and the right answer is no difference.

| score | says beats | says no difference | says worse | says mixed |
| :--- | ---: | ---: | ---: | ---: |
| Brier score | 2.5% | 95.3% | 2.2% | n/a |
| Log loss | 2.8% | 94.7% | 2.5% | n/a |
| Both scores, the rule that decides | 2.2% | 94.2% | 2.0% | 1.7% |

A 95% interval on one score should be wrong in about 5% of sets, half in each direction. The rule needs both scores to agree, so it should be wrong less often than that. It called a difference in 25 of 600 sets (4.2%, 95% range 2.8% to 6.1%). It said the forecaster beats the line, which is the call that would claim an edge, in 13 (2.2%, 95% range 1.3% to 3.7%). Half the width of the Brier interval averaged 1.4 thousandths here.

## How big a gap can it find?

The market is off by 0.25 and the forecaster is off by less and less. The first row has no advantage at all, so its share is a false alarm rate. A lead is the forecaster's score below the market's, in thousandths, and a minus sign is a deficit. In these sets half the width of the Brier interval averaged 3.4 thousandths, which is the size of gap a run of this size could see. A lead well under that is mostly missed, and a lead well over it is mostly found. The real run's own report states the figure for its sample.

| forecaster noise | Brier lead | log loss lead | Brier says beats | log loss says beats | rule says beats | rule says mixed |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.250 | +0.08 | +0.12 | 3% | 3% | 3% | 2% |
| 0.245 | +0.57 | +0.92 | 4% | 5% | 4% | 2% |
| 0.240 | +1.01 | +1.68 | 8% | 10% | 8% | 2% |
| 0.230 | +1.77 | +2.85 | 18% | 20% | 17% | 3% |
| 0.220 | +2.74 | +4.41 | 42% | 45% | 39% | 9% |
| 0.210 | +3.49 | +5.61 | 61% | 62% | 58% | 8% |
| 0.200 | +4.24 | +6.77 | 78% | 82% | 77% | 6% |
| 0.150 | +7.59 | +12.11 | 100% | 100% | 100% | 0% |
| 0.000 | +11.82 | +18.73 | 100% | 100% | 100% | 0% |

In the last row the forecaster is off by 0.000, which is a Brier lead of +11.8 thousandths. The rule finds it in 100% of sets.

## What this says about the real run

These leagues are made up, and they are kinder than real ones in one way that matters. The forecaster's error and the market's are fresh for every match. A real model that rates a team wrongly keeps rating it wrongly for weeks, so its score differences are linked from one week to the next, and an interval that resamples single weeks does not allow for that. The false alarm rates here are what the scorer does when that link is absent. The same check with errors that last is in docs/results_lasting_errors.md, and it shows how much worse the real run could do. Nothing here says what any real model or market would show.

It does fix how to read the real result. A gap smaller than the interval's half width could not be seen, so no difference means that and not that there is none. Needing both scores to agree keeps the false alarm rate down and costs some power, which is the mixed column.
