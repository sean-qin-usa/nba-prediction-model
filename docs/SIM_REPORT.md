# Testing the independent margin forecast

How well would the basketball forecast do if it never saw an opening line? I used the line only after predicting the home team's margin, to decide which games qualified and to grade the picks.

[Adjusted forecast](SIM_REPORT_OFFSET.md) · [Model details](OVERVIEW.md) · [Fixed thresholds](STRATEGIES.md) · [Variable stakes](ENGINE.md)

## The strategy

I compare the predicted margin with the opening spread and take the side the model favors when the gap clears that season's cutoff.

Before each season I choose among 600 combinations of gap, side and part of the season using earlier games only. Each pick risks one unit at −110 and settles at the final score. The December 18, 2026 run includes the repaired 2024–25 opening lines and uses the evening before each game as the information cutoff.

## Results, 2019-26

Across seven seasons, 1,190 picks returned 4.5% per unit at one book. The dollar amounts below illustrate a fixed $10,000 stake at the best of nine books. Only 2023–24 has multiple observed opening prices. For every other season, the nine-book comparison is modeled.

| Window | Betting days | Net | Per day | Sharpe | Winning days | Largest drawdown | Bets a day | Return per dollar staked |
|---|---|---|---|---|---|---|---|---|
| 2019-20 to 2021-22 | 287 | $219,191 | $764 | 0.6 | 45% | −$159,265 | 1.7 | +4.4% |
| 2022-23 to 2025-26 | 393 | $664,546 | $1,691 | 1.4 | 52% | −$144,704 | 1.8 | +9.6% |
| **All seven seasons** | **680** | **$883,736** | **$1,300** | **1.1** | **49%** | **−$159,265** | **1.8** | **+7.4%** |

![equity](../charts/sim_report_equity.png)

The second half is the stronger one: the first three seasons returned +4.4% after a drawdown of $159,265, and the last four returned +9.6% and made three quarters of the money. Those four are also among the seasons the model's pieces were designed on.

## By season

| Season | Bets | Return, one book | Return, nine books | Net at $10,000 a bet | Sharpe | Winning days |
|---|---|---|---|---|---|---|
| 2019-20 | 153 | +2.4% | +3.9% | $59,732 | 0.5 | 48% |
| 2020-21 | 169 | +0.1% | +1.8% | $29,577 | 0.3 | 42% |
| 2021-22 | 173 | +6.0% | +7.5% | $129,882 | 1.2 | 46% |
| 2022-23 | 204 | +7.2% | +8.0% | $163,809 | 1.3 | 50% |
| 2023-24 | 168 | +4.6% | +9.6% | $161,933 | 1.4 | 52% |
| 2024-25 | 153 | +19.8% | +23.8% | $363,878 | 3.6 | 59% |
| 2025-26 | 170 | −7.9% | −1.5% | −$25,074 | −0.2 | 48% |
| **All** | **1,190** | **+4.5%** | **+7.4%** | **$883,736** | **1.1** | **49%** |

Six of seven seasons are profitable, and 2024-25 alone supplies 41% of the total. Averaging the seasons equally gives +7.6% at nine books with a 95% interval of +0.1% to +15.1%, and +4.6% at one book with an interval of −3.2% to +12.3%; the first barely clears zero and the second contains it.

## All fourteen seasons

| Season | Bets | Return, nine books | Net at $10,000 a bet | Sharpe | Winning days |
|---|---|---|---|---|---|
| 2012-13 | 117 | +13.4% | $156,748 | 1.5 | 53% |
| 2013-14 | 123 | +1.6% | $20,203 | 0.2 | 44% |
| 2014-15 | 163 | −2.2% | −$36,094 | −0.3 | 44% |
| 2015-16 | 266 | +2.4% | $64,775 | 0.4 | 50% |
| 2016-17 | 95 | +8.8% | $83,182 | 0.9 | 50% |
| 2017-18 | 148 | −2.2% | −$33,129 | −0.3 | 44% |
| 2018-19 | 128 | +13.7% | $175,949 | 1.6 | 51% |
| 2019-20 to 2025-26 | 1,190 | +7.4% | $883,736 | 1.1 | 49% |
| **All** | **2,230** | **+5.9%** | **$1,315,371** | **0.8** | **49%** |

Eleven of fourteen seasons are profitable, with a largest drawdown of $179,004, and the interval on the season average is +2.1% to +10.6% at nine books and −0.6% to +8.0% at one. Daily injury reports begin on 2018-12-17; before that date the model's availability input is rebuilt from box scores, which is why the seven seasons above are the main frame and these fourteen are context.

## What line shopping adds

The same bets, priced at the best of one to nine books.

| Books | 2019-26 | 2012-26 |
|---|---|---|
| 1, as observed | +4.5% | +3.3% |
| 2 | +5.5% | +4.2% |
| 5 | +6.7% | +5.3% |
| 9 | +7.4% | +5.9% |
| 9, with a charge for prices far from the next book | +6.4% | +5.2% |

The ladder flattens quickly because books often post the same number. Several books were actually observed at the open in only one of the last seven seasons (2023-24, at 7.7 books a game) and the rest are modelled from a single book, so the multi-book rows describe a capability the project has not demonstrated.

## By month, 2019-26

| Month | Betting days | Net | Per day | Winning days |
|---|---|---|---|---|
| October | 46 | $273,052 | $5,936 | 57% |
| November | 112 | $196,040 | $1,750 | 54% |
| December | 99 | $102,073 | $1,031 | 46% |
| January | 114 | $128,379 | $1,126 | 50% |
| February | 93 | −$116,446 | −$1,252 | 48% |
| March | 130 | $211,446 | $1,627 | 48% |
| April | 63 | $25,103 | $398 | 38% |

The 23 betting days in May, July and August belong to the rescheduled 2019-20 and 2020-21 seasons and add $64,090. February is the one losing month; a month table from seven seasons is not a reason to skip it, and an earlier version of this page, on older data, had December as the losing month instead.

## Against the corrected line

Over 2019-26 this arm returns less per bet, +7.4% here against +10.6% for the corrected line, and it does it with one losing season and a deeper drawdown where the other has none. Over 2023-26 this arm is also behind, +10.2% on 491 bets against +11.6% on 430. The arms share 363 games, three in ten of this arm's bets and half of the other's, and always take the same side on those; the [companion page](SIM_REPORT_OFFSET.md#against-the-market-blind-arm) has the comparison.

## Caveats

- These are simulated bets on recorded opening prices, and no money has been staked on this strategy.
- No account limits, voided bets or price moves caused by the bets themselves are modelled.
- The model never sees a price; only the choice of which games to bet does.
- Sharpe is annualised on the days the strategy actually bets, about 97 a season, and not on 252. Counted per bet instead of per day it comes to 1.0.
- The number of bets depends on how many earlier seasons the selection is tuned on. The rule that sets this compares five windows, from the last season alone to all of history, and takes the longest whose score is within about two points of the best; the last five and all of history sit almost exactly that far apart, so a small change in the inputs can move the choice. This run uses all of history and places 1,190 bets over 2019-26, where the last five seasons would have placed 799 and returned +10.1% at nine books.
- The pieces of the model were chosen with 2021-26 in view, even though their weights are learned only from earlier seasons, so 2026-27 is the first season the whole design has not seen.
- Opening lines come from one archive through January 2023 and from two others after it, with no season in which they overlap, and spreads for the second half of 2022-23 come from a fourth source.
