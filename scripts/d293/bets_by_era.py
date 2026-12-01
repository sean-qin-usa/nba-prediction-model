"""D293: does the rise in bets from 2023-24 depend on how the spread model is tuned? Bets a season, 2015-23 vs
2023-26, for the flat spread rule (gap 2+) and for the engine (spread and totals legs), under several tunings.
Run from the repo root with TANK_TAG=clean."""
import numpy as np, pandas as pd
src = open("scripts/d287/tuning_charts.py").read(); exec(src[:src.index("S = {}")])
pos = {s: i for i, s in enumerate(seas_all)}; Kpos = K.season.map(pos).to_numpy(); Xall = np.column_stack([np.ones(len(K)), K[P].to_numpy(float)]); yall = K.margin_actual.to_numpy(float)
def wfit(mask, i, hl=None, window=None):
    if window: mask = mask & (Kpos >= i - window)
    w = np.ones(mask.sum()) if hl is None else 0.5 ** ((i - 1 - Kpos[mask]) / hl); return np.linalg.lstsq(Xall[mask] * np.sqrt(w)[:, None], yall[mask] * np.sqrt(w), rcond=None)[0]
def counts(A_s):
    x = A_s[(A_s.pred.abs() >= 2) & (A_s.res != 0)]; flat = x.groupby("season").size()
    Bx = pd.concat([prep(T, "totals"), prep(A_s, "spread")], ignore_index=True); Bx["gap_t"] = Bx.gap * Bx.tot; Bx["gap_s"] = Bx.gap * (1 - Bx.tot)
    for k in ("m_early", "m_feb", "m_mar", "m_apr"): Bx[k + "_t"] = Bx[k] * Bx.tot; Bx[k + "_s"] = Bx[k] * (1 - Bx.tot)
    ss = sorted(Bx.season.unique()); rows = []
    for i, s in enumerate(ss):
        if i < 3: continue
        tr = Bx[Bx.season.isin(ss[:i])]; te = Bx[Bx.season == s].copy(); pf, _ = fit(tr[F].to_numpy(float), tr.won.to_numpy()); te["p"] = pf(te[F].to_numpy(float)); d = te[(te.p * b - (1 - te.p)) > 0]
        rows.append(dict(season=s, eng_spread=int((d.tot == 0).sum()), eng_totals=int((d.tot == 1).sum()), cand_spread=int((te.tot == 0).sum())))
    e = pd.DataFrame(rows).set_index("season"); e["flat_spread"] = flat.reindex(e.index).fillna(0); e["sd_gap"] = A_s.groupby("season").pred.std().reindex(e.index); return e
def wf(**kw):
    m = K.m_total.to_numpy(float).copy()
    for s in TEST: m[Kpos == pos[s]] = Xall[Kpos == pos[s]] @ wfit(Kpos < pos[s], pos[s], **kw)
    return spread_preds(K, m)
rng = np.random.default_rng(0)
def rand():
    perm = rng.permutation(seas_all); A = set(perm[: len(seas_all) // 2]); ina = K.season.isin(A).to_numpy(); m = np.full(len(K), np.nan); m[~ina] = apply(weights(K[ina]), K[~ina]); m[ina] = apply(weights(K[~ina]), K[ina]); return spread_preds(K, m)
pre22 = K[K.season < "2021-22"]; m22 = K.m_total.to_numpy(float).copy()
for s in TEST: m22[(K.season == s).to_numpy()] = apply(weights(pre22[pre22.season != s]), K[K.season == s])
S = {"plain sum of the pieces": spread_preds(K, K.m_total.to_numpy()), "walk-forward, equal weight (published)": wf(), "walk-forward, half-life 2": wf(hl=2), "walk-forward, last 5 seasons": wf(window=5), "tuned on seasons before 2021-22": spread_preds(K, m22)}
out = []
for name, A_s in S.items():
    e = counts(A_s); a, r = e[e.index < "2023-24"].mean(), e[e.index >= "2023-24"].mean(); out.append(dict(tuning=name, flat_before=a.flat_spread, flat_after=r.flat_spread, eng_spread_before=a.eng_spread, eng_spread_after=r.eng_spread, eng_totals_before=a.eng_totals, eng_totals_after=r.eng_totals, sd_before=a.sd_gap, sd_after=r.sd_gap))
rr = [counts(rand()) for _ in range(10)]; a = pd.concat([e[e.index < "2023-24"].mean() for e in rr], axis=1).mean(1); r = pd.concat([e[e.index >= "2023-24"].mean() for e in rr], axis=1).mean(1)
out.append(dict(tuning="random halves (mean of 10)", flat_before=a.flat_spread, flat_after=r.flat_spread, eng_spread_before=a.eng_spread, eng_spread_after=r.eng_spread, eng_totals_before=a.eng_totals, eng_totals_after=r.eng_totals, sd_before=a.sd_gap, sd_after=r.sd_gap))
pd.set_option("display.width", 250); print(pd.DataFrame(out).round(1).to_string(index=False))
g = K.assign(e=K.m_total - K.open_margin); g["oc"] = (g.close_margin - g.open_margin).abs()
for lab, mk in (("2015-23", (g.season >= "2015-16") & (g.season < "2023-24")), ("2023-26", g.season >= "2023-24")): print(lab, "sd of blind model minus opener %.2f | mean |open-close| spread %.2f | games/season %.0f" % (g[mk].e.std(), g[mk].oc.mean(), mk.sum() / g[mk].season.nunique()))
t = T.copy(); t["oc"] = (t.close_total - t.open_total).abs() if "open_total" in t else np.nan
for lab, mk in (("2015-23", (t.season >= "2015-16") & (t.season < "2023-24")), ("2023-26", t.season >= "2023-24")): print(lab, "totals: sd of prediction %.2f | share of games at 2+ %.1f%% | games/season %.0f" % (t[mk].pred.std(), 100 * (t[mk].pred.abs() >= 2).mean(), mk.sum() / t[mk].season.nunique()))
