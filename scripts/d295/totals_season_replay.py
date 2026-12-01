"""D295: the totals paper view replayed over every 2026-27 game, date by date.

For each game date the frozen totals model (and the refit arm) prices that day's games using only games
played before it, exactly as `totals_view.scan` does: earlier games carry the DraftKings stated opener,
the game being priced carries the line under test. Two lines are tested:
  opener     the opener DraftKings states (hypothetical: it may be gone before any poll sees it), priced the
             evening before, so WITHOUT the results of the night before (those games are still being played)
  opener_la  the same with the night before's results known (one night of look-ahead; how D269 scored it)
  first      the first total our own polls saw, with the lead time that poll had and only the results that
             were final four hours before that poll
Flat 1 unit at 1.909 on |prediction| >= 2. Usage: python3 scripts/d295/totals_season_replay.py DB_SNAPSHOT"""
import sys, warnings, numpy as np, pandas as pd, duckdb
warnings.filterwarnings("ignore"); sys.path[:0] = [".", "scripts"]
import totals_view as tv
from nbapred.market import totals as tt
ev = tv.espn_totals(); con = duckdb.connect(sys.argv[1], read_only=True)
g = con.execute(f"""SELECT h.game_id, h.game_date, h.team_abbrev home, a.team_abbrev away, h.pts + a.pts total, h.season
    FROM nba_games h JOIN nba_games a USING (game_id) WHERE h.is_home AND NOT a.is_home AND h.game_id LIKE '{tv.SEASON_PREFIX}%'
      AND h.wl IS NOT NULL""").fetchdf().drop_duplicates("game_id")
tg = con.execute(f"SELECT game_id, team_abbrev team, game_date, season FROM nba_games WHERE game_id LIKE '{tv.SEASON_PREFIX}%'").fetchdf(); con.close()
g["game_date"] = pd.to_datetime(g.game_date); tg["game_date"] = pd.to_datetime(tg.game_date)
E_ = [ev.get(k, {}) for k in zip(g.home, g.away, g.game_date.dt.date)]
for c, k in (("opener", "opener"), ("first", "first"), ("close_total", "last")): g[c] = [e.get(k, np.nan) for e in E_]
g["first_ts"] = [e.get("first_ts") for e in E_]
g["lead_first"] = [((e["tip"] - e["first_ts"]).total_seconds() / 3600) if e else np.nan for e in E_]
g["open_margin"] = [-(e.get("sp_open", 0.0) if e.get("sp_open", 0.0) == e.get("sp_open", 0.0) else 0.0) for e in E_]
g["open_total"] = g.opener.fillna(g["first"]); g = g.dropna(subset=["open_total", "close_total"]).reset_index(drop=True)
C, R = tt.coefficients(), tt.coefficients_refit(); out = []
ET = tv.ET; g["cut_first"] = [pd.Timestamp((t - pd.Timedelta(hours=4)).astimezone(ET).date()) if t is not None else pd.NaT for t in g.first_ts]
for d in sorted(g.game_date.unique()):
    day = g[g.game_date == d]
    for which, col, cuts in (("opener", "opener", [d - pd.Timedelta(days=1)] * len(day)), ("opener_la", "opener", [d] * len(day)), ("first", "first", day.cut_first.clip(upper=d).tolist())):
        x = day.copy(); x["open_total"] = x[col]; x["cut"] = cuts; x = x.dropna(subset=["open_total", "cut"])
        for cut, xx in x.groupby("cut"):
            f = tt.add_features(pd.concat([g[g.game_date < cut], xx.drop(columns="cut")], ignore_index=True), tg[tg.game_date <= d]); f = f[f.game_date == d].copy()
            f["pred"] = tt.predict(C, f); f["pred_refit"] = tt.predict(R, f) if R else np.nan; f["at"] = which; f["line"] = f.open_total
            out.append(f[["game_id", "game_date", "home", "away", "at", "line", "pred", "pred_refit", "close_total", "total", "lead_first", "opener", "first"]])
T = pd.concat(out, ignore_index=True)
for p, s in (("pred", ""), ("pred_refit", "_refit")):
    sg = np.sign(T[p]); res = T.total - T.line
    T["won" + s] = np.where(res == 0, np.nan, (sg * res > 0).astype(float)); T["pnl" + s] = np.where(res == 0, 0.0, np.where(sg * res > 0, 0.909, -1.0)); T["clv" + s] = sg * (T.close_total - T.line)
T.to_csv("data/d295/totals_season_replay.csv", index=False); print("games priced:", T.groupby("at").size().to_dict())
def tab(x, s=""):
    x = x[x["won" + s].notna()]; w = int(x["won" + s].sum())
    return f"{w}-{len(x) - w}  {100 * w / max(len(x), 1):5.1f}%  {x['pnl' + s].sum():+6.2f}u  per bet {x['pnl' + s].mean():+.2f}  beat close {x['clv' + s].mean():+.2f} (n={len(x)})"
P = [("whole season", T.game_date >= "2026-10-01"), ("Oct 20-Nov 4 (game-day polls only)", T.game_date < "2026-11-05"), ("Nov 5-15 (evening polls, view not running)", (T.game_date >= "2026-11-05") & (T.game_date < "2026-11-16")), ("Nov 16-25 (view live)", T.game_date >= "2026-11-16")]
for lab, m, s in (("AT THE STATED OPENER WITH THE NIGHT BEFORE KNOWN (look-ahead), gap 2+", (T["at"] == "opener_la") & (T.pred.abs() >= 2), ""), ("AT THE STATED OPENER, gap 2+", (T["at"] == "opener") & (T.pred.abs() >= 2), ""), ("AT THE FIRST LINE WE SAW, gap 2+, any lead time", (T["at"] == "first") & (T.pred.abs() >= 2), ""),
                  ("AT THE FIRST LINE WE SAW, gap 2+, seen 12h+ before tip (the view's rule)", (T["at"] == "first") & (T.pred.abs() >= 2) & (T.lead_first >= 12), ""),
                  ("REFIT ARM, at the stated opener, gap 2+", (T["at"] == "opener") & (T.pred_refit.abs() >= 2), "_refit"), ("REFIT ARM, first line, 12h+", (T["at"] == "first") & (T.pred_refit.abs() >= 2) & (T.lead_first >= 12), "_refit"),
                  ("gap 1-2 at the opener (logged, never booked)", (T["at"] == "opener") & (T.pred.abs() >= 1) & (T.pred.abs() < 2), ""), ("gap 3+ at the opener", (T["at"] == "opener") & (T.pred.abs() >= 3), "")):
    print("\n" + lab)
    for pl, pm in P: print(f"   {pl:44} {tab(T[m & pm], s)}")
x = T[(T["at"] == "opener") & (T.pred.abs() >= 2)]; print("\nphantom openers (6+ points from the first line seen) among opener bets:", int(((x.opener - x["first"]).abs() >= 6).sum()), "| record without them:", tab(x[(x.opener - x["first"]).abs() < 6]))
print("over/under split at the opener:", {k: tab(v) for k, v in x.groupby(np.where(x.pred > 0, "over", "under"))})
