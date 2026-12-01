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
print("== 1. replicated engine, per season")
rows = []
for s, d in D.groupby("season"):
    rows.append(dict(season=s, bets=len(d), cover=100 * d.won.mean(), p_model=100 * d.p.mean(), stake_pct=100 * d.fa.mean(), turnover=d.fa.sum(), gap=d.gap.mean(), ret=100 * season_ret(d),
                     absmove=d.absmove.mean(), toward=d.mv_toward.mean(), cover_close=100 * d.won_close.mean()))
R = pd.DataFrame(rows); print(R.round(2).to_string(index=False))
print("\n== 2. 2024-25 vs the other ten seasons, by market")
for mk in ("totals", "spread"):
    for lab, d in (("2024-25", D[(D.season == "2024-25") & (D.mkt == mk)]), ("others ", D[(D.season != "2024-25") & (D.mkt == mk)])):
        print(f"{mk:7} {lab}: bets {len(d):5d}  cover {100 * d.won.mean():5.1f}%  model p {100 * d.p.mean():5.1f}%  gap {d.gap.mean():.2f}  |move| {d.absmove.mean():.2f}  move toward model {d.mv_toward.mean():+.2f}  cover at close {100 * d.won_close.mean():5.1f}%")
print("\n== 3. candidates (all gap>=1.5), per season: how rough was the opener")
C = B.groupby(["season", "mkt"]).agg(n=("won", "size"), cover=("won", "mean"), gap=("gap", "mean"), absmove=("absmove", "mean"), toward=("mv_toward", "mean"), cover_close=("won_close", "mean")).reset_index()
C["cover"] *= 100; C["cover_close"] *= 100
print(C[C.season >= "2021-22"].round(2).to_string(index=False))
print("\nall games (not just candidates): mean |close-open| per season")
al = pd.DataFrame({"totals": T.assign(a=T.move.abs()).groupby("season").a.mean(), "spread": A.assign(a=A.move.abs()).groupby("season").a.mean(), "tot_unchanged%": 100 * T.assign(a=T.move == 0).groupby("season").a.mean(), "tot_halfpt%": 100 * T.assign(a=(T.open_total % 1) != 0).groupby("season").a.mean()})
print(al.round(2).tail(6).to_string())
d = D[D.season == "2024-25"]
print("\n== 4. luck: 2024-25 cover vs what the engine itself expected")
exp = d.p.mean(); sd = np.sqrt((d.p * (1 - d.p)).sum()) / len(d); z = (d.won.mean() - exp) / sd
print(f"expected cover {100 * exp:.1f}%, actual {100 * d.won.mean():.1f}% on {len(d)} bets: z {z:+.2f}, one-season p {stats.norm.sf(z):.4f}, as the best of 11 seasons p {1 - (1 - stats.norm.sf(z)) ** 11:.3f}")
zs = [(g.won.mean() - g.p.mean()) / (np.sqrt((g.p * (1 - g.p)).sum()) / len(g)) for _, g in D.groupby("season")]; print("z by season:", " ".join(f"{x:+.1f}" for x in zs))
print("\n== 5. compounding: same 2024-25 bets and stakes, different cover rates (2,000 draws each)")
rng = np.random.default_rng(0)
for pc in (0.56, 0.58, 0.60, 0.614):
    sims = [season_ret(d, (rng.random(len(d)) < pc).astype(float)) for _ in range(2000)]; print(f"cover {100 * pc:.1f}% -> median season return {100 * np.median(sims):+7.0f}%  (10th-90th pct {100 * np.percentile(sims, 10):+.0f}% to {100 * np.percentile(sims, 90):+.0f}%)")
for s2 in ("2023-24", "2025-26"):
    o = D[D.season == s2]; print(f"{s2}: turnover {o.fa.sum():.1f}x bankroll, mean stake {100 * o.fa.mean():.2f}%   |  2024-25: turnover {d.fa.sum():.1f}x, mean stake {100 * d.fa.mean():.2f}%")
print("\n== 6. feed check, spreads 2024-25: same bets graded against the other opener (TeamRankings book 1)")
sp = D[(D.mkt == "spread")].merge(A[["game_id", "open_margin", "close_margin", "margin_actual"]], on="game_id").merge(U, on="game_id", how="left")
for s2 in ("2023-24", "2024-25"):
    x = sp[sp.season == s2]; h = x[x.u_open.notna()].copy()
    # open_margin is the home margin the market expects; a bet on sign(pred) wins if sign(pred)*(margin_actual - open) > 0
    h["diff"] = h.u_open - h.open_margin; r2 = h.margin_actual - h.u_open; h["won_u"] = np.where(r2 == 0, np.nan, (np.sign(h.pred) * r2 > 0).astype(float)); h["worse"] = np.sign(h.pred) * h["diff"]
    print(f"{s2}: spread bets {len(x)}, with second opener {len(h)} | cover vs engine opener {100 * h.won.mean():.1f}%  vs second opener {100 * h.won_u.mean():.1f}%  | mean |difference| {h['diff'].abs().mean():.2f} pts, second opener closer to model by {h.worse.mean():+.2f} pts, identical {100 * (h['diff'] == 0).mean():.0f}%")
    k = h[h["diff"].abs() <= 0.5]; print(f"         bets where the two openers agree within half a point: {len(k)}, cover {100 * k.won.mean():.1f}%;  disagree by more: {len(h) - len(k)}, cover {100 * h[h['diff'].abs() > 0.5].won.mean():.1f}% (vs second opener {100 * h[h['diff'].abs() > 0.5].won_u.mean():.1f}%)")
print("\n== 7. 2024-25 by month and market (cover, bets, log-growth contribution)")
d = d.assign(mon=d.game_date.dt.strftime("%Y-%m"), lg=np.log1p(np.where(d.won > 0, b, -1.0) * d.fa))
print(d.groupby("mkt").agg(bets=("won", "size"), cover=("won", "mean"), log_growth=("lg", "sum")).round(3).to_string())
print(d.groupby("mon").agg(bets=("won", "size"), cover=("won", "mean"), log_growth=("lg", "sum")).round(3).to_string())
