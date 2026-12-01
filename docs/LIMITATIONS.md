# Limitations

What the results on this site do not show, as of 2026-12-01. The short version is that nothing here has been bet with real money, the backtests rest on a model whose design has not yet faced a season it did not see, and the live season so far has not confirmed them.

## Nothing is live

- **No money has been staked.** Every figure is a simulation on recorded prices or a paper bet logged at the price on screen.
- **The live record is short and mixed.** Through November 30 the totals view is 6-5 and the day-before spread view 2-4, far too few bets to read either way; they will be judged at 60 and 40 bets, on points of line captured against the close.
- **The model has not out-forecast the market this season.** Over 302 games its win probabilities trail the market's at every time of day, in each of the three periods measured, and the moneyline paper book has a winning record on heavy favourites without beating the closing line, which is the test it was registered to pass. That book lost 5.1 units in the second half of November.
- **Opening prices were not captured live before November 16.** Results for the first four weeks of the season are replays against recorded openers, and the stated opener was seldom still on screen when the price poller first looked.

## How much the backtests can be trusted

- **The model's design is not out of sample.** Its pieces were chosen with 2021-26 in view. Their weights, and every rule in the engine, are learned from earlier seasons only, but 2026-27 is the first season the whole design has not seen.
- **Results moved each time the data was repaired.** In November 2026 the backtests were rebuilt five times: for faulty 2024-25 opening lines, a rebuilt availability feed, weights learned walk-forward, a fault that had skipped the older games of three renamed franchises, and pricing on evening-before information. The engine's median season went from +65% to +53% on the last of those alone, and the walk-forward spread backtest ranged from +5.8% to +12.4% across the five versions.
- **The engine has losing seasons and deep drawdowns.** It lost 15.9% in 2017-18, and its largest drawdown at quarter Kelly is 36%.
- **The largest seasons are volume, not skill.** 2023-24 and 2024-25 compound to +154% and +332% because the engine placed nearly twice as many bets in them; per unit staked they earned about what earlier seasons did.
- **Much of the extra totals volume has not paid.** The rise in totals bets since 2023 comes mostly from one input that tracks league-wide scoring drift, and the bets that qualify only because of it won 49.6% in 2023-26.
- **Totals at a 2 to 3 point gap are break-even.** They win 52.2% of 1,535 bets, against a break-even of 52.4%; the edge in the backtest sits at 3 points and above (61.5% of 522).
- **Some findings did not repeat on fresh data** and should not be used: a mid-season window for totals, the idea that the totals edge holds only while the line stays within a point of the opener, and the first two weeks of the day-before spread view, which went 7-2 on the dates it was designed on and 4-8 after.
- **The engine's month and side inputs have no fresh sample.** Its forecast is no more accurate with them than without (log loss 0.68822 against 0.68821).

## Data

- **Injury reports begin on 2018-12-17.** Before that date, who was expected to play is rebuilt from box scores, and reports after it are dated by day and not by hour.
- **Opening lines come from different sources in different years**, with no season in which they overlap: one archive through January 2023 and two others from 2023-24.
- **Half of 2022-23 is thin.** Totals have no opening lines after 2023-01-16, and spreads for the rest of that season come from a fourth source whose lines sit further from the model.
- **Several books at the open were observed in one season only**, 2023-24. Figures at "nine books" are modelled from a single book elsewhere.
- **Player ratings are restated by their provider**, so historical ratings may carry hindsight.

## Execution

- **Backtests assume the opener can be bet.** Opening lines move within minutes: replayed over this season to November 25, the totals rule is 30-18 at the stated opener and 9-8 at the first price actually seen.
- **Every bet is priced at −110**, with no account limits, voided bets or price impact.
- **Kelly sizing assumes the win probabilities are right.** If the true edge is smaller than the backtest's, quarter Kelly is too large a stake.

## Operations

- **The live coefficients are frozen for the season.** They were fitted before the opening-line repair and before the change to evening-before pricing, and by the project's own rule they are not refitted mid-season, so the live views run a slightly older fit than the backtests describe.
- **Everything runs on one workstation.** Downtime leaves holes in the price capture, and one data source has a nightly gap.
- **The code is published but the data is not.** The game database and raw price captures are too large to include, so reproducing a backtest means rebuilding the database from public sources first.
