"""D266 gate. PRE-DECLARED before running:
  baseline v1  shipped offset: ridge 3000, all history, [edge, rest_diff, abs_open]
  M1 PRIMARY   [edge, rest_diff, abs_open, rk]; features standardized, ridge 400 (the same
               shrinkage the shipped fit puts on edge), seasons weighted 0.5^(age/4) because
               the rest effect is a documented regime shift (+0.05 over 2007-26, +0.20 since 2012)
  M1b          M1 without rk (isolates the weighting from the new feature)
  M2           M1 + [g7_diff, h_b2b, a_b2b, lastcov_diff, km_diff]
  M3           M1 with [P, Tr] in place of edge
Test seasons 2012-13..2025-26, each fitted on strictly earlier seasons.
PASS = M1 minus v1 log-loss, season-clustered, t <= -2 and better in >= 10 of 14 seasons."""
import numpy as np, pandas as pd, statsmodels.api as sm, sys
S = "data/session_inputs"   # D277: durable copy of the session inputs; run from the repo root
g = pd.read_csv(f"{S}/replay/d266_frame.csv", dtype={"game_id": str})
seas = sorted(g.season.unique()); HL = 4.0
FAM = ["g7_diff", "h_b2b", "a_b2b", "lastcov_diff", "km_diff"]
SP = {"M1 primary": ["edge", "rest_diff", "abs_open", "rk"], "M1b no rookies": ["edge", "rest_diff", "abs_open"],
      "M2 + family": ["edge", "rest_diff", "abs_open", "rk"] + FAM, "M3 split": ["P", "Tr", "rest_diff", "abs_open", "rk"]}
f = g[g.season >= "2012-13"]
m = sm.OLS(f.res, sm.add_constant(f[SP["M2 + family"]])).fit(cov_type="cluster", cov_kwds={"groups": f.season})
mv = sm.OLS(f.move, sm.add_constant(f[SP["M2 + family"]])).fit(cov_type="cluster", cov_kwds={"groups": f.season})
print("JOINT, 2012-26 (season-clustered). final-vs-opener coef (t) | line-move coef (t)")
for k in SP["M2 + family"]:
    print(f"   {k:13} {m.params[k]:+.4f} ({m.tvalues[k]:+.1f}) | {mv.params[k]:+.4f} ({mv.tvalues[k]:+.1f})")
def fit_shipped(tr, fe): 
    X = tr[fe].to_numpy(float); return np.linalg.solve(X.T @ X + 3000 * np.eye(len(fe)), X.T @ tr.res.to_numpy(float)), None
def fit_w(tr, fe, i):
    age = i - 1 - tr.season.map({s: k for k, s in enumerate(seas)}).to_numpy(); w = 0.5 ** (age / HL)
    X = tr[fe].to_numpy(float); sd = np.sqrt((w[:, None] * X ** 2).sum(0) / w.sum()); sd[sd == 0] = 1
    Z = np.column_stack([np.ones(len(X)), X / sd]); P = 400.0 * np.eye(Z.shape[1]); P[0, 0] = 0
    b = np.linalg.solve(Z.T @ (Z * w[:, None]) + P, Z.T @ (w * tr.res.to_numpy(float)))
    return b[1:] / sd, b[0]
pred = {k: [] for k in ["v1", *SP]}; dl = {k: [] for k in pred}; keep = []; last = {}
for i, sn in enumerate(seas):
    if i < 5: continue
    tr, te = g[g.season.isin(seas[:i])], g[g.season == sn]; keep.append(te)
    y = (te.margin_actual > 0).astype(float).to_numpy(); o = te.open_margin.to_numpy(float)
    L = lambda mm: -(y * np.log(np.clip(1 / (1 + np.exp(-mm / 7.0)), 1e-6, 1)) + (1 - y) * np.log(np.clip(1 - 1 / (1 + np.exp(-mm / 7.0)), 1e-6, 1)))
    b, _ = fit_shipped(tr, ["edge", "rest_diff", "abs_open"]); p = te[["edge", "rest_diff", "abs_open"]].to_numpy(float) @ b
    pred["v1"].append(p); dl["v1"].append((L(o + p) - L(o)).mean())
    for k, fe in SP.items():
        b, c = fit_w(tr, fe, i); p = te[fe].to_numpy(float) @ b + c
        pred[k].append(p); dl[k].append((L(o + p) - L(o)).mean()); last[k] = dict(zip(fe, np.round(b, 4)), const=round(c, 3))
T = pd.concat(keep); rr = T.res.to_numpy(); mvv = T.move.to_numpy(); se = lambda x: np.std(x, ddof=1) / np.sqrt(len(x))
print("\nWALK-FORWARD, 14 seasons, against the opener")
for k in pred:
    p = np.concatenate(pred[k]); d = np.array(dl[k]); line = f" {k:15} LL {d.mean():+.5f} (t {d.mean() / se(d):+.2f}, {int((d < 0).sum())}/14)"
    for thr in (1.5, 2.0, 2.5):
        ms = (np.abs(p) >= thr) & (rr != 0); w = (np.sign(p[ms]) * rr[ms]) > 0
        by = T[ms].assign(w=w).groupby("season").w.mean(); l3 = w[(T.season[ms] >= "2023-24").to_numpy()]
        line += f" | >={thr}: {100 * w.mean():.1f}% n={len(w)} ({(by > .524).sum()}/{len(by)}; l3 {100 * l3.mean():.1f}%)"
    thr = np.quantile(np.abs(p), .90); ms = (np.abs(p) >= thr) & (rr != 0); w = (np.sign(p[ms]) * rr[ms]) > 0
    line += f" | top10%: {100 * w.mean():.1f}% clv {(np.sign(p[ms]) * mvv[ms]).mean():+.2f}"
    print(line)
print()
for k in SP:
    d = np.array(dl[k]) - np.array(dl["v1"])
    print(f" {k:15} minus shipped: {d.mean():+.5f} (t {d.mean() / se(d):+.2f}), better in {int((d < 0).sum())}/14 | by season {np.round(d * 1e4, 1)}")
d = np.array(dl["M1 primary"]) - np.array(dl["M1b no rookies"]); print(f" rookies alone (M1 - M1b): {d.mean():+.5f} (t {d.mean() / se(d):+.2f}), better in {int((d < 0).sum())}/14")
print("\nfinal-fold coefficients:", last["M1 primary"])
T.assign(**{k.split()[0]: np.concatenate(v) for k, v in pred.items()}).to_csv(f"{S}/replay/d266_preds.csv", index=False)
