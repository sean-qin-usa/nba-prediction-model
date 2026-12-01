"""D278c: why does the totals model fire on twice as many games from 2023-24? Per walk-forward fold: the
fitted coefficients (per raw unit), the spread of each input, and bets under a FIXED set of coefficients."""
import sys, numpy as np, pandas as pd, duckdb
sys.path.insert(0, ".")
from nbapred.market import totals as tt
S = "data/session_inputs"
f = pd.read_csv("data/ats19_frame_offset.csv.gz", dtype={"game_id": str}); f["game_id"] = f.game_id.str.zfill(10)
f = f.dropna(subset=["open_total", "close_total", "open_margin"]).drop_duplicates("game_id"); f = f[(f.open_total > 150) & (f.close_total > 150)]
c = duckdb.connect(f"{S}/replay/snap5.duckdb", read_only=True)
pts = c.execute("select h.game_id,h.pts+a.pts total from nba_games h join nba_games a using(game_id) where h.is_home and not a.is_home and h.game_id like '002%' and h.wl is not null").fetchdf().drop_duplicates("game_id")
tg = c.execute("select game_id,team_abbrev team,game_date,season from nba_games where game_id like '002%' and season>='2007-08' and season<='2025-26'").fetchdf()
g = tt.add_features(f.merge(pts, on="game_id")[["season", "game_id", "game_date", "home", "away", "open_total", "close_total", "total", "open_margin"]], tg)
seas = sorted(g.season.unique()); rows = []; K = ["z_mkt", "lg_bias", "rest_sum", "abs_spread", "e_model"]
co17 = tt.fit(g[g.season < "2017-18"], seas, seas.index("2017-18"))      # one fixed model, fitted on 2007-17 only
for i, sn in enumerate(seas):
    if i < 5: continue
    te = g[g.season == sn]; co = tt.fit(g[g.season.isin(seas[:i])], seas, i); per = {k: b / s for k, b, s in zip(co["features"], co["beta"], co["sd"])}
    p = tt.predict(co, te); pf = tt.predict(co17, te); r = te.res.to_numpy()
    def cov(q): m = (np.abs(q) >= 2) & (r != 0); return m.sum(), 100 * ((np.sign(q[m]) * r[m]) > 0).mean() if m.sum() else np.nan
    n1, c1 = cov(p); n2, c2 = cov(pf)
    rows.append(dict(season=sn, icpt=co["intercept"], **{"b_" + k: per[k] for k in K[:3]}, **{"sd_" + k: te[k].std() for k in K[:2]}, mean_lg_bias=te.lg_bias.mean(), open_total=te.open_total.mean(), sd_res=te.res.std(),
                     bets=n1, cover=c1, bets_fixed=n2, cover_fixed=c2))
R = pd.DataFrame(rows); pd.set_option("display.width", 250); print(R.round(3).to_string(index=False))
for lab, m in (("2017-18..2022-23", (R.season >= "2017-18") & (R.season <= "2022-23")), ("2023-24..2025-26", R.season >= "2023-24")):
    x = R[m]; print(f"{lab}: walk-forward bets/season {x.bets.mean():.0f}, cover {np.average(x.cover, weights=x.bets):.1f}% | FIXED 2007-17 model: bets/season {x.bets_fixed.mean():.0f}, cover {np.average(x.cover_fixed, weights=x.bets_fixed):.1f}%")
print("how fit() weights seasons:"); import inspect; print(inspect.getsource(tt.fit)[:900])
