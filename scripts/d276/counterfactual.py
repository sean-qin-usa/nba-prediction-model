"""Why was 2024-25 so far out of line in the D274 engine? Replicates the +all engine and decomposes."""
import numpy as np, pandas as pd
from scipy import stats
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40)
S = "data/session_inputs"
T = pd.read_csv("data/d266_totals_walkforward.csv.gz"); A = pd.read_csv(f"{S}/replay/d266_preds.csv").rename(columns={"v1": "pred"})
U = pd.read_csv("data/odds_unified.csv.gz")[["game_id", "u_open", "u_close", "feed_src"]]
def prep(d, mkt):
    d = d[(d.pred.abs() >= 1.5) & (d.res != 0)].copy(); d["tot"] = float(mkt == "totals"); d["mkt"] = mkt
    d["won"] = ((np.sign(d.pred) * d.res) > 0).astype(float); d["gap"] = d.pred.abs(); d["game_date"] = pd.to_datetime(d.game_date); m = d.game_date.dt.month
    for k, ms in (("m_early", (10, 11)), ("m_feb", (2,)), ("m_mar", (3,)), ("m_apr", (4,))): d[k] = m.isin(ms).astype(float)
    d["under"] = ((d.pred < 0) & (mkt == "totals")).astype(float)
    d["on_fav"] = ((np.sign(d.pred) == np.sign(d.open_margin)) & (mkt == "spread")).astype(float) if mkt == "spread" else 0.0
    d["on_home"] = ((d.pred > 0) & (mkt == "spread")).astype(float)
    # line move toward the model's side, in points (move = close - open in the same sign convention as res)
    d["mv_toward"] = np.sign(d.pred) * d.move; d["absmove"] = d.move.abs()
    # same side graded at the close: res_close = res - move
    rc = d.res - d.move; d["won_close"] = np.where(rc == 0, np.nan, (np.sign(d.pred) * rc > 0).astype(float))
    return d[["season", "game_id", "game_date", "mkt", "tot", "won", "gap", "pred", "res", "move", "mv_toward", "absmove", "won_close", "m_early", "m_feb", "m_mar", "m_apr", "under", "on_fav", "on_home"]]
B = pd.concat([prep(T, "totals"), prep(A, "spread")], ignore_index=True)
B["gap_t"] = B.gap * B.tot; B["gap_s"] = B.gap * (1 - B.tot)
for k in ("m_early", "m_feb", "m_mar", "m_apr"):
    B[k + "_t"] = B[k] * B.tot; B[k + "_s"] = B[k] * (1 - B.tot)
F = ["tot", "gap_t", "gap_s"] + [k + s for k in ("m_early", "m_feb", "m_mar", "m_apr") for s in ("_t", "_s")] + ["under", "on_fav", "on_home"]
seas = sorted(B.season.unique()); b = 0.909
def fit(X, y, lam=20.0):
    mu, sd = X.mean(0), X.std(0); sd[sd == 0] = 1; Z = np.column_stack([np.ones(len(X)), (X - mu) / sd]); w = np.zeros(Z.shape[1]); R = lam * np.eye(Z.shape[1]); R[0, 0] = 0
    for _ in range(50):
        p = 1 / (1 + np.exp(-Z @ w)); g = Z.T @ (p - y) + R @ w; Hs = (Z * (p * (1 - p))[:, None]).T @ Z + R; st = np.linalg.solve(Hs, g); w -= st
        if np.abs(st).max() < 1e-8: break
    return lambda Xn: 1 / (1 + np.exp(-np.column_stack([np.ones(len(Xn)), (Xn - mu) / sd]) @ w))
parts = []
for i, s in enumerate(seas):
    if i < 3: continue
    tr = B[B.season.isin(seas[:i])]; te = B[B.season == s].copy()
    te["p"] = fit(tr[F].to_numpy(float), tr.won.to_numpy())(te[F].to_numpy(float)); te["f"] = np.maximum((te.p * b - (1 - te.p)) / b, 0) * 0.25
    te = te[te.f > 0].copy(); te["fa"] = te.f * np.minimum(1.0, 0.25 / te.groupby("game_date").f.transform("sum")); parts.append(te)
D = pd.concat(parts, ignore_index=True)
def season_ret(d, won=None):
    w = d.won.to_numpy() if won is None else won; r = np.where(w > 0, b, -1.0) * d.fa.to_numpy()
    return np.exp(np.log1p(pd.Series(r).groupby(d.game_date.to_numpy()).sum()).sum()) - 1
d = D[D.season == "2024-25"].copy()
x = d.merge(A[["game_id", "open_margin", "margin_actual"]], on="game_id", how="left").merge(U, on="game_id", how="left")
isp = (x.mkt == "spread"); has = isp & x.u_open.notna()
r2 = x.margin_actual - x.u_open; x["won_u"] = np.where(has, (np.sign(x.pred) * r2 > 0).astype(float), x.won); x["push_u"] = has & (r2 == 0)
x["gap_u"] = np.where(has, x.gap - np.sign(x.pred) * (x.u_open - x.open_margin), x.gap)
def ret(y, won, fa=None):
    fa = y.fa.to_numpy() if fa is None else fa; r = np.where(won > 0, b, -1.0) * fa
    return 100 * (np.exp(np.log1p(pd.Series(r).groupby(y.game_date.to_numpy()).sum()).sum()) - 1)
print(f"as published                                            {ret(x, x.won.to_numpy()):+8.0f}%")
fa = np.where(x.push_u, 0, x.fa); print(f"spread bets graded at the second opener (130 of 167)     {ret(x, x.won_u.to_numpy(), fa):+8.0f}%")
keep = ~(has & (x.gap_u < 1.5)); fa2 = np.where(keep & ~x.push_u, x.fa, 0)
print(f"... and dropping spread bets whose gap falls under 1.5   {ret(x, x.won_u.to_numpy(), fa2):+8.0f}%   (spread bets left {int((keep & isp).sum())}, cover {100 * x[keep & has & ~x.push_u].won_u.mean():.1f}% on {int((keep & has & ~x.push_u).sum())})")
fa3 = np.where(isp, 0, x.fa); print(f"totals only                                              {ret(x, x.won.to_numpy(), fa3):+8.0f}%")
fa4 = np.where(isp, x.fa, 0); print(f"spread only, as published                                {ret(x, x.won.to_numpy(), fa4):+8.0f}%")
nov = x.game_date.dt.month.isin([10, 11]); print(f"without October-November                                 {ret(x[~nov], x[~nov].won.to_numpy()):+8.0f}%   | October-November alone {ret(x[nov], x[nov].won.to_numpy()):+.0f}%")
print("\nOct-Nov 2024 bets:"); print(x[nov].groupby("mkt").agg(bets=("won", "size"), cover=("won", "mean"), cover_2nd_opener=("won_u", "mean"), gap=("gap", "mean"), move_toward=("mv_toward", "mean")).round(3).to_string())
print("\nhow far the recorded spread opener sat from the second opener, all 2024-25 games with both, by month:")
g = A[A.season == "2024-25"].merge(U, on="game_id"); g = g[g.u_open.notna()]; g["ad"] = (g.u_open - g.open_margin).abs(); g["mon"] = pd.to_datetime(g.game_date).dt.strftime("%Y-%m")
print(g.groupby("mon").agg(games=("ad", "size"), mean_abs_diff=("ad", "mean"), share_2pts_plus=("ad", lambda s: (s >= 2).mean())).round(2).to_string())
g3 = A[A.season == "2023-24"].merge(U, on="game_id"); g3 = g3[g3.u_open.notna()]; print(f"2023-24 for comparison: mean abs diff {(g3.u_open - g3.open_margin).abs().mean():.2f}, share 2+ pts {((g3.u_open - g3.open_margin).abs() >= 2).mean():.2f}")
print("\ntotals: no second opener held. Recorded totals opener vs close, all games, Oct-Nov vs rest, 2024-25 and neighbours:")
t = T.assign(am=T.move.abs(), early=pd.to_datetime(T.game_date).dt.month.isin([10, 11])); print((t[t.season >= "2022-23"].groupby(["season", "early"]).am.agg(["size", "mean"]).round(2)).to_string())
