# Face-Value: does the model beat the closing line?

Produced by `face-value 0.1.0`.

## Result

- base rate cannot be told apart from the closing line on Brier score or log loss.
- elo beats the closing line on Brier score and on log loss. The interval that links a team's matches could not be made for this sample, because its variance estimate was not above zero, so this is not a confirmed result.
- poisson beats the closing line on Brier score and on log loss. The interval that links a team's matches could not be made for this sample, because its variance estimate was not above zero, so this is not a confirmed result.

On this sample a Brier score gap smaller than about 0.0103 could not be told from zero, so a real but smaller edge would not show up. A verdict of no difference means that this run could not see one, not that there is none.

A model that beats the closing line is a claim that needs more than one run. Check that it holds in other seasons and leagues, that it survives the choice of margin method below, and read the profit table before believing it.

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
| closing line | 0.6411 | 1.0686 | 0.2255 |
| base rate | 0.6485 | 1.0716 | 0.2320 |
| elo | 0.6274 | 1.0439 | 0.2212 |
| poisson | 0.6209 | 1.0331 | 0.2186 |

## Against the closing line

Model score minus the closing line's score on the same matches, so below zero means the model did better. The interval comes from resampling whole weeks (2,000 draws), and draws better is the share of those draws in which the model scored better. The verdict is read from the Brier score and log loss; the ranked probability score is shown for information.

The team interval is for the same difference. It lets any two matches that share a team be linked, whenever they were played, which resampling whole weeks does not allow for, and it needs many teams to be right. A verdict of beats is confirmed only where this interval is below zero on both scores too, and the result above says whether it is.

| model | score | difference | 95% interval | team interval | draws better | verdict |
| :--- | :--- | ---: | ---: | ---: | ---: | :--- |
| base rate | Brier score | +0.0074 | -0.0054 to +0.0199 | -0.0145 to +0.0292 | 13% | no detectable difference |
| base rate | Log loss | +0.0030 | -0.0182 to +0.0231 | -0.0285 to +0.0344 | 39% | no detectable difference |
| base rate | Ranked probability score | +0.0065 | +0.0009 to +0.0119 | -0.0044 to +0.0173 | 1% | worse than the closing line |
| elo | Brier score | -0.0137 | -0.0253 to -0.0025 | n/a | 99% | beats the closing line |
| elo | Log loss | -0.0247 | -0.0431 to -0.0074 | -0.0343 to -0.0151 | 100% | beats the closing line |
| elo | Ranked probability score | -0.0043 | -0.0092 to +0.0004 | -0.0075 to -0.0012 | 96% | no detectable difference |
| poisson | Brier score | -0.0202 | -0.0306 to -0.0099 | n/a | 100% | beats the closing line |
| poisson | Log loss | -0.0355 | -0.0532 to -0.0193 | n/a | 100% | beats the closing line |
| poisson | Ranked probability score | -0.0069 | -0.0115 to -0.0025 | n/a | 100% | beats the closing line |

## How much the margin method matters

The closing line's own score under each way of taking the bookmaker's margin out of its price. The models are compared to the method named under Data.

| method | Brier score | Log loss | Ranked probability score |
| :--- | ---: | ---: | ---: |
| proportional | 0.6411 | 1.0686 | 0.2255 |
| power | 0.6452 | 1.0772 | 0.2271 |
| shin | 0.6440 | 1.0754 | 0.2266 |

## Calibration

Every match gives three forecasts, one per outcome. They are pooled, cut into ten bins of equal size, and each bin's average forecast is set against how often it happened. The error is the gap averaged over bins. The bins are in the picture and in the tables below.

|  | calibration error | forecasts |
| :--- | ---: | ---: |
| closing line | 0.0563 | 6,840 |
| base rate | 0.0225 | 6,840 |
| elo | 0.0294 | 6,840 |
| poisson | 0.0115 | 6,840 |

<details><summary>closing line</summary>

| forecast | happened | 95% interval | forecasts in bin |
| ---: | ---: | ---: | ---: |
| 0.088 | 0.177 | 0.150 to 0.207 | 684 |
| 0.147 | 0.213 | 0.184 to 0.246 | 684 |
| 0.190 | 0.268 | 0.236 to 0.302 | 684 |
| 0.231 | 0.270 | 0.239 to 0.305 | 684 |
| 0.276 | 0.285 | 0.253 to 0.320 | 684 |
| 0.324 | 0.320 | 0.286 to 0.356 | 684 |
| 0.381 | 0.373 | 0.337 to 0.410 | 684 |
| 0.450 | 0.402 | 0.366 to 0.439 | 684 |
| 0.543 | 0.462 | 0.425 to 0.499 | 684 |
| 0.704 | 0.563 | 0.525 to 0.600 | 684 |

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
| base rate | 2,222 | +929.3 | +41.8% | +28.8% to +55.4% | 24.0% | 126.7% | 58.3 |
| elo | 2,182 | +937.2 | +43.0% | +30.2% to +56.3% | 29.2% | 77.6% | 44.4 |
| poisson | 2,180 | +1082.6 | +49.7% | +36.9% to +64.2% | 28.1% | 79.6% | 50.8 |

The interval comes from resampling whole weeks. If it includes zero, the profit cannot be told from luck. The edge a model expected is what it thought it would make per unit; a large gap between that and the return actually made is the sign of a model that is overconfident where it disagrees with the market.

<details><summary>Every threshold and commission (exploratory)</summary>

These cells were not chosen in advance. With this many looks, one will show a profit by luck now and then, so only the cell above counts.

| model | threshold | commission | bets | return per unit | 95% interval |
| :--- | ---: | ---: | ---: | ---: | ---: |
| base rate | 0% | 0% | 2,262 | +43.5% | +30.2% to +57.3% |
| base rate | 0% | 2% | 2,262 | +41.1% | +28.1% to +54.6% |
| base rate | 0% | 5% | 2,262 | +37.5% | +24.9% to +50.7% |
| base rate | 2% | 0% | 2,251 | +43.6% | +30.5% to +57.3% |
| base rate | 2% | 2% | 2,251 | +41.2% | +28.4% to +54.7% |
| base rate | 2% | 5% | 2,251 | +37.7% | +25.1% to +50.7% |
| base rate | 5% | 0% | 2,222 | +44.2% | +31.0% to +58.1% |
| base rate | 5% | 2% | 2,222 | +41.8% | +28.8% to +55.4% |
| base rate | 5% | 5% | 2,222 | +38.2% | +25.5% to +51.4% |
| base rate | 10% | 0% | 2,157 | +45.5% | +31.5% to +59.6% |
| base rate | 10% | 2% | 2,157 | +43.0% | +29.3% to +56.9% |
| base rate | 10% | 5% | 2,157 | +39.4% | +26.0% to +52.9% |
| elo | 0% | 0% | 2,261 | +44.3% | +31.7% to +57.5% |
| elo | 0% | 2% | 2,261 | +42.0% | +29.6% to +55.0% |
| elo | 0% | 5% | 2,261 | +38.6% | +26.6% to +51.2% |
| elo | 2% | 0% | 2,235 | +44.1% | +31.4% to +57.4% |
| elo | 2% | 2% | 2,235 | +41.8% | +29.3% to +54.8% |
| elo | 2% | 5% | 2,235 | +38.3% | +26.1% to +51.0% |
| elo | 5% | 0% | 2,182 | +45.3% | +32.3% to +58.9% |
| elo | 5% | 2% | 2,182 | +43.0% | +30.2% to +56.3% |
| elo | 5% | 5% | 2,182 | +39.5% | +27.1% to +52.5% |
| elo | 10% | 0% | 2,070 | +46.7% | +33.3% to +60.8% |
| elo | 10% | 2% | 2,070 | +44.4% | +31.2% to +58.2% |
| elo | 10% | 5% | 2,070 | +40.8% | +28.0% to +54.2% |
| poisson | 0% | 0% | 2,250 | +49.7% | +37.1% to +64.1% |
| poisson | 0% | 2% | 2,250 | +47.3% | +34.8% to +61.5% |
| poisson | 0% | 5% | 2,250 | +43.7% | +31.5% to +57.5% |
| poisson | 2% | 0% | 2,224 | +50.8% | +38.1% to +65.5% |
| poisson | 2% | 2% | 2,224 | +48.3% | +35.8% to +62.8% |
| poisson | 2% | 5% | 2,224 | +44.7% | +32.5% to +58.8% |
| poisson | 5% | 0% | 2,180 | +52.1% | +39.1% to +67.0% |
| poisson | 5% | 2% | 2,180 | +49.7% | +36.9% to +64.2% |
| poisson | 5% | 5% | 2,180 | +45.9% | +33.5% to +60.1% |
| poisson | 10% | 0% | 2,069 | +54.1% | +40.4% to +69.3% |
| poisson | 10% | 2% | 2,069 | +51.6% | +38.1% to +66.5% |
| poisson | 10% | 5% | 2,069 | +47.8% | +34.7% to +62.3% |

</details>

![Running profit](profit.png)

## Largest flagged edges

The ten biggest of poisson's flagged edges, which is the model with the lowest Brier score.

| date | match | backed | model | market | odds | edge | happened |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| 2026-03-14 | Team 06 v Team 08 | away | 20.1% | 1.6% | 59.41 | +1091.4% | no |
| 2025-12-20 | Team 08 v Team 11 | home | 42.3% | 4.0% | 24.02 | +916.2% | no |
| 2020-11-07 | Team 03 v Team 11 | draw | 20.1% | 2.2% | 43.55 | +773.4% | no |
| 2025-11-22 | Team 14 v Team 13 | away | 7.8% | 0.9% | 111.67 | +766.9% | no |
| 2023-12-02 | Team 06 v Team 19 | away | 36.7% | 4.4% | 21.86 | +702.2% | no |
| 2024-10-26 | Team 14 v Team 02 | away | 32.1% | 4.3% | 22.12 | +609.7% | no |
| 2025-11-01 | Team 08 v Team 06 | draw | 23.6% | 3.3% | 29.06 | +586.9% | no |
| 2022-02-26 | Team 08 v Team 12 | away | 18.4% | 3.0% | 31.77 | +484.8% | yes |
| 2024-12-14 | Team 06 v Team 15 | away | 14.9% | 2.4% | 39.37 | +484.8% | no |
| 2024-08-17 | Team 15 v Team 02 | draw | 31.4% | 5.1% | 18.58 | +483.5% | yes |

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
