"""D276b: rerun the D274 +all engine and the flat/sized rules with alternate-line openers removed everywhere
(training and test). Writes data/d276_alt_openers.csv (game_id, tot_alt, spr_alt)."""
import numpy as np, pandas as pd
S = "data/session_inputs"
T = pd.read_csv("data/d266_totals_walkforward.csv.gz"); A = pd.read_csv(f"{S}/replay/d266_preds.csv").rename(columns={"v1": "pred"})
off = lambda o: o.notna() & ((o < -135) | (o > 115))
fix = {"GS": "GSW", "NY": "NYK", "SA": "SAS", "NO": "NOP", "UTAH": "UTA", "WSH": "WAS"}
fl = []
for ssn in ("2023-24", "2024-25", "2025-26"):
    E = pd.read_csv(f"data/raw/sbr_ext/espn_nba_open_close_{ssn}.csv"); E = E[E.season_type == "regular-season"].copy()
    E["home"] = E.home_abbr.replace(fix); E["away"] = E.away_abbr.replace(fix); E["game_date"] = E.game_date_et
    E["tot_alt"] = off(E.open_over_odds) | off(E.open_under_odds); E["spr_alt"] = off(E.open_home_spread_odds) | off(E.open_away_spread_odds)
    if ssn == "2024-25": E = E[E.provider_name == "ESPN BET"]          # the only book with an opener that season
    else: E = E.assign(tot_alt=False, spr_alt=False)                    # many books averaged; a stray off-market row is diluted
    fl.append(E.groupby(["game_date", "home", "away"])[["tot_alt", "spr_alt"]].max().reset_index())
fl = pd.concat(fl); k = T[["game_id", "game_date", "home", "away"]].merge(fl, on=["game_date", "home", "away"], how="left"); k["tot_alt"] = k.tot_alt.eq(True); k["spr_alt"] = k.spr_alt.eq(True)
k[["game_id", "tot_alt", "spr_alt"]][k.tot_alt | k.spr_alt].to_csv("data/d276_alt_openers.csv", index=False)
bad_t = set(k[k.tot_alt].game_id); bad_s = set(k[k.spr_alt].game_id); print(f"alternate-line openers: totals {len(bad_t)} games, spread {len(bad_s)} games")
b = 0.909
def prep(d, mkt):
    d = d[(d.pred.abs() >= 1.5) & (d.res != 0)].copy(); d["tot"] = float(mkt == "totals"); d["mkt"] = mkt
    d["won"] = ((np.sign(d.pred) * d.res) > 0).astype(float); d["gap"] = d.pred.abs(); d["game_date"] = pd.to_datetime(d.game_date); m = d.game_date.dt.month
    for kk, ms in (("m_early", (10, 11)), ("m_feb", (2,)), ("m_mar", (3,)), ("m_apr", (4,))): d[kk] = m.isin(ms).astype(float)
    d["under"] = ((d.pred < 0) & (mkt == "totals")).astype(float)
    d["on_fav"] = ((np.sign(d.pred) == np.sign(d.open_margin)) & (mkt == "spread")).astype(float) if mkt == "spread" else 0.0
    d["on_home"] = ((d.pred > 0) & (mkt == "spread")).astype(float)
    return d[["season", "game_id", "game_date", "mkt", "tot", "won", "gap", "m_early", "m_feb", "m_mar", "m_apr", "under", "on_fav", "on_home"]]
def build(drop):
    t, a = (T[~T.game_id.isin(bad_t)], A[~A.game_id.isin(bad_s)]) if drop else (T, A)
    B = pd.concat([prep(t, "totals"), prep(a, "spread")], ignore_index=True); B["gap_t"] = B.gap * B.tot; B["gap_s"] = B.gap * (1 - B.tot)
    for kk in ("m_early", "m_feb", "m_mar", "m_apr"): B[kk + "_t"] = B[kk] * B.tot; B[kk + "_s"] = B[kk] * (1 - B.tot)
    return B
F = ["tot", "gap_t", "gap_s"] + [kk + s for kk in ("m_early", "m_feb", "m_mar", "m_apr") for s in ("_t", "_s")] + ["under", "on_fav", "on_home"]
def fit(X, y, lam=20.0):
    mu, sd = X.mean(0), X.std(0); sd[sd == 0] = 1; Z = np.column_stack([np.ones(len(X)), (X - mu) / sd]); w = np.zeros(Z.shape[1]); R = lam * np.eye(Z.shape[1]); R[0, 0] = 0
    for _ in range(50):
        p = 1 / (1 + np.exp(-Z @ w)); g = Z.T @ (p - y) + R @ w; Hs = (Z * (p * (1 - p))[:, None]).T @ Z + R; st = np.linalg.solve(Hs, g); w -= st
        if np.abs(st).max() < 1e-8: break
    return lambda Xn: 1 / (1 + np.exp(-np.column_stack([np.ones(len(Xn)), (Xn - mu) / sd]) @ w))
def run(B, mult=0.25):
    seas = sorted(B.season.unique()); rows = []
    for i, s in enumerate(seas):
        if i < 3: continue
        tr = B[B.season.isin(seas[:i])]; te = B[B.season == s].copy(); te["p"] = fit(tr[F].to_numpy(float), tr.won.to_numpy())(te[F].to_numpy(float)); te["f"] = np.maximum((te.p * b - (1 - te.p)) / b, 0) * mult
        d = te[te.f > 0]; bank = peak = 1.0; dd = staked = profit = 0.0
        for _, day in d.groupby("game_date"):
            f = day.f.to_numpy(); f = f * min(1.0, 0.25 / f.sum()); r = np.where(day.won > 0, b, -1.0); staked += bank * f.sum(); profit += bank * (f * r).sum(); bank *= 1 + (f * r).sum(); peak = max(peak, bank); dd = max(dd, 1 - bank / peak)
        rows.append(dict(season=s, bets=len(d), cover=100 * d.won.mean(), roi=100 * profit / staked, ret=100 * (bank - 1), dd=100 * dd))
    return pd.DataFrame(rows)
r0 = run(build(False)); r1 = run(build(True)); pd.set_option("display.width", 200); r1.to_csv("data/d276_engine_corrected.csv", index=False)
print(r0.merge(r1, on="season", suffixes=("_pub", "_corr")).round(1).to_string(index=False))
for lab, r in (("published", r0), ("corrected", r1)):
    print(f"{lab}: median {r.ret.median():+.1f}%  mean {r.ret.mean():+.1f}%  worst {r.ret.min():+.1f}%  max drawdown {r.dd.max():.0f}%  losing {(r.ret < 0).sum()}  bets/season {r.bets.mean():.0f}  pooled ROI/unit ~{r.roi.mean():+.1f}%")
for kl, mult in (("half", .5), ("full", 1.0)):
    rr = run(build(True), mult); print(f"corrected {kl} Kelly: median {rr.ret.median():+.0f}%  worst {rr.ret.min():+.0f}%  max drawdown {rr.dd.max():.0f}%")
print("\nflat and sized rules, gap >= 2, 2012-26 (sized stake = gap/2 capped at 2.5 units)")
for nm, fr, bad in (("spread", A, bad_s), ("totals", T, bad_t)):
    for lab, x in (("published", fr), ("corrected", fr[~fr.game_id.isin(bad)])):
        x = x[(x.pred.abs() >= 2) & (x.res != 0)].copy(); w = np.sign(x.pred) * x.res > 0; st = np.minimum(x.pred.abs() / 2, 2.5); pnl = np.where(w, b, -1.0)
        by = pd.DataFrame({"s": x.season, "p": pnl * st, "f": pnl}).groupby("s").sum()
        print(f"  {nm} {lab}: n {len(x)}  cover {100 * w.mean():.1f}%  flat ROI {100 * pnl.mean():+.1f}%  sized ROI {100 * (pnl * st).sum() / st.sum():+.1f}%  losing seasons flat {(by.f < 0).sum()}/14 sized {(by.p < 0).sum()}/14")
