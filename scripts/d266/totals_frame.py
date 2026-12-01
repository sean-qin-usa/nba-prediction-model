"""D266 totals: can anything known when the total opens predict (final total - opener)?
All features strictly from games before the date. Team effects reset each season and are
seeded by nothing (early games carry zero model signal by construction)."""
import numpy as np, pandas as pd, duckdb
S = "data/scratch"
R = "."
f = pd.read_csv(f"{R}/data/ats19_frame_offset.csv.gz", dtype={"game_id": str}); f["game_id"] = f.game_id.str.zfill(10)
f = f.dropna(subset=["open_total", "close_total", "open_margin", "close_margin", "margin_actual"]).drop_duplicates("game_id")
c = duckdb.connect(f"{S}/replay/snap4.duckdb", read_only=True)
pts = c.execute("""select h.game_id, h.pts hp, a.pts ap from nba_games h join nba_games a using (game_id)
  where h.is_home and not a.is_home and h.game_id like '002%' and h.wl is not null""").fetchdf().drop_duplicates("game_id")
f = f.merge(pts, on="game_id"); f["total"] = f.hp + f.ap
f["game_date"] = pd.to_datetime(f.game_date); f = f.sort_values(["game_date", "game_id"]).reset_index(drop=True)
f = f[(f.open_total > 150) & (f.close_total > 150)]
HL, LAM = 30.0, 3.0
def trailing(d, target, sign_away=+1.0):
    teams = sorted(set(d.home) | set(d.away)); ix = {t: i for i, t in enumerate(teams)}; n = len(teams)
    h = d.home.map(ix).to_numpy(); a = d.away.map(ix).to_numpy(); y = d[target].to_numpy(float)
    days = (d.game_date - d.game_date.min()).dt.days.to_numpy(float); out = np.full(len(d), np.nan)
    for day in np.unique(days):
        past = days < day; cur = days == day
        if past.sum() < 30: continue
        w = 0.5 ** ((day - days[past]) / HL); X = np.zeros((past.sum(), n + 1)); r = np.arange(past.sum())
        X[r, h[past]] += 1; X[r, a[past]] += sign_away; X[:, n] = 1
        P = np.eye(n + 1) * LAM; P[n, n] = 1e-6
        mu = np.average(y[past], weights=w)
        b = np.linalg.solve(X.T @ (X * w[:, None]) + P, X.T @ (w * (y[past] - mu)))
        out[cur] = mu + b[h[cur]] + sign_away * b[a[cur]] + b[n]
    return out
parts = []
for s, d in f.groupby("season", sort=False):
    d = d.copy()
    d["t_model"] = trailing(d, "total")              # where trailing RESULTS put this total
    d["t_mkt"] = trailing(d, "close_total")          # where trailing CLOSING totals put it
    d["over_close"] = d.total - d.close_total
    days = (d.game_date - d.game_date.min()).dt.days.to_numpy(float); oc = d.over_close.to_numpy(); lb = np.zeros(len(d))
    for day in np.unique(days):
        past = (days < day) & (days >= day - 30)
        if past.sum() >= 40: lb[days == day] = oc[past].mean()
    d["lg_bias"] = lb                                 # league-wide: have totals been landing over the close lately
    parts.append(d)
f = pd.concat(parts)
f["e_model"] = (f.t_model - f.open_total).fillna(0.0)
f["z_mkt"] = (f.t_mkt - f.open_total).fillna(0.0)
f["res"] = f.total - f.open_total; f["move"] = f.close_total - f.open_total
# schedule + recency, per team then summed (a total has no sides)
T = c.execute("""select game_id, team_id, team_abbrev, game_date, season from nba_games where game_id like '002%' and season >= '2007-08'""").fetchdf().drop_duplicates(["game_id", "team_id"])
T["game_date"] = pd.to_datetime(T.game_date); T = T.sort_values(["team_id", "game_date"])
T["rest"] = (T.game_date - T.groupby(["team_id", "season"]).game_date.shift(1)).dt.days.clip(upper=7).fillna(7)
T["b2b"] = (T.rest == 1).astype(float)
T = T.merge(f[["game_id", "over_close"]], on="game_id", how="left")
T["last_over"] = T.groupby(["team_id", "season"]).over_close.shift(1).fillna(0.0).clip(-40, 40)
T["over3"] = T.groupby(["team_id", "season"]).over_close.transform(lambda s: s.shift(1).rolling(5, min_periods=2).mean()).fillna(0.0)
agg = T.groupby("game_id").agg(n_b2b=("b2b", "sum"), rest_sum=("rest", "sum"), last_over=("last_over", "sum"), over5=("over3", "sum")).reset_index()
f = f.merge(agg, on="game_id", how="left")
f["abs_spread"] = f.open_margin.abs()
f["d_total_level"] = f.open_total - f.groupby("season").open_total.transform("mean")
f.to_csv(f"{S}/replay/d266_totals.csv", index=False)
print("games", len(f), "seasons", f.season.nunique(), "| sd(final - open total)", round(f.res.std(), 2), "| sd(close - open)", round(f.move.std(), 2), "| moved", round((f.move != 0).mean(), 2))
ll = lambda t, line: None
print("mean abs error: opener", round((f.total - f.open_total).abs().mean(), 3), "| close", round((f.total - f.close_total).abs().mean(), 3),
      "| results model", round((f.total - f.t_model).abs().mean(), 3), "| bias opener", round(f.res.mean(), 2), "close", round(f.over_close.mean(), 2))
import statsmodels.api as sm
g = f[f.season >= "2012-13"]; FE = ["e_model", "z_mkt", "lg_bias", "n_b2b", "rest_sum", "last_over", "over5", "abs_spread", "d_total_level"]
m = sm.OLS(g.res, sm.add_constant(g[FE])).fit(cov_type="cluster", cov_kwds={"groups": g.season})
mv = sm.OLS(g.move, sm.add_constant(g[FE])).fit(cov_type="cluster", cov_kwds={"groups": g.season})
mc = sm.OLS(g.over_close, sm.add_constant(g[FE])).fit(cov_type="cluster", cov_kwds={"groups": g.season})
print("JOINT 2012-26: final-vs-OPENER coef (t) | line move coef (t) | final-vs-CLOSE coef (t)")
for k in FE:
    print(f"   {k:14} {m.params[k]:+.4f} ({m.tvalues[k]:+.1f}) | {mv.params[k]:+.4f} ({mv.tvalues[k]:+.1f}) | {mc.params[k]:+.4f} ({mc.tvalues[k]:+.1f})")
print("no model, UNDER when both teams on a back-to-back etc:")
r = g.res.to_numpy()
for lab, msk, side in (("either team on b2b: under", g.n_b2b >= 1, -1), ("both on b2b: under", g.n_b2b >= 2, -1), ("league running over by 2+: over", g.lg_bias >= 2, 1), ("league running under by 2+: under", g.lg_bias <= -2, -1)):
    ms = msk.to_numpy() & (r != 0); w = (side * r[ms]) > 0
    print(f"   {lab:36} {100 * w.mean():.1f}% ±{100 * np.sqrt(w.mean() * (1 - w.mean()) / max(len(w), 1)):.1f} n={len(w)}")
