"""D277 diagnostic (changes nothing): how far would the frozen 2026-27 coefficients move if refitted on
the repaired opening lines? Totals: data/totals_offset_coefs.json. Spread: ridge 3000 on [edge, rest_diff, abs_open]."""
import sys, json, numpy as np, pandas as pd, duckdb
sys.path.insert(0, ".")
from nbapred.market import totals as tt
S = "data/session_inputs"
def feats(path):
    f = pd.read_csv(path, dtype={"game_id": str}); f["game_id"] = f.game_id.str.zfill(10)
    f = f.dropna(subset=["open_total", "close_total", "open_margin"]).drop_duplicates("game_id"); f = f[(f.open_total > 150) & (f.close_total > 150)]
    c = duckdb.connect(f"{S}/replay/snap5.duckdb", read_only=True)
    pts = c.execute("select h.game_id,h.pts+a.pts total from nba_games h join nba_games a using(game_id) where h.is_home and not a.is_home and h.game_id like '002%' and h.wl is not null").fetchdf().drop_duplicates("game_id")
    tg = c.execute("select game_id,team_abbrev team,game_date,season from nba_games where game_id like '002%' and season>='2007-08' and season<='2025-26'").fetchdf()
    return tt.add_features(f.merge(pts, on="game_id")[["season", "game_id", "game_date", "home", "away", "open_total", "close_total", "total", "open_margin"]], tg)
fz = tt.coefficients(); gn = feats("data/ats19_frame_offset.csv.gz"); go = feats("data/backup_pre_d277/ats19_frame_offset.csv.gz")
seas = sorted(gn.season.unique()); rn = tt.fit(gn, seas + ["2026-27"], len(seas)); ro = tt.fit(go, seas + ["2026-27"], len(seas))
per = lambda co: {k: round(b / s, 4) for k, b, s in zip(co["features"], co["beta"], co["sd"])}
print("TOTALS coefficients per raw unit\n  frozen (live)      ", per(fz), "intercept", round(fz["intercept"], 3))
print("  refit, old openers ", per(ro), "intercept", round(ro["intercept"], 3)); print("  refit, repaired    ", per(rn), "intercept", round(rn["intercept"], 3))
x = gn[gn.season == "2025-26"]; pf = tt.predict(fz, x); pn = tt.predict(rn, x)
print(f"  on 2025-26 games ({len(x)}): mean |frozen - repaired prediction| {np.abs(pf - pn).mean():.2f} pts, corr {np.corrcoef(pf, pn)[0, 1]:.3f}; 2+ point bets frozen {int((np.abs(pf) >= 2).sum())}, repaired {int((np.abs(pn) >= 2).sum())}, in both {int(((np.abs(pf) >= 2) & (np.abs(pn) >= 2) & (np.sign(pf) == np.sign(pn))).sum())}")
r = x.res.to_numpy(); 
for lab, p in (("frozen", pf), ("repaired refit", pn)):
    m = (np.abs(p) >= 2) & (r != 0); w = (np.sign(p[m]) * r[m]) > 0; print(f"     {lab:15} in-sample 2025-26 cover at 2+: {100 * w.mean():.1f}% n={m.sum()}")
try:
    import time
    for i in range(6):
        try: c = duckdb.connect("data/nba.duckdb", read_only=True); break
        except Exception: time.sleep(10)
    tp = c.execute("select game_date, home, away, pred, bucket, features from totals_paper").fetchdf(); F = pd.DataFrame([json.loads(s) for s in tp.features])
    if set(fz["features"]) <= set(F.columns):
        pl = tt.predict(rn, F); pfz = tt.predict(fz, F)
        print(f"  this season's {len(tp)} logged totals: frozen reproduces the logged prediction to {np.abs(pfz - tp.pred).max():.3f}; repaired refit differs by {np.abs(pl - tp.pred).mean():.2f} pts on average (max {np.abs(pl - tp.pred).max():.2f}); |pred|>=2 logged {int((tp.pred.abs() >= 2).sum())}, refit {int((np.abs(pl) >= 2).sum())}")
    else: print("  totals_paper features do not carry all model inputs:", sorted(set(fz["features"]) - set(F.columns)))
except Exception as e: print("  live table check skipped:", str(e)[:120])
print("\nSPREAD offset, ridge 3000 on all seasons [edge, rest_diff, abs_open]")
for lab, p in (("old openers", "data/backup_pre_d277/pvt_frame.csv"), ("repaired", f"{S}/replay/pvt_frame.csv")):
    f = pd.read_csv(p); X = f[["edge", "rest_diff", "abs_open"]].to_numpy(float); b = np.linalg.solve(X.T @ X + 3000 * np.eye(3), X.T @ f.res.to_numpy(float)); print(f"  {lab:12} {np.round(b, 4).tolist()}  (n={len(f)})")
try: print("  live data/offset_coefs.json:", json.dumps(json.load(open("data/offset_coefs.json")))[:300])
except Exception as e: print(e)
