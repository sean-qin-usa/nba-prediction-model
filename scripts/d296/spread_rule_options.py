"""D296: is the live day-before spread rule (market-blind model 5+ points from the first line) what past seasons
would choose? (A) 2012-26, evening-before pricing: cover by size of the raw disagreement and by part of season,
and three rules side by side: raw 5+, corrected gap 2+ (trust layer), and the engine's spread leg (bet when the
walk-forward win probability clears break-even). (B) the same three on the 2026-27 day-before replay, graded at
the consensus first line at -110. Usage: python3 scripts/d296/spread_rule_options.py DB_SNAPSHOT"""
import sys, numpy as np, pandas as pd, duckdb
src = open("scripts/d273/full_engine.py").read(); argv = sys.argv; sys.argv = ["x", "data/session_inputs"]; exec(src[:src.index('print(f"candidates')]); sys.argv = argv
g = pd.read_csv("data/session_inputs/replay/d266_frame.csv", dtype={"game_id": str}); P = pd.read_csv("data/session_inputs/replay/d266_preds.csv", dtype={"game_id": str})
g = g.merge(P[["game_id", "v1"]], on="game_id"); g = g[g.res != 0].copy(); g["game_date"] = pd.to_datetime(g.game_date); g["mon"] = g.game_date.dt.month
g["w_raw"] = (np.sign(g.edge) * g.res > 0).astype(int); g["w_cor"] = (np.sign(g.v1) * g.res > 0).astype(int); g["ae"] = g.edge.abs()
def line(x, w): 
    by = x.groupby("season")[w].agg(["sum", "size"]); u = (by["sum"] * 0.909 - (by["size"] - by["sum"]))
    return f"{100 * x[w].mean():5.1f}% on {len(x):4d} ({len(x) / 14:5.1f}/season) | units {u.sum():+6.1f} | losing seasons {(u < 0).sum()}/{len(u)}"
print("A. 2012-26, model against the opening spread, evening-before pricing")
for lo, hi in ((3, 4), (4, 5), (5, 6), (6, 99)): print(f"   raw disagreement {lo}-{hi if hi < 99 else '+'}: {line(g[(g.ae >= lo) & (g.ae < hi)], 'w_raw')}")
r5 = g[g.ae >= 5]
for lab, m in (("Oct-Nov", r5.mon.isin([10, 11])), ("Dec-Mar", r5.mon.isin([12, 1, 2, 3])), ("Apr", r5.mon == 4)): print(f"   raw 5+ in {lab}: {line(r5[m], 'w_raw')}")
for thr in (4, 5, 6): print(f"   RULE raw {thr}+: {line(g[g.ae >= thr], 'w_raw')}")
print(f"   RULE corrected gap 2+: {line(g[g.v1.abs() >= 2], 'w_cor')}")
r, Pp = run(ENG["+all"], 0.25); sp = Pp[(Pp.tot == 0) & (Pp.f > 0)]; print(f"   RULE engine spread leg (2015-26 only, 11 seasons): {100 * sp.won.mean():.1f}% on {len(sp)} ({len(sp) / 11:.1f}/season) | units {(sp.won * 1.909 - 1).sum():+.1f} | losing seasons {int(((sp.won * 1.909 - 1).groupby(sp.season).sum() < 0).sum())}/11")
for lab, m in (("Oct-Nov", sp.m_early_s == 1), ("Dec-Jan", (sp.m_early_s + sp.m_feb_s + sp.m_mar_s + sp.m_apr_s) == 0), ("Feb", sp.m_feb_s == 1), ("Mar", sp.m_mar_s == 1), ("Apr", sp.m_apr_s == 1)): print(f"      engine spread bets in {lab}: {int(m.sum())} ({100 * sp[m].won.mean():.1f}%)")
# B. this season's replay
R = pd.read_csv("data/d295/spread_season_replay.csv", parse_dates=["game_date"]); R = R[R.margin != R.m_line].copy()
con = duckdb.connect(sys.argv[1], read_only=True); t = con.execute("select distinct game_date d, team_abbrev t from nba_games where game_id like '002%' and game_date >= '2026-10-01'").fetchdf(); t["d"] = pd.to_datetime(t.d); t = t.sort_values("d"); t["prev"] = t.groupby("t").d.shift(1)
rest = {(x.t, x.d): min((x.d - x.prev).days, 7) if pd.notna(x.prev) else 7 for x in t.itertuples()}
R["rest_diff"] = [rest.get((h, d), 7) - rest.get((a, d), 7) for h, a, d in zip(R.home, R.away, R.game_date)]; R["abs_open"] = R.m_line.abs(); R["e_wf"] = R.m_wf - R.m_line; R["e_reg"] = R.m_model - R.m_line
X = g[["edge", "rest_diff", "abs_open"]].to_numpy(float); bco = np.linalg.solve(X.T @ X + 3000 * np.eye(3), X.T @ g.res.to_numpy(float)); print("\nB. 2026-27 replay, 261 games, graded at the consensus first line at -110 | trust coefficients fitted on 2012-26:", np.round(bco, 3))
R["pred"] = R[["e_wf", "rest_diff", "abs_open"]].to_numpy(float) @ bco; res = R.margin - R.m_line
pf, _ = fit(B[ENG["+all"]].to_numpy(float), B.won.to_numpy()); F = pd.DataFrame(0.0, index=R.index, columns=ENG["+all"]); m = R.game_date.dt.month
F["gap_s"] = R.pred.abs(); F["m_early_s"] = m.isin([10, 11]).astype(float); F["m_feb_s"] = (m == 2).astype(float); F["m_mar_s"] = (m == 3).astype(float); F["m_apr_s"] = (m == 4).astype(float)
F["on_fav"] = (np.sign(R.pred) == np.sign(R.m_line)).astype(float); F["on_home"] = (R.pred > 0).astype(float); R["p_eng"] = pf(F.to_numpy(float))
def rec(mask, side):
    w = (np.sign(side[mask]) * res[mask] > 0); a = R.game_date[mask] < "2026-11-05"
    f1 = lambda x: f"{int(x.sum())}-{int((~x).sum())}"
    return f"{f1(w):>6} ({(w.sum() * 0.909 - (~w).sum()):+5.2f}u) | Oct 21-Nov 4 {f1(w[a])} | since {f1(w[~a])}"
print("   registered: plain-sum model 5+        ", rec(R.e_reg.abs() >= 5, R.e_reg)); print("   walk-forward weights 5+               ", rec(R.e_wf.abs() >= 5, R.e_wf))
print("   corrected gap 2+ (walk-forward model) ", rec(R.pred.abs() >= 2, R.pred)); print("   corrected gap 1.5+                    ", rec(R.pred.abs() >= 1.5, R.pred))
print("   engine spread leg (p above break-even)", rec(R.p_eng > BE, R.pred), "| threshold gap where p crosses break-even in Nov:", round(float(R[(R.p_eng > BE)].pred.abs().min()), 2) if (R.p_eng > BE).any() else None)
print("   share of games each rule bets:", {k: round(100 * float(v.mean()), 1) for k, v in (("reg5", R.e_reg.abs() >= 5), ("wf5", R.e_wf.abs() >= 5), ("gap2", R.pred.abs() >= 2), ("engine", R.p_eng > BE))})
