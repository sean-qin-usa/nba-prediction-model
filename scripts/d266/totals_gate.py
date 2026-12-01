"""D266 totals gate, on the shared code path (nbapred/market/totals.py).
PRE-DECLARED: features and fit as in that module; test seasons 2012-13..2025-26, each fitted
on strictly earlier seasons. PASS = over/under at the OPENER on |prediction| >= 2.0 covers
above 52.4% with the season-level mean t >= 2, and squared error beats the opener in >= 10/14.
  --freeze   also write data/totals_offset_coefs.json (fit on every completed season, for 2026-27)"""
import json, sys
import numpy as np, pandas as pd, duckdb
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
from nbapred.market import totals as tt
DB = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else str(ROOT / "data" / "nba.duckdb")
f = pd.read_csv(ROOT / "data" / "ats19_frame_offset.csv.gz", dtype={"game_id": str}); f["game_id"] = f.game_id.str.zfill(10)
f = f.dropna(subset=["open_total", "close_total", "open_margin"]).drop_duplicates("game_id")
f = f[(f.open_total > 150) & (f.close_total > 150)]
c = duckdb.connect(DB, read_only=True)
pts = c.execute("""select h.game_id, h.pts + a.pts total from nba_games h join nba_games a using (game_id)
  where h.is_home and not a.is_home and h.game_id like '002%' and h.wl is not null""").fetchdf().drop_duplicates("game_id")
tg = c.execute("""select game_id, team_abbrev team, game_date, season from nba_games
  where game_id like '002%' and season >= '2007-08' and season <= '2025-26'""").fetchdf()
g = tt.add_features(f.merge(pts, on="game_id")[["season", "game_id", "game_date", "home", "away", "open_total", "close_total", "total", "open_margin"]], tg)
seas = sorted(g.season.unique()); preds, keep, rows = [], [], []
for i, sn in enumerate(seas):
    if i < 5: continue
    te = g[g.season == sn]; p = tt.predict(tt.fit(g[g.season.isin(seas[:i])], seas, i), te); preds.append(p); keep.append(te)
    r = te.res.to_numpy(); rows.append(dict(season=sn, gain=(r ** 2).mean() - ((r - p) ** 2).mean()))
O = pd.DataFrame(rows); T = pd.concat(keep); P = np.concatenate(preds); r = T.res.to_numpy(); rc = (T.total - T.close_total).to_numpy()
se = lambda x: np.std(x, ddof=1) / np.sqrt(len(x))
print(f"games {len(g)} | squared error vs opener: gain {O.gain.mean():+.3f} (t {O.gain.mean() / se(O.gain):+.2f}), better in {(O.gain > 0).sum()}/14")
for thr in (1.5, 2.0, 3.0):
    ms = (np.abs(P) >= thr) & (r != 0); w = (np.sign(P[ms]) * r[ms]) > 0
    by = T[ms].assign(w=w).groupby("season").w.mean(); t = (by.mean() - 0.524) / se(by.to_numpy())
    msc = (np.abs(P) >= thr) & (rc != 0); wc = (np.sign(P[msc]) * rc[msc]) > 0
    print(f"  |prediction| >= {thr}: {100 * w.mean():.1f}% ±{100 * np.sqrt(w.mean() * (1 - w.mean()) / len(w)):.1f} n={len(w)} | seasons above 52.4%: {(by > .524).sum()}/14 (t {t:+.1f}) | overs {100 * (P[ms] > 0).mean():.0f}% | line moved our way {(np.sign(P[ms]) * T.move.to_numpy()[ms]).mean():+.2f} | at the close {100 * wc.mean():.1f}%")
T.assign(pred=P).to_csv(ROOT / "data" / "d266_totals_walkforward.csv.gz", index=False)
if "--freeze" in sys.argv:
    co = tt.fit(g, seas + ["2026-27"], len(seas)); co.update(seasons=seas, frozen_for="2026-27", gate="D266")
    json.dump(co, open(tt.COEF_PATH, "w"), indent=1)
    print("frozen:", {k: round(b / s, 4) for k, b, s in zip(co["features"], co["beta"], co["sd"])}, "intercept", round(co["intercept"], 3))
