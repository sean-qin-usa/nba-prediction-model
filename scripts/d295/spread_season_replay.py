"""D295: the day-before spread view replayed over every 2026-27 game date (`early_view.py --replay`, one JSON
a date in REPLAY_DIR), collected and scored. Registered arm = frozen model; wf arm = walk-forward piece weights.
Usage: python3 scripts/d295/spread_season_replay.py REPLAY_DIR DB_SNAPSHOT"""
import sys, glob, json, numpy as np, pandas as pd, duckdb
R = pd.DataFrame([r for f in sorted(glob.glob(sys.argv[1] + "/early_*.json")) for r in json.load(open(f))]); R["game_date"] = pd.to_datetime(R.game_date)
R.to_csv("data/d295/spread_season_replay.csv", index=False); print("games replayed:", len(R), "| dates", R.game_date.nunique(), "| median lead", round(R.lead_hours.median(), 1), "h, books", round(R.n_books.median(), 1))
def tab(x, p=""):
    o = x[p + "outcome"]; price = x[p + "price"]; pnl = np.where(o == 1, price - 1, np.where(o == 0, -1.0, 0.0)); w = int((o == 1).sum()); l = int((o == 0).sum())
    return f"{w}-{l}  {100 * w / max(w + l, 1):5.1f}%  {pnl.sum():+6.2f}u  per bet {pnl.mean() if len(x) else float('nan'):+.2f}  beat close {x[p + 'clv_pts'].mean():+.2f} (n={len(x)})"
P = [("whole season", R.game_date >= "2026-10-01"), ("Oct 21-Nov 4 (rule was shaped on these)", R.game_date < "2026-11-05"), ("Nov 5-15 (rule frozen, view not running)", (R.game_date >= "2026-11-05") & (R.game_date < "2026-11-16")), ("Nov 16-25 (view live)", R.game_date >= "2026-11-16")]
for lab, p in (("REGISTERED ARM", ""), ("WALK-FORWARD ARM", "wf_")):
    for b, bl in (("E5", "gap 5+ (booked)"), ("E3", "gap 3-5 (logged)"), ("E0", "under 3 (control)")):
        print(f"\n{lab}, {bl}")
        for pl, pm in P: print(f"   {pl:42} {tab(R[pm & (R[p + 'bucket'] == b)], p)}")
x = R.assign(edge_abs=R.edge.abs()); late = R.game_date >= "2026-11-05"
for nm, m in (("whole season", x.edge_abs > -1), ("since Nov 5", late)):
    d = x[m].dropna(subset=["m_close"]); mv = d.m_close - d.m_line; sl = np.polyfit(d.edge, mv, 1)[0]; se = np.sqrt(((mv - sl * d.edge - (mv - sl * d.edge).mean()) ** 2).sum() / (len(d) - 2) / ((d.edge - d.edge.mean()) ** 2).sum())
    print(f"\nline move to the close per point of (model - first line), {nm}: {sl:+.3f} +- {se:.3f} (n={len(d)})")
con = duckdb.connect(sys.argv[2], read_only=True); L = con.execute("select game_date, home, away, m_model, edge, bucket, side, taken_margin, outcome, pnl_units, clv_pts, quote_ts from early_paper where game_date >= '2026-11-16'").fetchdf(); L["game_date"] = pd.to_datetime(L.game_date)
M = R.merge(L, on=["game_date", "home", "away"], suffixes=("", "_live")); d = (M.m_model - M.m_model_live).abs()
print(f"\nparity with the live view since Nov 16: {len(M)} games in both; model margin differs by median {d.median():.3f}, 90th pct {d.quantile(.9):.3f}, max {d.max():.2f}; same bucket in {int((M.bucket == M.bucket_live).sum())}")
print("live booked:", L[L.bucket == "E5"][["game_date", "home", "away", "edge", "side", "outcome"]].round(2).to_string(index=False)); print("replay booked since Nov 16:", R[(R.bucket == "E5") & (R.game_date >= "2026-11-16")][["game_date", "home", "away", "edge", "side", "outcome", "quote_ts"]].round(2).to_string(index=False))
