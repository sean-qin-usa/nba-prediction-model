# NBA Prediction Model

A market-anchored NBA model for spreads and totals, together with the research record behind it. The shipped spread forecast is an ensemble: about two-thirds the market's opening line and one-third a market-blind model built from player ratings, minutes and availability. The model does not out-forecast the market on average. What it does is pick out the games where the opening line is furthest off, and those are the only games it bets.

## Backtest results

| | |
|---|---|
| 55.8% | Share of spread bets won when the market-blind model is 5 or more points from the opening spread, over 1,117 bets from 2012 to 2026, against a break-even of 52.4%; this is the rule the live day-before view runs. |
| +6.5% | Return per unit staked at flat one-unit stakes and -110, which comes to about 5 units a season on 80 bets; 13 of the 14 seasons made money, and resampling whole seasons puts the figure between +2.9% and +10.7%. |
| 53.7% | Share of the same bets won when they are graded at the closing line, with no line movement captured at all; that is +2.5% per unit, still positive though within one standard error of break-even. |

This is the result we would run, and it is the headline because it survives two tests the other rules do not. An opening number is not always there to be bet, so a rule has to hold up when its bets are graded at later prices: the spread rule keeps 53.7% at the close and 54.3% if no bet ever captures more than 2 points of line movement. And its line value has shown up this season at prices we actually logged, with the line moving 0.8 points toward the model across 130 games priced the day before at the best number of about six books. The bets are still chosen at the opening line; chosen against later lines the model has no edge, so the day-before entry matters even though the exact opening number does not.

The totals rule fails the first test: it wins 54.5% of 2,057 bets at the opening total but 51.4% of the same bets at the close, and this season its line value sat in opening numbers that were gone before our polls saw them. The [betting engine](docs/ENGINE.md), which combines both rules and sizes each stake to the estimated edge, compounds to a median season of +53% on the assumption that every opener is bet at size; it stays on its own page as an upper bound and is not what we would run. No capital has been deployed on any of it.

Every game is priced with what was known the evening before, which is when the opening line is posted, and every season is scored with weights learned only from the seasons before it, including the weights that combine the spread model's pieces. The choice of those pieces was still made with recent seasons in view; the rule covers 55.4% in 2012-21 and 56.2% since.

![spread rule by season](charts/spread_rule_by_season.png)

## This season, 2026-27

Paper bets logged as they happened, through December 10 (354 games played), with no real money staked.

| Bet type | Record | Win rate | Units | Per bet | Beat the close by |
|---|---|---|---|---|---|
| Totals (since Nov 16) | 14-13 | 51.9% | -0.24 | -0.01 | -0.5 points |
| Day-before spread (since Nov 16) | 6-6 | 50.0% | -0.55 | -0.05 | +0.5 points |
| Moneyline (since Oct 21) | 220-86 | 71.9% | +5.45 | +0.02 | none |

Break-even is 52.4% for totals and spreads and 71.3% for the moneyline book, which backs favourites. These samples are too small to settle anything; the [season page](docs/SEASON_2026_27.md#live-paper-views-from-november-16) lists every bet, along with replays of the weeks before the live views started.

## Pages

| Page | What it covers |
|---|---|
| [Betting engine](docs/ENGINE.md) | Every rule combined at opening lines with sized stakes: an upper bound on what the rules could return |
| [Strategies](docs/STRATEGIES.md) | Each rule's results by month and by size of disagreement, what survives at later prices, and tested explanations |
| [2026-27 season](docs/SEASON_2026_27.md) | This season out of sample: log loss against the market, every bet type, the live book |
| [Model overview](docs/OVERVIEW.md) | What the spread model is, its data limits, its accuracy against the market and its walk-forward backtest |
| [Three-page review (PDF)](nba_model_and_strategy_review.pdf) | The spread model and its backtest in three pages |
| [Decision register](docs/DECISIONS.md) | Decisions and rejections in order, through August 2026 |
| [Limitations](docs/LIMITATIONS.md) | What the results do not show |

## Status

Two paper views began on 2026-11-16, and for every spread and total they record the opening price, the price actually available and the close. A second totals arm, with coefficients refitted on the repaired 2024-25 opening lines, is logged beside the frozen one, and since December 11 the day-before spread view books its bets with the walk-forward weights used in the headline backtest, logging the original weights beside them. Nothing has been bet with real money.

## Licence & disclaimer

For research and educational purposes. Nothing here is betting advice, and the project's own conclusion is that nothing in it is statistically resolved.
