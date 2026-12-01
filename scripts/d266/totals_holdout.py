"""D267: (1) reverse holdout. The D266 gate tested 2012-26 and only ever TRAINED on 2007-12.
Fit once on 2012-13..2025-26 and score 2007-08..2011-12, five seasons no test has touched.
(2) Do expected absences (as-of-open, 2019-26) add to the totals model? Joint regression."""
import sys, numpy as np, pandas as pd, duckdb, statsmodels.api as sm
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
from nbapred.market import totals as tt
f = pd.read_csv(ROOT / "data" / "ats19_frame_offset.csv.gz", dtype={"game_id": str}); f["game_id"] = f.game_id.str.zfill(10)
f = f.dropna(subset=["open_total", "close_total", "open_margin"]).drop_duplicates("game_id"); f = f[(f.open_total > 150) & (f.close_total > 150)]
c = duckdb.connect(sys.argv[1], read_only=True)
pts = c.execute("""select h.game_id, h.pts + a.pts total from nba_games h join nba_games a using (game_id)
  where h.is_home and not a.is_home and h.game_id like '002%' and h.wl is not null""").fetchdf().drop_duplicates("game_id")
tg = c.execute("select game_id, team_abbrev team, game_date, season from nba_games where game_id like '002%' and season >= '2007-08' and season <= '2025-26'").fetchdf()
g = tt.add_features(f.merge(pts, on="game_id")[["season", "game_id", "game_date", "home", "away", "open_total", "close_total", "total", "open_margin"]], tg)
seas = sorted(g.season.unique()); early = seas[:5]
tr = g[~g.season.isin(early)]; te = g[g.season.isin(early)]
co = tt.fit(tr.assign(season="x"), ["x", "y"], 1)          # equal weights: no "age" runs backwards
p = tt.predict(co, te); r = te.res.to_numpy(); rc = (te.total - te.close_total).to_numpy()
print("REVERSE HOLDOUT: fit 2012-26, test", early[0], "to", early[-1], "| games", len(te))
print(f"   squared error: opener {np.mean(r ** 2):.2f} | model {np.mean((r - p) ** 2):.2f} | close {np.mean(rc ** 2):.2f}")
for thr in (1.5, 2.0, 3.0):
    ms = (np.abs(p) >= thr) & (r != 0); w = (np.sign(p[ms]) * r[ms]) > 0
    by = te[ms].assign(w=w).groupby("season").w.agg(["mean", "size"])
    print(f"   |prediction| >= {thr}: {100 * w.mean():.1f}% ±{100 * np.sqrt(w.mean() * (1 - w.mean()) / len(w)):.1f} n={len(w)} | by season {dict(zip(by.index, (100 * by['mean']).round(1)))} | overs {100 * (p[ms] > 0).mean():.0f}% | line moved our way {(np.sign(p[ms]) * te.move.to_numpy()[ms]).mean():+.2f}")
print("   every over, no model:", round(100 * (r[r != 0] > 0).mean(), 1), "%")
cap = pd.read_csv(ROOT / "data" / "capstone_2019_26.csv", dtype={"game_id": str}); cap["game_id"] = cap.game_id.str.zfill(10)
m = g.merge(cap[["game_id", "eo_home", "eo_away", "p_us"]], on="game_id", how="inner")
m["eo_sum"] = m.eo_home + m.eo_away
m["resc"] = m.total - m.close_total
print("\nEXPECTED ABSENCES (as-of-open), 2019-26, added to the nine totals features. games", len(m), "| sd eo_sum", round(m.eo_sum.std(), 2))
for y, lab in (("res", "final - OPENER"), ("move", "line move"), ("resc", "final - CLOSE")):
    q = sm.OLS(m[y], sm.add_constant(m[tt.FEATURES + ["eo_sum"]])).fit(cov_type="cluster", cov_kwds={"groups": m.season})
    print(f"   {lab:15} per expected absence: {q.params['eo_sum']:+.3f} ± {q.bse['eo_sum']:.3f} (t {q.tvalues['eo_sum']:+.1f})")

# (3) D267 PRE-STATED before running: the centred variant (prediction minus the season's
# running mean prediction) looked better on 2012-26 AFTER the gate was read. Adopt it as the
# next candidate only if, on this untouched 2007-12 holdout, it covers more than the plain
# prediction at |.| >= 2 AND at least 54%.
pc = p - te.assign(p=p).groupby("season").p.transform(lambda s: s.expanding().mean().shift(1).fillna(0)).to_numpy()
print("\nCENTRED VARIANT on the 2007-12 holdout:")
for thr in (1.5, 2.0, 3.0):
    ms = (np.abs(pc) >= thr) & (r != 0); w = (np.sign(pc[ms]) * r[ms]) > 0
    by = te[ms].assign(w=w).groupby("season").w.mean()
    print(f"   |centred| >= {thr}: {100 * w.mean():.1f}% ±{100 * np.sqrt(w.mean() * (1 - w.mean()) / len(w)):.1f} n={len(w)} | seasons above 52.4%: {(by > .524).sum()}/5 | overs {100 * (pc[ms] > 0).mean():.0f}%")
