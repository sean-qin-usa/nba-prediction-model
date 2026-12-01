"""D278: totals coefficients refitted on the repaired opening lines (D277), for the REFIT ARM of the
totals paper view. Writes data/totals_offset_coefs_refit.json. Never touches the frozen
data/totals_offset_coefs.json. Same code path and seasons as `d266/totals_gate.py --freeze`."""
import sys, json, numpy as np, pandas as pd, duckdb
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent.parent; sys.path.insert(0, str(ROOT))
from nbapred.market import totals as tt
DB = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "data" / "session_inputs" / "replay" / "snap5.duckdb")
f = pd.read_csv(ROOT / "data" / "ats19_frame_offset.csv.gz", dtype={"game_id": str}); f["game_id"] = f.game_id.str.zfill(10)
f = f.dropna(subset=["open_total", "close_total", "open_margin"]).drop_duplicates("game_id"); f = f[(f.open_total > 150) & (f.close_total > 150)]
c = duckdb.connect(DB, read_only=True)
pts = c.execute("""select h.game_id, h.pts + a.pts total from nba_games h join nba_games a using (game_id)
  where h.is_home and not a.is_home and h.game_id like '002%' and h.wl is not null""").fetchdf().drop_duplicates("game_id")
tg = c.execute("""select game_id, team_abbrev team, game_date, season from nba_games
  where game_id like '002%' and season >= '2007-08' and season <= '2025-26'""").fetchdf()
g = tt.add_features(f.merge(pts, on="game_id")[["season", "game_id", "game_date", "home", "away", "open_total", "close_total", "total", "open_margin"]], tg)
seas = sorted(g.season.unique()); co = tt.fit(g, seas + ["2026-27"], len(seas))
co.update(seasons=seas, fitted_for="2026-27 refit arm", gate="D266 features; D277 repaired openers; D278")
json.dump(co, open(tt.REFIT_COEF_PATH, "w"), indent=1)
fz = tt.coefficients(); per = lambda d: {k: round(b / s, 4) for k, b, s in zip(d["features"], d["beta"], d["sd"])}
print("frozen:", per(fz), "intercept", round(fz["intercept"], 3)); print("refit: ", per(co), "intercept", round(co["intercept"], 3), "| games", co["n"])
