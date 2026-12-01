import glob, json, sys, numpy as np, pandas as pd, statsmodels.api as sm
S = sys.argv[1]
pd.set_option("display.width", 210, "display.max_columns", 30)
def boot(d, n=4000, seed=5):
    d = np.asarray(d, float); g = np.random.default_rng(seed)
    m = d[g.integers(0, len(d), (n, len(d)))].mean(1); return d.mean(), np.percentile(m, 2.5), np.percentile(m, 97.5)
E = pd.concat([pd.DataFrame(json.load(open(f))) for f in sorted(glob.glob(f"{S}/replay/early/early_*.json"))], ignore_index=True)
print("=== DAY-BEFORE VIEW, as-of replay. games priced:", len(E), "of 121 | dates", E.game_date.nunique(),
      "| lead h median", round(E.lead_hours.median(), 1), "| books", round(E.n_books.mean(), 1))
E["hour_et"] = pd.to_datetime(E.quote_ts, utc=True).dt.tz_convert("America/New_York").dt.hour
print("first quote, ET hour:", E.hour_et.value_counts().sort_index().to_dict())
E["move"] = E.m_close - E.m_line
E["move_am"] = E.m_morning - E.m_line
for lab, col in (("to the close", "move"), ("to game-day morning", "move_am")):
    v = E.dropna(subset=[col]); f = sm.OLS(v[col], sm.add_constant(v.edge)).fit(cov_type="HC1")
    print(f"line move {lab:20} on (model - first line): slope {f.params.iloc[1]:+.3f} ± {f.bse.iloc[1]:.3f} n={len(v)} | mean |move| {v[col].abs().mean():.2f} pts")
E["win"] = E.outcome
for b in ("E5", "E3", "E0"):
    v = E[E.bucket == b]
    if v.empty: continue
    g = v.dropna(subset=["win"]); c = boot(v.clv_pts.dropna()) if v.clv_pts.notna().sum() > 2 else (np.nan,) * 3
    ret = np.where(g.win == 1, g.price - 1, -1.0)
    print(f"  {b}: games {len(v):3} | cover {100 * g.win.mean():5.1f}% ({int(g.win.sum())}-{int((g.win == 0).sum())}) | flat ROI {100 * ret.mean():+6.1f}% "
          f"| line captured {c[0]:+.2f} pts [{c[1]:+.2f},{c[2]:+.2f}] | avg price {v.price.mean():.3f}")
v = E[E.bucket.isin(["E5", "E3"])]; g = v.dropna(subset=["win"]); c = boot(v.clv_pts.dropna())
print(f"  3+ combined: games {len(v)} cover {100 * g.win.mean():.1f}% line captured {c[0]:+.2f} [{c[1]:+.2f},{c[2]:+.2f}]")
print(E[E.bucket == "E5"][["game_date", "home", "away", "m_model", "m_line", "edge", "side", "taken_margin", "price", "m_morning", "m_close", "margin", "outcome", "clv_pts", "eo_home", "eo_away"]].round(2).to_string(index=False))
E.to_csv(f"{S}/replay/early_replay.csv", index=False)

P = pd.concat([pd.DataFrame(json.load(open(f))) for f in sorted(glob.glob(f"{S}/replay/props/props_*.json"))], ignore_index=True)
print("\n=== PROPS ENGINE vs REAL POINTS LINES. player-lines:", len(P), "| events", P.game_id.nunique(), "| skipped:", P.get("skip", pd.Series(dtype=str)).value_counts().to_dict())
Q = P.dropna(subset=["p_model", "pts"]).copy(); Q = Q[Q.pts != Q.line]
Q["over"] = (Q.pts > Q.line).astype(float)
print("graded (played, no push):", len(Q), "| overs hit", round(Q.over.mean(), 3), "| books/line", round(Q.n_books.mean(), 1), "| hours before tip", round(Q.lead_h.median(), 1))
ll = lambda y, p: -(y * np.log(np.clip(p, 1e-6, 1)) + (1 - y) * np.log(np.clip(1 - p, 1e-6, 1)))
d = boot(ll(Q.over, Q.p_model) - ll(Q.over, Q.p_mkt))
print(f"log-loss: model {ll(Q.over, Q.p_model).mean():.4f} | market {ll(Q.over, Q.p_mkt).mean():.4f} | coin 0.6931 | model - market {d[0]:+.4f} [{d[1]:+.4f},{d[2]:+.4f}]")
print(f"bias: model mean - actual {(Q.model_mean - Q.pts).mean():+.2f} pts | line - actual {(Q.line - Q.pts).mean():+.2f} | MAE model {(Q.model_mean - Q.pts).abs().mean():.2f} vs line {(Q.line - Q.pts).abs().mean():.2f} | corr(model mean, line) {np.corrcoef(Q.model_mean, Q.line)[0, 1]:.3f}")
lg = lambda p: np.log(np.clip(p, 1e-4, 1 - 1e-4) / (1 - np.clip(p, 1e-4, 1 - 1e-4)))
f = sm.Logit(Q.over, sm.add_constant(np.column_stack([lg(Q.p_mkt), lg(Q.p_model) - lg(Q.p_mkt)]))).fit(disp=0)
print(f"does the model add to the line? weight on (model - market): {f.params.iloc[2]:+.3f} ± {f.bse.iloc[2]:.3f}")
Q["edge"] = Q.p_model - Q.p_mkt
for thr in (0.05, 0.10, 0.20):
    b = Q[Q.edge.abs() >= thr]
    if len(b) < 10: continue
    won = np.where(b.edge > 0, b.over, 1 - b.over); price = np.where(b.edge > 0, b.best_over, b.best_under)
    r = boot(np.where(won == 1, price - 1, -1.0))
    print(f"  model picks, |edge| >= {thr:.2f}: bets {len(b):3} ({100 * (b.edge > 0).mean():.0f}% overs) hit {100 * won.mean():.1f}% avg price {price.mean():.3f} ROI {100 * r[0]:+.1f}% [{100 * r[1]:+.1f},{100 * r[2]:+.1f}]")
hold = (1 / P.best_over + 1 / P.best_under - 1).mean()
print(f"shopped hold on a points line (best over + best under): {100 * hold:.2f}%")
P.to_csv(f"{S}/replay/props_replay.csv", index=False)
