"""D291: walk-forward tuning of the spread model's piece weights, with and without extra weight on recent
seasons. Each test season is scored with weights fitted on earlier seasons only. Run from the repo root."""
import sys, numpy as np, pandas as pd
src = open("scripts/d287/tuning_charts.py").read(); exec(src[:src.index("S = {}")])
pos = {s: i for i, s in enumerate(seas_all)}; Kpos = K.season.map(pos).to_numpy(); Xall = np.column_stack([np.ones(len(K)), K[P].to_numpy(float)]); yall = K.margin_actual.to_numpy(float)
def wfit(mask, i, hl=None, window=None):
    if window: mask = mask & (Kpos >= i - window)
    w = np.ones(mask.sum()) if hl is None else 0.5 ** ((i - 1 - Kpos[mask]) / hl)
    X = Xall[mask]; return np.linalg.lstsq(X * np.sqrt(w)[:, None], yall[mask] * np.sqrt(w), rcond=None)[0]
rows = []; W = {}
for name, kw in (("equal weight on all earlier seasons", {}), ("recent heavier, half-life 8 seasons", dict(hl=8)), ("half-life 4", dict(hl=4)), ("half-life 2", dict(hl=2)), ("last 8 seasons only", dict(window=8)), ("last 5 seasons only", dict(window=5))):
    m = K.m_total.to_numpy(float).copy()
    for s in TEST: w = wfit(Kpos < pos[s], pos[s], **kw); m[Kpos == pos[s]] = Xall[Kpos == pos[s]] @ w; W[(name, s)] = w
    eng, flat, us, cov, n, roi = evaluate(spread_preds(K, m)); A = spread_preds(K, m); x = A[(A.pred.abs() >= 2) & (A.res != 0)]; hit = np.sign(x.pred) * x.res > 0
    dev = x.season >= "2021-22"; rows.append(dict(tuning=name, cover=cov, bets=n, cover_2012_21=100 * hit[~dev].mean(), cover_2021_26=100 * hit[dev].mean(), units=us.sum(), spread_losing=int((us < 0).sum()), eng_median=eng.median(), eng_worst=eng.min(), eng_best=eng.max(), eng_losing=int((eng < 0).sum()), roi_min=roi.min(), roi_max=roi.max(),
                                 rmse=float(np.sqrt(np.mean((K.margin_actual - m)[K.season >= "2012-13"] ** 2)))))
    if not kw: print("engine by season:", " ".join(f"{s[2:]}:{v:+.0f}" for s, v in eng.items())); print("return per unit:", " ".join(f"{s[2:]}:{v:+.1f}" for s, v in roi.items())); print("spread units:", " ".join(f"{s[2:]}:{v:+.0f}" for s, v in us.items()))
pd.set_option("display.width", 250); print(pd.DataFrame(rows).round(2).to_string(index=False))
print("\nweights (intercept, four factors, composition, schedule, tanking, other), equal weighting:")
for s in ("2012-13", "2016-17", "2020-21", "2023-24", "2025-26"): print(" ", s, np.round(W[("equal weight on all earlier seasons", s)], 2))
print("  for 2026-27 (all seasons):", np.round(wfit(np.ones(len(K), bool), len(seas_all)), 3))
print("mean |piece| in points:", K[P].abs().mean().round(2).to_dict())
