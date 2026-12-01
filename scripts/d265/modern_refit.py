"""D266: the offset layer is fit on 2007-26, but the rest effect against the opener is
+0.05 over that span and +0.20 since 2012. Pre-declared fix: fit on the trailing 8
seasons only (no tuning), with and without the persistent/new split."""
import json, numpy as np, pandas as pd
S = "data/scratch"
g = pd.read_csv(f"{S}/replay/pvt_frame.csv", dtype={"game_id": str})
def ridge(X, y, lam): return np.linalg.solve(X.T @ X + lam * np.eye(X.shape[1]), X.T @ y)
seas = sorted(g.season.unique()); WIN = 8
A = ["edge", "rest_diff", "abs_open"]; B = ["P", "Tr", "rest_diff", "abs_open"]
SP = {"v1 shipped (all history)": (A, None, 3000.0), "v7 last 8 seasons": (A, WIN, 3000.0), "v8 last 8 + split": (B, WIN, 3000.0)}
pred = {k: [] for k in SP}; dl = {k: [] for k in SP}; keep = []; coefs = {k: [] for k in SP}
for i, sn in enumerate(seas):
    if i < 5: continue
    te = g[g.season == sn]; keep.append(te)
    y = (te.margin_actual > 0).astype(float).to_numpy(); o = te.open_margin.to_numpy(float)
    L = lambda mm: -(y * np.log(np.clip(1 / (1 + np.exp(-mm / 7.0)), 1e-6, 1)) + (1 - y) * np.log(np.clip(1 - 1 / (1 + np.exp(-mm / 7.0)), 1e-6, 1)))
    for k, (fe, win, lam) in SP.items():
        tr = g[g.season.isin(seas[max(0, i - win) if win else 0:i])]
        b = ridge(tr[fe].to_numpy(float), tr.res.to_numpy(float), lam)
        p = te[fe].to_numpy(float) @ b; pred[k].append(p); dl[k].append((L(o + p) - L(o)).mean()); coefs[k].append(b)
T = pd.concat(keep); rr = T.res.to_numpy(); se = lambda x: np.std(x, ddof=1) / np.sqrt(len(x))
print("rest weight by fold, shipped construction:", np.round([c[1] for c in coefs["v1 shipped (all history)"]], 3))
print("rest weight by fold, last 8 seasons:      ", np.round([c[1] for c in coefs["v7 last 8 seasons"]], 3))
print("\nWALK-FORWARD 2012-26 (14 seasons), against the opener")
for k in SP:
    p = np.concatenate(pred[k]); d = np.array(dl[k]); line = f" {k:25} log-loss {d.mean():+.5f} (t {d.mean() / se(d):+.2f}, {int((d < 0).sum())}/14)"
    for thr in (1.5, 2.0, 2.5):
        m = (np.abs(p) >= thr) & (rr != 0); w = (np.sign(p[m]) * rr[m]) > 0
        by = T[m].assign(w=w).groupby("season").w.mean(); l3 = w[(T.season[m] >= "2023-24").to_numpy()]
        line += f" | gap>={thr}: {100 * w.mean():.1f}% ±{100 * np.sqrt(w.mean() * (1 - w.mean()) / len(w)):.1f} n={len(w)} ({(by > .524).sum()}/{len(by)}; last3 {100 * l3.mean():.1f}%)"
    print(line)
for k in list(SP)[1:]:
    d = np.array(dl[k]) - np.array(dl["v1 shipped (all history)"])
    print(f" {k} minus shipped: {d.mean():+.5f} (t {d.mean() / se(d):+.2f}), better in {int((d < 0).sum())}/14 | last 5 seasons {np.round(d[-5:], 5)}")
print("\nSAME NUMBER OF BETS (top 10% by predicted gap):")
for k in SP:
    p = np.concatenate(pred[k]); thr = np.quantile(np.abs(p), .90); m = (np.abs(p) >= thr) & (rr != 0); w = (np.sign(p[m]) * rr[m]) > 0
    c = (np.sign(p[m]) * T.move.to_numpy()[m]).mean()
    print(f" {k:25} {100 * w.mean():.1f}% ±{100 * np.sqrt(w.mean() * (1 - w.mean()) / len(w)):.1f} n={len(w)} | line moved our way {c:+.2f} pts")
# candidate coefficients for 2026-27: last 8 completed seasons
tr = g[g.season.isin(seas[-WIN:])]
for name, fe in (("offset_coefs_v2_candidate.json", A), ("offset_coefs_v2split_candidate.json", B)):
    b = ridge(tr[fe].to_numpy(float), tr.res.to_numpy(float), 3000.0)
    json.dump({"features": fe, "coefs": b.tolist(), "lam": 3000.0, "n": int(len(tr)), "seasons": seas[-WIN:],
               "status": "CANDIDATE - not loaded by production", "note": "D266 trailing-8-season fit"},
              open(f"data/{name}", "w"), indent=1)
    print(name, dict(zip(fe, np.round(b, 4))))
