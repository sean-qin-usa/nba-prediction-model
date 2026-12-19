# How far to trust the NBA backtests

The model was designed with recent seasons in view. I refit the weights before each season using only earlier games, but that can't undo what I knew when I chose the inputs. The 2026–27 season is the first prospective test of the overall design. All stakes are simulated.

[Model and data](OVERVIEW.md) · [Recorded picks](SEASON_2026_27.md#live-paper-views-from-november-16) · [Backtest corrections](OVERVIEW.md#corrections-made-along-the-way)

## What happened when I recorded prices as they appeared?

Through November 30, the model's win probabilities trailed the market across 302 games. The moneyline picks often won because they favored heavy favorites, yet they failed to beat the closing line and lost 5.1 units in the second half of November.

I started recording available prices for the spread and totals rules on November 16. On November 30 those picks stood at 2–4 and 6–5, respectively. The planned checks compare the prices captured with closing lines after 40 spread bets and 60 totals bets. The [season log](SEASON_2026_27.md) carries later results.

A replay through November 25 illustrates the price problem. The totals rule went 30–18 at recorded openers and 9–8 at the first prices the tracker actually saw. Changing when the tracker looked also changed which games qualified.

## How much the backtests can be trusted

Five rebuilds in November 2026 corrected opening lines, availability estimates, model weights, team-name matching and the timing of inputs. The spread return ranged from 5.8% to 12.4% across those versions. The market-blind backtest also depends on which training window its selection rule picks: the last five seasons and all of history scored within about two percentage points of each other, so a small change in the inputs can change the window, and with it the number of bets over 2019–26, about 800 with the five-season window and about 1,190 with all of history. Using only information available the evening before a game cut the combined simulation's median season from +65% to +53%; on the current inputs it is +55%.

Even in that simulation the portfolio lost 15.9% in 2017–18 and experienced a 35% peak-to-trough decline. In 2023–24 and 2024–25 it placed nearly twice as many bets as in many earlier seasons. Compounding that volume helps explain the unusually large returns of +138% and +310%.

### Results that need a fresh sample

- Totals with a two- to three-point gap won 52.2% of 1,535 bets. The 522 picks with larger gaps won 61.5%. The break-even rate was 52.4%.
- A league scoring adjustment added many picks after 2023. The games that qualified only because of that adjustment won 49.6% of the time.
- The midseason totals pattern and the proposed one-point limit on line movement failed to repeat. The early spread rule went 7–2 on the dates used to design it and 4–8 afterward.
- Adding month and side to the stake model left log loss at 0.68822. That offers little evidence of better forecasts.

## Data

Before December 17, 2018, I inferred player availability from box scores. Later reports carry dates but lack precise publication times. The provider can revise historical player ratings, which may introduce hindsight.

The opening-line archives change in 2023 with no season of overlap. Opening totals disappear after January 16 for the rest of 2022–23. A fourth source supplies spreads for that period. Only 2023–24 has opening quotes from multiple books, so the nine-book comparisons elsewhere rely on simulated prices.

## Execution

Historical spread and total simulations generally assume −110 odds and a full fill at the opener. They omit account limits, voids and price impact. Kelly sizing also depends on accurate win probabilities. Overestimating the advantage increases the stake and magnifies losses.

## Operations

The original live coefficients predate the opening-line repair. A second totals fit and the change to spread weights on December 11 are documented in the [project summary](../README.md). The historical backtest and a live record can therefore use different versions.

The price collector runs on one workstation. Downtime and a nightly gap in one source leave missing quotes. The repository includes code and smaller records. To rerun the historical tests, first rebuild the game database from the underlying sources.
