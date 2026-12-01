"""D266 frame: every opener-era game 2007-26 with the model's disagreement and a small,
theory-first family of things an opener set a day ahead may misprice. All features use
only games strictly before the game date."""
import numpy as np, pandas as pd, duckdb, sys
S = "data/scratch"
R = "."
sys.path.insert(0, R)
g = pd.read_csv(f"{S}/replay/pvt_frame.csv", dtype={"game_id": str}); g["game_id"] = g.game_id.str.zfill(10)
g["game_date"] = pd.to_datetime(g.game_date)
c = duckdb.connect(f"{S}/replay/snap4.duckdb", read_only=True)
# ---- rookie exposure, PIT roster exactly as CompositionModel builds it
c.execute("""create temp table q as
  select s.player_id, s.team_id, g.game_date, s.seconds/60.0 m,
    avg(s.seconds/60.0) over (partition by s.player_id order by g.game_date rows between 9 preceding and current row) tr,
    lead(g.game_date) over (partition by s.player_id order by g.game_date) nxt
  from player_game_stats s join (select distinct game_id, game_date from nba_games) g using (game_id)
  where s.game_id like '002%' and s.seconds >= 720""")
c.execute("""create temp table fg as select s.player_id, min(g.game_date) d0
  from player_game_stats s join (select distinct game_id, game_date from nba_games) g using (game_id)
  where s.game_id like '002%' and s.seconds > 0 group by 1""")
c.execute("""create temp table tg as select game_id, team_id, team_abbrev, game_date, is_home, season, pts from nba_games
  where game_id like '002%' and season >= '2007-08' and season <= '2025-26' and wl is not null""")
rk = c.execute("""
  with r as (select tg.game_id, tg.team_id, tg.game_date, tg.season, q.player_id, q.tr
    from tg join q on q.team_id = tg.team_id and q.game_date < tg.game_date
      and q.game_date >= tg.game_date - 12 and (q.nxt is null or q.nxt >= tg.game_date)
    qualify row_number() over (partition by tg.game_id, tg.team_id, q.player_id order by q.game_date desc) = 1)
  select r.game_id, r.team_id,
    sum(case when (case when month(fg.d0) >= 8 then year(fg.d0) else year(fg.d0) - 1 end) = cast(substr(r.season, 1, 4) as int)
             then r.tr / 48.0 else 0 end) rk_u, sum(r.tr / 48.0) tot_u, count(*) n_rot
  from r join fg using (player_id) group by 1, 2""").fetchdf()
T = c.execute("select game_id, team_id, team_abbrev, game_date, is_home, season, pts from tg").fetchdf()
T["game_date"] = pd.to_datetime(T.game_date); T = T.drop_duplicates(["game_id", "team_id"]); T = T.merge(rk, on=["game_id", "team_id"], how="left").fillna({"rk_u": 0.0})
T = T.sort_values(["team_id", "game_date"])
grp = T.groupby(["team_id", "season"])
T["prev"] = grp.game_date.shift(1)
T["rest"] = (T.game_date - T.prev).dt.days.clip(upper=7).fillna(7)
T["b2b"] = (T.rest == 1).astype(float)
# games in the previous 7 days
d = T.game_date.values.astype("datetime64[D]").astype(int); T["g7"] = 0.0
for (_t, _s), idx in grp.indices.items():
    dd = d[idx]; T.iloc[idx, T.columns.get_loc("g7")] = [np.sum((dd[:i] >= dd[i] - 7)) for i in range(len(dd))]
# last game's cover margin (did the team beat its closing spread last time)
lines = g[["game_id", "close_margin", "margin_actual"]].drop_duplicates("game_id")
T = T.merge(lines, on="game_id", how="left")
sgn = np.where(T.is_home, 1.0, -1.0)
T["cov"] = sgn * (T.margin_actual - T.close_margin)
T = T.sort_values(["team_id", "game_date"])
T["last_cov"] = T.groupby(["team_id", "season"])["cov"].shift(1).fillna(0.0).clip(-25, 25)
T["cov3"] = T.groupby(["team_id", "season"])["cov"].transform(lambda s: s.shift(1).rolling(3, min_periods=1).mean()).fillna(0.0)
# travel for the visiting side: km from its previous game's arena
try:
    from nbapred.model import travel as tv
    arena = pd.read_csv(tv._ARENA_CSV)
    key = [k for k in arena.columns if "abbr" in k.lower() or k.lower() in ("team", "team_abbrev")][0]
    lat = [k for k in arena.columns if "lat" in k.lower()][0]; lon = [k for k in arena.columns if "lon" in k.lower() or "lng" in k.lower()][0]
    A = arena.drop_duplicates(key).set_index(key)[[lat, lon]]
    homeab = T[T.is_home][["game_id", "team_abbrev"]].drop_duplicates("game_id").rename(columns={"team_abbrev": "site"}); T = T.merge(homeab, on="game_id", how="left")
    T = T.sort_values(["team_id", "game_date"]); T["prev_site"] = T.groupby(["team_id", "season"]).site.shift(1)
    def km(a, b):
        if a not in A.index or b not in A.index or pd.isna(a) or pd.isna(b): return 0.0
        p1, p2 = np.radians(A.loc[a].to_numpy(float)), np.radians(A.loc[b].to_numpy(float))
        h = np.sin((p2[0] - p1[0]) / 2) ** 2 + np.cos(p1[0]) * np.cos(p2[0]) * np.sin((p2[1] - p1[1]) / 2) ** 2
        return 2 * 6371 * np.arcsin(np.sqrt(h))
    T["km"] = [km(a, b) for a, b in zip(T.prev_site, T.site)]
    T.loc[T.rest >= 4, "km"] = 0.0          # long layoffs: travel fatigue is gone
except Exception as e:
    print("travel skipped:", e); T["km"] = 0.0
H = T[T.is_home].drop_duplicates("game_id").set_index("game_id"); Aw = T[~T.is_home].drop_duplicates("game_id").set_index("game_id")
F = pd.DataFrame({"rk": H.rk_u - Aw.rk_u, "g7_diff": H.g7 - Aw.g7, "h_b2b": H.b2b, "a_b2b": Aw.b2b,
                  "lastcov_diff": H.last_cov - Aw.last_cov, "cov3_diff": H.cov3 - Aw.cov3,
                  "km_diff": (H.km - Aw.km) / 1000.0}).dropna()
out = g.drop_duplicates("game_id").merge(F.reset_index(), on="game_id", how="inner")
out.to_csv(f"{S}/replay/d266_frame.csv", index=False)
print("games", len(out), "seasons", out.season.nunique(), "| sds:", out[["edge", "rest_diff", "rk", "g7_diff", "lastcov_diff", "cov3_diff", "km_diff"]].std().round(2).to_dict())
