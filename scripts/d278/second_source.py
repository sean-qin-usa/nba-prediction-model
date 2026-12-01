"""D278b: rerun the totals walk-forward for 2023-26 with the ACTION NETWORK opener in place of the
ESPN-feed opener. If the doubling of bets is a property of the ESPN `open` field, it should shrink."""
import sys, numpy as np, pandas as pd, duckdb
sys.path.insert(0, ".")
from nbapred.market import totals as tt
S = "data/session_inputs"
f = pd.read_csv("data/ats19_frame_offset.csv.gz", dtype={"game_id": str}); f["game_id"] = f.game_id.str.zfill(10)
an = pd.read_csv("data/d278_second_openers.csv")[["game_date", "home", "away", "an_open_total"]].drop_duplicates(["game_date", "home", "away"])
c = duckdb.connect(f"{S}/replay/snap5.duckdb", read_only=True)
pts = c.execute("select h.game_id,h.pts+a.pts total from nba_games h join nba_games a using(game_id) where h.is_home and not a.is_home and h.game_id like '002%' and h.wl is not null").fetchdf().drop_duplicates("game_id")
tg = c.execute("select game_id,team_abbrev team,game_date,season from nba_games where game_id like '002%' and season>='2007-08' and season<='2025-26'").fetchdf()
def wf(frame, label):
    g = frame.dropna(subset=["open_total", "close_total", "open_margin"]).drop_duplicates("game_id"); g = g[(g.open_total > 150) & (g.close_total > 150)]
    g = tt.add_features(g.merge(pts, on="game_id")[["season", "game_id", "game_date", "home", "away", "open_total", "close_total", "total", "open_margin"]], tg)
    seas = sorted(g.season.unique()); out = []
    for i, sn in enumerate(seas):
        if sn < "2021-22": continue
        te = g[g.season == sn].copy(); te["pred"] = tt.predict(tt.fit(g[g.season.isin(seas[:i])], seas, i), te); out.append(te)
    d = pd.concat(out); d["bet"] = (d.pred.abs() >= 2) & (d.res != 0); d["won"] = np.sign(d.pred) * d.res > 0; print(f"\n{label}")
    for s, x in d.groupby("season"):
        b = x[x.bet]; print(f"   {s}: games {len(x):4d} | bets {len(b):3d} ({100 * len(b) / len(x):4.1f}% of games) | cover {100 * b.won.mean():.1f}% | ROI {100 * np.where(b.won, .909, -1).mean():+5.1f}% | sd of prediction {x.pred.std():.2f} | sd of opener-vs-recent-closes {x.z_mkt.std():.2f} | mean |open-close| {x.move.abs().mean():.2f}")
    return d
base = wf(f, "ESPN-feed opener (as published)")
g2 = f.merge(an, on=["game_date", "home", "away"], how="left"); m = g2.season.isin(["2023-24", "2024-25", "2025-26"])
g2.loc[m, "open_total"] = g2.loc[m, "an_open_total"]; alt = wf(g2.drop(columns="an_open_total"), "Action Network opener for 2023-26 (games without one drop out)")
k = base[base.season >= "2023-24"][["game_id", "pred", "bet", "won"]].merge(alt[["game_id", "pred", "bet", "won"]], on="game_id", suffixes=("_e", "_a"))
print(f"\nsame games, 2023-26 ({len(k)}): bets ESPN {int(k.bet_e.sum())}, Action Network {int(k.bet_a.sum())}, both {int((k.bet_e & k.bet_a).sum())}; corr of predictions {np.corrcoef(k.pred_e, k.pred_a)[0, 1]:.2f}")
for lab, mm in (("bet under both openers", k.bet_e & k.bet_a), ("bet only at the ESPN opener", k.bet_e & ~k.bet_a), ("bet only at the Action Network opener", ~k.bet_e & k.bet_a)):
    x = k[mm]; print(f"   {lab:38} n {len(x):4d} | cover at ESPN opener {100 * x.won_e.mean():.1f}% | at Action Network opener {100 * x.won_a.mean():.1f}%")
