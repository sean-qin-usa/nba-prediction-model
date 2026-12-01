"""D296: for every rule or cut on the public pages, the sample it was FOUND on against a sample it was not.
Rate and bets on each, the difference, and a two-sided p-value (Fisher's exact test). Fresh samples:
  totals   2007-12 reverse holdout (fit 2012-26, never used to choose anything); 2026-27 replay
  spreads  the seasons before the model's development seasons (2012-21 vs 2021-26); earlier vs later halves; 2026-27 replay
Everything on evening-before information (D295). Usage: TOTALS_LAG_NIGHT=1 python3 scripts/d296/design_vs_fresh.py DB_SNAPSHOT"""
import sys, warnings, numpy as np, pandas as pd, duckdb
from scipy.stats import fisher_exact
warnings.filterwarnings("ignore"); sys.path[:0] = ["."]
from nbapred.market import totals as tt
f = pd.read_csv("data/ats19_frame_offset.csv.gz", dtype={"game_id": str}); f["game_id"] = f.game_id.str.zfill(10)
f = f.dropna(subset=["open_total", "close_total", "open_margin"]).drop_duplicates("game_id"); f = f[(f.open_total > 150) & (f.close_total > 150)]
c = duckdb.connect(sys.argv[1], read_only=True)
pts = c.execute("select h.game_id, h.pts + a.pts total from nba_games h join nba_games a using (game_id) where h.is_home and not a.is_home and h.game_id like '002%' and h.wl is not null").fetchdf().drop_duplicates("game_id")
tg = c.execute("select game_id, team_abbrev team, game_date, season from nba_games where game_id like '002%' and season >= '2007-08' and season <= '2025-26'").fetchdf()
g = tt.add_features(f.merge(pts, on="game_id")[["season", "game_id", "game_date", "home", "away", "open_total", "close_total", "total", "open_margin"]], tg)
seas = sorted(g.season.unique()); early = seas[:5]; te = g[g.season.isin(early)].copy(); te["pred"] = tt.predict(tt.fit(g[~g.season.isin(early)].assign(season="x"), ["x", "y"], 1), te)
T = pd.read_csv("data/d266_totals_walkforward.csv.gz"); A = pd.read_csv("data/session_inputs/replay/d266_preds.csv").rename(columns={"v1": "pred"})
def prep(d, kind):
    d = d[(d.pred.abs() >= 2) & (d.res != 0)].copy(); d["w"] = (np.sign(d.pred) * d.res > 0).astype(int); d["gap"] = d.pred.abs(); d["game_date"] = pd.to_datetime(d.game_date); d["mon"] = d.game_date.dt.month
    d["day"] = (d.game_date - d.groupby("season").game_date.transform("min")).dt.days
    if kind == "t": d["moved"] = np.sign(d.pred) * (d.close_total - d.open_total)
    return d
W, H, S = prep(T, "t"), prep(te, "t"), prep(A, "s"); rows = []
def add(area, what, a, b, la, lb, note=""):
    wa, na, wb, nb = int(a.sum()), len(a), int(b.sum()), len(b)
    if na == 0 or nb == 0: return
    p = fisher_exact([[wa, na - wa], [wb, nb - wb]])[1]
    rows.append(dict(area=area, measure=what, found_on=la, rate_a=round(100 * wa / na, 1), n_a=na, fresh=lb, rate_b=round(100 * wb / nb, 1), n_b=nb, diff=round(100 * (wb / nb - wa / na), 1), p=round(p, 3), note=note))
MON = {"Oct-Nov": (10, 11), "Dec": (12,), "Jan": (1,), "Feb": (2,), "Mar": (3,), "Apr": (4,)}
add("totals", "rule, gap 2+", W.w, H.w, "2012-26", "2007-12")
add("totals", "gap 2 to 3", W[W.gap < 3].w, H[H.gap < 3].w, "2012-26", "2007-12"); add("totals", "gap 3+", W[W.gap >= 3].w, H[H.gap >= 3].w, "2012-26", "2007-12")
for k, m in MON.items(): add("totals", f"month {k}", W[W.mon.isin(m)].w, H[H.mon.isin(m)].w, "2012-26", "2007-12")
add("totals", "unders", W[W.pred < 0].w, H[H.pred < 0].w, "2012-26", "2007-12"); add("totals", "overs", W[W.pred > 0].w, H[H.pred > 0].w, "2012-26", "2007-12")
add("totals", "season day 75 on", W[W.day >= 75].w, H[H.day >= 75].w, "2012-26", "2007-12"); add("totals", "season days 45 to 75", W[(W.day >= 45) & (W.day < 75)].w, H[(H.day >= 45) & (H.day < 75)].w, "2012-26", "2007-12")
add("totals", "line later moved 1+ against the bet (opener price)", W[W.moved <= -1].w, H[H.moved <= -1].w, "2012-26", "2007-12"); add("totals", "line stayed within 1 (opener price)", W[W.moved.abs() < 1].w, H[H.moved.abs() < 1].w, "2012-26", "2007-12")
add("totals", "rule, gap 2+, by era", W[W.season < "2023-24"].w, W[W.season >= "2023-24"].w, "2012-23", "2023-26", "not a tuning split: drift check")
add("spread", "rule, gap 2+ (walk-forward weights)", S[S.season >= "2021-22"].w, S[S.season < "2021-22"].w, "2021-26 (model designed here)", "2012-21")
add("spread", "rule, gap 2+, by era", S[S.season < "2023-24"].w, S[S.season >= "2023-24"].w, "2012-23", "2023-26", "drift check")
h1, h2 = S[S.season < "2019-20"], S[S.season >= "2019-20"]
for k, m in MON.items(): add("spread", f"month {k}", h1[h1.mon.isin(m)].w, h2[h2.mon.isin(m)].w, "2012-19", "2019-26", "split halves; cut found on all 14")
add("spread", "gap 3+", h1[h1.gap >= 3].w, h2[h2.gap >= 3].w, "2012-19", "2019-26", "split halves"); add("spread", "model on away side", h1[h1.pred < 0].w, h2[h2.pred < 0].w, "2012-19", "2019-26", "split halves")
w1, w2 = W[W.season < "2019-20"], W[W.season >= "2019-20"]
R = pd.read_csv("data/d295/spread_season_replay.csv", parse_dates=["game_date"]); e5 = R[(R.bucket == "E5") & R.outcome.notna()]
add("live", "day-before spread, gap 5+", e5[e5.game_date < "2026-11-05"].outcome, e5[e5.game_date >= "2026-11-05"].outcome, "Oct 21-Nov 4 (view designed here)", "Nov 5-25")
Q = pd.read_csv("data/d295/totals_season_replay.csv", parse_dates=["game_date"]); o = Q[(Q["at"] == "opener") & (Q.pred.abs() >= 2) & Q.won.notna()]; fs = Q[(Q["at"] == "first") & (Q.pred.abs() >= 2) & Q.won.notna()]
add("live", "totals at the stated opener vs the backtest", W.w, o.won, "2012-26 backtest", "2026-27 replay"); add("live", "totals at the first line seen vs the backtest", W.w, fs.won, "2012-26 backtest (opener)", "2026-27, line on screen")
add("live", "totals gap 3+ at the stated opener", W[W.gap >= 3].w, o[o.pred.abs() >= 3].won, "2012-26 backtest", "2026-27 replay")
O = pd.DataFrame(rows); pd.set_option("display.width", 260); pd.set_option("display.max_colwidth", 52); O.to_csv("data/d296/design_vs_fresh.csv", index=False); print(O.to_string(index=False))
