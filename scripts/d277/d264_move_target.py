"""Is the CLOSE a better training target than the final score for the offset layer?
Same features, same walk-forward, same ridge as D224/D225. Only the target differs."""
import numpy as np, pandas as pd
R = "."
f = pd.read_csv(f"{R}/data/ats19_frame_offset.csv.gz", dtype={"game_id": str})
f = f.dropna(subset=["m_us_blind", "open_margin", "close_margin", "margin_actual"]).copy()
f["game_date"] = pd.to_datetime(f.game_date)
import duckdb
con = duckdb.connect("data/session_inputs/replay/snap5.duckdb", read_only=True)
g = con.execute("select distinct game_date d, team_abbrev t from nba_games where game_id like '002%'").fetchdf()
g["d"] = pd.to_datetime(g.d); g = g.sort_values("d"); g["prev"] = g.groupby("t").d.shift(1)
rest = {(x.t, x.d): min((x.d - x.prev).days, 7) if pd.notna(x.prev) else 7 for x in g.itertuples()}
f["rest_diff"] = [rest.get((h, d), 7) - rest.get((a, d), 7) for h, a, d in zip(f.home, f.away, f.game_date)]
f["edge"] = f.m_us_blind - f.open_margin
f["abs_open"] = f.open_margin.abs()
f["move"] = f.close_margin - f.open_margin
f["res"] = f.margin_actual - f.open_margin
FE = ["edge", "rest_diff", "abs_open"]
print("n", len(f), "seasons", f.season.min(), f.season.max(), "| sd(final - open)", round(f.res.std(), 2), "| sd(close - open)", round(f.move.std(), 2),
      "| moved games", round((f.move != 0).mean(), 3))
def ridge(X, y, lam): return np.linalg.solve(X.T @ X + lam * np.eye(X.shape[1]), X.T @ y)
def ll(y, m, s=7.0):
    p = np.clip(1 / (1 + np.exp(-m / s)), 1e-6, 1 - 1e-6); return -(y * np.log(p) + (1 - y) * np.log(1 - p))
seas = sorted(f.season.unique()); out = []; coefs = []
for i, s in enumerate(seas):
    if i < 5: continue
    tr, te = f[f.season.isin(seas[:i])], f[f.season == s]
    Xtr, Xte = tr[FE].to_numpy(float), te[FE].to_numpy(float)
    b_out = ridge(Xtr, tr.res.to_numpy(float), 3000.0)            # shipped construction
    b_mv = ridge(Xtr, tr.move.to_numpy(float), 3000.0)            # same, target = the move
    y = (te.margin_actual > 0).astype(float).to_numpy()
    o = te.open_margin.to_numpy(float)
    out.append(dict(season=s, n=len(te), open=ll(y, o).mean(), close=ll(y, te.close_margin.to_numpy(float)).mean(),
                    blind=ll(y, te.m_us_blind.to_numpy(float)).mean(),
                    off_outcome=ll(y, o + Xte @ b_out).mean(), off_move=ll(y, o + Xte @ b_mv).mean(),
                    d_out=(ll(y, o + Xte @ b_out) - ll(y, o)).mean(), d_mv=(ll(y, o + Xte @ b_mv) - ll(y, o)).mean(),
                    mv_r2=1 - ((te.move - Xte @ b_mv) ** 2).sum() / ((te.move - te.move.mean()) ** 2).sum(),
                    corr=np.corrcoef(te.edge, te.move)[0, 1],
                    clv_pts=(np.sign(te.edge) * te.move)[te.edge.abs() > 2].mean()))
    coefs.append((s, b_out[0], b_mv[0]))
O = pd.DataFrame(out)
pd.set_option("display.width", 220)
print(O.round(4).to_string(index=False))
w = O.n / O.n.sum()
print("\nPOOLED walk-forward vs the opener (negative = better):  outcome-trained", round((O.d_out * w).sum(), 5), "| move-trained", round((O.d_mv * w).sum(), 5),
      "| close itself", round(((O.close - O.open) * w).sum(), 5))
se = lambda d: d.std(ddof=1) / np.sqrt(len(d))
print("season-clustered t: outcome-trained", round(O.d_out.mean() / se(O.d_out), 2), "| move-trained", round(O.d_mv.mean() / se(O.d_mv), 2),
      "| move minus outcome", round((O.d_mv - O.d_out).mean() / se(O.d_mv - O.d_out), 2), "| seasons move-trained better:", int((O.d_mv < O.d_out).sum()), "of", len(O))
c = pd.DataFrame(coefs, columns=["season", "b_outcome", "b_move"])
print("trust coefficient on model disagreement: outcome-trained mean", round(c.b_outcome.mean(), 3), "sd across folds", round(c.b_outcome.std(), 3),
      "| move-trained mean", round(c.b_move.mean(), 3), "sd", round(c.b_move.std(), 3))
print("share of the open->close move the three features explain (walk-forward R2):", round((O.mv_r2 * w).sum(), 4), "| corr(edge, move) pooled", round(np.corrcoef(f.edge, f.move)[0, 1], 3))
print("average points of line captured when the model disagrees by 2+ points:", round((O.clv_pts * w).sum(), 3), "pts (1 pt is roughly 3% win probability near even)")
r3 = O[O.season >= "2023-24"]; print("last 3 seasons: outcome", round(r3.d_out.mean(), 5), "move", round(r3.d_mv.mean(), 5), "corr", round(r3["corr"].mean(), 3))
