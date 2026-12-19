# Adjusting the opening spread

The independent forecast differed from the opening line by 2.29 points on average. After I combined it with the market price, that gap fell to 0.85 points. This test asks whether the smaller disagreements still help identify games to pick.

[Independent forecast](SIM_REPORT.md) · [Model details](OVERVIEW.md) · [Fixed thresholds](STRATEGIES.md) · [Variable stakes](ENGINE.md)

## The strategy

A ridge regression combines the gap, rest difference and size of the spread. It gives the gap a weight of about 0.36. The [fixed two-point rule](STRATEGIES.md#spread-rule) uses the same forecast. Here the minimum gap can change each season.

Before each season I choose among 600 combinations of gap, side and part of the season using earlier games only. Each pick risks one unit at −110 and settles at the final score. The December 1, 2026 run includes the repaired 2024–25 opening lines and uses the evening before each game as the information cutoff.

## Results, 2019-26

Across seven seasons, 702 picks returned 7.6% per unit at one book. The dollar amounts below illustrate a fixed $10,000 stake at the best of nine books. Only 2023–24 has multiple observed opening prices. For every other season, the nine-book comparison is modeled.

| Window | Betting days | Net | Per day | Sharpe | Winning days | Largest drawdown | Bets a day | Return per dollar staked |
|---|---|---|---|---|---|---|---|---|
| 2019-20 to 2021-22 | 148 | $264,177 | $1,785 | 1.2 | 55% | −$56,387 | 1.3 | +13.9% |
| 2022-23 to 2025-26 | 194 | $544,889 | $2,809 | 1.3 | 52% | −$102,840 | 2.6 | +10.6% |
| **All seven seasons** | **342** | **$809,066** | **$2,366** | **1.2** | **53%** | **−$102,840** | **2.1** | **+11.5%** |

![equity](../charts/sim_report_equity_offset.png)

Sharpe is annualised on the days the strategy actually bets, about 49 a season, and not on 252.

## By season

| Season | Bets | Return, one book | Return, nine books | Net at $10,000 a bet | Sharpe | Winning days |
|---|---|---|---|---|---|---|
| 2019-20 | 53 | +9.9% | +11.9% | $63,261 | 0.9 | 57% |
| 2020-21 | 80 | +11.0% | +12.8% | $102,059 | 1.2 | 54% |
| 2021-22 | 57 | +15.6% | +17.3% | $98,857 | 1.5 | 55% |
| 2022-23 | 84 | +2.3% | +3.0% | $25,537 | 0.3 | 45% |
| 2023-24 | 144 | +0.8% | +5.9% | $85,248 | 0.8 | 48% |
| 2024-25 | 168 | +8.0% | +14.0% | $234,776 | 1.8 | 51% |
| 2025-26 | 116 | +11.9% | +17.2% | $199,328 | 2.2 | 63% |
| **All** | **702** | **+7.6%** | **+11.5%** | **$809,066** | **1.2** | **53%** |

All seven seasons are profitable at one book and at nine, and no season supplies more than 29% of the total. Averaging the seasons equally gives +11.7% with a 95% interval of +6.7% to +16.8% at nine books, and +8.5% with an interval of +3.6% to +13.4% at one.

## How far to trust that interval

It excludes zero, which no earlier version of this backtest did, and three things argue against leaning on it.

The first is that the same backtest gave a different answer on each state of the data it was run on in November, as the table shows, and the interval contained zero on three of the five.

| Data | Bets | Return, one book | Return, nine books | Seasons in profit | 95% interval, nine books |
|---|---|---|---|---|---|
| As first published | 888 | +5.2% | +9.1% | 5 of 7 | −2.8% to +16.1% |
| 2024-25 openers repaired | 867 | +4.9% | +8.7% | 5 of 7 | −1.7% to +15.6% |
| Availability feed rebuilt | 771 | +3.3% | +5.8% | 4 of 7 | −5.4% to +18.0% |
| Pieces weighted from earlier seasons | 974 | +8.9% | +12.4% | 7 of 7 | +5.6% to +18.9% |
| Priced the evening before (this page) | 702 | +7.6% | +11.5% | 7 of 7 | +6.7% to +16.8% |

The selection procedure picks different bets each time its inputs move, so a result that swings between +5.8% and +12.4% over five honest versions of the same data is not pinned down to the width its own interval suggests.

The second is that seven seasons is a small sample for an interval built on season averages. The third is that the pieces of the model were chosen with 2021-26 in view, even though their weights are now learned only from earlier seasons, so 2026-27 remains the first season the whole design has not seen. The live record so far is on the [season page](SEASON_2026_27.md), and it is too short to confirm or contradict the backtest.

## What line shopping adds

The same 702 bets, priced at the best of one to nine books.

| Books | Return | Units |
|---|---|---|
| 1, as observed | +7.6% | +53.3 |
| 2 | +9.0% | +63.1 |
| 5 | +10.6% | +74.4 |
| 9 | +11.5% | +80.9 |
| 9, with a charge for prices far from the next book | +9.9% | +69.8 |

About two thirds of the nine-book return is already there at a single book. The multi-book rows are modelled from one observed book in every season but 2023-24, which had 7.7 books a game at the open, so they describe a capability the project has not demonstrated.

## The last three seasons

This page used to lead with 2023-26, the most recent three seasons and among those the model was designed on. On today's data that window returns +6.6% at one book and +12.1% at nine on 428 bets, with season returns of +5.9%, +14.0% and +17.2% at nine books and an interval, on three seasons, of −2.1% to +26.8%. It is reported here for continuity and is no longer the headline, because a three-season window chosen after the fact overstates what the strategy earns.

## Against the market-blind arm

| | Market-blind | Corrected line |
|---|---|---|
| 2019-26, nine books | +10.1% on 801 bets | +11.5% on 702 bets |
| 2019-26, one book | +7.2% | +7.6% |
| Seasons in profit | 5 of 7 | 7 of 7 |
| 95% interval, nine books | −0.5% to +18.5% | +6.7% to +16.8% |
| Largest drawdown, day by day | 16.6 units | 10.3 units |
| 2023-26, nine books | +16.8% on 364 bets | +12.1% on 428 bets |

Over seven seasons the two arms earn about the same and the corrected line earns it more evenly; over the last three the market-blind arm is ahead, which reverses the order this page reported before the rebuild. The arms now overlap much less than they did: they share 172 games, a quarter of this arm's bets, and take the same side on every one, while their daily returns have a correlation of +0.14. A half-and-half blend returned the same 80.7 units over 2019-26 with a quarter less day-to-day variation than either arm alone.

## By month, 2019-26

| Month | Betting days | Net | Per day | Winning days |
|---|---|---|---|---|
| October | 16 | $109,261 | $6,829 | 62% |
| November | 28 | $6,642 | $237 | 54% |
| December | 28 | −$27,648 | −$987 | 46% |
| January | 37 | $50,553 | $1,366 | 54% |
| February | 48 | $67,013 | $1,396 | 52% |
| March | 121 | $433,043 | $3,579 | 53% |
| April | 49 | $150,508 | $3,072 | 53% |

The 15 betting days in May, July and August belong to the rescheduled 2019-20 and 2020-21 seasons and add $19,692. March carries a third of the days because the procedure chose late-season configurations in each of the last three seasons, and a month table from so few seasons is not a reason to skip any month.

## Before 2019

Run over 2012-26 the arm returns +10.4% at nine books on 928 bets, with 12 of 14 seasons in profit, but it placed only 226 bets in the seven seasons before 2019-20, two of them in 2012-13. Daily injury reports begin on 2018-12-17, and before that date the model's availability input is rebuilt from box scores, so those seasons are context for the seven above and not part of the headline.

## Caveats

- These are simulated bets on recorded opening prices, and no money has been staked on this strategy.
- No account limits, voided bets or price moves caused by the bets themselves are modelled.
- Opening lines come from one archive through January 2023 and from two others after it, with no season in which they overlap, and spreads for the second half of 2022-23 come from a fourth source.
- The corrected line improves on the opener's forecast only slightly (the [overview](OVERVIEW.md#forecast-accuracy) has the table), so the return here comes from selecting a few hundred games, and a selection of that size can look good by chance.
