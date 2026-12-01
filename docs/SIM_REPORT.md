# Backtest: betting the market-blind model at the opener

This is the market-blind arm of the walk-forward spread backtest, and its companion, [SIM_REPORT_OFFSET.md](SIM_REPORT_OFFSET.md), bets the corrected line through the same machinery on the same games. Every figure on this page was recomputed on 2026-12-01 from the data behind the [engine](ENGINE.md) and [strategies](STRATEGIES.md) pages: opening lines repaired for 2024-25, the model's pieces weighted from earlier seasons only, and every game priced on what was known the evening before, when the opener posts.

## The strategy

A margin model that never sees a price forecasts every regular-season game, and a bet is placed when its forecast is far enough from the opening spread. Each bet is one unit at −110 on one side of one game, placed at the opener and held to the final score, with no hedge and no exit. How far the forecast must be from the spread, which sides qualify and which part of the season is played are chosen before each season from a fixed menu of 600 configurations, using earlier seasons only, and nothing is refitted on the season being scored.

## Results, 2019-26

Seven seasons, 801 bets. Dollar figures assume a flat $10,000 a bet and the best price among nine books; only 2023-24 has several books actually observed at the open, so the one-book figures further down are the ones that were really available.

| Window | Betting days | Net | Per day | Sharpe | Winning days | Largest drawdown | Bets a day | Return per dollar staked |
|---|---|---|---|---|---|---|---|---|
| 2019-20 to 2021-22 | 238 | $19,549 | $82 | 0.1 | 47% | −$166,174 | 1.4 | +0.6% |
| 2022-23 to 2025-26 | 306 | $785,292 | $2,566 | 2.0 | 61% | −$93,320 | 1.5 | +16.6% |
| **All seven seasons** | **544** | **$804,841** | **$1,479** | **1.2** | **55%** | **−$166,174** | **1.5** | **+10.1%** |

![equity](../charts/sim_report_equity.png)

The two halves could hardly be more different: the first three seasons broke even after a drawdown of $166,174, and the last four made almost all of the money. Those four are also among the seasons the model's pieces were designed on.

## By season

| Season | Bets | Return, one book | Return, nine books | Net at $10,000 a bet | Sharpe | Winning days |
|---|---|---|---|---|---|---|
| 2019-20 | 104 | −2.6% | −0.5% | −$5,099 | −0.1 | 46% |
| 2020-21 | 82 | −5.7% | −4.4% | −$36,236 | −0.4 | 46% |
| 2021-22 | 142 | +2.9% | +4.3% | $60,885 | 0.6 | 48% |
| 2022-23 | 109 | +14.8% | +16.1% | $175,603 | 2.0 | 61% |
| 2023-24 | 122 | +4.9% | +9.8% | $119,371 | 1.2 | 59% |
| 2024-25 | 144 | +23.3% | +25.7% | $369,749 | 3.5 | 67% |
| 2025-26 | 98 | +5.2% | +12.3% | $120,568 | 1.3 | 58% |
| **All** | **801** | **+7.2%** | **+10.1%** | **$804,841** | **1.2** | **55%** |

Five of seven seasons are profitable, and 2024-25 alone supplies 46% of the total. Averaging the seasons equally gives +9.0% at nine books with a 95% interval of −0.5% to +18.5%, and +6.1% at one book with an interval of −3.1% to +15.3%; both contain zero.

## All fourteen seasons

| Season | Bets | Return, nine books | Net at $10,000 a bet | Sharpe | Winning days |
|---|---|---|---|---|---|
| 2012-13 | 117 | +13.4% | $156,748 | 1.5 | 53% |
| 2013-14 | 123 | +1.6% | $20,203 | 0.2 | 44% |
| 2014-15 | 181 | +7.9% | $142,449 | 1.1 | 48% |
| 2015-16 | 116 | −6.0% | −$69,690 | −0.7 | 45% |
| 2016-17 | 92 | +1.6% | $14,319 | 0.2 | 51% |
| 2017-18 | 151 | +6.2% | $94,331 | 0.8 | 46% |
| 2018-19 | 127 | −3.7% | −$47,548 | −0.4 | 47% |
| 2019-20 to 2025-26 | 801 | +10.1% | $804,841 | 1.2 | 55% |
| **All** | **1,708** | **+6.5%** | **$1,115,653** | **0.8** | **51%** |

Ten of fourteen seasons are profitable, with a largest drawdown of $186,297, and the interval on the season average is +0.9% to +11.2% at nine books and −1.4% to +8.3% at one. Daily injury reports begin on 2018-12-17; before that date the model's availability input is rebuilt from box scores, which is why the seven seasons above are the main frame and these fourteen are context.

## What line shopping adds

The same bets, priced at the best of one to nine books.

| Books | 2019-26 | 2012-26 |
|---|---|---|
| 1, as observed | +7.2% | +4.1% |
| 2 | +8.2% | +4.9% |
| 5 | +9.4% | +5.9% |
| 9 | +10.1% | +6.5% |
| 9, with a charge for prices far from the next book | +9.1% | +5.9% |

The ladder flattens quickly because books often post the same number. Several books were actually observed at the open in only one of the last seven seasons (2023-24, at 7.7 books a game) and the rest are modelled from a single book, so the multi-book rows describe a capability the project has not demonstrated.

## By month, 2019-26

| Month | Betting days | Net | Per day | Winning days |
|---|---|---|---|---|
| October | 37 | $94,108 | $2,543 | 59% |
| November | 82 | $216,934 | $2,646 | 61% |
| December | 68 | $132,641 | $1,951 | 57% |
| January | 88 | $206,039 | $2,341 | 57% |
| February | 90 | −$149,308 | −$1,659 | 40% |
| March | 115 | $217,757 | $1,894 | 57% |
| April | 51 | $81,597 | $1,600 | 63% |

The 13 betting days in May, July and August belong to the rescheduled 2019-20 and 2020-21 seasons and add $5,072. February is the one losing month; a month table from seven seasons is not a reason to skip it, and an earlier version of this page, on older data, had December as the losing month instead.

## Against the corrected line

Over 2019-26 the two arms earn about the same, +10.1% here against +11.5% for the corrected line, but this arm does it with two losing seasons and a deeper drawdown where the other has none. Over 2023-26 this arm is ahead, +16.8% on 364 bets against +12.1% on 428. The arms share a quarter of their bets and always take the same side on those; the [companion page](SIM_REPORT_OFFSET.md#against-the-market-blind-arm) has the comparison.

## Caveats

- These are simulated bets on recorded opening prices, and no money has been staked on this strategy.
- No account limits, voided bets or price moves caused by the bets themselves are modelled.
- The model never sees a price; only the choice of which games to bet does.
- Sharpe is annualised on the days the strategy actually bets, about 78 a season, and not on 252. Counted per bet instead of per day it comes to the same 1.2.
- The pieces of the model were chosen with 2021-26 in view, even though their weights are learned only from earlier seasons, so 2026-27 is the first season the whole design has not seen.
- Opening lines come from one archive through January 2023 and from two others after it, with no season in which they overlap, and spreads for the second half of 2022-23 come from a fourth source.
