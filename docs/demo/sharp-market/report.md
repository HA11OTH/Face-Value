# Face-Value: does the model beat the closing line?

Produced by `face-value 0.1.0`.

## Result

- base rate is worse than the closing line on Brier score and on log loss.
- elo is worse than the closing line on Brier score and on log loss.
- poisson is worse than the closing line on Brier score and on log loss.

On this sample a Brier score gap smaller than about 0.0045 could not be told from zero, so a real but smaller edge would not show up. A verdict of no difference means that this run could not see one, not that there is none.

![Model score minus closing line score](skill.png)

## Data

- Scored: 2,280 matches from 2020-08-08 to 2026-04-18, each forecast by models that had seen only earlier matches, after a warm up of 760 earlier matches
- Models refitted 114 times, each on matches from strictly before the window
- Margin removed from the closing price by the proportional method (the other two are shown below)
- Closing price used for 2,280 scored matches:
  - simulated: 2,280

## Scores

Mean score per match. Lower is better.

|  | Brier score | Log loss | Ranked probability score |
| :--- | ---: | ---: | ---: |
| closing line | 0.6084 | 1.0149 | 0.2129 |
| base rate | 0.6485 | 1.0716 | 0.2320 |
| elo | 0.6274 | 1.0439 | 0.2212 |
| poisson | 0.6209 | 1.0331 | 0.2186 |

## Against the closing line

Model score minus the closing line's score on the same matches, so below zero means the model did better. The interval comes from resampling whole weeks (2,000 draws), and draws better is the share of those draws in which the model scored better. The verdict is read from the Brier score and log loss; the ranked probability score is shown for information.

The team interval is for the same difference. It lets any two matches that share a team be linked, whenever they were played, which resampling whole weeks does not allow for, and it needs many teams to be right. A verdict of beats is confirmed only where this interval is below zero on both scores too, and the result above says whether it is.

| model | score | difference | 95% interval | team interval | draws better | verdict |
| :--- | :--- | ---: | ---: | ---: | ---: | :--- |
| base rate | Brier score | +0.0401 | +0.0312 to +0.0495 | +0.0173 to +0.0630 | 0% | worse than the closing line |
| base rate | Log loss | +0.0567 | +0.0440 to +0.0700 | +0.0245 to +0.0889 | 0% | worse than the closing line |
| base rate | Ranked probability score | +0.0191 | +0.0149 to +0.0236 | +0.0082 to +0.0301 | 0% | worse than the closing line |
| elo | Brier score | +0.0191 | +0.0128 to +0.0251 | +0.0161 to +0.0220 | 0% | worse than the closing line |
| elo | Log loss | +0.0290 | +0.0197 to +0.0380 | +0.0248 to +0.0332 | 0% | worse than the closing line |
| elo | Ranked probability score | +0.0084 | +0.0055 to +0.0111 | +0.0065 to +0.0103 | 0% | worse than the closing line |
| poisson | Brier score | +0.0126 | +0.0080 to +0.0170 | n/a | 0% | worse than the closing line |
| poisson | Log loss | +0.0182 | +0.0116 to +0.0244 | n/a | 0% | worse than the closing line |
| poisson | Ranked probability score | +0.0058 | +0.0036 to +0.0079 | n/a | 0% | worse than the closing line |

## How much the margin method matters

The closing line's own score under each way of taking the bookmaker's margin out of its price. The models are compared to the method named under Data.

| method | Brier score | Log loss | Ranked probability score |
| :--- | ---: | ---: | ---: |
| proportional | 0.6084 | 1.0149 | 0.2129 |
| power | 0.6090 | 1.0157 | 0.2131 |
| shin | 0.6087 | 1.0154 | 0.2130 |

## Calibration

Every match gives three forecasts, one per outcome. They are pooled, cut into ten bins of equal size, and each bin's average forecast is set against how often it happened. The error is the gap averaged over bins. The bins are in the picture and in the tables below.

|  | calibration error | forecasts |
| :--- | ---: | ---: |
| closing line | 0.0153 | 6,840 |
| base rate | 0.0225 | 6,840 |
| elo | 0.0294 | 6,840 |
| poisson | 0.0115 | 6,840 |

<details><summary>closing line</summary>

| forecast | happened | 95% interval | forecasts in bin |
| ---: | ---: | ---: | ---: |
| 0.139 | 0.151 | 0.126 to 0.179 | 684 |
| 0.201 | 0.194 | 0.167 to 0.226 | 684 |
| 0.230 | 0.237 | 0.207 to 0.270 | 684 |
| 0.252 | 0.273 | 0.241 to 0.308 | 684 |
| 0.276 | 0.278 | 0.246 to 0.313 | 684 |
| 0.308 | 0.311 | 0.278 to 0.347 | 684 |
| 0.357 | 0.377 | 0.342 to 0.414 | 684 |
| 0.422 | 0.382 | 0.346 to 0.419 | 684 |
| 0.502 | 0.513 | 0.476 to 0.550 | 684 |
| 0.646 | 0.617 | 0.580 to 0.653 | 684 |

</details>

<details><summary>base rate</summary>

| forecast | happened | 95% interval | forecasts in bin |
| ---: | ---: | ---: | ---: |
| 0.251 | 0.285 | 0.253 to 0.320 | 684 |
| 0.253 | 0.216 | 0.187 to 0.249 | 684 |
| 0.258 | 0.237 | 0.207 to 0.270 | 684 |
| 0.298 | 0.303 | 0.269 to 0.338 | 684 |
| 0.317 | 0.354 | 0.319 to 0.390 | 684 |
| 0.319 | 0.284 | 0.251 to 0.319 | 684 |
| 0.353 | 0.370 | 0.335 to 0.407 | 684 |
| 0.424 | 0.433 | 0.396 to 0.470 | 684 |
| 0.428 | 0.440 | 0.403 to 0.477 | 684 |
| 0.432 | 0.412 | 0.376 to 0.450 | 684 |

</details>

<details><summary>elo</summary>

| forecast | happened | 95% interval | forecasts in bin |
| ---: | ---: | ---: | ---: |
| 0.125 | 0.187 | 0.160 to 0.218 | 684 |
| 0.193 | 0.224 | 0.194 to 0.256 | 684 |
| 0.231 | 0.275 | 0.243 to 0.309 | 684 |
| 0.256 | 0.257 | 0.226 to 0.291 | 684 |
| 0.271 | 0.269 | 0.237 to 0.303 | 684 |
| 0.287 | 0.285 | 0.253 to 0.320 | 684 |
| 0.349 | 0.358 | 0.323 to 0.395 | 684 |
| 0.427 | 0.408 | 0.372 to 0.445 | 684 |
| 0.519 | 0.488 | 0.451 to 0.526 | 684 |
| 0.675 | 0.582 | 0.545 to 0.618 | 684 |

</details>

<details><summary>poisson</summary>

| forecast | happened | 95% interval | forecasts in bin |
| ---: | ---: | ---: | ---: |
| 0.153 | 0.170 | 0.143 to 0.200 | 684 |
| 0.213 | 0.218 | 0.189 to 0.250 | 684 |
| 0.240 | 0.260 | 0.229 to 0.294 | 684 |
| 0.261 | 0.253 | 0.222 to 0.287 | 684 |
| 0.284 | 0.287 | 0.254 to 0.322 | 684 |
| 0.314 | 0.304 | 0.271 to 0.340 | 684 |
| 0.354 | 0.354 | 0.319 to 0.390 | 684 |
| 0.413 | 0.425 | 0.389 to 0.463 | 684 |
| 0.482 | 0.466 | 0.429 to 0.504 | 684 |
| 0.620 | 0.596 | 0.559 to 0.633 | 684 |

</details>

![Reliability](reliability.png)

## Edges and simulated profit

Where a model's probability times the closing odds is above one by more than a threshold, it has a flagged edge. The simulation backs the single largest edge in each match, if above 5%, with one unit at the closing odds, and takes 2% commission on net winnings. That cell was chosen before the run and is the result. Nothing is staked: no account is opened and no order is placed.

| model | bets | profit (units) | return per unit | 95% interval | hit rate | edge it expected | worst drawdown |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| base rate | 2,037 | -85.7 | -4.2% | -12.4% to +4.0% | 24.1% | 64.5% | 130.7 |
| elo | 1,771 | -176.7 | -10.0% | -17.4% to -2.5% | 29.8% | 22.3% | 192.0 |
| poisson | 1,540 | -82.1 | -5.3% | -14.0% to +3.3% | 27.0% | 21.6% | 174.9 |

The interval comes from resampling whole weeks. If it includes zero, the profit cannot be told from luck. The edge a model expected is what it thought it would make per unit; a large gap between that and the return actually made is the sign of a model that is overconfident where it disagrees with the market.

<details><summary>Every threshold and commission (exploratory)</summary>

These cells were not chosen in advance. With this many looks, one will show a profit by luck now and then, so only the cell above counts.

| model | threshold | commission | bets | return per unit | 95% interval |
| :--- | ---: | ---: | ---: | ---: | ---: |
| base rate | 0% | 0% | 2,196 | -3.9% | -11.9% to +4.1% |
| base rate | 0% | 2% | 2,196 | -5.3% | -13.2% to +2.5% |
| base rate | 0% | 5% | 2,196 | -7.5% | -15.1% to +0.1% |
| base rate | 2% | 0% | 2,129 | -3.4% | -11.4% to +4.8% |
| base rate | 2% | 2% | 2,129 | -4.8% | -12.7% to +3.2% |
| base rate | 2% | 5% | 2,129 | -7.0% | -14.7% to +0.8% |
| base rate | 5% | 0% | 2,037 | -2.7% | -11.1% to +5.5% |
| base rate | 5% | 2% | 2,037 | -4.2% | -12.4% to +4.0% |
| base rate | 5% | 5% | 2,037 | -6.4% | -14.4% to +1.6% |
| base rate | 10% | 0% | 1,851 | -1.5% | -10.3% to +7.7% |
| base rate | 10% | 2% | 1,851 | -3.0% | -11.7% to +6.0% |
| base rate | 10% | 5% | 1,851 | -5.3% | -13.7% to +3.6% |
| elo | 0% | 0% | 2,117 | -7.2% | -13.7% to -0.8% |
| elo | 0% | 2% | 2,117 | -8.5% | -14.8% to -2.2% |
| elo | 0% | 5% | 2,117 | -10.3% | -16.5% to -4.1% |
| elo | 2% | 0% | 1,984 | -7.8% | -14.6% to -1.2% |
| elo | 2% | 2% | 1,984 | -9.0% | -15.7% to -2.5% |
| elo | 2% | 5% | 1,984 | -10.9% | -17.4% to -4.5% |
| elo | 5% | 0% | 1,771 | -8.7% | -16.2% to -1.2% |
| elo | 5% | 2% | 1,771 | -10.0% | -17.4% to -2.5% |
| elo | 5% | 5% | 1,771 | -11.8% | -19.0% to -4.6% |
| elo | 10% | 0% | 1,362 | -10.2% | -18.8% to -1.0% |
| elo | 10% | 2% | 1,362 | -11.5% | -19.9% to -2.4% |
| elo | 10% | 5% | 1,362 | -13.3% | -21.6% to -4.4% |
| poisson | 0% | 0% | 1,994 | -3.6% | -10.8% to +3.6% |
| poisson | 0% | 2% | 1,994 | -5.0% | -12.0% to +2.2% |
| poisson | 0% | 5% | 1,994 | -7.0% | -13.9% to -0.1% |
| poisson | 2% | 0% | 1,824 | -4.6% | -12.4% to +3.3% |
| poisson | 2% | 2% | 1,824 | -6.0% | -13.6% to +1.8% |
| poisson | 2% | 5% | 1,824 | -8.0% | -15.5% to -0.4% |
| poisson | 5% | 0% | 1,540 | -3.9% | -12.7% to +4.9% |
| poisson | 5% | 2% | 1,540 | -5.3% | -14.0% to +3.3% |
| poisson | 5% | 5% | 1,540 | -7.4% | -15.8% to +1.1% |
| poisson | 10% | 0% | 1,151 | -7.2% | -17.5% to +3.4% |
| poisson | 10% | 2% | 1,151 | -8.6% | -18.7% to +1.9% |
| poisson | 10% | 5% | 1,151 | -10.6% | -20.5% to -0.4% |

</details>

![Running profit](profit.png)

## Largest flagged edges

The ten biggest of poisson's flagged edges, which is the model with the lowest Brier score.

| date | match | backed | model | market | odds | edge | happened |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| 2022-10-15 | Team 07 v Team 13 | away | 12.5% | 4.9% | 19.19 | +139.0% | no |
| 2026-03-14 | Team 06 v Team 08 | away | 20.1% | 8.5% | 11.20 | +124.6% | no |
| 2021-10-30 | Team 03 v Team 13 | away | 16.3% | 7.0% | 13.65 | +122.6% | no |
| 2021-12-04 | Team 12 v Team 13 | away | 27.5% | 12.6% | 7.59 | +108.6% | no |
| 2022-12-24 | Team 12 v Team 07 | home | 37.4% | 17.4% | 5.46 | +104.5% | no |
| 2021-11-27 | Team 14 v Team 13 | away | 22.8% | 10.6% | 8.95 | +104.3% | yes |
| 2023-04-08 | Team 13 v Team 14 | home | 17.6% | 8.3% | 11.46 | +101.7% | no |
| 2026-03-21 | Team 04 v Team 08 | away | 29.9% | 14.5% | 6.56 | +96.2% | no |
| 2022-09-10 | Team 07 v Team 04 | away | 32.2% | 15.9% | 5.98 | +92.7% | no |
| 2022-03-12 | Team 13 v Team 03 | home | 22.9% | 11.5% | 8.28 | +89.2% | no |

## Limits

- The closing price is a benchmark and not a price anyone can trade at. Limits, delays and the
  fact that the price moves when you bet are not modelled, so profit here is generous.
- Exchange commission, liquidity and the price on offer differ from the bookmaker odds in the
  files. The odds used are the quoted ones, margin included.
- Staking is one flat unit. There is no bankroll and no sizing.
- The profit grid has many cells. Only the cell chosen in advance counts as a result.
- How the margin is taken out changes the benchmark a little. The three methods are shown.
- The Poisson model treats the two sides' goals as independent and has no low score correction.
  A team new to the data starts at the average.
- A past season is one sample. Nothing here says what the next one will do.
