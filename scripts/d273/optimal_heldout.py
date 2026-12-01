"""D273: season return of a strategy whose every choice is learned from EARLIER seasons.

Inputs are the walk-forward predictions (each season already predicted by a model fitted
on earlier seasons). On top of that, for each test season:
  - bets are grouped by market and gap bucket (totals 2-3, 3-4, 4+; spread 2-2.5, 2.5-3, 3+)
  - each bucket's cover rate is estimated from earlier seasons only, shrunk toward the
    52.4% break-even with the weight of 100 bets
  - a bucket is bet only if that estimate beats break-even, at a fraction of the Kelly
    stake it implies; at most 25% of bankroll is at risk on one night
Nothing about the test season is used to choose anything. First test season: 2015-16
(three earlier seasons of predictions to learn from)."""
import sys, numpy as np, pandas as pd
S = sys.argv[1]
T = pd.read_csv("data/d266_totals_walkforward.csv.gz"); T["mkt"] = "totals"
A = pd.read_csv(f"{S}/replay/d266_preds.csv").rename(columns={"v1": "pred"}); A["mkt"] = "spread"
def prep(d, edges, names):
    d = d[(d.pred.abs() >= edges[0]) & (d.res != 0)].copy()
    d["bucket"] = d.mkt + " " + pd.cut(d.pred.abs(), edges + [99], labels=names, right=False).astype(str)
    d["won"] = (np.sign(d.pred) * d.res) > 0
    return d[["season", "game_date", "mkt", "bucket", "won"]]
B = pd.concat([prep(T, [2, 3, 4], ["2-3", "3-4", "4+"]), prep(A, [2, 2.5, 3], ["2-2.5", "2.5-3", "3+"])])
B["game_date"] = pd.to_datetime(B.game_date); seas = sorted(B.season.unique()); b = 0.909; BE = 1 / (1 + b); K = 100
def run(mult, markets, first=3):
    rows = []
    for i, s in enumerate(seas):
        if i < first: continue
        prior = B[B.season.isin(seas[:i]) & B.mkt.isin(markets)]; est = {}
        for k, v in prior.groupby("bucket"):
            p = (v.won.sum() + BE * K) / (len(v) + K); est[k] = max((p * b - (1 - p)) / b, 0.0) * mult
        d = B[(B.season == s) & B.mkt.isin(markets)].copy(); d["f"] = d.bucket.map(est).fillna(0.0); d = d[d.f > 0]
        bank = 1.0; peak = 1.0; dd = 0.0; staked = 0.0; profit = 0.0
        for _, day in d.groupby("game_date"):
            f = day.f.to_numpy(); tot = f.sum(); f = f * min(1.0, 0.25 / tot) if tot > 0 else f
            r = np.where(day.won, b, -1.0); staked += bank * f.sum(); profit += bank * (f * r).sum()
            bank *= 1 + (f * r).sum(); peak = max(peak, bank); dd = max(dd, 1 - bank / peak)
        rows.append(dict(season=s, bets=len(d), ret=bank - 1, dd=dd, roi=profit / staked if staked else np.nan, avg_stake=d.f.mean() if len(d) else 0))
    return pd.DataFrame(rows)
pd.set_option("display.width", 200)
print("test seasons:", seas[3], "to", seas[-1], f"({len(seas) - 3} seasons)")
for lab, mk in (("totals + spread", ["totals", "spread"]), ("totals only", ["totals"]), ("spread only", ["spread"])):
    for kl, mult in (("quarter Kelly", .25), ("half Kelly", .5), ("full Kelly", 1.0)):
        r = run(mult, mk); g = (1 + r.ret).prod() ** (1 / len(r)) - 1
        print(f"{lab:16} {kl:13} season return: mean {100 * r.ret.mean():+6.1f}% median {100 * r.ret.median():+6.1f}% sd {100 * r.ret.std(ddof=1):5.1f}% worst {100 * r.ret.min():+6.1f}% best {100 * r.ret.max():+7.1f}% | losing {(r.ret < 0).sum()}/{len(r)} | max drawdown {100 * r.dd.max():.0f}% | compound {100 * g:+.1f}%/season | ROI per unit staked {100 * np.nanmean(r.roi):+.1f}% | bets/season {r.bets.mean():.0f}")
r = run(.25, ["totals", "spread"])
print("\nquarter Kelly, totals + spread, by season:")
print(r.assign(ret=(100 * r.ret).round(1), dd=(100 * r.dd).round(0), roi=(100 * r.roi).round(1), avg_stake=(100 * r.avg_stake).round(2)).to_string(index=False))
x = r[r.season != "2024-25"]; print(f"without 2024-25: mean {100 * x.ret.mean():+.1f}% median {100 * x.ret.median():+.1f}% sd {100 * x.ret.std(ddof=1):.1f}%")
r.to_csv("data/d273_optimal_heldout.csv", index=False)
