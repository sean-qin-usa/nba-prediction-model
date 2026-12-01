"""Why was 2024-25 so far out of line in the D274 engine? Replicates the +all engine and decomposes."""
import numpy as np, pandas as pd
from scipy import stats
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40)
S = "data/session_inputs"
T = pd.read_csv("data/d266_totals_walkforward.csv.gz"); A = pd.read_csv(f"{S}/replay/d266_preds.csv").rename(columns={"v1": "pred"})
U = pd.read_csv("data/odds_unified.csv.gz")[["game_id", "u_open", "u_close", "feed_src"]]
def prep(d, mkt):
    d = d[(d.pred.abs() >= 1.5) & (d.res != 0)].copy(); d["tot"] = float(mkt == "totals"); d["mkt"] = mkt
    d["won"] = ((np.sign(d.pred) * d.res) > 0).astype(float); d["gap"] = d.pred.abs(); d["game_date"] = pd.to_datetime(d.game_date); m = d.game_date.dt.month
    for k, ms in (("m_early", (10, 11)), ("m_feb", (2,)), ("m_mar", (3,)), ("m_apr", (4,))): d[k] = m.isin(ms).astype(float)
    d["under"] = ((d.pred < 0) & (mkt == "totals")).astype(float)
    d["on_fav"] = ((np.sign(d.pred) == np.sign(d.open_margin)) & (mkt == "spread")).astype(float) if mkt == "spread" else 0.0
    d["on_home"] = ((d.pred > 0) & (mkt == "spread")).astype(float)
    # line move toward the model's side, in points (move = close - open in the same sign convention as res)
    d["mv_toward"] = np.sign(d.pred) * d.move; d["absmove"] = d.move.abs()
    # same side graded at the close: res_close = res - move
    rc = d.res - d.move; d["won_close"] = np.where(rc == 0, np.nan, (np.sign(d.pred) * rc > 0).astype(float))
    return d[["season", "game_id", "game_date", "mkt", "tot", "won", "gap", "pred", "res", "move", "mv_toward", "absmove", "won_close", "m_early", "m_feb", "m_mar", "m_apr", "under", "on_fav", "on_home"]]
B = pd.concat([prep(T, "totals"), prep(A, "spread")], ignore_index=True)
B["gap_t"] = B.gap * B.tot; B["gap_s"] = B.gap * (1 - B.tot)
for k in ("m_early", "m_feb", "m_mar", "m_apr"):
    B[k + "_t"] = B[k] * B.tot; B[k + "_s"] = B[k] * (1 - B.tot)
F = ["tot", "gap_t", "gap_s"] + [k + s for k in ("m_early", "m_feb", "m_mar", "m_apr") for s in ("_t", "_s")] + ["under", "on_fav", "on_home"]
seas = sorted(B.season.unique()); b = 0.909
def fit(X, y, lam=20.0):
    mu, sd = X.mean(0), X.std(0); sd[sd == 0] = 1; Z = np.column_stack([np.ones(len(X)), (X - mu) / sd]); w = np.zeros(Z.shape[1]); R = lam * np.eye(Z.shape[1]); R[0, 0] = 0
    for _ in range(50):
        p = 1 / (1 + np.exp(-Z @ w)); g = Z.T @ (p - y) + R @ w; Hs = (Z * (p * (1 - p))[:, None]).T @ Z + R; st = np.linalg.solve(Hs, g); w -= st
        if np.abs(st).max() < 1e-8: break
    return lambda Xn: 1 / (1 + np.exp(-np.column_stack([np.ones(len(Xn)), (Xn - mu) / sd]) @ w))
parts = []
for i, s in enumerate(seas):
    if i < 3: continue
    tr = B[B.season.isin(seas[:i])]; te = B[B.season == s].copy()
    te["p"] = fit(tr[F].to_numpy(float), tr.won.to_numpy())(te[F].to_numpy(float)); te["f"] = np.maximum((te.p * b - (1 - te.p)) / b, 0) * 0.25
    te = te[te.f > 0].copy(); te["fa"] = te.f * np.minimum(1.0, 0.25 / te.groupby("game_date").f.transform("sum")); parts.append(te)
D = pd.concat(parts, ignore_index=True)
def season_ret(d, won=None):
    w = d.won.to_numpy() if won is None else won; r = np.where(w > 0, b, -1.0) * d.fa.to_numpy()
    return np.exp(np.log1p(pd.Series(r).groupby(d.game_date.to_numpy()).sum()).sum()) - 1
# D276b: the cause. ESPN's "open" for ESPN BET in Oct-Nov 2024 is often an ALTERNATE line (price far from -110).
E = pd.read_csv("data/raw/sbr_ext/espn_nba_open_close_2024-25.csv"); E = E[(E.season_type == "regular-season") & (E.provider_name == "ESPN BET")].copy()
M = pd.read_csv("data/raw/sbr_ext/nba_open_close_2024-25.csv"); M = M[M.season_type == "regular-season"][["event_id", "an_open_total", "an_open_spread", "an_close_total"]]
E = E.merge(M, on="event_id", how="left")
fix = {"GS": "GSW", "NY": "NYK", "SA": "SAS", "NO": "NOP", "UTAH": "UTA", "WSH": "WAS", "PHO": "PHX", "BRK": "BKN", "CHO": "CHA"}
E["home"] = E.home_abbr.replace(fix); E["away"] = E.away_abbr.replace(fix); E["game_date"] = pd.to_datetime(E.game_date_et)
off = lambda o: o.notna() & ((o < -135) | (o > 115))
E["tot_alt"] = off(E.open_over_odds) | off(E.open_under_odds); E["spr_alt"] = off(E.open_home_spread_odds) | off(E.open_away_spread_odds)
E = E.drop_duplicates(["game_date", "home", "away"])[["game_date", "home", "away", "tot_alt", "spr_alt", "open_total", "open_over_odds", "an_open_total", "an_open_spread", "open_home_spread", "open_home_spread_odds"]]
key = pd.concat([T[["game_id", "game_date", "home", "away", "total", "open_total"]].rename(columns={"open_total": "t_open"})]); key["game_date"] = pd.to_datetime(key.game_date)
key = key[key.game_date >= "2024-10-01"].merge(E, on=["game_date", "home", "away"], how="inner")
allg = T[T.season == "2024-25"]; print(f"2024-25 games in the totals frame {len(allg)}, matched to ESPN rows {key.game_id.nunique()}, opener identical {100 * (key.t_open == key.open_total).mean():.0f}%")
key["mon"] = key.game_date.dt.strftime("%Y-%m"); key["d_an"] = (key.open_total - key.an_open_total).abs()
print("\nall games: share whose recorded opener carries an off-market price, and distance from the Action Network opener")
print(key.groupby("mon").agg(games=("tot_alt", "size"), totals_alt=("tot_alt", "mean"), spread_alt=("spr_alt", "mean"), dist_alt=("d_an", lambda s: s[key.loc[s.index, "tot_alt"]].mean()), dist_normal=("d_an", lambda s: s[~key.loc[s.index, "tot_alt"]].mean())).round(2).to_string())
print("\nprice on the off-market totals openers (over side):"); print(key[key.tot_alt].open_over_odds.describe().round(0).to_string())
d = D[D.season == "2024-25"].merge(key[["game_id", "tot_alt", "spr_alt", "an_open_total", "an_open_spread", "total"]], on="game_id", how="left")
d["alt"] = np.where(d.mkt == "totals", d.tot_alt, d.spr_alt); d["alt"] = d.alt.fillna(False).astype(bool); early = d.game_date.dt.month.isin([10, 11])
def ret(y, fa): r = np.where(y.won > 0, b, -1.0) * fa; return 100 * (np.exp(np.log1p(pd.Series(r).groupby(y.game_date.to_numpy()).sum()).sum()) - 1)
print("\nengine bets in 2024-25, by whether the opener they were graded on was an alternate line")
for lab, m in (("alternate-line opener", d.alt), ("normal opener, Oct-Nov", ~d.alt & early), ("normal opener, Dec-Apr", ~d.alt & ~early)):
    for mk in ("totals", "spread"):
        x = d[m & (d.mkt == mk)]; print(f"  {lab:24} {mk:7} bets {len(x):4d}  cover {100 * x.won.mean():5.1f}%  gap {x.gap.mean():.2f}  later move toward model {x.mv_toward.mean():+.2f}")
print(f"\nseason return as published {ret(d, d.fa.to_numpy()):+.0f}%  | dropping the {int(d.alt.sum())} alternate-line bets {ret(d, np.where(d.alt, 0, d.fa)):+.0f}%  (cover {100 * d[~d.alt].won.mean():.1f}% on {int((~d.alt).sum())})")
# totals regraded at the Action Network opener
t = d[(d.mkt == "totals") & d.an_open_total.notna()].copy(); r2 = t.total - t.an_open_total; t["won_an"] = np.where(r2 == 0, np.nan, (np.sign(t.pred) * r2 > 0).astype(float))
for lab, m in (("alternate-line", t.alt), ("normal", ~t.alt)):
    x = t[m]; print(f"totals bets, {lab:14}: {len(x):4d}  cover at recorded opener {100 * x.won.mean():.1f}%  at Action Network opener {100 * x.won_an.mean():.1f}%")
# headline rules without alternate-line games
print("\nheadline rules (gap >= 2, flat stakes, 2012-26), dropping only games whose opener was an alternate line")
bad_t = set(key[key.tot_alt].game_id); bad_s = set(key[key.spr_alt].game_id)
for nm, fr, bad in (("spread", A, bad_s), ("totals", T, bad_t)):
    x = fr[(fr.pred.abs() >= 2) & (fr.res != 0)].copy(); x["won"] = np.sign(x.pred) * x.res > 0; y = x[~x.game_id.isin(bad)]; z = x[x.game_id.isin(bad)]
    e = y[pd.to_datetime(y.game_date).dt.month.isin([10, 11])]
    print(f"  {nm}: all {100 * x.won.mean():.1f}% ({len(x)})  ->  {100 * y.won.mean():.1f}% ({len(y)});  the dropped bets covered {100 * z.won.mean():.1f}% ({len(z)});  Oct-Nov after the drop {100 * e.won.mean():.1f}% ({len(e)})")
# any other season with off-market opener prices?
for ssn in ("2023-24", "2025-26"):
    X = pd.read_csv(f"data/raw/sbr_ext/espn_nba_open_close_{ssn}.csv"); X = X[X.season_type == "regular-season"]; print(f"{ssn}: rows with an off-market opening total price {100 * (off(X.open_over_odds)).mean():.1f}%, spread price {100 * off(X.open_home_spread_odds).mean():.1f}%")
