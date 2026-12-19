"""D281: a SYNTHETIC injury feed for seasons with no injury report. For every player in a team's 12-day
rotation window, P(out tonight) from box scores before game day only: did he miss the team's last game,
how many in a row, days since he last played, his minutes, a back-to-back. Fitted walk-forward by season.
Writes data/p_out_synth.csv.gz (game_date, player_id, p_out) in the D201 artifact format.
PRE-DECLARED (before any margin or bet was scored): features and ridge below; no tuning on results."""
import os, numpy as np, pandas as pd, duckdb
# D295: LAG_NIGHT=1 builds the feed as known the EVENING BEFORE: on the second night of a back-to-back the
# features do not yet include last night's game. Written to *_lag files; the default files are untouched.
LAG = os.environ.get("LAG_NIGHT", "0") == "1"; SFX = "_lag" if LAG else ""
c = duckdb.connect("data/session_inputs/replay/snap5.duckdb", read_only=True)
g = c.execute("select game_id, team_id, game_date, season from nba_games where game_id like '002%' and season >= '2007-08' and season <= '2025-26'").fetchdf().drop_duplicates(["game_id", "team_id"])
s = c.execute("select s.game_id, s.team_id, s.player_id, s.seconds from player_game_stats s where s.game_id like '002%' and s.seconds > 0").fetchdf()
g["game_date"] = pd.to_datetime(g.game_date); s = s.merge(g, on=["game_id", "team_id"]); print("team-games", len(g), "player-games", len(s))
rows = []
for (season, team), tg in g.sort_values("game_date").groupby(["season", "team_id"]):
    tg = tg.reset_index(drop=True); ps = s[(s.season == season) & (s.team_id == team)]
    played = {gid: dict(zip(d.player_id, d.seconds)) for gid, d in ps.groupby("game_id")}; dates = tg.game_date.to_numpy(); gids = tg.game_id.tolist()
    last = {}; hist = {}; pend = None        # player -> last date played for this team; list of (game index, seconds)
    for i, gid in enumerate(gids):
        d = dates[i]; cur = played.get(gid, {})
        b2b = i > 0 and (d - dates[i - 1]) / np.timedelta64(1, "D") == 1
        hold = LAG and b2b                    # last night's game is not known yet
        if pend is not None and not hold:
            for pid, sec in pend[1].items(): last[pid] = pend[2]; hist.setdefault(pid, []).append((pend[0], sec))
            pend = None
        k = i - 1 if hold else i              # the team game the state is known up to (exclusive)
        for pid, ld in last.items():
            gap = (d - ld) / np.timedelta64(1, "D")
            if gap > 12: continue
            h = hist[pid]; li = h[-1][0]; miss = k - 1 - li                       # team games missed in a row, as known
            mins = np.mean([x[1] for x in h[-10:]]) / 60.0; share = len([x for x in h if x[0] >= k - 10]) / min(k, 10)
            rows.append((season, team, gid, d, pid, int(pid not in cur), min(miss, 5), float(miss >= 1), min(gap, 12.0), mins, share, float(b2b)))
        if pend is not None:
            for pid, sec in pend[1].items(): last[pid] = pend[2]; hist.setdefault(pid, []).append((pend[0], sec))
        pend = (i, cur, d)
R = pd.DataFrame(rows, columns=["season", "team_id", "game_id", "game_date", "player_id", "out", "miss", "missed_last", "gap", "mins", "share", "b2b"])
# a player's rows count only for the team he most recently played for (the artifact is keyed by date and player)
lt = s.sort_values("game_date")[["player_id", "game_date", "team_id"]].copy(); lt["game_date"] = lt.game_date.astype("datetime64[ns]"); R["game_date"] = pd.to_datetime(R.game_date).astype("datetime64[ns]"); R = R.sort_values("game_date"); R = pd.merge_asof(R, lt.rename(columns={"team_id": "last_team"}), on="game_date", by="player_id", allow_exact_matches=False)
R = R[R.last_team == R.team_id].copy(); print("candidate rows", len(R), "| out rate", round(R.out.mean(), 4), "| out rate if he missed the last game", round(R[R.missed_last == 1].out.mean(), 3), "| if he played it", round(R[R.missed_last == 0].out.mean(), 4))
F = ["missed_last", "miss", "gap", "mins", "share", "b2b"]; R["mins_x_b2b"] = R.mins * R.b2b; F.append("mins_x_b2b")
def fit(X, y, lam=10.0):
    mu, sd = X.mean(0), X.std(0); sd[sd == 0] = 1; Z = np.column_stack([np.ones(len(X)), (X - mu) / sd]); w = np.zeros(Z.shape[1]); P = lam * np.eye(Z.shape[1]); P[0, 0] = 0
    for _ in range(60):
        p = 1 / (1 + np.exp(-Z @ w)); st = np.linalg.solve((Z * (p * (1 - p))[:, None]).T @ Z + P, Z.T @ (p - y) + P @ w); w -= st
        if np.abs(st).max() < 1e-8: break
    return lambda Xn: 1 / (1 + np.exp(-np.column_stack([np.ones(len(Xn)), (Xn - mu) / sd]) @ w))
seas = sorted(R.season.unique()); R["p_out"] = np.nan
for i, sn in enumerate(seas):
    if i < 3: continue
    tr = R[R.season.isin(seas[:i])]; te = R.season == sn; R.loc[te, "p_out"] = fit(tr[F].to_numpy(float), tr.out.to_numpy(float))(R.loc[te, F].to_numpy(float))
# D282: the three earliest seasons have no earlier season to learn from. They are only ever TRAINING seasons for
# the spread correction, never scored, so they take a fit pooled on themselves rather than staying feedless.
first = R.season.isin(seas[:3]); R.loc[first, "p_out"] = fit(R.loc[first, F].to_numpy(float), R.loc[first, "out"].to_numpy(float))(R.loc[first, F].to_numpy(float)); R["insample"] = first
V = R[~R.insample].dropna(subset=["p_out"]).copy(); ll = lambda p, y: float((-(y * np.log(np.clip(p, 1e-4, 1 - 1e-4)) + (1 - y) * np.log(np.clip(1 - p, 1e-4, 1 - 1e-4)))).mean())
print(f"\nwalk-forward {seas[3]}..{seas[-1]}: {len(V)} rows | log loss synthetic {ll(V.p_out, V.out):.4f} vs base rate {ll(np.full(len(V), V.out.mean()), V.out):.4f} | calibration by decile:")
V["dec"] = pd.qcut(V.p_out, 10, duplicates="drop"); print(V.groupby("dec", observed=True).agg(n=("out", "size"), said=("p_out", "mean"), happened=("out", "mean")).round(3).to_string())
real = pd.read_csv("data/" + os.environ.get("POUT_REAL", "p_out.csv.gz")); real["game_date"] = pd.to_datetime(real.game_date); W = V[V.season >= "2021-22"].merge(real.rename(columns={"p_out": "p_real"}), on=["game_date", "player_id"], how="left"); W["p_real"] = W.p_real.fillna(0.02)
mw = W.mins / W.mins.sum()
print(f"\n2021-26, same players: log loss real feed {ll(W.p_real, W.out):.4f} | synthetic {ll(W.p_out, W.out):.4f} | base {ll(np.full(len(W), W.out.mean()), W.out):.4f} | corr(real, synthetic) {np.corrcoef(W.p_real, W.p_out)[0, 1]:.2f}")
tg = W.assign(act=W.out * W.mins, er=W.p_real * W.mins, es=W.p_out * W.mins).groupby(["game_id", "team_id"])[["act", "er", "es"]].sum()
print(f"   minutes out per team-game: actual {tg.act.mean():.1f} | real feed expects {tg.er.mean():.1f} (error {(tg.er - tg.act).abs().mean():.1f}, corr {np.corrcoef(tg.er, tg.act)[0, 1]:.2f}) | synthetic expects {tg.es.mean():.1f} (error {(tg.es - tg.act).abs().mean():.1f}, corr {np.corrcoef(tg.es, tg.act)[0, 1]:.2f})")
A_ = R.dropna(subset=["p_out"]); A_.assign(game_date=A_.game_date.dt.strftime("%Y-%m-%d"))[["game_date", "player_id", "p_out"]].round({"p_out": 4}).to_csv(f"data/p_out_synth{SFX}.csv.gz", index=False, compression="gzip")
# D282 hybrid: the synthetic feed until the real report feed starts (2018-12-18), the real feed from then on
CUT = "2018-12-18"; hy = pd.concat([A_[A_.game_date < CUT].assign(game_date=lambda d: d.game_date.dt.strftime("%Y-%m-%d"))[["game_date", "player_id", "p_out"]].round({"p_out": 4}), real.assign(game_date=real.game_date.dt.strftime("%Y-%m-%d"))[["game_date", "player_id", "p_out"]]])
hy.to_csv(f"data/p_out_hybrid{SFX}.csv.gz", index=False, compression="gzip"); print(f"wrote data/p_out_hybrid{SFX}.csv.gz", len(hy), "rows:", int((hy.game_date < CUT).sum()), "synthetic,", int((hy.game_date >= CUT).sum()), "real | duplicates", int(hy.duplicated(["game_date", "player_id"]).sum()))
print(f"wrote data/p_out_synth{SFX}.csv.gz", len(V), "rows", V.game_date.min().date(), "..", V.game_date.max().date(), "| duplicates:", int(V.duplicated(["game_date", "player_id"]).sum()))
