# Face-Value: does the model beat the closing line?

Produced by `face-value 0.1.0 run --plan docs/analysis_plan.toml`.

## Result

- base rate is worse than the closing line on Brier score and on log loss.
- elo is worse than the closing line on Brier score and on log loss.
- poisson is worse than the closing line on Brier score and on log loss.

On this sample a Brier score gap smaller than about 0.0023 could not be told from zero, so a real but smaller edge would not show up. A verdict of no difference means that this run could not see one, not that there is none.

![Model score minus closing line score](skill.png)

## Data

- Files read: 45; rows read: 16,185; matches kept: 16,185; with a usable price: 16,183
- Scored: 10,707 matches from 2019-08-09 to 2025-05-25, each forecast by models that had seen only earlier matches, each league after its own warm up of earlier matches, in the table below
- Models refitted 536 times, each on matches from strictly before the window, every league on its own matches only
- Margin removed from the closing price by the shin method (the other two are shown below)
- Closing price used for 10,707 scored matches:
  - Pinnacle closing: 10,707
- Earlier price of the same bookmaker, for closing line value: 10,699 of 10,707 scored matches
- Scoring window: from 2019-08-01 to 2025-06-30
- Leak audit: passed. The newest match any model had seen was at least 1 day(s) before the match it forecast, for all 10,707 forecasts
- Input fingerprint: 075aff95486ffc48 (run.json lists each file's name and hash)
- Analysis plan: docs/analysis_plan.toml, sha256 8984021eb8d38117, last changed in commit ceefdcd0ed0786d6dfd7d8cc8d58f5fd17ca6201. The settings of this run are the plan's
- Match rows: none are in this report or its pictures, only totals, so that no source data is republished

| league | matches loaded | in the window | scored | no usable price | first scored | last scored |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| D1 | 2,754 | 1,836 | 1,836 | 0 | 2019-08-16 | 2025-05-17 |
| E0 | 3,420 | 2,280 | 2,280 | 0 | 2019-08-09 | 2025-05-25 |
| F1 | 3,171 | 2,031 | 2,031 | 0 | 2019-08-09 | 2025-05-17 |
| I1 | 3,420 | 2,280 | 2,280 | 0 | 2019-08-24 | 2025-05-25 |
| SP1 | 3,420 | 2,280 | 2,280 | 0 | 2019-08-16 | 2025-05-25 |

## Scores

Mean score per match. Lower is better.

|  | Brier score | Log loss | Ranked probability score |
| :--- | ---: | ---: | ---: |
| closing line | 0.5757 | 0.9690 | 0.1952 |
| base rate | 0.6511 | 1.0754 | 0.2313 |
| elo | 0.5930 | 0.9943 | 0.2028 |
| poisson | 0.5906 | 0.9909 | 0.2019 |

## Against the closing line

Model score minus the closing line's score on the same matches, so below zero means the model did better. The interval comes from resampling whole weeks (10,000 draws), and draws better is the share of those draws in which the model scored better. The verdict is read from the Brier score and log loss; the ranked probability score is shown for information.

The team interval is for the same difference. It lets any two matches that share a team be linked, whenever they were played, which resampling whole weeks does not allow for, and it needs many teams to be right. A verdict of beats is confirmed only where this interval is below zero on both scores too, and the result above says whether it is.

| model | score | difference | 95% interval | team interval | draws better | verdict |
| :--- | :--- | ---: | ---: | ---: | ---: | :--- |
| base rate | Brier score | +0.0754 | +0.0704 to +0.0802 | +0.0613 to +0.0894 | 0% | worse than the closing line |
| base rate | Log loss | +0.1064 | +0.0992 to +0.1135 | +0.0869 to +0.1260 | 0% | worse than the closing line |
| base rate | Ranked probability score | +0.0361 | +0.0337 to +0.0384 | +0.0293 to +0.0428 | 0% | worse than the closing line |
| elo | Brier score | +0.0172 | +0.0146 to +0.0199 | +0.0153 to +0.0192 | 0% | worse than the closing line |
| elo | Log loss | +0.0254 | +0.0215 to +0.0292 | +0.0224 to +0.0284 | 0% | worse than the closing line |
| elo | Ranked probability score | +0.0076 | +0.0064 to +0.0088 | +0.0068 to +0.0084 | 0% | worse than the closing line |
| poisson | Brier score | +0.0148 | +0.0126 to +0.0172 | +0.0132 to +0.0165 | 0% | worse than the closing line |
| poisson | Log loss | +0.0219 | +0.0185 to +0.0254 | +0.0195 to +0.0244 | 0% | worse than the closing line |
| poisson | Ranked probability score | +0.0067 | +0.0057 to +0.0078 | +0.0059 to +0.0075 | 0% | worse than the closing line |

## By season

The same comparison as above, made inside each season: model score minus the closing line's, so below zero means the model did better. One season is a small sample and its interval is wide, so the signs across the seasons say more than any single row. The list under the table counts the seasons in which each model's average was below the closing line's on both scores. That counts signs and is not a test.

| season | matches | model | Brier | 95% interval | log loss | 95% interval |
| :--- | ---: | :--- | ---: | ---: | ---: | ---: |
| 2019/20 | 1,725 | base rate | +0.0688 | +0.0551 to +0.0821 | +0.0964 | +0.0762 to +0.1155 |
| 2019/20 | 1,725 | elo | +0.0193 | +0.0141 to +0.0249 | +0.0272 | +0.0187 to +0.0359 |
| 2019/20 | 1,725 | poisson | +0.0120 | +0.0068 to +0.0174 | +0.0168 | +0.0083 to +0.0254 |
| 2020/21 | 1,826 | base rate | +0.0812 | +0.0718 to +0.0912 | +0.1112 | +0.0982 to +0.1251 |
| 2020/21 | 1,826 | elo | +0.0184 | +0.0103 to +0.0262 | +0.0268 | +0.0152 to +0.0382 |
| 2020/21 | 1,826 | poisson | +0.0181 | +0.0117 to +0.0244 | +0.0258 | +0.0168 to +0.0345 |
| 2021/22 | 1,826 | base rate | +0.0710 | +0.0610 to +0.0811 | +0.0998 | +0.0847 to +0.1151 |
| 2021/22 | 1,826 | elo | +0.0150 | +0.0107 to +0.0193 | +0.0218 | +0.0157 to +0.0279 |
| 2021/22 | 1,826 | poisson | +0.0113 | +0.0062 to +0.0167 | +0.0165 | +0.0088 to +0.0245 |
| 2022/23 | 1,826 | base rate | +0.0624 | +0.0513 to +0.0728 | +0.0889 | +0.0724 to +0.1044 |
| 2022/23 | 1,826 | elo | +0.0122 | +0.0059 to +0.0180 | +0.0204 | +0.0111 to +0.0291 |
| 2022/23 | 1,826 | poisson | +0.0142 | +0.0090 to +0.0193 | +0.0219 | +0.0144 to +0.0293 |
| 2023/24 | 1,752 | base rate | +0.0862 | +0.0740 to +0.0979 | +0.1248 | +0.1073 to +0.1414 |
| 2023/24 | 1,752 | elo | +0.0180 | +0.0113 to +0.0247 | +0.0256 | +0.0157 to +0.0356 |
| 2023/24 | 1,752 | poisson | +0.0170 | +0.0118 to +0.0222 | +0.0259 | +0.0181 to +0.0339 |
| 2024/25 | 1,752 | base rate | +0.0829 | +0.0695 to +0.0958 | +0.1181 | +0.0989 to +0.1363 |
| 2024/25 | 1,752 | elo | +0.0208 | +0.0142 to +0.0274 | +0.0307 | +0.0209 to +0.0407 |
| 2024/25 | 1,752 | poisson | +0.0164 | +0.0103 to +0.0222 | +0.0247 | +0.0161 to +0.0330 |

- base rate: below the closing line on both scores in 0 of 6 seasons
- elo: below the closing line on both scores in 0 of 6 seasons
- poisson: below the closing line on both scores in 0 of 6 seasons

## By league

The same comparison as above, made inside each league: model score minus the closing line's, so below zero means the model did better. One league is a small sample and its interval is wide, so the signs across the leagues say more than any single row. The list under the table counts the leagues in which each model's average was below the closing line's on both scores. That counts signs and is not a test.

| league | matches | model | Brier | 95% interval | log loss | 95% interval |
| :--- | ---: | :--- | ---: | ---: | ---: | ---: |
| D1 | 1,836 | base rate | +0.0692 | +0.0564 to +0.0823 | +0.0970 | +0.0782 to +0.1161 |
| D1 | 1,836 | elo | +0.0195 | +0.0135 to +0.0255 | +0.0277 | +0.0185 to +0.0369 |
| D1 | 1,836 | poisson | +0.0173 | +0.0115 to +0.0232 | +0.0245 | +0.0157 to +0.0334 |
| E0 | 2,280 | base rate | +0.0813 | +0.0701 to +0.0924 | +0.1124 | +0.0957 to +0.1287 |
| E0 | 2,280 | elo | +0.0170 | +0.0116 to +0.0224 | +0.0242 | +0.0160 to +0.0323 |
| E0 | 2,280 | poisson | +0.0148 | +0.0097 to +0.0197 | +0.0210 | +0.0133 to +0.0285 |
| F1 | 2,031 | base rate | +0.0642 | +0.0532 to +0.0749 | +0.0906 | +0.0748 to +0.1059 |
| F1 | 2,031 | elo | +0.0161 | +0.0102 to +0.0218 | +0.0253 | +0.0166 to +0.0338 |
| F1 | 2,031 | poisson | +0.0131 | +0.0079 to +0.0183 | +0.0196 | +0.0120 to +0.0271 |
| I1 | 2,280 | base rate | +0.0876 | +0.0767 to +0.0984 | +0.1255 | +0.1098 to +0.1408 |
| I1 | 2,280 | elo | +0.0177 | +0.0124 to +0.0231 | +0.0261 | +0.0181 to +0.0342 |
| I1 | 2,280 | poisson | +0.0151 | +0.0101 to +0.0201 | +0.0237 | +0.0161 to +0.0311 |
| SP1 | 2,280 | base rate | +0.0720 | +0.0610 to +0.0831 | +0.1031 | +0.0868 to +0.1194 |
| SP1 | 2,280 | elo | +0.0162 | +0.0102 to +0.0224 | +0.0240 | +0.0148 to +0.0335 |
| SP1 | 2,280 | poisson | +0.0142 | +0.0091 to +0.0194 | +0.0211 | +0.0135 to +0.0287 |

- base rate: below the closing line on both scores in 0 of 5 leagues
- elo: below the closing line on both scores in 0 of 5 leagues
- poisson: below the closing line on both scores in 0 of 5 leagues

## How much the margin method matters

The closing line's own score under each way of taking the bookmaker's margin out of its price. The models are compared to the method named under Data.

| method | Brier score | Log loss | Ranked probability score |
| :--- | ---: | ---: | ---: |
| proportional | 0.5758 | 0.9691 | 0.1953 |
| power | 0.5757 | 0.9690 | 0.1952 |
| shin | 0.5757 | 0.9690 | 0.1952 |

## Calibration

Every match gives three forecasts, one per outcome. They are pooled, cut into ten bins of equal size, and each bin's average forecast is set against how often it happened. The error is the gap averaged over bins. The bins are in the picture and in the tables below.

|  | calibration error | forecasts |
| :--- | ---: | ---: |
| closing line | 0.0038 | 32,121 |
| base rate | 0.0142 | 32,121 |
| elo | 0.0213 | 32,121 |
| poisson | 0.0077 | 32,121 |

<details><summary>closing line</summary>

| forecast | happened | 95% interval | forecasts in bin |
| ---: | ---: | ---: | ---: |
| 0.104 | 0.101 | 0.091 to 0.112 | 3,213 |
| 0.176 | 0.173 | 0.161 to 0.187 | 3,212 |
| 0.221 | 0.219 | 0.205 to 0.234 | 3,212 |
| 0.253 | 0.247 | 0.232 to 0.262 | 3,212 |
| 0.276 | 0.281 | 0.265 to 0.296 | 3,212 |
| 0.300 | 0.300 | 0.285 to 0.317 | 3,212 |
| 0.343 | 0.339 | 0.323 to 0.355 | 3,212 |
| 0.424 | 0.429 | 0.412 to 0.446 | 3,212 |
| 0.530 | 0.534 | 0.517 to 0.551 | 3,212 |
| 0.704 | 0.710 | 0.695 to 0.726 | 3,212 |

</details>

<details><summary>base rate</summary>

| forecast | happened | 95% interval | forecasts in bin |
| ---: | ---: | ---: | ---: |
| 0.230 | 0.236 | 0.222 to 0.251 | 3,213 |
| 0.247 | 0.261 | 0.246 to 0.276 | 3,212 |
| 0.260 | 0.261 | 0.246 to 0.277 | 3,212 |
| 0.276 | 0.281 | 0.266 to 0.297 | 3,212 |
| 0.297 | 0.315 | 0.299 to 0.331 | 3,212 |
| 0.315 | 0.342 | 0.326 to 0.358 | 3,212 |
| 0.360 | 0.344 | 0.327 to 0.360 | 3,212 |
| 0.439 | 0.424 | 0.407 to 0.442 | 3,212 |
| 0.450 | 0.447 | 0.430 to 0.464 | 3,212 |
| 0.459 | 0.422 | 0.405 to 0.439 | 3,212 |

</details>

<details><summary>elo</summary>

| forecast | happened | 95% interval | forecasts in bin |
| ---: | ---: | ---: | ---: |
| 0.092 | 0.120 | 0.109 to 0.132 | 3,213 |
| 0.161 | 0.190 | 0.176 to 0.204 | 3,212 |
| 0.209 | 0.234 | 0.220 to 0.249 | 3,212 |
| 0.246 | 0.272 | 0.257 to 0.287 | 3,212 |
| 0.271 | 0.269 | 0.254 to 0.285 | 3,212 |
| 0.292 | 0.283 | 0.268 to 0.299 | 3,212 |
| 0.341 | 0.341 | 0.325 to 0.358 | 3,212 |
| 0.434 | 0.433 | 0.416 to 0.450 | 3,212 |
| 0.552 | 0.517 | 0.500 to 0.534 | 3,212 |
| 0.733 | 0.674 | 0.658 to 0.690 | 3,212 |

</details>

<details><summary>poisson</summary>

| forecast | happened | 95% interval | forecasts in bin |
| ---: | ---: | ---: | ---: |
| 0.121 | 0.124 | 0.114 to 0.136 | 3,213 |
| 0.190 | 0.185 | 0.172 to 0.198 | 3,212 |
| 0.224 | 0.230 | 0.216 to 0.245 | 3,212 |
| 0.245 | 0.264 | 0.249 to 0.279 | 3,212 |
| 0.266 | 0.275 | 0.260 to 0.291 | 3,212 |
| 0.297 | 0.289 | 0.274 to 0.305 | 3,212 |
| 0.355 | 0.347 | 0.331 to 0.364 | 3,212 |
| 0.431 | 0.427 | 0.410 to 0.445 | 3,212 |
| 0.524 | 0.515 | 0.498 to 0.532 | 3,212 |
| 0.682 | 0.677 | 0.660 to 0.693 | 3,212 |

</details>

![Reliability](reliability.png)

## Edges and simulated profit

Where a model's probability times the closing odds is above one by more than a threshold, it has a flagged edge. The simulation backs the single largest edge in each match, if above 5%, with one unit at the closing odds, and takes 2% commission on net winnings. That cell was chosen before the run and is the result. Nothing is staked: no account is opened and no order is placed.

| model | bets | profit (units) | return per unit | 95% interval | hit rate | edge it expected | worst drawdown |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| base rate | 10,352 | -918.1 | -8.9% | -12.6% to -5.1% | 21.4% | 98.9% | 1018.6 |
| elo | 8,209 | -573.8 | -7.0% | -10.4% to -3.5% | 34.9% | 23.7% | 683.5 |
| poisson | 8,718 | -612.9 | -7.0% | -11.2% to -2.8% | 27.5% | 27.0% | 735.2 |

The interval comes from resampling whole weeks. If it includes zero, the profit cannot be told from luck. The edge a model expected is what it thought it would make per unit; a large gap between that and the return actually made is the sign of a model that is overconfident where it disagrees with the market.

<details><summary>Every threshold and commission (exploratory)</summary>

These cells were not chosen in advance. With this many looks, one will show a profit by luck now and then, so only the cell above counts.

| model | threshold | commission | bets | return per unit | 95% interval |
| :--- | ---: | ---: | ---: | ---: | ---: |
| base rate | 0% | 0% | 10,670 | -7.3% | -11.1% to -3.6% |
| base rate | 0% | 2% | 10,670 | -8.8% | -12.4% to -5.1% |
| base rate | 0% | 5% | 10,670 | -10.9% | -14.4% to -7.3% |
| base rate | 2% | 0% | 10,594 | -7.4% | -11.2% to -3.7% |
| base rate | 2% | 2% | 10,594 | -8.9% | -12.6% to -5.2% |
| base rate | 2% | 5% | 10,594 | -11.0% | -14.6% to -7.4% |
| base rate | 5% | 0% | 10,352 | -7.4% | -11.3% to -3.6% |
| base rate | 5% | 2% | 10,352 | -8.9% | -12.6% to -5.1% |
| base rate | 5% | 5% | 10,352 | -11.0% | -14.7% to -7.3% |
| base rate | 10% | 0% | 9,699 | -7.4% | -11.5% to -3.4% |
| base rate | 10% | 2% | 9,699 | -8.8% | -12.9% to -4.9% |
| base rate | 10% | 5% | 9,699 | -11.0% | -14.9% to -7.1% |
| elo | 0% | 0% | 10,211 | -5.6% | -8.6% to -2.4% |
| elo | 0% | 2% | 10,211 | -6.7% | -9.8% to -3.6% |
| elo | 0% | 5% | 10,211 | -8.5% | -11.4% to -5.4% |
| elo | 2% | 0% | 9,466 | -6.0% | -9.1% to -2.7% |
| elo | 2% | 2% | 9,466 | -7.2% | -10.3% to -4.0% |
| elo | 2% | 5% | 9,466 | -8.9% | -11.9% to -5.8% |
| elo | 5% | 0% | 8,209 | -5.8% | -9.2% to -2.2% |
| elo | 5% | 2% | 8,209 | -7.0% | -10.4% to -3.5% |
| elo | 5% | 5% | 8,209 | -8.8% | -12.0% to -5.3% |
| elo | 10% | 0% | 6,355 | -6.6% | -10.6% to -2.4% |
| elo | 10% | 2% | 6,355 | -7.8% | -11.8% to -3.6% |
| elo | 10% | 5% | 6,355 | -9.7% | -13.5% to -5.6% |
| poisson | 0% | 0% | 10,342 | -6.5% | -10.2% to -2.8% |
| poisson | 0% | 2% | 10,342 | -7.8% | -11.4% to -4.2% |
| poisson | 0% | 5% | 10,342 | -9.7% | -13.2% to -6.2% |
| poisson | 2% | 0% | 9,764 | -6.9% | -10.7% to -3.0% |
| poisson | 2% | 2% | 9,764 | -8.2% | -11.9% to -4.3% |
| poisson | 2% | 5% | 9,764 | -10.1% | -13.8% to -6.4% |
| poisson | 5% | 0% | 8,718 | -5.7% | -9.9% to -1.4% |
| poisson | 5% | 2% | 8,718 | -7.0% | -11.2% to -2.8% |
| poisson | 5% | 5% | 8,718 | -9.0% | -13.1% to -5.0% |
| poisson | 10% | 0% | 6,974 | -7.5% | -12.4% to -2.4% |
| poisson | 10% | 2% | 6,974 | -8.9% | -13.7% to -3.9% |
| poisson | 10% | 5% | 6,974 | -10.9% | -15.6% to -6.0% |

</details>

![Running profit](profit.png)

## Closing line value

Profit over a few thousand bets is mostly luck, because it depends on who won. This section asks something that does not: did the market come round to the model's bets before the close? Each bet is chosen from the earlier price by the rule used above (the largest edge in the match, if above 5%), and is then judged against the closing price whatever the result was. The earlier price is the same bookmaker's price from the files' earlier columns, taken some time before the closing price; the files do not say exactly when. It is present for 10,699 of the 10,707 scored matches, and only those are used here.

A model that learns only from past results cannot see the odds, so how far it disagrees with the earlier price is not tied to the news that arrives before the close. If the market moves toward its bets by more than it moves toward other sides that started at similar probabilities, the model knew something the earlier price did not.

### Did the market move toward the bets?

Movement is the rise in the fair probability of the backed side from the earlier price to the close, in percentage points, with the margin taken out of both prices by the shin method. Sides are home, draw and away.

| model | bets | sides | moved | similar sides | difference | 95% interval | verdict |
| :--- | ---: | :--- | ---: | ---: | ---: | ---: | :--- |
| base rate | 10,215 | 5,105 / 10 / 5,100 | -0.18 | 0.00 | -0.18 | -0.23 to -0.13 | moved away from the bets |
| elo | 7,792 | 4,062 / 734 / 2,996 | -0.21 | -0.02 | -0.19 | -0.27 to -0.12 | moved away from the bets |
| poisson | 8,135 | 3,514 / 186 / 4,435 | -0.22 | -0.01 | -0.21 | -0.28 to -0.15 | moved away from the bets |

### What the bets were worth at the earlier price

Worth is the return per unit staked at the earlier odds, after 2% commission on winnings, if the closing fair probability is the true one. It includes the margin in the earlier price, and so does the average for similar sides.

| model | worth | similar sides | difference | 95% interval | verdict |
| :--- | ---: | ---: | ---: | ---: | :--- |
| base rate | -6.9% | -6.2% | -0.7% | -1.0% to -0.4% | a difference too small to count |
| elo | -5.0% | -4.6% | -0.4% | -0.6% to -0.1% | a difference too small to count |
| poisson | -6.1% | -5.6% | -0.6% | -0.8% to -0.3% | a difference too small to count |

Similar sides are every side of every match, bet or not, whose earlier probability was in the same band of ten points. A price from before the close carries noise that the close does not, so how far a side moves depends on where it started, whatever any model thinks, and a big disagreement tends to sit at an extreme price. A model that mostly backed such sides would collect that drift with no skill, so the difference from the average of similar sides is what counts, and the interval is for that difference. It comes from resampling whole weeks. A move counts only if the whole interval is beyond 0.1 percentage points, and a difference in worth only if it is beyond 0.5% of the stake, because anything smaller is lost in the margin and the commission.

This is a diagnostic and not a result. The earlier price is a quote in a file, not a price anyone was sure to get, and the closing price is only an estimate of the truth. A model can also move the market toward its bets and still lose money.

<details><summary>Every margin method (exploratory)</summary>

| model | margin method | moved, difference | 95% interval | worth, difference | 95% interval |
| :--- | :--- | ---: | ---: | ---: | ---: |
| base rate | proportional | -0.18 | -0.23 to -0.13 | -0.6% | -0.9% to -0.4% |
| base rate | power | -0.18 | -0.23 to -0.13 | -0.4% | -0.7% to -0.1% |
| base rate | shin | -0.18 | -0.23 to -0.13 | -0.7% | -1.0% to -0.4% |
| elo | proportional | -0.19 | -0.26 to -0.12 | -0.4% | -0.6% to -0.1% |
| elo | power | -0.20 | -0.27 to -0.12 | -0.3% | -0.6% to -0.1% |
| elo | shin | -0.19 | -0.27 to -0.12 | -0.4% | -0.6% to -0.1% |
| poisson | proportional | -0.21 | -0.27 to -0.14 | -0.5% | -0.8% to -0.3% |
| poisson | power | -0.21 | -0.28 to -0.15 | -0.4% | -0.7% to -0.1% |
| poisson | shin | -0.21 | -0.28 to -0.15 | -0.6% | -0.8% to -0.3% |

</details>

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
