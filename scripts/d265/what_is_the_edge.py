import numpy as np, pandas as pd, statsmodels.api as sm
S = "data/scratch"
f = pd.read_csv(f"{S}/replay/pvt_frame.csv", dtype={"game_id": str}); f = f[f.season >= "2012-13"].copy()
r = f.res.to_numpy()
def cov(side, m):
    m = m & (r != 0); w = (side[m] * r[m]) > 0
    by = f[m].assign(w=w).groupby("season").w.mean()
    return f"{100 * w.mean():.1f}% ±{100 * np.sqrt(w.mean() * (1 - w.mean()) / max(len(w), 1)):.1f} n={len(w)} ({(by > .524).sum()}/{len(by)} seasons)"
print("n", len(f), "| sd model margin", round(f.m_us_blind.std(), 2), "| sd opener", round(f.open_margin.std(), 2), "| sd close", round(f.close_margin.std(), 2),
      "| corr(edge, opener)", round(np.corrcoef(f.edge, f.open_margin)[0, 1], 3))
print("\nNO MODEL AT ALL: take the underdog at the opening spread")
dog = -np.sign(f.open_margin.to_numpy()); a = f.open_margin.abs()
for lo, hi in ((0.5, 3), (3, 6), (6, 9), (9, 12), (12, 99)):
    print(f"   spread {lo}-{hi if hi < 99 else '+'}: underdog covers {cov(dog, (a >= lo) & (a < hi))}")
print(f"   home team, any spread: {cov(np.ones(len(f)), a >= 0)}")
print("\nNO MODEL: opener vs where trailing CLOSING lines would put the game (z)")
z = f.z.to_numpy(); zs = np.sign(z)
for top in (0.05, 0.10, 0.20):
    thr = np.quantile(np.abs(z[z != 0]), 1 - top); print(f"   top {int(top*100)}% |z| (>= {thr:.1f} pts): {cov(zs, (np.abs(z) >= thr))}")
print("\nSIGNALS, top 10% each, against the opener")
for k in ("edge", "Tr", "B", "P"):
    v = f[k].to_numpy(); thr = np.quantile(np.abs(v), 0.90); print(f"   {k:5} {cov(np.sign(v), np.abs(v) >= thr)}")
both = (np.sign(f.edge) == zs) & (f.edge.abs() >= 3) & (np.abs(z) >= 2)
opp = (np.sign(f.edge) != zs) & (f.edge.abs() >= 3) & (np.abs(z) >= 2)
print(f"   model 3+ AND trailing closes agree (2+): {cov(np.sign(f.edge.to_numpy()), both.to_numpy())}")
print(f"   model 3+ BUT trailing closes disagree:   {cov(np.sign(f.edge.to_numpy()), opp.to_numpy())}")
def ols(y, xs):
    return sm.OLS(f[y], sm.add_constant(f[xs])).fit(cov_type="cluster", cov_kwds={"groups": f.season})
m = ols("res", ["edge", "open_margin", "rest_diff"])
print("\nfinal score vs opener ~ edge + opener + rest:", {k: f"{m.params[k]:+.3f}±{m.bse[k]:.3f}" for k in ["edge", "open_margin", "rest_diff"]})
m = ols("res", ["P", "Tr", "open_margin"]); print("                       ~ P + Tr + opener:", {k: f"{m.params[k]:+.3f}±{m.bse[k]:.3f}" for k in ["P", "Tr", "open_margin"]})
m = ols("res", ["open_margin"]); print("                       ~ opener alone:", f"{m.params['open_margin']:+.4f}±{m.bse['open_margin']:.4f}")
e = f.edge.to_numpy(); big = np.abs(e) >= 5; s = np.sign(e)
print("\nWHERE THE 5+ DISAGREEMENTS ARE")
print(f"   model on the underdog: {cov(s, big & (s == dog))} | model on the favourite: {cov(s, big & (s == -dog))}")
print(f"   model on home: {cov(s, big & (s > 0))} | on away: {cov(s, big & (s < 0))}")
mon = pd.to_datetime(f.game_date).dt.month.to_numpy()
for lab, ms in (("Oct-Nov", (10, 11)), ("Dec-Jan", (12, 1)), ("Feb-Apr", (2, 3, 4))):
    print(f"   {lab}: {cov(s, big & np.isin(mon, ms))}")
def ridge(X, y, lam): return np.linalg.solve(X.T @ X + lam * np.eye(X.shape[1]), X.T @ y)
g = pd.read_csv(f"{S}/replay/pvt_frame.csv", dtype={"game_id": str}); seas = sorted(g.season.unique())
SP = {"v1 shipped": ["edge", "rest_diff", "abs_open"], "v4 +opener": ["P", "Tr", "rest_diff", "open_margin"], "v5 no model": ["z", "rest_diff", "open_margin"]}
pred = {k: [] for k in SP}; keep = []; d = {k: [] for k in SP}
for i, sn in enumerate(seas):
    if i < 5: continue
    tr, te = g[g.season.isin(seas[:i])], g[g.season == sn]; keep.append(te)
    y = (te.margin_actual > 0).astype(float).to_numpy(); o = te.open_margin.to_numpy(float)
    L = lambda mm: -(y * np.log(np.clip(1 / (1 + np.exp(-mm / 7.0)), 1e-6, 1)) + (1 - y) * np.log(np.clip(1 - 1 / (1 + np.exp(-mm / 7.0)), 1e-6, 1)))
    for k, fe in SP.items():
        p = te[fe].to_numpy(float) @ ridge(tr[fe].to_numpy(float), tr.res.to_numpy(float), 3000.0)
        pred[k].append(p); d[k].append((L(o + p) - L(o)).mean())
T = pd.concat(keep); rr = T.res.to_numpy(); se = lambda x: np.std(x, ddof=1) / np.sqrt(len(x))
print("\nWALK-FORWARD")
for k in SP:
    p = np.concatenate(pred[k]); dd = np.array(d[k]); line = f"   {k:12} vs opener {dd.mean():+.5f} (t {dd.mean() / se(dd):+.2f}, {int((dd < 0).sum())}/14)"
    for top in (0.05, 0.10, 0.20):
        thr = np.quantile(np.abs(p), 1 - top); m_ = (np.abs(p) >= thr) & (rr != 0); w = (np.sign(p[m_]) * rr[m_]) > 0
        line += f" | top {int(top*100)}%: {100 * w.mean():.1f}%"
    print(line)
dd = np.array(d["v4 +opener"]) - np.array(d["v1 shipped"]); print(f"   v4 minus shipped {dd.mean():+.5f} (t {dd.mean() / se(dd):+.2f}), better in {int((dd < 0).sum())}/14")
