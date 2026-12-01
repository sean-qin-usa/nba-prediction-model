"""D284: (1) why does the engine bet more in recent seasons? (2) how much rests on 2024-25, and was anything
fitted on it? Rebuilt frames (D282). Run from the repo root."""
import sys, numpy as np, pandas as pd
src = open("scripts/d273/full_engine.py").read(); pre = src[:src.index('print(f"candidates')]; sys.argv = ["x", "data/session_inputs"]; exec(pre)
pd.set_option("display.width", 230)
F = ENG["+all"]
def engine(Bx, mult=0.25, label_all=False):
    seas_ = sorted(Bx.season.unique()); rows = []
    for i, s in enumerate(seas_):
        if i < 3: continue
        tr = Bx[Bx.season.isin(seas_[:i])]; te = Bx[Bx.season == s].copy(); pf, _ = fit(tr[F].to_numpy(float), tr.won.to_numpy()); te["p"] = pf(te[F].to_numpy(float)); te["f"] = np.maximum((te.p * b - (1 - te.p)) / b, 0) * mult
        d = te[te.f > 0]; bank = 1.0
        for _, day in d.groupby("game_date"):
            f = day.f.to_numpy(); f = f * min(1.0, 0.25 / f.sum()); bank *= 1 + (f * np.where(day.won > 0, b, -1.0)).sum()
        rows.append(dict(season=s, cand_tot=int((te.tot == 1).sum()), bet_tot=int((d.tot == 1).sum()), cand_spr=int((te.tot == 0).sum()), bet_spr=int((d.tot == 0).sum()), p_tot=100 * te[te.tot == 1].p.mean(), p_spr=100 * te[te.tot == 0].p.mean(),
                         gap_tot=te[te.tot == 1].gap.mean(), gap_spr=te[te.tot == 0].gap.mean(), ret=100 * (bank - 1)))
    return pd.DataFrame(rows)
R = engine(B); R["take_tot"] = 100 * R.bet_tot / R.cand_tot; R["take_spr"] = 100 * R.bet_spr / R.cand_spr
print("1. CANDIDATES (model 1.5+ points from the opener) and the share the engine bets, by season")
print(R[["season", "cand_tot", "bet_tot", "take_tot", "p_tot", "cand_spr", "bet_spr", "take_spr", "p_spr", "ret"]].round(1).to_string(index=False))
for lab, m in (("2015-16..2022-23", R.season < "2023-24"), ("2023-24..2025-26", R.season >= "2023-24")):
    x = R[m]; print(f"   {lab}: totals candidates {x.cand_tot.mean():.0f}, bet {x.bet_tot.mean():.0f} ({100 * x.bet_tot.sum() / x.cand_tot.sum():.0f}%) | spread candidates {x.cand_spr.mean():.0f}, bet {x.bet_spr.mean():.0f} ({100 * x.bet_spr.sum() / x.cand_spr.sum():.0f}%)")
a, c = R[R.season < "2023-24"], R[R.season >= "2023-24"]; more = (c.bet_tot + c.bet_spr).mean() - (a.bet_tot + a.bet_spr).mean()
rate_a = (a.bet_tot.sum() + a.bet_spr.sum()) / (a.cand_tot.sum() + a.cand_spr.sum()); from_cand = ((c.cand_tot + c.cand_spr).mean() - (a.cand_tot + a.cand_spr).mean()) * rate_a
print(f"   extra bets a season: {more:.0f}; of which from more candidates at the old take-up rate: {from_cand:.0f} ({100 * from_cand / more:.0f}%), from betting a larger share of them: {more - from_cand:.0f}")
T0 = pd.read_csv("data/d266_totals_walkforward.csv.gz"); A0 = pd.read_csv("data/session_inputs/replay/d266_preds.csv").rename(columns={"v1": "pred"})
print("\n   why more candidates: totals opener vs model, and line movement, by era")
for lab, lo, hi in (("2015-16..2019-20", "2015-16", "2019-20"), ("2020-21..2022-23", "2020-21", "2022-23"), ("2023-24..2025-26", "2023-24", "2025-26")):
    t = T0[(T0.season >= lo) & (T0.season <= hi)]; s_ = A0[(A0.season >= lo) & (A0.season <= hi)]
    print(f"   {lab}: totals: sd of prediction {t.pred.std():.2f}, sd of (opener - recent closes) {t.z_mkt.std():.2f}, mean |open-close| {t.move.abs().mean():.2f}, mean opening total {t.open_total.mean():.0f} | spread: sd of prediction {s_.pred.std():.2f}, sd of blind gap {s_.edge.std():.2f}, mean |open-close| {s_.move.abs().mean():.2f}")
print("\n2. HOW MUCH RESTS ON 2024-25")
for nm, d0 in (("spread rule, gap 2+", A0), ("totals rule, gap 2+", T0)):
    x = d0[(d0.pred.abs() >= 2) & (d0.res != 0)].copy(); x["w"] = np.sign(x.pred) * x.res > 0; u = np.where(x.w, .909, -1.0); y = x[x.season != "2024-25"]; uy = np.where(y.w, .909, -1.0)
    print(f"   {nm}: all {100 * x.w.mean():.1f}% on {len(x)}, {u.sum():+.1f} units | without 2024-25 {100 * y.w.mean():.1f}% on {len(y)}, {uy.sum():+.1f} units | 2024-25 share of the profit {100 * (u.sum() - uy.sum()) / u.sum():.0f}%")
print(f"   engine: median {R.ret.median():+.1f}%, without 2024-25 {R[R.season != '2024-25'].ret.median():+.1f}%; mean {R.ret.mean():+.1f}% vs {R[R.season != '2024-25'].ret.mean():+.1f}%")
R2 = engine(B[B.season != "2024-25"]); r26 = R2[R2.season == "2025-26"].ret.iloc[0]; print(f"   2025-26 is the only season whose rules were learned from 2024-25: {R[R.season == '2025-26'].ret.iloc[0]:+.1f}% as run, {r26:+.1f}% if 2024-25 is withheld from its training")
g = pd.read_csv("data/session_inputs/replay/d266_frame.csv"); X = g[["edge", "rest_diff", "abs_open"]].to_numpy(float); h = g[g.season != "2024-25"]; Xh = h[["edge", "rest_diff", "abs_open"]].to_numpy(float)
tr = lambda X_, y_: np.linalg.solve(X_.T @ X_ + 3000 * np.eye(3), X_.T @ y_)[0]
print(f"   trust in the spread model fitted on all seasons {tr(X, g.res.to_numpy(float)):.3f}; without 2024-25 {tr(Xh, h.res.to_numpy(float)):.3f}")
x = A0[(A0.pred.abs() >= 2) & (A0.res != 0)].copy(); x["w"] = np.sign(x.pred) * x.res > 0; x["early"] = pd.to_datetime(x.game_date).dt.month.isin([10, 11])
print(f"   spread rule in Oct-Nov: {100 * x[x.early].w.mean():.1f}% on {int(x.early.sum())}; without 2024-25 {100 * x[x.early & (x.season != '2024-25')].w.mean():.1f}% on {int((x.early & (x.season != '2024-25')).sum())} | 2024-25 by month: " + " ".join(f"{m}:{100 * v.w.mean():.0f}%({len(v)})" for m, v in x[x.season == '2024-25'].groupby(pd.to_datetime(x[x.season == '2024-25'].game_date).dt.strftime('%b'), sort=False)))
by = x.groupby("season").w.agg(["mean", "size"]); z = (by["mean"] - x.w.mean()) / np.sqrt(x.w.mean() * (1 - x.w.mean()) / by["size"]); print("   spread rule, each season's z-score against the pooled rate:", " ".join(f"{s[2:]}:{v:+.1f}" for s, v in z.items()))
