"""D297: why the totals rule fires more often in recent seasons. For each test season the walk-forward prediction is
intercept + sum of (coefficient x standardized input). The count of games at 2+ is recomputed with one thing at a
time held at its 2012-20 state: the model (coefficients of an early fold), the intercept alone, and each input's
spread. Also by direction, by leading input, and by opener source. Usage: TOTALS_LAG_NIGHT=1 python3 ... DB_SNAPSHOT"""
import sys, warnings, numpy as np, pandas as pd, duckdb
warnings.filterwarnings("ignore"); sys.path[:0] = ["."]
from nbapred.market import totals as tt
f = pd.read_csv("data/ats19_frame_offset.csv.gz", dtype={"game_id": str}); f["game_id"] = f.game_id.str.zfill(10)
f = f.dropna(subset=["open_total", "close_total", "open_margin"]).drop_duplicates("game_id"); f = f[(f.open_total > 150) & (f.close_total > 150)]
c = duckdb.connect(sys.argv[1], read_only=True)
pts = c.execute("select h.game_id, h.pts + a.pts total from nba_games h join nba_games a using (game_id) where h.is_home and not a.is_home and h.game_id like '002%' and h.wl is not null").fetchdf().drop_duplicates("game_id")
tg = c.execute("select game_id, team_abbrev team, game_date, season from nba_games where game_id like '002%' and season >= '2007-08' and season <= '2025-26'").fetchdf()
g = tt.add_features(f.merge(pts, on="game_id")[["season", "game_id", "game_date", "home", "away", "open_total", "close_total", "total", "open_margin"]], tg)
seas = sorted(g.season.unique()); F = tt.FEATURES; rows = []; parts = []; CO = {}
for i, sn in enumerate(seas):
    if i < 5: continue
    co = tt.fit(g[g.season.isin(seas[:i])], seas, i); CO[sn] = co; te = g[g.season == sn].copy()
    Z = (te[F].to_numpy(float) - np.array(co["mu"])) / np.array(co["sd"]); C = Z * np.array(co["beta"]); te["pred"] = co["intercept"] + C.sum(1); te["icpt"] = co["intercept"]
    for k, name in enumerate(F): te["c_" + name] = C[:, k]
    parts.append(te)
T = pd.concat(parts); T["bet"] = T.pred.abs() >= 2; T["w"] = np.where(T.res == 0, np.nan, (np.sign(T.pred) * T.res > 0).astype(float)); CC = ["c_" + k for k in F]
T["lead"] = T[CC].abs().idxmax(axis=1).str[2:]; T["feat"] = T[CC].sum(1); T["lean_only"] = T.bet & (T.feat.abs() < 2)
S = T.groupby("season").agg(games=("bet", "size"), bets=("bet", "sum"), overs=("pred", lambda x: int(((x >= 2)).sum())), unders=("pred", lambda x: int((x <= -2).sum())), icpt=("icpt", "first"), sd_pred=("pred", "std"), sd_zmkt=("c_z_mkt", "std"), sd_lg=("c_lg_bias", "std"), mean_lg=("c_lg_bias", "mean"), sd_last=("c_last_over", "std"), sd_rest=("c_rest_sum", "std"), open_total=("open_total", "mean"), absmove=("move", lambda x: x.abs().mean()), lean_only=("lean_only", "sum"))
S["share%"] = 100 * S.bets / S.games; pd.set_option("display.width", 260); print(S.round(2).to_string())
E1, E2 = T[T.season < "2020-21"], T[T.season >= "2023-24"]; n1, n2 = E1.season.nunique(), E2.season.nunique()
def share(d, pred): return 100 * (np.abs(pred) >= 2).mean()
print(f"\nshare of games at 2+: 2012-20 {share(E1, E1.pred):.1f}% | 2023-26 {share(E2, E2.pred):.1f}%   (2020-23: {share(T, T[(T.season >= '2020-21') & (T.season < '2023-24')].pred):.1f}%)")
co0 = CO["2019-20"]   # a model fitted on 2007-19 and never updated
def pred_with(d, co): return co["intercept"] + ((d[F].to_numpy(float) - np.array(co["mu"])) / np.array(co["sd"])) @ np.array(co["beta"])
print("counterfactuals for 2023-26 (share of games at 2+):")
print(f"   as run                                        {share(E2, E2.pred):.1f}%")
print(f"   model frozen at its 2019-20 fit (same inputs) {share(E2, pred_with(E2, co0)):.1f}%   | the same frozen model on 2012-20: {share(E1, pred_with(E1, co0)):.1f}%")
i0 = E1.icpt.mean(); print(f"   intercept held at its 2012-20 mean ({i0:.2f} against {E2.icpt.mean():.2f})   {share(E2, E2.pred - E2.icpt + i0):.1f}%")
for k in ("z_mkt", "lg_bias", "last_over", "rest_sum", "over5", "e_model"):
    s1, s2 = E1["c_" + k].std(), E2["c_" + k].std(); m1, m2 = E1["c_" + k].mean(), E2["c_" + k].mean(); adj = (E2["c_" + k] - m2) * s1 / s2 + m1
    print(f"   {k:10} contribution rescaled to its 2012-20 mean and spread (sd {s1:.2f} -> {s2:.2f}, mean {m1:+.2f} -> {m2:+.2f})   {share(E2, E2.pred - E2['c_' + k] + adj):.1f}%")
allp = E2.icpt.to_numpy() * 0 + i0 + sum(((E2["c_" + k] - E2["c_" + k].mean()) * E1["c_" + k].std() / E2["c_" + k].std() + E1["c_" + k].mean()) for k in F if E2["c_" + k].std() > 0)
print(f"   everything rescaled                           {share(E2, allp):.1f}%")
print("\nbets a season by leading input and era:")
L = pd.DataFrame({"2012-20": E1[E1.bet].groupby("lead").size() / n1, "2023-26": E2[E2.bet].groupby("lead").size() / n2}).fillna(0).round(1); L["cover_2012-20"] = (100 * E1[E1.bet].groupby("lead").w.mean()).round(1); L["cover_2023-26"] = (100 * E2[E2.bet].groupby("lead").w.mean()).round(1); print(L.to_string())
print("\novers/unders a season:", {"2012-20": (round((E1.pred >= 2).sum() / n1), round((E1.pred <= -2).sum() / n1)), "2023-26": (round((E2.pred >= 2).sum() / n2), round((E2.pred <= -2).sum() / n2))}, "| bets that qualify only with the lean:", round(E1.lean_only.sum() / n1), "->", round(E2.lean_only.sum() / n2))
print("raw inputs by era (sd): ", {k: (round(E1[k].std(), 2), round(E2[k].std(), 2)) for k in ("z_mkt", "lg_bias", "last_over", "over5", "e_model")}, "| mean lg_bias", round(E1.lg_bias.mean(), 2), round(E2.lg_bias.mean(), 2), "| sd of (final - close):", round((E1.total - E1.close_total).std(), 1), round((E2.total - E2.close_total).std(), 1), "| sd close-to-close of team totals proxied by sd(close - trailing closes):", round((E1.z_mkt + E1.move).std(), 2), round((E2.z_mkt + E2.move).std(), 2))
T.to_csv("data/d297/totals_contrib.csv.gz", index=False)
