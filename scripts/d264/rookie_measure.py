"""Where does the composition leg misprice minutes? PIT features, 2019-26.
Groups are defined by what the model can see before tip. Coefficient = margin points
of model error per 48 minutes of that group's projected time (home minus away)."""
import duckdb, numpy as np, pandas as pd, statsmodels.api as sm
S = "data/scratch"
R = "."
pd.set_option("display.width", 200, "display.max_columns", 30)
c = duckdb.connect(f"{S}/replay/snap3.duckdb", read_only=True)
c.execute("""create temp table q as
  select s.player_id, s.team_id, g.game_date, s.seconds/60.0 m,
    avg(s.seconds/60.0) over (partition by s.player_id order by g.game_date rows between 9 preceding and current row) tr,
    lead(g.game_date) over (partition by s.player_id order by g.game_date) nxt,
    row_number() over (partition by s.player_id order by g.game_date) k
  from player_game_stats s join (select distinct game_id, game_date from nba_games) g using (game_id)
  where s.game_id like '002%' and s.seconds >= 720""")
c.execute("""create temp table first as select s.player_id, min(g.game_date) fg
  from player_game_stats s join (select distinct game_id, game_date from nba_games) g using (game_id)
  where s.game_id like '002%' and s.seconds > 0 group by 1""")
c.execute("""create temp table tg as select game_id, team_id, game_date, is_home, season, pts from nba_games
  where game_id like '002%' and season >= '2019-20' and season <= '2025-26' and wl is not null""")
roster = c.execute("""
  with r as (select tg.game_id, tg.team_id, tg.game_date, tg.season, q.player_id, q.tr, q.k, q.game_date lp
    from tg join q on q.team_id = tg.team_id and q.game_date < tg.game_date
      and q.game_date >= tg.game_date - 12 and (q.nxt is null or q.nxt >= tg.game_date)
    qualify row_number() over (partition by tg.game_id, tg.team_id, q.player_id order by q.game_date desc) = 1)
  select r.*, f.fg, h.dpm from r join first f using (player_id)
  asof left join darko_history h on h.player_id = r.player_id and h.date < r.game_date""").fetchdf()
roster["yr"] = roster.season.str[:4].astype(int)
fg = pd.to_datetime(roster.fg)
roster["rook"] = (np.where(fg.dt.month >= 8, fg.dt.year, fg.dt.year - 1) == roster.yr)
roster["u"] = roster.tr / 48.0
print("roster rows", len(roster), "| talent missing share of projected minutes", round(roster[roster.dpm.isna()].u.sum() / roster.u.sum(), 4))
def grp(r):
    if r.rook:
        return "rk_01_10" if r.k <= 10 else ("rk_11_30" if r.k <= 30 else "rk_31p")
    return "soph" if r.k <= 110 else "vet"
roster["g"] = np.where(roster.rook, np.where(roster.k <= 10, "rk_01_10", np.where(roster.k <= 30, "rk_11_30", "rk_31p")),
                       np.where(roster.k <= 110, "lowexp", "vet"))
F = roster.pivot_table(index=["game_id", "team_id"], columns="g", values="u", aggfunc="sum", fill_value=0).reset_index()
# who actually played but was invisible to the model
box = c.execute("""select s.game_id, s.team_id, s.player_id, s.seconds/60.0 m from player_game_stats s
  join tg using (game_id, team_id) where s.seconds > 0""").fetchdf()
vis = roster[["game_id", "team_id", "player_id"]].assign(vis=1)
b = box.merge(vis, on=["game_id", "team_id", "player_id"], how="left").merge(
    c.execute("select player_id, fg from first").fetchdf(), on="player_id")
gd = c.execute("select distinct game_id, game_date, season from tg").fetchdf()
b = b.merge(gd, on="game_id")
inv = b[b.vis.isna()].copy()
c.register("_inv", inv[["game_id", "team_id", "player_id", "game_date"]])
lastq = c.execute("""select i.game_id, i.player_id, q.game_date lq, q.team_id lt, q.tr ltr
  from _inv i asof left join q on q.player_id = i.player_id and q.game_date < i.game_date""").fetchdf()
inv = inv.merge(lastq, on=["game_id", "player_id"], how="left")
gap = (pd.to_datetime(inv.game_date) - pd.to_datetime(inv.lq)).dt.days
inv["why"] = np.where(inv.lq.isna(), "never had a 12-min game",
              np.where(inv["lt"].astype("float") != inv.team_id.astype("float"), "changed team",
              np.where(gap > 12, "back after >12 days", "bench, no recent 12-min game")))
tot = b.m.sum()
print("\nMINUTES THE MODEL COULD NOT SEE (played tonight, not on its roster):", round(inv.m.sum() / tot, 4), "of all minutes")
w = inv.groupby("why").agg(share=("m", lambda x: x.sum() / tot), n=("m", "size"), avg_min=("m", "mean"),
                           prior_role=("ltr", "mean")).round(4)
print(w.to_string())
ret = inv[inv.why == "back after >12 days"]
print("  returners who were >=28 mpg players:", int((ret.ltr >= 28).sum()), "player-games,", round(ret[ret.ltr >= 28].m.sum() / tot, 4), "of minutes; per season", (ret[ret.ltr >= 28].groupby("season").size()).to_dict())
# returner feature: prior-role minutes/48 of players who return tonight (oracle: they played) -- size of the hole
RET = ret.assign(u=ret.ltr / 48.0).groupby(["game_id", "team_id"]).u.sum().rename("ret_u").reset_index()
F = F.merge(RET, on=["game_id", "team_id"], how="left").fillna({"ret_u": 0})
T = c.execute("select game_id, team_id, is_home, pts from tg").fetchdf().merge(F, on=["game_id", "team_id"], how="left").fillna(0)
H, A = T[T.is_home].set_index("game_id"), T[~T.is_home].set_index("game_id")
cols = ["rk_01_10", "rk_11_30", "rk_31p", "lowexp", "ret_u"]
D = (H[cols] - A[cols]).assign(margin=H.pts - A.pts).dropna()
cap = pd.read_csv(f"{R}/data/capstone_2019_26.csv", dtype={"game_id": str}).set_index("game_id")
D = D.join(cap[["season", "p_us", "p_mkt", "game_date"]], how="inner")
lg = lambda p: np.log(p / (1 - p))
D = D[(D.p_us > 0) & (D.p_us < 1) & (D.p_mkt > 0) & (D.p_mkt < 1)]
D["r_model"] = D.margin - 7.2 * lg(D.p_us)
D["r_mkt"] = D.margin - 6.96 * lg(D.p_mkt)
print("\nn games", len(D), "| sd of group exposure diffs:", D[cols].std().round(3).to_dict())
def fit(y, xs, d=D):
    X = sm.add_constant(d[xs])
    return sm.OLS(d[y], X).fit(cov_type="cluster", cov_kwds={"groups": d.season})
for y, lab in (("r_model", "MODEL residual"), ("r_mkt", "MARKET residual")):
    f = fit(y, cols[:4])
    print(f"\n{lab}: margin pts per 48 projected minutes (season-clustered SE)")
    print(pd.DataFrame({"coef": f.params, "se": f.bse, "t": f.tvalues}).round(3).iloc[1:].to_string())
f = fit("r_model", ["ret_u"]); print("\nMODEL residual on returning-player hole (oracle: he played):", round(f.params["ret_u"], 3), "±", round(f.bse["ret_u"], 3))
f = fit("r_mkt", ["ret_u"]); print("MARKET residual on same:", round(f.params["ret_u"], 3), "±", round(f.bse["ret_u"], 3))
print("\nper-season MODEL coefficient, all rookie minutes pooled:")
D["rk"] = D.rk_01_10 + D.rk_11_30 + D.rk_31p
for s, d in D.groupby("season"):
    f = sm.OLS(d.r_model, sm.add_constant(d[["rk"]])).fit()
    f2 = sm.OLS(d.r_mkt, sm.add_constant(d[["rk"]])).fit()
    print(f"  {s} n={len(d)} model {f.params['rk']:+.2f} ± {f.bse['rk']:.2f} | market {f2.params['rk']:+.2f} ± {f2.bse['rk']:.2f}")
f = fit("r_model", ["rk"]); print("  pooled model", round(f.params["rk"], 3), "±", round(f.bse["rk"], 3))
f = fit("r_mkt", ["rk"]); print("  pooled market", round(f.params["rk"], 3), "±", round(f.bse["rk"], 3))
# what talent did the model hold for rookies vs how they later rated
rk = roster[roster.rook]
print("\nrookie as-of DARKO by experience bucket (projected-minute weighted):",
      {g: round(np.average(d.dpm.fillna(0), weights=d.u), 3) for g, d in rk.groupby("g")},
      "| missing talent share:", {g: round(d[d.dpm.isna()].u.sum() / d.u.sum(), 3) for g, d in rk.groupby("g")})
D.to_csv(f"{S}/replay/rookie_frame.csv")
