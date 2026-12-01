"""D285: Sharpe ratios of the backtested strategies. Daily P&L over every game day of a season (zero on days
with no bet), annualised to one NBA season (mean/sd x sqrt(game days per season)). No risk-free rate.
Also the cruder season-level ratio: mean season result / sd of season results."""
import sys, numpy as np, pandas as pd
src = open("scripts/d273/full_engine.py").read(); pre = src[:src.index('print(f"candidates')]; sys.argv = ["x", "data/session_inputs"]; exec(pre)
T0 = pd.read_csv("data/d266_totals_walkforward.csv.gz"); A0 = pd.read_csv("data/session_inputs/replay/d266_preds.csv").rename(columns={"v1": "pred"})
for d in (T0, A0): d["game_date"] = pd.to_datetime(d.game_date)
days = pd.concat([T0[["season", "game_date"]], A0[["season", "game_date"]]]).drop_duplicates(); D = days.groupby("season").size()
def report(name, daily, seasons, unit="units"):
    # daily: Series indexed by (season, game_date) of P&L; fill no-bet game days with zero
    idx = pd.MultiIndex.from_frame(days[days.season.isin(seasons)]); x = daily.reindex(idx).fillna(0.0); dps = D[seasons].mean()
    sh = x.mean() / x.std(ddof=1) * np.sqrt(dps); by = x.groupby(level=0); ss = (by.mean() / by.std(ddof=1) * np.sqrt(by.size())); tot = by.sum()
    rng = np.random.default_rng(0); S = list(seasons); bs = []
    for _ in range(2000):
        k = rng.choice(len(S), len(S)); y = pd.concat([x.xs(S[i], level=0) for i in k]); bs.append(y.mean() / y.std(ddof=1) * np.sqrt(dps))
    print(f"{name:44} Sharpe {sh:4.2f} (95% {np.percentile(bs, 2.5):.2f} to {np.percentile(bs, 97.5):.2f}) | by season: median {ss.median():.2f}, worst {ss.min():.2f}, best {ss.max():.2f}, negative in {int((ss < 0).sum())}/{len(ss)} | season-level mean/sd {tot.mean() / tot.std(ddof=1):.2f} | bet days {100 * (x != 0).mean():.0f}%")
    return ss
def flat(d, thr, sized=False):
    b = d[(d.pred.abs() >= thr) & (d.res != 0)].copy(); st = np.minimum(b.pred.abs() / 2, 2.5) if sized else 1.0; b["pnl"] = np.where(np.sign(b.pred) * b.res > 0, .909, -1.0) * st
    return b.groupby(["season", "game_date"]).pnl.sum()
S14 = sorted(T0.season.unique()); print(f"game days per season: {D[S14].mean():.0f}\n\nFLAT 1 UNIT PER BET, 2012-26")
st = flat(T0, 2); ss = flat(A0, 2)
report("totals rule, gap 2+", st, S14); report("spread rule, gap 2+", ss, S14); report("both rules together", st.add(ss, fill_value=0), S14)
report("both rules, staked in proportion to the gap", flat(T0, 2, True).add(flat(A0, 2, True), fill_value=0), S14)
x = A0[(A0.edge.abs() >= 5) & (A0.res != 0)].copy(); x["pnl"] = np.where(np.sign(x.edge) * x.res > 0, .909, -1.0); report("day-before spread rule (blind model 5+)", x.groupby(["season", "game_date"]).pnl.sum(), S14)
report("both rules together, without 2024-25", st.add(ss, fill_value=0), [s for s in S14 if s != "2024-25"])
print("\nENGINE (stakes a share of the bankroll; daily return on bankroll), 2015-26")
def eng(feats, mult):
    out = []
    for i, s in enumerate(seas):
        if i < 3: continue
        tr = B[B.season.isin(seas[:i])]; te = B[B.season == s].copy(); pf, _ = fit(tr[feats].to_numpy(float), tr.won.to_numpy()); te["p"] = pf(te[feats].to_numpy(float)); te["f"] = np.maximum((te.p * b - (1 - te.p)) / b, 0) * mult
        d = te[te.f > 0].copy(); d["fa"] = d.f * np.minimum(1.0, 0.25 / d.groupby("game_date").f.transform("sum")); d["r"] = d.fa * np.where(d.won > 0, b, -1.0); out.append(d.groupby(["season", "game_date"]).r.sum())
    return pd.concat(out)
S11 = seas[3:]
for lab, f_, m_ in (("all rules, quarter Kelly", ENG["+all"], .25), ("all rules, half Kelly", ENG["+all"], .5), ("all rules, full Kelly", ENG["+all"], 1.0), ("gap size only, quarter Kelly", ENG["gap"], .25)):
    report(lab, eng(f_, m_), S11)
