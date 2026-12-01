"""D274: a betting engine that uses every rule we have described, with each rule's weight
learned only from EARLIER seasons.

Candidates: every game where a walk-forward model is 1.5+ points from the opening line
(totals and spread). For each test season a ridge logistic regression is fitted on the
candidates of earlier seasons: did the bet win, given the inputs below. The fitted win
probability sets the stake (a fraction of Kelly; no bet at or under break-even; at most
25% of bankroll at risk per night). Engines differ only in which inputs they may use:
  gap        market, size of the gap
  +season    ... and the part of the season (Oct-Nov, Dec-Jan, Feb, Mar, Apr) by market
  +side      ... and over/under, model on favourite, model on home
  +all       all of the above
Test seasons 2015-16..2025-26. Nothing from the test season is used."""
import sys, numpy as np, pandas as pd
S = sys.argv[1]
T = pd.read_csv("data/d266_totals_walkforward.csv.gz"); A = pd.read_csv(f"{S}/replay/d266_preds.csv").rename(columns={"v1": "pred"})
def prep(d, mkt):
    d = d[(d.pred.abs() >= 1.5) & (d.res != 0)].copy(); d["tot"] = float(mkt == "totals")
    d["won"] = ((np.sign(d.pred) * d.res) > 0).astype(float); d["gap"] = d.pred.abs(); d["game_date"] = pd.to_datetime(d.game_date); m = d.game_date.dt.month
    for k, ms in (("m_early", (10, 11)), ("m_feb", (2,)), ("m_mar", (3,)), ("m_apr", (4,))): d[k] = m.isin(ms).astype(float)
    d["under"] = ((d.pred < 0) & (mkt == "totals")).astype(float)
    d["on_fav"] = ((np.sign(d.pred) == np.sign(d.open_margin)) & (mkt == "spread")).astype(float) if mkt == "spread" else 0.0
    d["on_home"] = ((d.pred > 0) & (mkt == "spread")).astype(float)
    return d[["season", "game_date", "tot", "won", "gap", "m_early", "m_feb", "m_mar", "m_apr", "under", "on_fav", "on_home"]]
B = pd.concat([prep(T, "totals"), prep(A, "spread")], ignore_index=True)
B["gap_t"] = B.gap * B.tot; B["gap_s"] = B.gap * (1 - B.tot)
for k in ("m_early", "m_feb", "m_mar", "m_apr"):
    B[k + "_t"] = B[k] * B.tot; B[k + "_s"] = B[k] * (1 - B.tot)
GAP = ["tot", "gap_t", "gap_s"]; SEA = [k + s for k in ("m_early", "m_feb", "m_mar", "m_apr") for s in ("_t", "_s")]; SIDE = ["under", "on_fav", "on_home"]
ENG = {"gap": GAP, "+season": GAP + SEA, "+side": GAP + SIDE, "+all": GAP + SEA + SIDE}
seas = sorted(B.season.unique()); b = 0.909; BE = 1 / (1 + b)
def fit(X, y, lam=20.0):
    mu, sd = X.mean(0), X.std(0); sd[sd == 0] = 1; Z = np.column_stack([np.ones(len(X)), (X - mu) / sd]); w = np.zeros(Z.shape[1]); R = lam * np.eye(Z.shape[1]); R[0, 0] = 0
    for _ in range(50):
        p = 1 / (1 + np.exp(-Z @ w)); g = Z.T @ (p - y) + R @ w; Hs = (Z * (p * (1 - p))[:, None]).T @ Z + R; st = np.linalg.solve(Hs, g); w -= st
        if np.abs(st).max() < 1e-8: break
    return lambda Xn: 1 / (1 + np.exp(-np.column_stack([np.ones(len(Xn)), (Xn - mu) / sd]) @ w)), dict(zip(["const"], [w[0]]))
def run(feats, mult, first=3):
    rows = []; allp = []
    for i, s in enumerate(seas):
        if i < first: continue
        tr = B[B.season.isin(seas[:i])]; te = B[B.season == s].copy()
        pf, _ = fit(tr[feats].to_numpy(float), tr.won.to_numpy()); te["p"] = pf(te[feats].to_numpy(float)); te["f"] = np.maximum((te.p * b - (1 - te.p)) / b, 0) * mult
        allp.append(te); d = te[te.f > 0]; bank = 1.0; peak = 1.0; dd = 0.0; staked = profit = 0.0
        for _, day in d.groupby("game_date"):
            f = day.f.to_numpy(); f = f * min(1.0, 0.25 / f.sum()); r = np.where(day.won > 0, b, -1.0)
            staked += bank * f.sum(); profit += bank * (f * r).sum(); bank *= 1 + (f * r).sum(); peak = max(peak, bank); dd = max(dd, 1 - bank / peak)
        rows.append(dict(season=s, bets=len(d), ret=bank - 1, dd=dd, roi=profit / staked if staked else np.nan, cover=d.won.mean() if len(d) else np.nan,
                         bets_totals=int((d.tot == 1).sum()), bets_spread=int((d.tot == 0).sum()), cover_totals=d[d.tot == 1].won.mean(), cover_spread=d[d.tot == 0].won.mean()))
    return pd.DataFrame(rows), pd.concat(allp)
print(f"candidates {len(B)} | test seasons {seas[3]}..{seas[-1]}")
out = {}
for name, feats in ENG.items():
    r, P = run(feats, 0.25); out[name] = (r, P); x = r[r.season != "2024-25"]; g = (1 + r.ret).prod() ** (1 / len(r)) - 1
    ll = -(P.won * np.log(P.p) + (1 - P.won) * np.log(1 - P.p)).mean()
    print(f"{name:8} quarter Kelly: median {100 * r.ret.median():+5.1f}% mean {100 * r.ret.mean():+5.1f}% sd {100 * r.ret.std(ddof=1):5.1f}% worst {100 * r.ret.min():+5.1f}% losing {(r.ret < 0).sum()}/11 maxDD {100 * r.dd.max():.0f}% compound {100 * g:+.1f}% | ex-2024-25 median {100 * x.ret.median():+.1f}% mean {100 * x.ret.mean():+.1f}% | ROI/unit {100 * np.nanmean(r.roi):+.1f}% | bets/season {r.bets.mean():.0f} cover {100 * np.nanmean(r.cover):.1f}% | win-prob log loss {ll:.5f}")
base = out["gap"][0].ret
for name in ("+season", "+side", "+all"):
    d = out[name][0].ret - base; print(f"   {name} minus gap-only: better in {(d > 0).sum()}/11 seasons, mean {100 * d.mean():+.1f}pp, median {100 * d.median():+.1f}pp")
r = out["+all"][0]; g = out["gap"][0]
pd.set_option("display.width", 200)
print(pd.DataFrame({"season": r.season, "gap_only_ret%": (100 * g.ret).round(1), "all_rules_ret%": (100 * r.ret).round(1), "all_bets": r.bets, "all_cover%": (100 * r.cover).round(1), "all_roi%": (100 * r.roi).round(1), "all_dd%": (100 * r.dd).round(0)}).to_string(index=False))
for kl, mult in (("half", .5), ("full", 1.0)):
    rr, _ = run(ENG["+all"], mult); print(f"+all {kl} Kelly: median {100 * rr.ret.median():+.1f}% mean {100 * rr.ret.mean():+.1f}% worst {100 * rr.ret.min():+.1f}% maxDD {100 * rr.dd.max():.0f}%")
pf, _ = fit(B[ENG["+all"]].to_numpy(float), B.won.to_numpy()); X0 = B[ENG["+all"]].to_numpy(float)
print("what the full engine learned on all seasons (win probability for a typical case):")
def case(**kw):
    v = pd.Series(0.0, index=ENG["+all"]); 
    for k, val in kw.items(): v[k] = val
    return float(pf(v.to_numpy()[None, :])[0])
for lab, kw in (("totals over, gap 2, Dec-Jan", dict(tot=1, gap_t=2)), ("totals over, gap 2, Oct-Nov", dict(tot=1, gap_t=2, m_early_t=1)), ("totals over, gap 2, Apr", dict(tot=1, gap_t=2, m_apr_t=1)), ("totals under, gap 2, Dec-Jan", dict(tot=1, gap_t=2, under=1)), ("totals over, gap 4, Dec-Jan", dict(tot=1, gap_t=4)),
                ("spread, gap 2, Dec-Jan, on underdog away", dict(gap_s=2)), ("spread, gap 2, Oct-Nov", dict(gap_s=2, m_early_s=1)), ("spread, gap 2, Apr", dict(gap_s=2, m_apr_s=1)), ("spread, gap 3, Oct-Nov", dict(gap_s=3, m_early_s=1))):
    print(f"   {lab:42} {100 * case(**kw):.1f}%")
out["+all"][0].to_csv("data/d274_full_engine.csv", index=False)
