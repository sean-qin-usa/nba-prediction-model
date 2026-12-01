"""D294 follow-up: the engine's take-up rule fitted on the last N seasons, N = 2..10 and all; and where the
largest drawdown of the 3-season version happens. Run from the repo root."""
import numpy as np, pandas as pd
src = open("scripts/d293/engine_weighting.py").read(); exec(src[:src.index("V = [")])
def path(window, season):
    i = seas.index(season); tr = B[B.season.isin(seas[:i])]; age = i - 1 - tr.season.map(idx).to_numpy()
    if window: tr = tr[age < window]
    te = B[B.season == season].copy(); te["p"] = fitw(tr[F].to_numpy(float), tr.won.to_numpy(), np.ones(len(tr)))(te[F].to_numpy(float)); te["f"] = np.maximum((te.p * b - (1 - te.p)) / b, 0) * 0.25
    d = te[te.f > 0]; bank = 1.0; rows = []
    for day_, day in d.groupby("game_date"):
        f = day.f.to_numpy(); f = f * min(1.0, 0.25 / f.sum()); r = np.where(day.won > 0, b, -1.0); bank *= 1 + (f * r).sum(); rows.append(dict(date=day_, bank=bank, n=len(f), staked=f.sum(), won=int((day.won > 0).sum()), tot=int(day.tot.sum())))
    return pd.DataFrame(rows), d
out = []
for N in (2, 3, 4, 5, 6, 7, 8, 10, None):
    R_, ll, ll_s = run_w(window=N); out.append(dict(seasons_used="all" if N is None else N, median=R_.ret.median(), mean=R_.ret.mean(), worst=R_.ret.min(), best=R_.ret.max(), losing=int((R_.ret < 0).sum()), max_dd=R_.dd.max(), dd_season=R_.dd.idxmax(), median_dd=R_.dd.median(), roi=(R_.roi * R_.bets).sum() / R_.bets.sum(), bets=R_.bets.mean(), logloss_x1e4=1e4 * ll))
    if N in (3, 4, None): print(f"last {N} seasons: drawdown by season:", " ".join(f"{s[2:]}:{v:.0f}" for s, v in R_.dd.items()), "| mean stake %:", "")
o = pd.DataFrame(out); o["logloss_x1e4"] = o.logloss_x1e4 - o.logloss_x1e4.iloc[-1]; pd.set_option("display.width", 250); print(o.round(1).to_string(index=False))
R3, _, _ = run_w(window=3); s = R3.dd.idxmax(); P3, d3 = path(3, s); Pa, da = path(None, s)
for lab, P_, d_ in (("last 3 seasons", P3, d3), ("all earlier seasons", Pa, da)):
    pk = P_.bank.cummax(); ddn = 1 - P_.bank / pk; j = ddn.idxmax(); k = P_.bank[: j + 1].idxmax(); seg = P_.iloc[k + 1: j + 1]; segb = d_[(d_.game_date > P_.date[k]) & (d_.game_date <= P_.date[j])]
    print(f"\n{s}, {lab}: {len(d_)} bets, mean stake {100 * d_.f.mean():.1f}% of bankroll, max stake {100 * d_.f.max():.1f}% | season return {100 * (P_.bank.iloc[-1] - 1):+.0f}%")
    print(f"   largest drawdown {100 * ddn.max():.0f}%: peak {str(P_.date[k])[:10]} (bankroll {P_.bank[k]:.2f}) to trough {str(P_.date[j])[:10]} ({P_.bank[j]:.2f}); in that stretch {len(segb)} bets, won {int(segb.won.sum())} ({100 * segb.won.mean():.0f}%), {int(segb.tot.sum())} totals / {int((1 - segb.tot).sum())} spread, mean stake {100 * segb.f.mean():.1f}%, mean stated win chance {100 * segb.p.mean():.1f}%")
    print(f"   days with 20%+ of the bankroll at risk: {int((P_.staked >= 0.2).sum())} of {len(P_)} | bankroll at season low {P_.bank.min():.2f}")
