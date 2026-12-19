# Predicting an NBA margin

[Backtest results](../README.md) · [Selection rules](STRATEGIES.md) · [Season log](SEASON_2026_27.md) · [Limitations](LIMITATIONS.md)

I built two estimates of the home team's winning margin. The first uses basketball data alone. The second starts with the opening spread and moves it toward the first estimate. Across 8,237 games, the adjustment improved slightly on the opener. The closing line was still the best forecast.

## The model in brief

| Piece | What it is | How it is fitted |
|---|---|---|
| Four factors | Opponent-adjusted team ratings on shooting, turnovers, offensive rebounding and free-throw rate | One ridge regression per factor, mapped to points |
| Who is playing | Each available player's rating (DARKO) times his recent minutes, weighted by the chance he plays | Injury reports as they stood before the opener; rebuilt from box scores before 2018-12-17 |
| Schedule | Home edge and back-to-backs, by team | Shrunk toward league averages |
| Late season | Teams with nothing left to play for, after game 55 | Zero before that point |
| Absences | A small adjustment per expected absence | One coefficient |

I estimate the five weights and an intercept using earlier seasons. For 2025–26 the weights in table order were 0.67, 1.14, 0.96, 0.98 and 0.76.

The second step fits a ridge regression to the gap between this forecast and the opening line, the difference in rest days and the size of the spread. A five-point gap generally moves the prediction by about a point and a half. Without an opener the code returns the basketball forecast alone.

I use the information available the evening before a game. That excludes the results of games still to be played that night.

## Forecast accuracy

I converted each margin into a win probability using a scale estimated on prior seasons. The table compares log loss for regular-season games from 2019–20 through 2025–26. Lower values mean the assigned probabilities fit the outcomes better.

![log loss by season](../charts/logloss_season_4way.png)

| | Opening line | Closing line | Corrected line | Market-blind model |
|---|---|---|---|---|
| Log loss, all games | 0.6073 | 0.5980 | 0.6047 | 0.6111 |
| Against the opener | — | −0.0093 | −0.0026 | +0.0038 |

| Season | Opening line | Closing line | Corrected line | Market-blind model |
|---|---|---|---|---|
| 2019-20 | 0.6102 | 0.6096 | 0.6106 | 0.6220 |
| 2020-21 | 0.6257 | 0.6174 | 0.6248 | 0.6340 |
| 2021-22 | 0.6170 | 0.6039 | 0.6141 | 0.6189 |
| 2022-23 | 0.6326 | 0.6239 | 0.6291 | 0.6331 |
| 2023-24 | 0.5923 | 0.5825 | 0.5901 | 0.5970 |
| 2024-25 | 0.5966 | 0.5809 | 0.5905 | 0.5911 |
| 2025-26 | 0.5800 | 0.5727 | 0.5780 | 0.5867 |

The adjustment improved on the opening line in six of seven seasons and closed roughly a quarter of the gap between opening and closing prices. The basketball forecast on its own trailed the opener in six seasons. The [2026–27 results](SEASON_2026_27.md) so far have been less encouraging.

## Data limits

![Availability of injury reports and opening lines](../charts/data_coverage.png)

Injury reports begin on December 17, 2018. For earlier games I reconstructed expected availability from box scores. That leaves seven full seasons with the intended injury feed. Historical player ratings may also include later revisions.

The opening-line archives change in 2023 without an overlapping season. After January 16, 2023 the rest of that season has no opening totals and uses a different spread source. Only 2023–24 includes several observed opening quotes per game, averaging 7.7 books. Elsewhere the nine-book comparison is a simulation based on a single observed price.

## Betting backtest

For this comparison I selected the threshold, side and part of the season using earlier seasons and risked one unit per pick at −110. The [main spread rule](STRATEGIES.md#spread-rule) instead keeps a five-point cutoff for the basketball forecast throughout.

![equity](../charts/review_equity.png)

| 2019-26 | Market-blind | Corrected line |
|---|---|---|
| Bets | 1,190 | 706 |
| Return at one book, as observed | +4.5% | +6.7% |
| Return at the best of nine books, modelled | +7.4% | +10.6% |
| Units won at nine books | +88.4 | +75.0 |
| Seasons in profit | 6 of 7 | 7 of 7 |
| 95% interval on the season average, nine books | +0.1% to +15.1% | +6.2% to +14.9% |
| Largest drawdown | 15.9 units | 10.3 units |

The corrected forecast's interval excludes zero in this run. Across five versions of the data, the estimated return moved between 5.8% and 12.4% and three intervals included zero. I also chose features after looking at recent seasons. See the [corrected forecast](SIM_REPORT_OFFSET.md#how-far-to-trust-that-interval) and [basketball forecast](SIM_REPORT.md) reports for the season-by-season comparisons.

## Which games are in the model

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

No money was staked. The backtest assumes the opening price was available for the full stake. It also allows the selection rule to change every season, so small corrections to the data can change which games qualify. The [limitations](LIMITATIONS.md) explain the effect on reported returns.

## Corrections made along the way

- The first certified backtest built its injury lists from that night's box score, which the model could not have known; the live path was clean, but the published accuracy was too good.
- The availability input used an injury report published after the opening line it was bet against. It was rebuilt to forecast who would be out from what was known at the open.
- A team-name join silently dropped rows on four occasions, and a later version of the same fault skipped every game played by three renamed franchises; all games were re-priced.
- Opening lines for October and November 2024 held alternate lines for a fifth of spreads and two fifths of totals, which had inflated one season's result many times over. They were repaired at the source and everything downstream was rebuilt.
- Backtests had priced each game with the previous night's results, which are not known when the opener posts. Both models are now priced on evening-before information, and the published returns fell.
- A confidence interval was centred on one kind of average and given the spread of another, which briefly made a result look significant.
- The betting backtest was first reported on fourteen seasons when only seven have injury reports, and its headline was later moved from the best recent three-season window to all seven.

## Code and data in this repository

The [model package](../nbapred) contains the margin and [totals](../nbapred/market/totals.py) forecasts. The [simulation](../scripts/d273/full_engine.py), [totals tracker](../scripts/totals_view.py) and [spread tracker](../scripts/early_view.py) use those forecasts in different ways. See [tests](../tests) for checks on reproducibility and the timing of inputs.

The [data directory](../data) contains smaller fitted files and paper records. Rebuilding the game database requires the [ingestion scripts](../scripts) and access to the underlying sources. Raw price captures and credentials are excluded.

For the research history, see the [decision log](DECISIONS.md), [archive](DECISIONS_ARCHIVE.md) and [failed trials](FAILURES.md). The project also records [criteria for accepting changes](GATE_POLICY_V2.md), [rules on future information](LEAKAGE.md) and [fixed inputs](CONSTANTS.md).

## Licence & disclaimer

For research and education only. The historical results don't establish a reliable betting advantage.
