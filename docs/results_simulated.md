# Face-Value: does the scorer say the right thing?

Every number here comes from simulated leagues, where the right answer is known because it was set. They test the scorer. They say nothing about any real league or market.

A league is 3 seasons of 20 teams (1,140 matches). Team strengths drift, goals are drawn from a Poisson model, and the market is the true probability with noise in its logs, a 5% margin and odds rounded to two places. The forecaster is the true probability with noise of its own. Noise of 0.10 means each log probability is off by about 10% of its size, typically. Each interval uses 2,000 bootstrap draws, resampling whole weeks. The first check runs 200 leagues per scenario and the second 100.

## Does it say the right thing?

| scenario | score | forecaster v market noise | right answer | says beats | says no difference | says worse |
| :--- | :--- | :--- | :--- | ---: | ---: | ---: |
| Equal skill | Brier score | 0.10 v 0.10 | no detectable difference | 4% | 94% | 2% |
| Equal skill | Log loss | 0.10 v 0.10 | no detectable difference | 4% | 94% | 2% |
| Far better than the market | Brier score | 0.00 v 0.25 | beats the closing line | 88% | 12% | 0% |
| Far better than the market | Log loss | 0.00 v 0.25 | beats the closing line | 90% | 10% | 0% |
| Far worse than the market | Brier score | 0.25 v 0.00 | worse than the closing line | 0% | 16% | 84% |
| Far worse than the market | Log loss | 0.25 v 0.00 | worse than the closing line | 0% | 14% | 86% |

When the forecaster and the market are equally far from the truth the scorer should say there is no difference. When one side is clearly closer it should say so, and it should essentially never say the opposite.

A 95% interval should call a difference where there is none in about 5% of leagues, half in each direction. Counting every equal skill league in this report, 300 of them, the Brier score called a difference in 18 (6.0%, 95% range 3.8% to 9.3%). The range is wide with this many leagues, so `scripts/false_alarm.py` runs a larger check.

## How big a gap can it see?

The market is off by 0.25 and the forecaster is off by less and less, down to knowing the truth. The first row has no advantage at all, so its share is a false alarm rate. By the last row the forecaster is ahead by 11.4 thousandths of Brier score and is found in 87% of leagues. A lead of 9.7 thousandths is found in 66%.

| forecaster noise | Brier advantage (thousandths) | Brier says beats | log loss says beats |
| ---: | ---: | ---: | ---: |
| 0.25 | 0.05 | 6% | 6% |
| 0.20 | 4.15 | 17% | 19% |
| 0.15 | 7.37 | 36% | 43% |
| 0.10 | 9.66 | 66% | 70% |
| 0.05 | 11.01 | 82% | 84% |
| 0.00 | 11.40 | 87% | 89% |

![How often a real advantage is found](power.png)

A model that is only a little better than a market shows a gap of a few thousandths. In 1,140 matches the scorer finds some of those and misses many. That is why a verdict of no difference means that this run could not see one, and not that there is none. Four times as many matches halve the interval, and a run that pools several leagues and seasons has many more than this.

## Profit check

In each scenario the same forecaster backs its largest edge in every match, when above 5%, with 2% commission. Return per unit staked, averaged over the leagues that placed a bet, and how often the interval on it was wholly above zero:

| scenario | return per unit | leagues with a profit above zero |
| :--- | ---: | ---: |
| Equal skill | +3.4% | 11 of 200 |
| Far better than the market | +24.0% | 185 of 200 |
| Far worse than the market | -5.5% | 0 of 200 |

Two rows need a word. Where the market is exactly right, the forecaster can only lose the margin and the commission, which is what having no edge looks like. Where the forecaster and the market are equally good but make independent errors, the truth tends to lie between them where they disagree most, so backing the forecaster pays a little. That belongs to this simulated world, where the errors are independent. In real data a profit without a better score is the pattern to check twice.

## Whole pipeline on simulated leagues

The same code that runs on real files, with the real models, on one simulated league.

The league has 3,040 matches. The first 760 are the warm up and the other 2,280 are scored. The market's margin is known to be proportional here, so that is how it is removed. Each expectation is set in the code and the run checks it. The known gap is how far each model's Brier score should sit from the closing line's on average, worked out from the true probabilities. The measured gap is what this one sample showed, so the two differ by luck, and a 95% interval misses the known value one time in twenty.

### Sharp market

The market is almost exactly right, with noise of 0.05. Expected: no model beats the closing line. It came out as expected.

- base rate is worse than the closing line on Brier score and on log loss.
- elo is worse than the closing line on Brier score and on log loss.
- poisson is worse than the closing line on Brier score and on log loss.

| model | known gap (Brier) | measured gap | 95% interval | verdict |
| :--- | ---: | ---: | ---: | :--- |
| base rate | +0.0446 | +0.0401 | +0.0312 to +0.0495 | worse than the closing line |
| elo | +0.0148 | +0.0191 | +0.0128 to +0.0251 | worse than the closing line |
| poisson | +0.0088 | +0.0126 | +0.0080 to +0.0170 | worse than the closing line |

Full report: [demo/sharp-market/report.md](demo/sharp-market/report.md)

### Weak market

The market is often well off, with noise of 0.50. Expected: at least one model beats the closing line. It came out as expected.

- base rate cannot be told apart from the closing line on Brier score or log loss.
- elo beats the closing line on Brier score and on log loss. The interval that links a team's matches could not be made for this sample, because its variance estimate was not above zero, so this is not a confirmed result.
- poisson beats the closing line on Brier score and on log loss. The interval that links a team's matches could not be made for this sample, because its variance estimate was not above zero, so this is not a confirmed result.

| model | known gap (Brier) | measured gap | 95% interval | verdict |
| :--- | ---: | ---: | ---: | :--- |
| base rate | +0.0020 | +0.0074 | -0.0054 to +0.0199 | no detectable difference |
| elo | -0.0278 | -0.0137 | -0.0253 to -0.0025 | beats the closing line |
| poisson | -0.0338 | -0.0202 | -0.0306 to -0.0099 | beats the closing line |

Full report: [demo/weak-market/report.md](demo/weak-market/report.md)
