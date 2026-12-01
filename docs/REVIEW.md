# NBA opening-spread model and strategy review

Code, data pipeline and the full research register: **github.com/sean-qin-usa/nba-prediction-model**

*Figures recomputed on 1 December 2026 from the same data as the engine and strategies pages: 2024-25 opening lines repaired, the model's pieces weighted from earlier seasons only, and every game priced on what was known the evening before, when the opener posts.*

## Strategy

Directional bets against the opening point spread in NBA regular-season games. A market-blind margin model prices every game, and its disagreement with the opening spread is then spent, at about a third of face value, as a correction to that spread:

```
corrected line = opening line + f(model − opener, rest difference, size of the spread)
```

where `f` is a ridge regression shrunk hard toward zero and refitted each season on earlier seasons only. One side is taken when the corrected line still disagrees with the opener by more than a threshold. Every position is one side of one game at −110, entered at the open and held to the final score, with no hedge and no exit, and each bet is a flat 1 unit, so returns do not compound.

Selection is what the strategy consists of. The threshold, the sides that qualify and the part of the season that is played are chosen before each season from a fixed menu of 600 configurations, using earlier seasons only, and nothing is refitted on the season being scored. Over 2019-26 that selects 702 bets from about 8,200 games, roughly one game in twelve.

## Results, 2019-26

| Season | Bets | Units, nine books | Return, nine books | Return, one book | Sharpe |
|---|---|---|---|---|---|
| 2019-20 | 53 | +6.3 | +11.9% | +9.9% | 0.9 |
| 2020-21 | 80 | +10.2 | +12.8% | +11.0% | 1.2 |
| 2021-22 | 57 | +9.9 | +17.3% | +15.6% | 1.5 |
| 2022-23 | 84 | +2.6 | +3.0% | +2.3% | 0.3 |
| 2023-24 | 144 | +8.5 | +5.9% | +0.8% | 0.8 |
| 2024-25 | 168 | +23.5 | +14.0% | +8.0% | 1.8 |
| 2025-26 | 116 | +19.9 | +17.2% | +11.9% | 2.2 |
| **All seven** | **702** | **+80.9** | **+11.5%** | **+7.6%** | **1.2** |

Return is profit per unit staked, and Sharpe is annualised on the days the strategy bets, about 49 a season. The nine-book column takes the best price among nine books, which was observed directly only in 2023-24 (7.7 books a game at the open) and is modelled from a single book in the other seasons; the one-book column is what was actually on offer, and about two thirds of the return survives there.

![equity](../charts/review_equity.png)

*Cumulative units for both arms, flat 1 unit a bet at the opening spread and −110. The corrected line ends at +80.9 units on 702 bets with a largest drawdown of 10.3 units; betting the market-blind model directly ends at +80.5 units on 801 bets with a drawdown of 16.6.*

All seven seasons are profitable. Averaging the seasons equally gives +11.7% at nine books with a 95% interval of +6.7% to +16.8%, and +8.5% at one book with an interval of +3.6% to +13.4%. Both exclude zero, and the result should still be held loosely: the same backtest returned between +5.8% and +12.4% on five successive states of the data in November 2026, the interval contained zero on three of them, and seven seasons is a small sample.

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
| **Log loss** | 0.6073 | **0.5980** | 0.6048 | 0.6112 |

The corrected line beats the opener in six of seven seasons and recovers about a quarter of what the market learns between the open and the close. The market-blind model alone is worse than the opener in six of seven, which is why the strategy is built as a correction to the line and not as a forecast that competes with it.

## The same line, bet three ways

| | Bets | Result |
|---|---|---|
| Walk-forward selection, 2019-26 (this review) | 702 | +7.6% at one book |
| Fixed rule, corrected line 2 or more points from the opener, 2012-26 | 814 | 56.3% won, +7.4% at one book |
| Market-blind model with the same selection, 2019-26 | 801 | +7.2% at one book, two losing seasons |

The fixed rule and the walk-forward selection agree to within a fraction of a point, which is some reassurance that the return does not depend on the selection procedure. The project's betting engine combines the fixed spread rule with a totals rule and sizes bets by confidence; its results are on the engine page.

<!--PAGEBREAK-->

## Considerations

### What line shopping adds

| Books | 2019-26 return |
|---|---|
| 1, as observed | +7.6% |
| 2 | +9.0% |
| 5 | +10.6% |
| **9** | **+11.5%** |
| 9, with a charge for prices far from the next book | +9.9% |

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

Through November 2026 the live season has not confirmed the backtest. The model's win probabilities trail the market's, and a paper book of moneyline bets built on the same forecast has a winning record on heavy favourites without beating the closing line, which it was expected to do. Two paper views that bet the spread and totals rules at the price actually on screen began on 16 November and have too few bets to read; they will be judged on points of line captured against the close at 40 and 60 bets. The season page carries the record and is updated as games settle.
