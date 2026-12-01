# Model overview

What the spread model is, what data it rests on, how accurate it is against the market, and what its walk-forward betting backtest returns. Every figure on this page was recomputed on 2026-12-01 from the same data as the [engine](ENGINE.md) and [strategies](STRATEGIES.md) pages; those two pages cover the betting rules now in use, including totals, and the [season page](SEASON_2026_27.md) has the live record.

## The model in brief

A market-blind model forecasts the home team's margin in every regular-season game from five pieces, and never sees a betting line.

| Piece | What it is | How it is fitted |
|---|---|---|
| Four factors | Opponent-adjusted team ratings on shooting, turnovers, offensive rebounding and free-throw rate | One ridge regression per factor, mapped to points |
| Who is playing | Each available player's rating (DARKO) times his recent minutes, weighted by the chance he plays | Injury reports as they stood before the opener; rebuilt from box scores before 2018-12-17 |
| Schedule | Home edge and back-to-backs, by team | Shrunk toward league averages |
| Late season | Teams with nothing left to play for, after game 55 | Zero before that point |
| Absences | A small adjustment per expected absence | One coefficient |

The pieces are added with an intercept and one multiplier each, and those multipliers are learned from earlier seasons only. For 2025-26 they were 0.67 on four factors, 1.14 on who is playing, 0.96 on schedule, 0.98 on the late-season term and 0.76 on absences.

The model's disagreement with the opening spread is then spent at about a third of face value, as a correction to that spread:

```
corrected line = opening line + f(model − opener, rest difference, size of the spread)
```

Two thirds of every corrected line is therefore the market's own number, which is why it can improve on the opener only by a little. The correction is a ridge regression shrunk toward zero, refitted each season on earlier seasons, and the code keeps the two layers apart: the model never receives a price, and with no opener available the correction returns the model's forecast unchanged.

Every backtest on this site prices a game on what was known the evening before it, because that is when the opening line is posted.

## Data limits

![data coverage](../charts/data_coverage.png)

- **Injury reports begin on 2018-12-17.** Before that date the "who is playing" piece runs on a feed rebuilt from box scores, so 2019-20 to 2025-26 is the only frame in which the model runs as designed, and seven seasons is a short record for anything measured season by season.
- **Opening lines come from different sources in different years**: one archive through January 2023, two others from 2023-24, and no season in which they overlap. Spreads for the second half of 2022-23 come from a fourth source, and totals have no opening lines at all for that half-season.
- **Several books at the open were observed in one season only**, 2023-24, at 7.7 books a game. Any figure quoted at "nine books" is modelled from a single observed book in the other seasons.
- **Player ratings are restated by their provider**, so the historical values used in backtests may carry some hindsight.

## Forecast accuracy

Four forecasts of the same 8,237 games, 2019-20 to 2025-26, each turned into a win probability with a scale fitted on earlier seasons. Lower is better.

![log loss by season](../charts/logloss_season_4way.png)

| | Opening line | Closing line | Corrected line | Market-blind model |
|---|---|---|---|---|
| Log loss, all games | 0.6073 | 0.5980 | 0.6048 | 0.6112 |
| Against the opener | — | −0.0093 | −0.0025 | +0.0039 |

| Season | Opening line | Closing line | Corrected line | Market-blind model |
|---|---|---|---|---|
| 2019-20 | 0.6102 | 0.6096 | 0.6106 | 0.6220 |
| 2020-21 | 0.6257 | 0.6174 | 0.6251 | 0.6348 |
| 2021-22 | 0.6170 | 0.6039 | 0.6142 | 0.6190 |
| 2022-23 | 0.6326 | 0.6239 | 0.6291 | 0.6331 |
| 2023-24 | 0.5923 | 0.5825 | 0.5902 | 0.5971 |
| 2024-25 | 0.5966 | 0.5809 | 0.5905 | 0.5911 |
| 2025-26 | 0.5800 | 0.5727 | 0.5780 | 0.5867 |

The corrected line beats the opener in six of the seven seasons and recovers about a quarter of what the market itself learns between the open and the close. The market-blind model on its own is worse than the opener in six of seven. That asymmetry is why the system is built as a correction to the line and not as a forecast that competes with it: the model does not know more than the market, but where the two disagree, the disagreement carries a little information.

This season the corrected line has not beaten the market so far; the [season page](SEASON_2026_27.md) has those numbers.

## Betting backtest

Both forecasts are bet the same way: one unit at −110 at the opening spread, on the games where the forecast is far enough from the line, with the threshold, sides and part of the season chosen before each season from earlier seasons only.

![equity](../charts/review_equity.png)

| 2019-26 | Market-blind | Corrected line |
|---|---|---|
| Bets | 801 | 702 |
| Return at one book, as observed | +7.2% | +7.6% |
| Return at the best of nine books, modelled | +10.1% | +11.5% |
| Units won at nine books | +80.5 | +80.9 |
| Seasons in profit | 5 of 7 | 7 of 7 |
| 95% interval on the season average, nine books | −0.5% to +18.5% | +6.7% to +16.8% |
| Largest drawdown | 16.6 units | 10.3 units |

The corrected line's interval excludes zero, and the [backtest page](SIM_REPORT_OFFSET.md#how-far-to-trust-that-interval) explains why that should be read cautiously: the same backtest returned between +5.8% and +12.4% on five successive states of the data in November, the interval contained zero on three of them, and the model's pieces were chosen with 2021-26 in view. The two pages with the full tables are [the corrected line](SIM_REPORT_OFFSET.md) and [the market-blind model](SIM_REPORT.md).

This backtest and the spread rule on the strategies page are two ways of betting the same corrected line. The rule there uses a fixed 2-point threshold and wins 56.3% of 814 bets over 2012-26; the version here re-chooses its threshold every season, which makes it more flexible and also less stable, since it selects different bets whenever its inputs move.

## Which games are in the model

Every model surface keeps regular-season games only, by game-id prefix.

| Prefix | Type | Games | In the model |
|---|---|---|---|
| `002` | Regular season | 35,827 | Yes |
| `004` | Playoffs | 2,440 | No |
| `001` | Preseason | 2,086 | No |
| `003` | All-Star weekend | 83 | No |
| `005` | Play-in | 37 | No |
| `006` | NBA Cup final | 3 | No, since it does not count in the standings |

NBA Cup group games are in, because they do count in the standings.

## What the results do not show

- **No money has been staked.** Every figure is a simulation on recorded prices or a paper bet.
- **The backtests assume the opener can be bet at size.** Opening lines move within minutes, and no account limits or voided bets are modelled.
- **The model's design is not out of sample before 2026-27.** Its pieces were chosen with recent seasons in view; only their weights are walk-forward.
- **Small selections can look good by chance.** A few hundred bets a season is enough for a selection procedure to find a pattern in noise, which is why every result here is reported with its losing seasons and its interval.
- **The live season does not yet agree with the backtests.** The moneyline paper book has a winning record without beating the closing line, and the two paper views that carry the spread and totals rules have too few bets to read.

The [limitations page](LIMITATIONS.md) has the full list.

## Corrections made along the way

- The first certified backtest built its injury lists from that night's box score, which the model could not have known; the live path was clean, but the published accuracy was too good.
- The availability input used an injury report published after the opening line it was bet against. It was rebuilt to forecast who would be out from what was known at the open.
- A team-name join silently dropped rows on four occasions, and a later version of the same fault skipped every game played by three renamed franchises; all games were re-priced.
- Opening lines for October and November 2024 held alternate lines for a fifth of spreads and two fifths of totals, which had inflated one season's result many times over. They were repaired at the source and everything downstream was rebuilt.
- Backtests had priced each game with the previous night's results, which are not known when the opener posts. Both models are now priced on evening-before information, and the published returns fell.
- A confidence interval was centred on one kind of average and given the spread of another, which briefly made a result look significant.
- The betting backtest was first reported on fourteen seasons when only seven have injury reports, and its headline was later moved from the best recent three-season window to all seven.

## Code and data in this repository

```
nbapred/     the spread model (four factors, who is playing, schedule, late season, the correction layer) and the totals model
scripts/     backtests, data pulls, the betting engine, the live paper views
tests/       leakage and reproducibility checks
docs/        results pages and the decision register
charts/      figures used on the pages
data/        small fitted files and this season's bet logs
```

The research record is in [DECISIONS.md](DECISIONS.md) (the register, through August 2026) and [DECISIONS_ARCHIVE.md](DECISIONS_ARCHIVE.md), with [FAILURES.md](FAILURES.md) grouping what was tried by why it failed; [GATE_POLICY_V2.md](GATE_POLICY_V2.md) sets out how a change was promoted, and [LEAKAGE.md](LEAKAGE.md) and [CONSTANTS.md](CONSTANTS.md) cover look-ahead rules and fixed constants.

The totals model is `nbapred/market/totals.py`, the betting engine is `scripts/d273/full_engine.py`, and the two live paper views are `scripts/totals_view.py` and `scripts/early_view.py`; scripts written during the season sit in folders named for the decision that produced them. The game database, raw captures and credentials are not included, so the backtests cannot be rerun from a fresh clone without first rebuilding the database with the ingest scripts, which pull from public sources.

## Licence & disclaimer

For research and educational purposes. Nothing here is betting advice, and the project's own conclusion is that nothing in it is statistically resolved.
