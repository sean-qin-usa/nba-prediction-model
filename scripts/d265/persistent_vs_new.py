"""D266 hypothesis: the model's disagreement with the opener is two different things.
  P  = persistent: the model has rated these teams differently from the market for weeks
       (trailing opponent-adjusted gap between model margin and CLOSING line)
  Tr = new: whatever is left today
Theory: P is mostly the model's own rating error (the close has seen those games too);
Tr is where new information can be. One pre-declared construction: half-life 30 days,
ridge 3 games, within-season, strictly prior games. No grid.
"""
import numpy as np, pandas as pd, duckdb
R = "."
f = pd.read_csv(f"{R}/data/ats19_frame_offset.csv.gz", dtype={"game_id": str})
f = f.dropna(subset=["m_us_blind", "open_margin", "close_margin", "margin_actual"]).copy()
f["game_date"] = pd.to_datetime(f.game_date)
f = f.sort_values(["game_date", "game_id"]).reset_index(drop=True)
HL, LAM = 30.0, 3.0

def trailing(season_df, target):
    """Predicted `target` for each game from opponent-adjusted team effects fitted on
    strictly earlier games of the same season."""
    teams = sorted(set(season_df.home) | set(season_df.away)); ix = {t: i for i, t in enumerate(teams)}
    n = len(teams); h = season_df.home.map(ix).to_numpy(); a = season_df.away.map(ix).to_numpy()
    d = season_df.game_date.to_numpy(); y = season_df[target].to_numpy(float)
    out = np.zeros(len(season_df)); days = (d - d.min()).astype("timedelta64[D]").astype(float)
    for day in np.unique(days):
        past = days < day; cur = days == day
        if past.sum() < 20:
            continue
        w = 0.5 ** ((day - days[past]) / HL)
        X = np.zeros((past.sum(), n + 1)); r = np.arange(past.sum())
        X[r, h[past]] = 1; X[r, a[past]] -= 1; X[:, n] = 1
        P = np.eye(n + 1) * LAM; P[n, n] = 1e-6
        b = np.linalg.solve(X.T @ (X * w[:, None]) + P, X.T @ (w * y[past]))
        out[cur] = b[h[cur]] - b[a[cur]] + b[n]
    return out

f["gap_close"] = f.m_us_blind - f.close_margin
parts = []
for s, d in f.groupby("season", sort=False):
    d = d.copy()
    d["P"] = trailing(d, "gap_close")                 # persistent model-vs-market gap
    d["m_mr"] = trailing(d, "close_margin")           # where trailing closes would put this game
    parts.append(d)
f = pd.concat(parts).sort_values(["game_date", "game_id"])
f["edge"] = f.m_us_blind - f.open_margin
f["Tr"] = f.edge - f.P
f["z"] = np.where(f.m_mr != 0, f.m_mr - f.open_margin, 0.0)     # opener vs trailing market ratings
f["B"] = f.Tr - f.z
con = duckdb.connect("data/scratch/replay/snap4.duckdb", read_only=True)
g = con.execute("select distinct game_date d, team_abbrev t from nba_games where game_id like '002%'").fetchdf()
g["d"] = pd.to_datetime(g.d); g = g.sort_values("d"); g["prev"] = g.groupby("t").d.shift(1)
rest = {(x.t, x.d): min((x.d - x.prev).days, 7) if pd.notna(x.prev) else 7 for x in g.itertuples()}
f["rest_diff"] = [rest.get((h, d), 7) - rest.get((a, d), 7) for h, a, d in zip(f.home, f.away, f.game_date)]
f["abs_open"] = f.open_margin.abs()
f["res"] = f.margin_actual - f.open_margin
f["move"] = f.close_margin - f.open_margin
print("n", len(f), "| sd edge", round(f.edge.std(), 2), "| sd P", round(f.P.std(), 2), "| sd Tr", round(f.Tr.std(), 2), "| corr(P,Tr)", round(np.corrcoef(f.P, f.Tr)[0, 1], 3),
      "| share of edge variance that is persistent", round(f.P.var() / f.edge.var(), 2))
import statsmodels.api as sm
def ols(y, xs, d=f):
    return sm.OLS(d[y], sm.add_constant(d[xs])).fit(cov_type="cluster", cov_kwds={"groups": d.season})
m = ols("res", ["P", "Tr"]); mv = ols("move", ["P", "Tr"])
print(f"FINAL SCORE vs opener: persistent {m.params['P']:+.3f} ± {m.bse['P']:.3f} | new {m.params['Tr']:+.3f} ± {m.bse['Tr']:.3f}   (shipped single trust 0.357)")
print(f"LINE MOVE to close:    persistent {mv.params['P']:+.3f} ± {mv.bse['P']:.3f} | new {mv.params['Tr']:+.3f} ± {mv.bse['Tr']:.3f}")
m3 = ols("res", ["P", "B", "z"]); print("3-way (final score):", {k: f"{m3.params[k]:+.3f}±{m3.bse[k]:.3f}" for k in ["P", "B", "z"]})
def ridge(X, y, lam): return np.linalg.solve(X.T @ X + lam * np.eye(X.shape[1]), X.T @ y)
def ll(y, m, s=7.0):
    p = np.clip(1 / (1 + np.exp(-m / s)), 1e-6, 1 - 1e-6); return -(y * np.log(p) + (1 - y) * np.log(1 - p))
SPECS = {"v1 shipped": ["edge", "rest_diff", "abs_open"], "v2 split": ["P", "Tr", "rest_diff", "abs_open"], "v3 three-way": ["P", "B", "z", "rest_diff", "abs_open"]}
seas = sorted(f.season.unique()); rows = []; preds = {k: [] for k in SPECS}; keep = []
for i, s in enumerate(seas):
    if i < 5: continue
    tr, te = f[f.season.isin(seas[:i])], f[f.season == s]
    y = (te.margin_actual > 0).astype(float).to_numpy(); o = te.open_margin.to_numpy(float)
    row = dict(season=s, n=len(te), open=ll(y, o).mean(), close=ll(y, te.close_margin.to_numpy(float)).mean())
    for k, fe in SPECS.items():
        b = ridge(tr[fe].to_numpy(float), tr.res.to_numpy(float), 3000.0)
        p = te[fe].to_numpy(float) @ b; preds[k].append(p)
        row[k] = (ll(y, o + p) - ll(y, o)).mean()
        if k == "v2 split": row["b_P"], row["b_Tr"] = b[0], b[1]
    rows.append(row); keep.append(te)
O = pd.DataFrame(rows); T = pd.concat(keep)
pd.set_option("display.width", 200)
print(O.round(4).to_string(index=False))
se = lambda d: d.std(ddof=1) / np.sqrt(len(d)); w = O.n / O.n.sum()
for k in SPECS:
    print(f"{k:14} vs opener {(O[k] * w).sum():+.5f} (t {O[k].mean() / se(O[k]):+.2f}) | better than opener in {(O[k] < 0).sum()}/{len(O)} seasons")
for k in ("v2 split", "v3 three-way"):
    d = O[k] - O["v1 shipped"]; print(f"{k} minus shipped: {(d * w).sum():+.5f} (t {d.mean() / se(d):+.2f}), better in {(d < 0).sum()}/{len(O)} seasons | last 3 seasons {d.tail(3).mean():+.5f}")
print("close minus opener:", round(((O.close - O.open) * w).sum(), 5))
print("\nAGAINST THE OPENING SPREAD, walk-forward, same number of bets for each model (break-even 52.4%)")
r = T.res.to_numpy()
for k in SPECS:
    p = np.concatenate(preds[k]); T[k] = p
for top in (0.05, 0.10, 0.20):
    line = f"  top {int(top * 100):2}% biggest predicted gaps:"
    for k in SPECS:
        thr = np.quantile(np.abs(T[k]), 1 - top); msk = (np.abs(T[k]) >= thr) & (r != 0)
        won = (np.sign(T[k][msk]) * r[msk]) > 0
        by = T[msk].assign(w=won).groupby("season").w.mean()
        l3 = T[msk & (T.season >= "2023-24")].assign(w=won[T.season[msk] >= "2023-24"]).w
        line += f" | {k} {100 * won.mean():.1f}% ±{100 * np.sqrt(won.mean() * (1 - won.mean()) / len(won)):.1f} n={len(won)} ({(by > .524).sum()}/{len(by)} seasons; last3 {100 * l3.mean():.1f}%)"
    print(line)
f.to_csv("data/scratch/replay/pvt_frame.csv", index=False)
