"""D287: remake the market-blind spread model's COMBINATION on other seasons.
The model's pieces (four-factors leg, composition leg, schedule term, tanking term, and the rest: availability
and the like) are re-weighted by a regression of the final margin on them, fitted only on a tuning set of
seasons, then scored on seasons outside it. Schemes:
  shipped        the model as it is (designed on 2021-26)
  no tank term   shipped minus the tanking term, which only exists from 2020-21
  walk-forward   weights from all EARLIER seasons
  non-dev        weights from 2007-21 only (never the development seasons), leaving the test season out
  random halves  100 random splits of the 19 seasons; each half scored with weights from the other
What cannot be redone here: the design of each piece, which was also made on 2021-26.
Run from the repo root."""
import glob, numpy as np, pandas as pd
C = pd.concat([pd.read_csv(f, dtype={"game_id": str}) for f in sorted(glob.glob("data/d281/hybrid_[0-9]_comp.csv"))]); C["game_id"] = C.game_id.str.zfill(10)
C["m_other"] = C.m_total - (C.m_ff + C.m_comp + C.m_sched + C.m_tank)
g = pd.read_csv("data/session_inputs/replay/d266_frame.csv", dtype={"game_id": str}); g["game_id"] = g.game_id.str.zfill(10)
g = g[["season", "game_id", "game_date", "open_margin", "close_margin", "margin_actual", "rest_diff", "abs_open", "res", "move"]].merge(C[["game_id", "m_ff", "m_comp", "m_sched", "m_tank", "m_other", "m_total"]], on="game_id")
seas = sorted(g.season.unique()); TEST = [s for s in seas if s >= "2012-13"]; DEV = [s for s in seas if s >= "2021-22"]; P = ["m_ff", "m_comp", "m_sched", "m_tank", "m_other"]
print(f"games {len(g)} | seasons {seas[0]}..{seas[-1]} | test seasons {len(TEST)}")
def weights(tr):
    X = np.column_stack([np.ones(len(tr)), tr[P].to_numpy(float)]); keep = np.r_[True, X[:, 1:].std(0) > 1e-9]            # a piece that never varies in the tuning set gets no weight
    w = np.zeros(X.shape[1]); w[keep] = np.linalg.lstsq(X[:, keep], tr.margin_actual.to_numpy(float), rcond=None)[0]; return w
def apply(w, te): return w[0] + te[P].to_numpy(float) @ w[1:]
def score(m, label, quiet=False):
    d = g.assign(m=m).dropna(subset=["m"]); d["edge"] = d.m - d.open_margin; out = {}
    preds = []
    for i, s in enumerate(seas):
        if s not in TEST: continue
        tr = d[d.season < s]; te = d[d.season == s]; X = tr[["edge", "rest_diff", "abs_open"]].to_numpy(float); bcoef = np.linalg.solve(X.T @ X + 3000 * np.eye(3), X.T @ tr.res.to_numpy(float))
        preds.append(te.assign(pred=te[["edge", "rest_diff", "abs_open"]].to_numpy(float) @ bcoef))
    t = pd.concat(preds); y = (t.margin_actual > 0).astype(float)
    L = lambda mm, sc: -(y * np.log(np.clip(1 / (1 + np.exp(-mm / sc)), 1e-6, 1)) + (1 - y) * np.log(np.clip(1 - 1 / (1 + np.exp(-mm / sc)), 1e-6, 1)))
    for era, msk in (("2012-21", ~t.season.isin(DEV)), ("2021-26", t.season.isin(DEV)), ("all", t.season.notna())):
        x = t[msk]; b = x[(x.pred.abs() >= 2) & (x.res != 0)]; w = np.sign(b.pred) * b.res > 0; b5 = x[(x.edge.abs() >= 5) & (x.res != 0)]; w5 = np.sign(b5.edge) * b5.res > 0
        out[era] = dict(n2=len(b), c2=100 * w.mean(), u2=float(np.where(w, .909, -1).sum()), n5=len(b5), c5=100 * w5.mean(), ll=1e4 * float((L(x.m, 7.2) - L(x.open_margin, 6.96))[msk].mean()), trust=float((x.edge * x.res).sum() / (x.edge ** 2).sum()))
    if not quiet:
        print(f"{label:34}" + " | ".join(f"{e}: gap-2 rule {o['c2']:.1f}% ({o['n2']}), {o['u2']:+.0f}u; 5+ rule {o['c5']:.1f}% ({o['n5']}); blind LL vs opener {o['ll']:+.0f}; trust {o['trust']:.2f}" for e, o in out.items()))
    return out
print("\nlog loss is the market-blind margin against the opening line, x1e-4 (negative = the model alone beats the opener)\n")
score(g.m_total.to_numpy(), "shipped (designed on 2021-26)")
score((g.m_total - g.m_tank).to_numpy(), "shipped, no tanking term")
m = np.full(len(g), np.nan); wf = {}
for s in TEST:
    w = weights(g[g.season < s]); wf[s] = w; m[(g.season == s).to_numpy()] = apply(w, g[g.season == s])
score(m, "weights from earlier seasons")
m = np.full(len(g), np.nan); nd = g[~g.season.isin(DEV)]
for s in TEST:
    w = weights(nd[nd.season != s]); m[(g.season == s).to_numpy()] = apply(w, g[g.season == s])
score(m, "weights from 2007-21 only"); w_nd = weights(nd)
m = np.full(len(g), np.nan); dv = g[g.season.isin(DEV)]
for s in TEST:
    w = weights(dv[dv.season != s]); m[(g.season == s).to_numpy()] = apply(w, g[g.season == s])
score(m, "weights from 2021-26 only")
print("\nweights on [const, four factors, composition, schedule, tanking, other]:")
print("   tuned on 2007-21:", np.round(w_nd, 2).tolist()); print("   tuned on 2021-26:", np.round(weights(dv), 2).tolist()); print("   all seasons:     ", np.round(weights(g), 2).tolist(), "  (the shipped model is 1 on each piece)")
rng = np.random.default_rng(0); R = []
for k in range(100):
    perm = rng.permutation(seas); A = set(perm[: len(seas) // 2]); m = np.full(len(g), np.nan); ina = g.season.isin(A).to_numpy()
    wa, wb = weights(g[ina]), weights(g[~ina]); m[~ina] = apply(wa, g[~ina]); m[ina] = apply(wb, g[ina]); R.append(score(m, "", quiet=True))
print("\nrandom halves, 100 splits (mean, and the 5th-95th percentile across splits):")
for e in ("2012-21", "2021-26", "all"):
    c2 = np.array([r[e]["c2"] for r in R]); c5 = np.array([r[e]["c5"] for r in R]); ll = np.array([r[e]["ll"] for r in R]); n2 = np.mean([r[e]["n2"] for r in R])
    print(f"   {e}: gap-2 rule {c2.mean():.1f}% [{np.percentile(c2, 5):.1f}, {np.percentile(c2, 95):.1f}] on about {n2:.0f} bets | 5+ rule {c5.mean():.1f}% [{np.percentile(c5, 5):.1f}, {np.percentile(c5, 95):.1f}] | blind LL vs opener {ll.mean():+.0f}")
