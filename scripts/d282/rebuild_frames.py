"""D282: put today's market-blind margin, priced with the hybrid availability feed (D281), into the spread
frames. Step 1 (`honest`): data/ats19_frame_honest.csv.gz takes p_us / m_us from data/d281/hybrid_*.csv.
Then run scripts/d204_offset_frame.py. Step 2 (`spread`): refresh pvt_frame and d266_frame from the new
offset frame (model-derived columns only; openers, closes, rest and schedule features are untouched).
Then run scripts/d277/gate.py and scripts/d277/run_all.sh."""
import sys, glob, numpy as np, pandas as pd
lg = lambda p: np.log(p / (1 - p))
def z10(s): return s.astype(str).str.zfill(10)
if sys.argv[1] == "honest":
    comp = pd.concat([pd.read_csv(f, dtype={"game_id": str}) for f in sorted(glob.glob("data/d281/hybrid_[0-9]_comp.csv"))]); cap = pd.concat([pd.read_csv(f, dtype={"game_id": str}) for f in sorted(glob.glob("data/d281/hybrid_[0-9].csv"))])
    r = comp[["game_id", "m_total"]].merge(cap[["game_id", "p_us"]], on="game_id"); r["game_id"] = z10(r.game_id); r = r.drop_duplicates("game_id"); assert np.allclose(r.m_total, 7.2 * lg(r.p_us), atol=1e-6)
    if len(sys.argv) > 2: r = pd.read_csv(sys.argv[2], dtype={"game_id": str})[["game_id", "p_us"]]; r["game_id"] = z10(r.game_id)   # D291: a margin file (game_id, p_us) instead of the hybrid capstone
    p = "data/ats19_frame_honest.csv.gz"; H = pd.read_csv(p, dtype={"game_id": str}); k = z10(H.game_id).map(r.set_index("game_id").p_us); hit = k.notna()
    DROP = "--drop" in sys.argv        # D293: no game keeps a margin from an older build; a game today's model did not price leaves the frame
    print(f"frame games {len(H)}, re-priced {int(hit.sum())}, {'DROPPED' if DROP else 'kept at the old margin'} {int((~hit).sum())}: {H[~hit].groupby('season').size().to_dict()}")
    if DROP: H = H[hit].reset_index(drop=True); k = k[hit].reset_index(drop=True); hit = k.notna()
    old = H.m_us.copy(); H.loc[hit, "p_us"] = k[hit]; H.loc[hit, "m_us"] = 7.2 * lg(k[hit]); H["m_us696"] = 6.96 * lg(H.p_us); H["edge"] = H.m_us - H.open_margin; H["edge696"] = H.m_us696 - H.open_margin
    print("mean |new - old margin| by season:", (H.m_us - old).abs().groupby(H.season).mean().round(2).to_dict()); H.to_csv(p, index=False, compression="gzip")
else:
    O = pd.read_csv("data/ats19_frame_offset.csv.gz", dtype={"game_id": str}); O["k"] = z10(O.game_id); O = O.drop_duplicates("k").set_index("k")
    HL, LAM = 30.0, 3.0
    def trailing(d, target):                                   # persistent_vs_new.py, unchanged
        teams = sorted(set(d.home) | set(d.away)); ix = {t: i for i, t in enumerate(teams)}; n = len(teams); h = d.home.map(ix).to_numpy(); a = d.away.map(ix).to_numpy()
        dd = d.game_date.to_numpy(); y = d[target].to_numpy(float); out = np.zeros(len(d)); days = (dd - dd.min()).astype("timedelta64[D]").astype(float)
        for day in np.unique(days):
            past = days < day; cur = days == day
            if past.sum() < 20: continue
            w = 0.5 ** ((day - days[past]) / HL); X = np.zeros((past.sum(), n + 1)); rr = np.arange(past.sum()); X[rr, h[past]] = 1; X[rr, a[past]] -= 1; X[:, n] = 1
            P = np.eye(n + 1) * LAM; P[n, n] = 1e-6; b = np.linalg.solve(X.T @ (X * w[:, None]) + P, X.T @ (w * y[past])); out[cur] = b[h[cur]] - b[a[cur]] + b[n]
        return out
    for name in ("pvt_frame", "d266_frame"):
        p = f"data/session_inputs/replay/{name}.csv"; f = pd.read_csv(p, dtype={"game_id": str}); kk = z10(f.game_id); f["_olde"] = f.edge
        for c in ("p_us", "m_us", "m_us696", "m_us_blind", "edge696"): f[c] = kk.map(O[c]).to_numpy()
        if "--drop" in sys.argv: print(f"{name}: dropping {int(f.m_us_blind.isna().sum())} games today's model did not price"); f = f[f.m_us_blind.notna()].reset_index(drop=True)
        assert f.m_us_blind.notna().all()
        f["game_date"] = pd.to_datetime(f.game_date); f = f.sort_values(["game_date", "game_id"]).reset_index(drop=True); f["gap_close"] = f.m_us_blind - f.close_margin
        for _, d in f.groupby("season", sort=False): f.loc[d.index, "P"] = trailing(d, "gap_close")
        f["edge"] = f.m_us_blind - f.open_margin; f["Tr"] = f.edge - f.P; f["B"] = f.Tr - f.z
        print(f"{name}: {len(f)} games | mean |edge change| {(f.edge - f._olde).abs().mean():.2f} | sd of edge {f.edge.std():.2f}"); f = f.drop(columns="_olde")
        f["game_date"] = f.game_date.dt.strftime("%Y-%m-%d"); f.to_csv(p, index=False)
