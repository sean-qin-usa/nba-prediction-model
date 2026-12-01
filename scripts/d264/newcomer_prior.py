import numpy as np, pandas as pd, glob, json, duckdb
S = "data/scratch"
# rookies-only arm this season
def load(d):
    g = []
    for x in sorted(glob.glob(f"{S}/replay/{d}/d263_*.json")): g += json.load(open(x))["games"]
    return pd.DataFrame(g).set_index("game_id")
def ll(y, p):
    p = np.clip(p, 1e-6, 1 - 1e-6); return -(y * np.log(p) + (1 - y) * np.log(1 - p))
def boot(d, n=4000):
    d = np.asarray(d, float); g = np.random.default_rng(3); m = d[g.integers(0, len(d), (n, len(d)))].mean(1); return d.mean(), np.percentile(m, 2.5), np.percentile(m, 97.5)
N, Fz, Rk = load("new"), load("frozen"), load("rookonly")
Fz, Rk = Fz.loc[N.index], Rk.loc[N.index]
print("\nTHIS SEASON, blind model after the report (n=%d): everyone frozen %.4f | only newcomers updated %.4f | everyone updated %.4f" % (
    len(N), ll(N.y, Fz.p_blind_post_report).mean(), ll(N.y, Rk.p_blind_post_report).mean(), ll(N.y, N.p_blind_post_report).mean()))
a = boot(ll(N.y, Rk.p_blind_post_report) - ll(N.y, Fz.p_blind_post_report)); b = boot(ll(N.y, N.p_blind_post_report) - ll(N.y, Rk.p_blind_post_report))
print(f"  giving newcomers a rating: {a[0]:+.4f} [{a[1]:+.4f},{a[2]:+.4f}] | then updating veterans: {b[0]:+.4f} [{b[1]:+.4f},{b[2]:+.4f}]")
# what a player with no rating should default to
c = duckdb.connect(f"{S}/replay/snap3.duckdb", read_only=True)
d = c.execute("""with fg as (select s.player_id, min(g.game_date) d0 from player_game_stats s join (select distinct game_id, game_date from nba_games) g using (game_id)
     where s.game_id like '002%' and s.seconds > 0 group by 1),
   h as (select player_id, arg_min(dpm, date) first_dpm, min(date) hd from darko_history where date <= '2026-07-26' group by 1)
   select fg.player_id, fg.d0, h.first_dpm, dr.overall_pick, dr.draft_year from fg join h using (player_id)
   left join draft_history dr using (player_id) where fg.d0 >= '2017-10-01' and fg.d0 < '2026-07-01' and h.hd >= fg.d0 - 30""").fetchdf()
d["overall_pick"] = d.overall_pick.astype("float")
d["grp"] = np.where(d.overall_pick.isna(), "undrafted", np.where(d.overall_pick <= 5, "picks 1-5", np.where(d.overall_pick <= 14, "picks 6-14", np.where(d.overall_pick <= 30, "picks 15-30", "second round"))))
print("\nFIRST RATING DARKO GAVE A NEWCOMER, debuts 2017-26:", len(d))
print(d.groupby("grp").first_dpm.agg(["size", "mean", "std"]).round(2).to_string())
print("all newcomers mean", round(d.first_dpm.mean(), 2))

import json as _j
tab = {k: round(float(v), 3) for k, v in d.groupby("grp").first_dpm.mean().items()}
tab["default"] = round(float(d.first_dpm.mean()), 3)
_j.dump({"prior": tab, "n": int(len(d)), "source": "first DARKO rating of players debuting 2017-18..2025-26 (July 2026 vintage)", "frozen_for": "2026-27"}, open("data/newcomer_prior.json", "w"), indent=1)
print(tab)
