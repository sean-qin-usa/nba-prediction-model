"""Both live rules by season in the backtest (repaired frames): record, units and line value.
Totals: |prediction| >= 2 at the opening total. Spread: market-blind model 5+ points from the opening spread."""
import numpy as np, pandas as pd
T = pd.read_csv("data/d266_totals_walkforward.csv.gz"); A = pd.read_csv("data/session_inputs/replay/d266_frame.csv"); A = A[A.season >= "2012-13"]
def tab(d, gap, thr):
    b = d[(d[gap].abs() >= thr) & (d.res != 0)].copy(); b["w"] = np.sign(b[gap]) * b.res > 0; b["clv"] = np.sign(b[gap]) * b.move; b["u"] = np.where(b.w, .909, -1.0)
    r = b.groupby("season").agg(bets=("w", "size"), won=("w", "sum"), units=("u", "sum"), clv=("clv", "mean")); r["lost"] = r.bets - r.won; r["cover"] = 100 * r.won / r.bets
    tot = dict(bets=len(b), won=int(b.w.sum()), lost=int((~b.w).sum()), cover=100 * b.w.mean(), units=b.u.sum(), clv=b.clv.mean(), seasons_win=int((r.units > 0).sum()), seasons_clv=int((r.clv > 0).sum()))
    return r, tot
rt, tt_ = tab(T, "pred", 2.0); rs, ts = tab(A, "edge", 5.0)
J = rt.join(rs, lsuffix="_t", rsuffix="_s", how="outer"); pd.set_option("display.width", 220)
print(J[["won_t", "lost_t", "cover_t", "units_t", "clv_t", "won_s", "lost_s", "cover_s", "units_s", "clv_s"]].round(2).to_string())
print("TOTALS all:", {k: round(v, 2) for k, v in tt_.items()}); print("SPREAD all:", {k: round(v, 2) for k, v in ts.items()})
for lab, m in (("2012-19", J.index < "2019-20"), ("2019-26", J.index >= "2019-20")):
    x = J[m]; print(lab, f"totals {int(x.won_t.sum())}-{int(x.lost_t.sum())} ({100 * x.won_t.sum() / (x.won_t.sum() + x.lost_t.sum()):.1f}%) | spread {int(x.won_s.sum())}-{int(x.lost_s.sum())} ({100 * x.won_s.sum() / (x.won_s.sum() + x.lost_s.sum()):.1f}%)")
J.to_csv("data/d280_by_season.csv")
