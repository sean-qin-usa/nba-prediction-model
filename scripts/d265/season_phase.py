"""D266: should trust in the model's disagreement depend on how far into the season we are?
Theory: early on the opener has little current-season evidence, while the model carries
player talent across the summer. Pre-declared split: first 42 days of the season vs after."""
import numpy as np, pandas as pd, statsmodels.api as sm
S = "data/scratch"
g = pd.read_csv(f"{S}/replay/pvt_frame.csv", dtype={"game_id": str}); g["game_date"] = pd.to_datetime(g.game_date)
g["day"] = (g.game_date - g.groupby("season").game_date.transform("min")).dt.days
g = g[~g.season.isin(["2019-20", "2020-21"]) | True]
EARLY = 42
g["early"] = (g.day < EARLY).astype(float)
g["edge_early"] = g.edge * g.early; g["edge_late"] = g.edge * (1 - g.early)
def ols(d, y, xs): return sm.OLS(d[y], sm.add_constant(d[xs])).fit(cov_type="cluster", cov_kwds={"groups": d.season})
f = g[g.season >= "2012-13"]
print("TRUST BY SEASON PHASE (final score vs opener on model disagreement), 2012-26")
for lo, hi in ((0, 14), (14, 28), (28, 42), (42, 70), (70, 110), (110, 400)):
    d = f[(f.day >= lo) & (f.day < hi)]; m = ols(d, "res", ["edge"]); mv = ols(d, "move", ["edge"])
    r = d.res.to_numpy(); e = d.edge.to_numpy(); big = (np.abs(e) >= 5) & (r != 0); w = (np.sign(e[big]) * r[big]) > 0
    print(f"   days {lo:3}-{hi:3}: n={len(d):5} trust {m.params['edge']:+.3f} ± {m.bse['edge']:.3f} | line move {mv.params['edge']:+.3f} ± {mv.bse['edge']:.3f} | sd edge {e.std():.2f} | 5+ cover {100 * w.mean():.1f}% (n={len(w)})")
m = ols(f, "res", ["edge_early", "edge_late"]); print("pooled: early", f"{m.params['edge_early']:+.3f} ± {m.bse['edge_early']:.3f}", "| late", f"{m.params['edge_late']:+.3f} ± {m.bse['edge_late']:.3f}",
      "| difference t =", round((m.params['edge_early'] - m.params['edge_late']) / np.sqrt(m.bse['edge_early']**2 + m.bse['edge_late']**2), 2))
per = []
for s, d in f.groupby("season"):
    a = sm.OLS(d.res, sm.add_constant(d[["edge_early", "edge_late"]])).fit(); per.append((s, a.params["edge_early"], a.params["edge_late"]))
p = pd.DataFrame(per, columns=["season", "early", "late"]); print("seasons with early trust above late:", int((p.early > p.late).sum()), "of", len(p), "| median early", round(p.early.median(), 3), "late", round(p.late.median(), 3))
def ridge(X, y, lam): return np.linalg.solve(X.T @ X + lam * np.eye(X.shape[1]), X.T @ y)
seas = sorted(g.season.unique())
SP = {"v1 shipped": ["edge", "rest_diff", "abs_open"], "v6 phase": ["edge_early", "edge_late", "rest_diff", "abs_open"]}
pred = {k: [] for k in SP}; keep = []; dl = {k: [] for k in SP}; co = []
for i, sn in enumerate(seas):
    if i < 5: continue
    tr, te = g[g.season.isin(seas[:i])], g[g.season == sn]; keep.append(te)
    y = (te.margin_actual > 0).astype(float).to_numpy(); o = te.open_margin.to_numpy(float)
    L = lambda mm: -(y * np.log(np.clip(1 / (1 + np.exp(-mm / 7.0)), 1e-6, 1)) + (1 - y) * np.log(np.clip(1 - 1 / (1 + np.exp(-mm / 7.0)), 1e-6, 1)))
    for k, fe in SP.items():
        b = ridge(tr[fe].to_numpy(float), tr.res.to_numpy(float), 3000.0)
        pp = te[fe].to_numpy(float) @ b; pred[k].append(pp); dl[k].append((L(o + pp) - L(o)).mean())
        if k == "v6 phase": co.append((b[0], b[1]))
T = pd.concat(keep); rr = T.res.to_numpy(); se = lambda x: np.std(x, ddof=1) / np.sqrt(len(x))
print("\nWALK-FORWARD, 14 seasons. fitted trust early/late across folds:", round(np.mean([c[0] for c in co]), 3), "/", round(np.mean([c[1] for c in co]), 3))
for k in SP:
    pp = np.concatenate(pred[k]); dd = np.array(dl[k]); line = f"   {k:11} vs opener {dd.mean():+.5f} (t {dd.mean() / se(dd):+.2f}, {int((dd < 0).sum())}/14)"
    for top in (0.05, 0.10, 0.20):
        thr = np.quantile(np.abs(pp), 1 - top); m_ = (np.abs(pp) >= thr) & (rr != 0); w = (np.sign(pp[m_]) * rr[m_]) > 0
        by = T[m_].assign(w=w).groupby("season").w.mean(); l3 = w[(T.season[m_] >= "2023-24").to_numpy()]
        line += f" | top {int(top*100)}%: {100 * w.mean():.1f}% ±{100 * np.sqrt(w.mean() * (1 - w.mean()) / len(w)):.1f} ({(by > .524).sum()}/14; last3 {100 * l3.mean():.1f}%; early share {100 * T.early[m_].mean():.0f}%)"
    print(line)
dd = np.array(dl["v6 phase"]) - np.array(dl["v1 shipped"]); print(f"   v6 minus shipped {dd.mean():+.5f} (t {dd.mean() / se(dd):+.2f}), better in {int((dd < 0).sum())}/14 seasons; last 3: {dd[-3:].round(5)}")
# fixed-threshold rule the paper view uses: predicted gap in points
pp = np.concatenate(pred["v6 phase"]); p1 = np.concatenate(pred["v1 shipped"])
for lab, v in (("shipped", p1), ("phase", pp)):
    for thr in (1.5, 2.0):
        m_ = (np.abs(v) >= thr) & (rr != 0); w = (np.sign(v[m_]) * rr[m_]) > 0
        print(f"   {lab:8} predicted gap >= {thr} pts: {100 * w.mean():.1f}% n={len(w)} ({len(w) / 14:.0f} bets a season)")
