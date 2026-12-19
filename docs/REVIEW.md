# NBA opening spreads in seven seasons

Moving the opening spread partway toward an independent forecast produced 706 picks in about 8,200 regular-season games. The return was 6.7% per unit at a single book. The larger figure of 10.6% assumes access to nine books, a comparison I could observe directly in only one season.

[Model inputs](OVERVIEW.md) · [Full simulation](SIM_REPORT_OFFSET.md) · [Results at later prices](STRATEGIES.md#what-survives-at-later-prices) · [Limitations](LIMITATIONS.md)

## Strategy

First I estimate the home team's margin without using a betting line. A ridge regression then uses the difference between that estimate and the opener, the teams' relative rest and the size of the spread. On average it moves the opener about a third of the way toward the model.

Before each season I use earlier seasons to select from 600 combinations of minimum gap, eligible sides and months. Each qualifying game counts as one unit at −110, held through the final score. The stakes stay fixed.

The December 18, 2026 calculation uses corrected 2024–25 opening lines and the information available the evening before each game. I fit the weights on prior seasons.

## Results, 2019-26

| Season | Bets | Units, nine books | Return, nine books | Return, one book | Sharpe |
|---|---|---|---|---|---|
| 2019-20 | 53 | +6.3 | +11.9% | +9.9% | 0.9 |
| 2020-21 | 79 | +9.3 | +11.8% | +10.0% | 1.1 |
| 2021-22 | 60 | +6.9 | +11.5% | +9.8% | 1.0 |
| 2022-23 | 84 | +2.6 | +3.0% | +2.3% | 0.3 |
| 2023-24 | 145 | +7.5 | +5.2% | +0.1% | 0.7 |
| 2024-25 | 168 | +23.5 | +14.0% | +8.0% | 1.8 |
| 2025-26 | 117 | +18.9 | +16.2% | +11.0% | 2.1 |
| **All seven** | **706** | **+75.0** | **+10.6%** | **+6.7%** | **1.2** |

Return is profit per unit staked, and Sharpe is annualised on the days the strategy bets, about 49 a season. The nine-book column takes the best price among nine books, which was observed directly only in 2023-24 (7.7 books a game at the open) and is modelled from a single book in the other seasons; the one-book column is what was actually on offer, and about two thirds of the return survives there.

![equity](../charts/review_equity.png)

*Cumulative units for both arms, flat 1 unit a bet at the opening spread and −110. The corrected line ends at +75.0 units on 706 bets with a largest drawdown of 10.3 units; betting the market-blind model directly ends at +88.4 units on 1,190 bets with a drawdown of 15.9.*

All seven seasons are profitable. Averaging the seasons equally gives +10.5% at nine books with a 95% interval of +6.2% to +14.9%, and +7.3% at one book with an interval of +3.3% to +11.3%. Both exclude zero, and the result should still be held loosely: the same backtest returned between +5.8% and +12.4% on five successive states of the data in November 2026, the interval contained zero on three of them, and seven seasons is a small sample.

<!--PAGEBREAK-->

## The model

The model outputs a margin, not a probability. A spread is itself a margin forecast, so the test against the spread needs no conversion.

| Piece | What it is | How it is fitted |
|---|---|---|
| Four factors | Opponent-adjusted ratings on shooting, turnovers, offensive rebounding and free-throw rate | One ridge regression per factor, mapped to points |
| Who is playing | Each available player's DARKO rating times recent minutes, weighted by the chance he plays | From injury reports as they stood before the opener; rebuilt from box scores before 2018-12-17 |
| Schedule | Home edge and back-to-backs | Shrunk toward league averages |
| Late season | Teams with nothing left to play for, after game 55 | Zero before that point |
| Absences | A small adjustment per expected absence | One coefficient |
| Correction layer | The adjustment applied to the opening line | Ridge on three inputs known at the open; weight on the disagreement about 0.36 |

The five pieces are added with an intercept and one multiplier each, learned from earlier seasons only; for 2025-26 the multipliers were 0.67, 1.14, 0.96, 0.98 and 0.76 in the order above. The market-blind model never receives a price, and that is enforced in the code: only the correction layer sees the opener.

The inputs are public: box scores, the daily NBA injury report, DARKO player ratings, and historical odds, the last used by the correction layer and for scoring only.

**Accuracy.** Four forecasts are scored on the same 8,237 games, 2019-20 to 2025-26, each converted to a win probability with a scale fitted on earlier seasons.

![log loss](../charts/logloss_season_4way.png)

*Log loss by season, all four forecasts on identical games. Lower is better.*

| All games, 2019-26 | Opening line | Closing line | Corrected line | Market-blind model |
|---|---|---|---|---|
| **Log loss** | 0.6073 | **0.5980** | 0.6047 | 0.6111 |

The corrected line beats the opener in six of seven seasons and recovers about a quarter of what the market learns between the open and the close. The market-blind model alone is worse than the opener in six of seven, which is why the strategy is built as a correction to the line and not as a forecast that competes with it.

## The same line, bet three ways

| | Bets | Result |
|---|---|---|
| Walk-forward selection, 2019-26 (this review) | 706 | +6.7% at one book |
| Fixed rule, corrected line 2 or more points from the opener, 2012-26 | 816 | 56.1% won, +7.1% at one book |
| Market-blind model with the same selection, 2019-26 | 1,190 | +4.5% at one book, one losing season |

The fixed rule and the walk-forward selection agree to within a fraction of a point, which is some reassurance that the return does not depend on the selection procedure. The project's betting engine combines the fixed spread rule with a totals rule and sizes bets by confidence; its results are on the engine page.

<!--PAGEBREAK-->

## Considerations

### What line shopping adds

| Books | 2019-26 return |
|---|---|
| 1, as observed | +6.7% |
| 2 | +8.1% |
| 5 | +9.7% |
| **9** | **+10.6%** |
| 9, with a charge for prices far from the next book | +9.0% |

The ladder flattens quickly, because books often post the same number.

### Method

- **Walk-forward selection.** The configuration applied to a season is chosen from a fixed menu using earlier seasons only.
- **Priced the evening before.** Each game is priced on results, ratings and injury news known the evening before it, because that is when the opener is posted.
- **Settlement only.** Bets are entered at the recorded opening spread at −110 and held to the final score; no queue, partial fill or re-pricing is modelled.
- **Regular season only.** NBA Cup group games are kept because they count in the standings.
- **Intervals by season.** Every interval is computed on season averages, so one good season cannot make a result look certain.

### Caveats

- All results are simulated, and no money has been staked.
- The model's pieces were chosen with 2021-26 in view. Their weights are learned from earlier seasons only, but 2026-27 is the first season the whole design has not seen.
- The selection procedure is unstable: it chose different bets on each of the five states of the data it was run on, and the 2019-26 return moved by more than six points across them.
- Opening lines come from different archives in different years, with no season of overlap, and several books at the open were observed in 2023-24 only.
- Opening lines move within minutes. The backtest assumes the opener can be bet, with no account limits or voided bets.

### The live season so far

Through December 17, 2026 the live season has not confirmed the backtest. The model's win probabilities trail the market's, and a paper book of moneyline bets built on the same forecast has a winning record on heavy favourites without beating the closing line, which it was expected to do. Two paper views that bet the spread and totals rules at the price actually on screen began on 16 November and have too few bets to read; they will be judged on points of line captured against the close at 40 and 60 bets. The season page carries the record and is updated as games settle.
