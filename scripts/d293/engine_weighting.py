"""D294: which earlier seasons should teach the engine what to bet? The engine's take-up and stake come from a
regression of win/loss on gap, market, part of season and side, fitted before each test season. Published: all
earlier seasons, equal weight. Here the same regression with recent seasons weighted more (half-lives) or
fitted only on the last few seasons (windows). Everything else identical. Run from the repo root."""
import sys, numpy as np, pandas as pd
src = open("scripts/d273/full_engine.py").read(); sys.argv = ["x", "data/session_inputs"]; exec(src[:src.index('print(f"candidates')])
idx = {s: k for k, s in enumerate(seas)}; F = ENG["+all"]
def fitw(X, y, w, lam=20.0):
    mu = (w[:, None] * X).sum(0) / w.sum(); sd = np.sqrt((w[:, None] * (X - mu) ** 2).sum(0) / w.sum()); sd[sd == 0] = 1; Z = np.column_stack([np.ones(len(X)), (X - mu) / sd]); c = np.zeros(Z.shape[1]); R = lam * np.eye(Z.shape[1]); R[0, 0] = 0
    for _ in range(60):
        p = 1 / (1 + np.exp(-Z @ c)); g = Z.T @ (w * (p - y)) + R @ c; Hs = (Z * (w * p * (1 - p))[:, None]).T @ Z + R; st = np.linalg.solve(Hs, g); c -= st
        if np.abs(st).max() < 1e-8: break
    return lambda Xn: 1 / (1 + np.exp(-np.column_stack([np.ones(len(Xn)), (Xn - mu) / sd]) @ c))
def run_w(hl=None, window=None, first=3):
    rows = []; allp = []
    for i, s in enumerate(seas):
        if i < first: continue
        tr = B[B.season.isin(seas[:i])]; age = i - 1 - tr.season.map(idx).to_numpy()
        if window: tr = tr[age < window]; age = age[age < window]
        w = np.ones(len(tr)) if hl is None else 0.5 ** (age / hl)
        te = B[B.season == s].copy(); te["p"] = fitw(tr[F].to_numpy(float), tr.won.to_numpy(), w)(te[F].to_numpy(float)); te["f"] = np.maximum((te.p * b - (1 - te.p)) / b, 0) * 0.25
        allp.append(te); d = te[te.f > 0]; bank = 1.0; peak = 1.0; dd = 0.0; staked = profit = 0.0
        for _, day in d.groupby("game_date"):
            f = day.f.to_numpy(); f = f * min(1.0, 0.25 / f.sum()); r = np.where(day.won > 0, b, -1.0); staked += bank * f.sum(); profit += bank * (f * r).sum(); bank *= 1 + (f * r).sum(); peak = max(peak, bank); dd = max(dd, 1 - bank / peak)
        rows.append(dict(season=s, cand=len(te), bets=len(d), ret=100 * (bank - 1), dd=100 * dd, roi=100 * profit / staked if staked else np.nan, won=d.won.sum()))
    R_ = pd.DataFrame(rows).set_index("season"); Pp = pd.concat(allp); p = np.clip(Pp.p, 1e-6, 1 - 1e-6); ll = float(-(Pp.won * np.log(p) + (1 - Pp.won) * np.log(1 - p)).mean())
    ll_s = (-(Pp.won * np.log(p) + (1 - Pp.won) * np.log(1 - p))).groupby(Pp.season).mean(); return R_, ll, ll_s
V = [("all earlier seasons, equal weight (published)", {}), ("recent heavier, half-life 4 seasons", dict(hl=4)), ("half-life 2", dict(hl=2)), ("half-life 1", dict(hl=1)), ("last 8 seasons only", dict(window=8)), ("last 5 seasons only", dict(window=5)), ("last 3 seasons only", dict(window=3))]
out = []; base = None; keep = {}
for name, kw in V:
    R_, ll, ll_s = run_w(**kw); keep[name] = R_; base = base if base is not None else ll_s
    early, late = R_[R_.index < "2023-24"], R_[R_.index >= "2023-24"]; d = ll_s - base
    out.append(dict(rule=name, median=R_.ret.median(), mean=R_.ret.mean(), worst=R_.ret.min(), best=R_.ret.max(), losing=int((R_.ret < 0).sum()), max_dd=R_.dd.max(), roi=100 * (R_.roi * R_.bets).sum() / R_.bets.sum() / 100, roi_min=R_.roi.min(), cover=100 * R_.won.sum() / R_.bets.sum(),
                    bets_15_23=early.bets.mean(), bets_23_26=late.bets.mean(), take_15_23=100 * early.bets.sum() / early.cand.sum(), take_23_26=100 * late.bets.sum() / late.cand.sum(), logloss=ll, ll_vs_pub_x1e4=1e4 * d.mean(), ll_better_seasons=int((d < 0).sum())))
pd.set_option("display.width", 280); print(pd.DataFrame(out).round({"logloss": 5}).round(1).to_string(index=False))
print("\nseason returns, %:"); print(pd.DataFrame({k: v.ret for k, v in keep.items()}).round(0).T.to_string())
print("\nbets by season:"); print(pd.DataFrame({k: v.bets for k, v in keep.items()}).T.to_string())
