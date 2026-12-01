"""D295: does the totals backtest lean on the results of the night before?

`totals.add_features` uses every game played before the game's date. The opener is posted the evening before
(D279: 5:45pm to midnight ET), while that night's games are still being played, and the live view prices it
then. So for the opener the backtest knows one night more than the view does. Here the features are rebuilt
as the view sees them (nothing from the night before: no result, no closing total, no opener) and the D266
gate is rerun three ways:
  A  as published          fit and predict on features that include the night before
  B  as the view runs      fit as published, predict on lagged features
  C  clean                 fit and predict on lagged features
Usage: python3 scripts/d295/totals_lagged_gate.py DB_SNAPSHOT"""
import sys, warnings, numpy as np, pandas as pd, duckdb
warnings.filterwarnings("ignore"); sys.path[:0] = [".", "scripts"]
from nbapred.market import totals as tt

def trailing_lag(d, target):
    teams = sorted(set(d.home) | set(d.away)); ix = {t: i for i, t in enumerate(teams)}; n = len(teams)
    h, a = d.home.map(ix).to_numpy(), d.away.map(ix).to_numpy(); y = d[target].to_numpy(float)
    days = (d.game_date - d.game_date.min()).dt.days.to_numpy(float); known = ~np.isnan(y); out = np.full(len(d), np.nan)
    for day in np.unique(days):
        past = (days < day - 1) & known
        if past.sum() < tt.MIN_PAST_GAMES: continue
        cur = days == day; w = 0.5 ** ((day - days[past]) / tt.HALF_LIFE_DAYS); X = np.zeros((past.sum(), n + 1)); r = np.arange(past.sum())
        X[r, h[past]] += 1; X[r, a[past]] += 1; X[:, n] = 1; pen = np.eye(n + 1) * tt.TEAM_RIDGE; pen[n, n] = 1e-6; mu = np.average(y[past], weights=w)
        b = np.linalg.solve(X.T @ (X * w[:, None]) + pen, X.T @ (w * (y[past] - mu))); out[cur] = mu + b[h[cur]] + b[a[cur]] + b[n]
    return out

def add_features_lagged(games, team_games):
    f = games.copy(); f["game_date"] = pd.to_datetime(f.game_date); f = f.sort_values(["game_date", "game_id"]).reset_index(drop=True); f["over_close"] = f.total - f.close_total; parts = []
    for _s, d in f.groupby("season", sort=False):
        d = d.copy(); d["t_model"] = trailing_lag(d, "total"); d["t_mkt"] = trailing_lag(d, "close_total")
        days = (d.game_date - d.game_date.min()).dt.days.to_numpy(float); oc = d.over_close.to_numpy(); lb = np.zeros(len(d)); op = d.open_total.to_numpy(float); lvl = np.zeros(len(d))
        for day in np.unique(days):
            past = (days < day - 1) & (days >= day - tt.LG_WINDOW_DAYS) & ~np.isnan(oc)
            if past.sum() >= tt.LG_MIN_GAMES: lb[days == day] = oc[past].mean()
            prev = days < day - 1
            if prev.any(): lvl[days == day] = op[days == day] - op[prev].mean()
        d["lg_bias"] = lb; d["d_total_level"] = lvl; parts.append(d)
    f = pd.concat(parts); f["e_model"] = (f.t_model - f.open_total).fillna(0.0); f["z_mkt"] = (f.t_mkt - f.open_total).fillna(0.0)
    t = team_games.drop_duplicates(["game_id", "team"]).copy(); t["game_date"] = pd.to_datetime(t.game_date); t = t.sort_values(["team", "game_date"]); grp = t.groupby(["team", "season"])
    t["rest"] = (t.game_date - grp.game_date.shift(1)).dt.days.clip(upper=7).fillna(7); t["b2b"] = (t.rest == 1).astype(float)
    t = t.merge(f[["game_id", "over_close"]], on="game_id", how="left"); grp = t.groupby(["team", "season"])
    t["last_over"] = np.where(t.b2b == 1, 0.0, grp.over_close.shift(1).fillna(0.0)).clip(-40, 40)
    o5 = grp.over_close.transform(lambda s: s.shift(1).rolling(5, min_periods=2).mean()); o4 = grp.over_close.transform(lambda s: s.shift(2).rolling(4, min_periods=2).mean())
    t["over5"] = np.where(t.b2b == 1, o4, o5); t["over5"] = t.over5.fillna(0.0)
    agg = t.groupby("game_id").agg(n_b2b=("b2b", "sum"), rest_sum=("rest", "sum"), last_over=("last_over", "sum"), over5=("over5", "sum")).reset_index()
    f = f.merge(agg, on="game_id", how="left"); f["abs_spread"] = f.open_margin.abs(); f["res"] = f.total - f.open_total; f["move"] = f.close_total - f.open_total
    return f

if __name__ == "__main__":
    f = pd.read_csv("data/ats19_frame_offset.csv.gz", dtype={"game_id": str}); f["game_id"] = f.game_id.str.zfill(10)
    f = f.dropna(subset=["open_total", "close_total", "open_margin"]).drop_duplicates("game_id"); f = f[(f.open_total > 150) & (f.close_total > 150)]
    c = duckdb.connect(sys.argv[1], read_only=True)
    pts = c.execute("""select h.game_id, h.pts + a.pts total from nba_games h join nba_games a using (game_id)
      where h.is_home and not a.is_home and h.game_id like '002%' and h.wl is not null""").fetchdf().drop_duplicates("game_id")
    tg = c.execute("select game_id, team_abbrev team, game_date, season from nba_games where game_id like '002%' and season >= '2007-08' and season <= '2025-26'").fetchdf()
    base = f.merge(pts, on="game_id")[["season", "game_id", "game_date", "home", "away", "open_total", "close_total", "total", "open_margin"]]
    G = tt.add_features(base, tg).sort_values("game_id").reset_index(drop=True); L = add_features_lagged(base, tg).sort_values("game_id").reset_index(drop=True); assert (G.game_id == L.game_id).all()
    ch = (G[tt.FEATURES] - L[tt.FEATURES]).abs(); print("share of games where the lag changes a feature:", (100 * (ch > 1e-9).mean()).round(1).to_dict()); print("mean |change|:", ch.mean().round(3).to_dict())
    seas = sorted(G.season.unique()); se = lambda x: np.std(x, ddof=1) / np.sqrt(len(x)); keep = {}
    for lab, FIT, PRED in (("A as published", G, G), ("B as the view runs (fit published, predict lagged)", G, L), ("C clean (fit and predict lagged)", L, L)):
        P = []; T = []
        for i, sn in enumerate(seas):
            if i < 5: continue
            te = PRED[PRED.season == sn]; P.append(tt.predict(tt.fit(FIT[FIT.season.isin(seas[:i])], seas, i), te)); T.append(te)
        T = pd.concat(T).assign(pred=np.concatenate(P)); keep[lab] = T; r = T.res.to_numpy(); p = T.pred.to_numpy(); print("\n" + lab)
        for thr in (1.5, 2.0, 3.0):
            ms = (np.abs(p) >= thr) & (r != 0); w = (np.sign(p[ms]) * r[ms]) > 0; by = T[ms].assign(w=w).groupby("season").w.mean()
            print(f"   gap {thr}+: {100 * w.mean():.1f}% +-{100 * np.sqrt(w.mean() * (1 - w.mean()) / len(w)):.1f} n={len(w)} | seasons above 52.4%: {(by > .524).sum()}/14 (t {(by.mean() - .524) / se(by.to_numpy()):+.1f}) | line moved our way {(np.sign(p[ms]) * T.move.to_numpy()[ms]).mean():+.2f} | 2023-26: {100 * w[(T.season[ms] >= '2023-24').to_numpy()].mean():.1f}%")
    A, C = keep["A as published"], keep["C clean (fit and predict lagged)"]; b2 = (C.n_b2b > 0).to_numpy()
    for lab, T in (("A", A), ("C", C)):
        r = T.res.to_numpy(); p = T.pred.to_numpy(); ms = (np.abs(p) >= 2) & (r != 0); w = (np.sign(p) * r) > 0
        print(f"{lab} gap 2+ by whether a team played the night before: yes {100 * w[ms & b2].mean():.1f}% (n={int((ms & b2).sum())}) | no {100 * w[ms & ~b2].mean():.1f}% (n={int((ms & ~b2).sum())})")
    C.to_csv("data/d295/totals_walkforward_lagged.csv.gz", index=False)
