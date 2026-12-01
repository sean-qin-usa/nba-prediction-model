"""D278: why are the recent seasons' returns higher? Skill, volume, or the data source?
Run from the repo root. Reads the repaired frames (D277)."""
import numpy as np, pandas as pd
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40)
T = pd.read_csv("data/d266_totals_walkforward.csv.gz", dtype={"game_id": str}); A = pd.read_csv("data/session_inputs/replay/d266_preds.csv", dtype={"game_id": str}).rename(columns={"v1": "pred"})
oo = pd.read_csv("data/derived/odds_open.csv")[["game_date", "home", "away", "source"]]
def table(d, name):
    d = d.merge(oo, on=["game_date", "home", "away"], how="left"); d["bet"] = (d.pred.abs() >= 2) & (d.res != 0); d["won"] = np.sign(d.pred) * d.res > 0
    d["toward"] = np.sign(d.pred) * d.move; rc = d.res - d.move; d["won_close"] = np.where(rc == 0, np.nan, (np.sign(d.pred) * rc > 0).astype(float))
    rows = []
    for s, g in d.groupby("season"):
        b = g[g.bet]; rows.append(dict(season=s, src=g.source.mode().iat[0][:12], games=len(g), bets=len(b), bet_share=100 * len(b) / len(g), cover=100 * b.won.mean(), roi=100 * np.where(b.won, .909, -1).mean(),
                                       units=np.where(b.won, .909, -1).sum(), sd_pred=g.pred.std(), abs_move=g.move.abs().mean(), unchanged=100 * (g.move == 0).mean(), big_move=100 * (g.move.abs() >= 4).mean(),
                                       bet_toward=b.toward.mean(), cover_close=100 * b.won_close.mean()))
    r = pd.DataFrame(rows); print(f"\n== {name}: per season, rule = gap 2+ at the opener"); print(r.round(2).to_string(index=False))
    for lab, m in (("2012-13..2019-20", r.season <= "2019-20"), ("2020-21..2022-23", (r.season > "2019-20") & (r.season <= "2022-23")), ("2023-24..2025-26", r.season >= "2023-24")):
        x = r[m]; bb = d[d.bet & d.season.isin(x.season)]
        print(f"   {lab}: bets/season {x.bets.mean():6.1f} | share of games bet {x.bet_share.mean():5.1f}% | cover {100 * bb.won.mean():.1f}% | ROI {100 * np.where(bb.won, .909, -1).mean():+.1f}% | units/season {x.units.mean():+.1f} | mean |open-close| {x.abs_move.mean():.2f} | cover at close {100 * bb.won_close.mean():.1f}%")
    return d
Td = table(T, "TOTALS"); Ad = table(A, "SPREAD")
print("\n== is profit per bet higher lately, or only the number of bets? (pooled, both rules)")
B = pd.concat([Td[Td.bet][["season", "won"]], Ad[Ad.bet][["season", "won"]]]); B["era"] = np.where(B.season >= "2023-24", "2023-26", "2012-23")
for e, g in B.groupby("era"): print(f"   {e}: {len(g)} bets, {len(g) / g.season.nunique():.0f} a season, cover {100 * g.won.mean():.1f}% +- {100 * np.sqrt(g.won.mean() * (1 - g.won.mean()) / len(g)):.1f}, ROI {100 * np.where(g.won, .909, -1).mean():+.1f}%")
print("\n== second source for 2023-26 totals: Action Network opener vs the ESPN-feed opener, regular season")
fix = {"GS": "GSW", "NY": "NYK", "SA": "SAS", "NO": "NOP", "UTAH": "UTA", "WSH": "WAS"}
M = pd.concat([pd.read_csv(f"data/raw/sbr_ext/nba_open_close_{s}.csv").assign(season=s) for s in ("2023-24", "2024-25", "2025-26")]); M = M[M.season_type == "regular-season"].copy()
M["home"] = M.home_abbr.replace(fix); M["away"] = M.away_abbr.replace(fix); M["game_date"] = M.game_date_et
M["d_open"] = (M.espn_open_total - M.an_open_total).abs(); M["espn_mv"] = (M.espn_open_total - M.close_total).abs(); M["an_mv"] = (M.an_open_total - M.close_total).abs(); both = M.dropna(subset=["espn_open_total", "an_open_total", "close_total"])
both = both.reset_index(drop=True); both["espn_closer"] = both.espn_mv < both.an_mv; both["an_closer"] = both.an_mv < both.espn_mv
print(both.groupby("season").agg(games=("d_open", "size"), espn_books=("espn_n_books_open", "mean"), espn_vs_an=("d_open", "mean"), espn_open_to_close=("espn_mv", "mean"), an_open_to_close=("an_mv", "mean"), espn_closer=("espn_closer", "mean"), an_closer=("an_closer", "mean")).round(2).to_string())
M[["season", "game_date", "home", "away", "an_open_total", "espn_open_total", "an_open_spread", "espn_open_spread"]].to_csv("data/d278_second_openers.csv", index=False)
