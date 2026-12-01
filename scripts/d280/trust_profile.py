"""D280: is the 'one third' trust in the shipped model optimal? Profile of out-of-sample loss against the
trust coefficient, its stability, and whether it should vary. Repaired frame (D277). Run from repo root.
Trust t means: shipped margin = opener + t * (blind margin - opener)."""
import numpy as np, pandas as pd, statsmodels.api as sm
g = pd.read_csv("data/session_inputs/replay/d266_frame.csv", dtype={"game_id": str}); g["game_date"] = pd.to_datetime(g.game_date)
seas = sorted(g.season.unique()); print("games", len(g), seas[0], "..", seas[-1], "| sd of the blind model's gap from the opener:", round(g.edge.std(), 2), "| sd of (final - opener):", round(g.res.std(), 2))
def ll(y, m, s=7.0):
    p = np.clip(1 / (1 + np.exp(-m / s)), 1e-6, 1 - 1e-6); return -(y * np.log(p) + (1 - y) * np.log(1 - p))
m = sm.OLS(g.res, g[["edge"]]).fit(cov_type="cluster", cov_kwds={"groups": g.season}); print(f"\n1. least-squares trust, all seasons, edge only: {m.params.edge:.3f} +- {m.bse.edge:.3f}")
X = g[["edge", "rest_diff", "abs_open"]].to_numpy(float); y = g.res.to_numpy(float)
for lam in (0, 3000, 30000): print(f"   with rest and spread size, ridge {lam:>5}: trust {np.linalg.solve(X.T @ X + lam * np.eye(3), X.T @ y)[0]:.3f}")
print("\n2. out-of-sample loss by a FIXED trust, 2012-26 (difference from the opener; negative is better)")
t = g[g.season >= "2012-13"]; yb = (t.margin_actual > 0).astype(float).to_numpy(); o = t.open_margin.to_numpy(float); e = t.edge.to_numpy(float); r = t.res.to_numpy(float); S = t.season.to_numpy()
grid = np.round(np.arange(0, 0.81, 0.05), 2); L0 = ll(yb, o); rows = []
for tr in grid:
    d = ll(yb, o + tr * e) - L0; by = pd.Series(d).groupby(S).mean(); rows.append(dict(trust=tr, logloss=d.mean(), mse=((r - tr * e) ** 2).mean() - (r ** 2).mean(), seasons_better=int((by < 0).sum())))
P = pd.DataFrame(rows); print(P.assign(logloss=(1e4 * P.logloss).round(1), mse=P.mse.round(3)).rename(columns={"logloss": "logloss x1e4"}).to_string(index=False))
best = P.loc[P.logloss.idxmin()]; b35 = P[P.trust == 0.35].iloc[0]
print(f"   best fixed trust {best.trust:.2f} ({1e4 * best.logloss:.1f}); at 0.35 {1e4 * b35.logloss:.1f}; loss within 5% of the best for trust in [{P[P.logloss <= 0.95 * best.logloss].trust.min():.2f}, {P[P.logloss <= 0.95 * best.logloss].trust.max():.2f}]")
rng = np.random.default_rng(0); us = np.unique(S); arg = []
fine = np.round(np.arange(0, 0.81, 0.01), 2); D = np.column_stack([ll(yb, o + tr * e) - L0 for tr in fine]); bys = pd.DataFrame(D).groupby(S).sum(); cnt = pd.Series(1, index=S).groupby(level=0).sum()
for _ in range(4000):
    k = rng.choice(len(us), len(us)); arg.append(fine[np.argmin(bys.iloc[k].sum(0).to_numpy())])
print(f"   best trust resampling whole seasons: median {np.median(arg):.2f}, 95% interval [{np.percentile(arg, 2.5):.2f}, {np.percentile(arg, 97.5):.2f}]")
print("\n3. the trust each season would have wanted in hindsight, and what walk-forward fitting gave it")
rows = []
for i, s in enumerate(seas):
    if i < 5: continue
    te = g[g.season == s]; trn = g[g.season.isin(seas[:i])]; hs = (te.edge * te.res).sum() / (te.edge ** 2).sum(); wf = (trn.edge * trn.res).sum() / ((trn.edge ** 2).sum() + 3000)
    rows.append(dict(season=s, hindsight=hs, walk_forward=wf))
R = pd.DataFrame(rows); print("   " + " ".join(f"{r.season[2:]}:{r.hindsight:.2f}" for r in R.itertuples())); print(f"   hindsight: mean {R.hindsight.mean():.3f}, sd {R.hindsight.std():.3f}, range {R.hindsight.min():.2f} to {R.hindsight.max():.2f} | walk-forward: mean {R.walk_forward.mean():.3f}, sd {R.walk_forward.std():.3f}")
se_one = np.sqrt((t.res.var()) / ((t.edge ** 2).sum() / t.season.nunique())); print(f"   sampling noise alone in one season's estimate: about +-{se_one:.3f}, so the season-to-season spread is {'no more than noise' if R.hindsight.std() < 1.3 * se_one else 'more than noise'}")
print("\n4. should trust depend on the size of the disagreement, the time of season, or the era? (least squares within each slice, 2012-26)")
def sl(d): mm = sm.OLS(d.res, d[["edge"]]).fit(cov_type="cluster", cov_kwds={"groups": d.season}); return f"{mm.params.edge:.3f} +- {mm.bse.edge:.3f} (n={len(d)})"
a = t.edge.abs(); mon = t.game_date.dt.month
for lab, d in (("gap under 2 points", t[a < 2]), ("gap 2 to 5", t[(a >= 2) & (a < 5)]), ("gap 5 or more", t[a >= 5]), ("October-November", t[mon.isin([10, 11])]), ("December-March", t[mon.isin([12, 1, 2, 3])]), ("April", t[mon == 4]), ("2012-17", t[t.season < "2017-18"]), ("2017-22", t[(t.season >= "2017-18") & (t.season < "2022-23")]), ("2022-26", t[t.season >= "2022-23"])):
    print(f"   {lab:20} {sl(d)}")
q = sm.OLS(t.res, pd.DataFrame({"edge": t.edge, "edge_x_abs": t.edge * t.edge.abs()})).fit(cov_type="cluster", cov_kwds={"groups": t.season}); print(f"   curvature test (does trust change with gap size?): {q.params.edge_x_abs:+.4f} per point, t {q.tvalues.edge_x_abs:+.1f}")
print("\n5. walk-forward: fitted trust (shipped method) vs fixed alternatives, 14 seasons, log loss x1e4 vs opener")
out = {k: [] for k in ("fitted", "0.25", "0.35", "0.45", "by gap size")}
for i, s in enumerate(seas):
    if i < 5: continue
    trn, te = g[g.season.isin(seas[:i])], g[g.season == s]; yy = (te.margin_actual > 0).astype(float).to_numpy(); oo = te.open_margin.to_numpy(float); ee = te.edge.to_numpy(float); base = ll(yy, oo)
    wf = (trn.edge * trn.res).sum() / ((trn.edge ** 2).sum() + 3000); out["fitted"].append((ll(yy, oo + wf * ee) - base).mean())
    for k in ("0.25", "0.35", "0.45"): out[k].append((ll(yy, oo + float(k) * ee) - base).mean())
    lo = trn[trn.edge.abs() < 5]; hi = trn[trn.edge.abs() >= 5]; tl = (lo.edge * lo.res).sum() / ((lo.edge ** 2).sum() + 3000); th = (hi.edge * hi.res).sum() / ((hi.edge ** 2).sum() + 3000)
    out["by gap size"].append((ll(yy, oo + np.where(np.abs(ee) < 5, tl, th) * ee) - base).mean())
se = lambda x: np.std(x, ddof=1) / np.sqrt(len(x))
for k, v in out.items():
    v = np.array(v); d = v - np.array(out["fitted"]); print(f"   {k:12} {1e4 * v.mean():+6.1f} (t {v.mean() / se(v):+.1f}, better than opener in {int((v < 0).sum())}/14)" + ("" if k == "fitted" else f" | vs fitted {1e4 * d.mean():+.2f} (t {d.mean() / se(d):+.1f}), better in {int((d < 0).sum())}/14"))
print("\n6. the one slice that stands out, tested walk-forward: a separate trust for April (found after looking at nine slices)")
va, vb, na = [], [], []
for i, s in enumerate(seas):
    if i < 5: continue
    trn, te = g[g.season.isin(seas[:i])], g[g.season == s]; ap_tr = trn.game_date.dt.month == 4; ap_te = (te.game_date.dt.month == 4).to_numpy()
    f = lambda d: (d.edge * d.res).sum() / ((d.edge ** 2).sum() + 3000); t_all, t_apr, t_rest = f(trn), f(trn[ap_tr]), f(trn[~ap_tr])
    yy = (te.margin_actual > 0).astype(float).to_numpy(); oo = te.open_margin.to_numpy(float); ee = te.edge.to_numpy(float); base = ll(yy, oo)
    a_ = ll(yy, oo + t_all * ee) - base; b_ = ll(yy, oo + np.where(ap_te, t_apr, t_rest) * ee) - base; va.append(a_.mean()); vb.append(b_.mean()); na.append((b_[ap_te] - a_[ap_te]).mean() if ap_te.any() else np.nan)
va, vb = np.array(va), np.array(vb); d = vb - va
print(f"   one trust {1e4 * va.mean():+.1f} | April its own trust {1e4 * vb.mean():+.1f} | difference {1e4 * d.mean():+.2f} (t {d.mean() / se(d):+.1f}), better in {int((d < 0).sum())}/14 seasons | on April games alone {1e4 * np.nanmean(na):+.1f} per game, better in {int((np.array(na) < 0).sum())}/{int(np.isfinite(na).sum())} seasons")
