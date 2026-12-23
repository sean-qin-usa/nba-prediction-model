# NBA spreads and totals

My model does worse than the market at predicting the average NBA game. I kept working on it because of the games where the two forecasts were far apart.

Take a game where the home team opens as a four-point favorite. If the model expects it to win by nine, the gap is five points. That's enough to flag the game in the backtest. The final forecast is more conservative. It moves the market line about a third of the way toward the model, to roughly six points in this example.

[How the model works](docs/OVERVIEW.md) · [Three-page review](nba_model_and_strategy_review.pdf) · [2026–27 paper record](docs/SEASON_2026_27.md)

## How much did the opening price matter?

I picked games using the opening line, then graded the same picks twice. The closing line gives a sense of what happens when a price disappears before you can take it.

| Rule, 2012–26 | Bets | Win rate at open | Win rate at close |
| --- | ---: | ---: | ---: |
| Spread, gap of at least 5 points | 1,113 | 55.9% | 53.8% |
| Total, gap of at least 2 points | 2,057 | 54.5% | 51.4% |

At −110 odds, break-even is 52.4%. With one unit risked per pick, the spread rule returned 6.7% at the open and 2.7% at the close. The closing result is within one standard error of break-even. Totals fell below break-even at the close.

Timing matters twice here. Changing the price on a pick you've already made is different from waiting until later to choose the games. When I used later lines to select games, the spread advantage disappeared.

![Spread results by season](charts/spread_rule_by_season.png)

The backtest fits each season's weights using earlier seasons. I had already seen recent seasons when deciding which features to include. The [limitations](docs/LIMITATIONS.md) explain where the historical inputs also differ from what was available before tipoff.

## Paper results through December 22, 2026

These are picks logged as games came up, with no money staked. The spread and totals records start November 16. The moneyline record starts October 21.

| Market | Record | Net units | Average points better than close |
| --- | ---: | ---: | ---: |
| Day-before spread | 7–7 | −0.64 | +0.5 |
| Total | 20–18 | +0.21 | −0.1 |
| Moneyline | 272–127 | −10.19 | — |

The moneyline picks favor heavy favorites, and their 68.2% win rate is just under their 70.4% break-even rate. The [season log](docs/SEASON_2026_27.md#live-paper-views-from-november-16) separates these picks from historical replays. On December 11 the spread tracker switched to the season-by-season weights used above and kept the old weights for comparison.

## Further reading

The [strategy tests](docs/STRATEGIES.md) break down returns by month and by the size of the disagreement. The [betting simulation](docs/ENGINE.md) varies stakes and assumes every opening price was available in full. That optimistic assumption makes it useful as an upper bound. The [decision log](docs/DECISIONS.md) records the changes and rejected ideas behind these tests.

This is a research project. The live sample is too small to establish a betting advantage.
