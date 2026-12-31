#!/usr/bin/env python3
"""MARKET-ANCHORED MARGIN (D316/D317; EARLY view prereg amendment 8). Logged only.

A closing line is a price for two line-ups, so earlier closing lines say what the market thinks
each player and each team is worth beyond the public ratings. This module learns those
corrections from games dated two days or more before the game being priced, then prices that
game with its expected line-up:

  past game:  close - (a + b * sum(share_i * rating_i) + c * schedule + d * tank)
                  = sum(share_i * d_i) + t_team                          (home minus away)
              ridge on player and team columns, recent games weighted more
  tonight:    shares from the team's last three games x (1 - chance out), scaled to five players
              blind_av = sum(share_i * rating_i),  mem = sum(share_i * d_i) + t_team
              margin   = s0 + s . (four factors, schedule, tank, blind_av, mem)

It uses market prices (earlier closes), so it is NOT the market-blind model and never books a bet.
The EARLY view stores it beside each priced game and marks whether it agrees with the booked arm.
Every constant is frozen in data/anchored_params.json (scripts/d317/freeze_params.py).

`memory` and `tonight` are the whole method and take plain frames, so the backtest parity check
(scripts/d317/parity.py) runs the same code the live view runs.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
PARAMS = ROOT / "data" / "anchored_params.json"
Y_HIST = ROOT / "data" / "anchored_y_hist.csv.gz"          # first-stage residuals, 2025-26 games
CLOSES = ROOT / "data" / "anchored_closes.json"            # this season's closes, from the odds log
DEFAULT_RATING = -2.0
MAX_AGE_DAYS = 400
MIN_GAMES = 200
NS = "datetime64[ns]"


def params() -> dict:
    return json.loads(PARAMS.read_text())


def ratings(frame: pd.DataFrame, dk: pd.DataFrame) -> np.ndarray:
    """Each row's public rating dated two days or more before its game (DEFAULT_RATING if none)."""
    x = frame[["player_id", "game_date"]].copy()
    x["t"] = (x.game_date - pd.Timedelta(days=1)).astype(NS)
    x = x.reset_index().sort_values("t")
    m = pd.merge_asof(x, dk.rename(columns={"date": "t"}), on="t", by="player_id",
                      allow_exact_matches=False)
    return m.set_index("index").dpm.reindex(frame.index).fillna(DEFAULT_RATING).to_numpy()


def shares(pg: pd.DataFrame) -> pd.Series:
    """Minutes as a share of five players on the floor."""
    return 5.0 * pg.seconds / pg.groupby(["game_id", "team_id"]).seconds.transform("sum")


def memory(pg: pd.DataFrame, y: pd.Series, t: pd.Timestamp, lam_p: float, lam_t: float,
           half: float) -> tuple[dict, dict] | None:
    """Player and team corrections from games dated t-MAX_AGE_DAYS .. t-2.
    `pg`: one row per player-game with game_id, game_date, player_id, team_id, is_home, share.
    `y`: game_id -> first-stage residual of the close. Returns ({player: d}, {team: t})."""
    age = (t - pg.game_date).dt.days
    g = pg[(age >= 2) & (age <= MAX_AGE_DAYS) & pg.game_id.isin(y.index)]
    gid = {k: i for i, k in enumerate(sorted(g.game_id.unique()))}
    if len(gid) < MIN_GAMES:
        return None
    pid = {k: i for i, k in enumerate(sorted(g.player_id.unique()))}
    tid = {k: len(pid) + i for i, k in enumerate(sorted(g.team_id.unique()))}
    n, npl, nc = len(gid), len(pid), len(pid) + len(tid)
    X = np.zeros((n, nc))
    r = g.game_id.map(gid).to_numpy()
    sgn = np.where(g.is_home, 1.0, -1.0)
    np.add.at(X, (r, g.player_id.map(pid).to_numpy()), sgn * g.share.to_numpy())
    tm = g.drop_duplicates(["game_id", "team_id"])
    X[tm.game_id.map(gid).to_numpy(), tm.team_id.map(tid).to_numpy()] = np.where(tm.is_home, 1.0, -1.0)
    first = g.drop_duplicates("game_id").set_index("game_id")
    order = sorted(gid, key=gid.get)
    w = np.exp(-np.log(2) * (t - first.game_date.reindex(order)).dt.days.to_numpy() / half)
    yv = y.reindex(order).to_numpy(float)
    A = X.T @ (X * w[:, None])
    A[np.diag_indices_from(A)] += np.where(np.arange(nc) < npl, lam_p, lam_t)
    beta = np.linalg.solve(A, X.T @ (w * yv))
    return ({k: float(beta[i]) for k, i in pid.items()}, {k: float(beta[i]) for k, i in tid.items()})


def expected_lineup(pg: pd.DataFrame, team: int, season: str, t: pd.Timestamp,
                    p_out: dict) -> pd.DataFrame | None:
    """player_id, share: the team's last three games of `season` dated t-2 or earlier, each
    player's seconds x (1 - chance out), scaled to five."""
    g = pg[(pg.team_id == team) & (pg.season == season) & ((t - pg.game_date).dt.days >= 2)]
    last = sorted(g.game_date.unique())[-3:]
    s = g[g.game_date.isin(last)].groupby("player_id").seconds.sum()
    if s.empty:
        return None
    e = s * (1 - pd.Series({p: min(max(float(p_out.get(int(p), 0.0)), 0.0), 1.0) for p in s.index}))
    if e.sum() <= 0:
        return None
    return pd.DataFrame({"player_id": s.index.to_numpy(), "share": (5.0 * e / e.sum()).to_numpy()})


def tonight(pg: pd.DataFrame, dk: pd.DataFrame, mem: tuple[dict, dict] | None, t: pd.Timestamp,
            season: str, home: int, away: int, out_home: dict, out_away: dict) -> dict | None:
    """blind_av, mem_p, mem_t for one game (home minus away); None when a side has no line-up."""
    out = {"blind_av": 0.0, "mem_p": 0.0, "mem_t": 0.0}
    for team, sgn, po in ((home, 1.0, out_home), (away, -1.0, out_away)):
        lu = expected_lineup(pg, team, season, t, po or {})
        if lu is None:
            return None
        lu["game_date"] = t
        lu["game_date"] = lu.game_date.astype(NS)
        out["blind_av"] += sgn * float((lu.share * ratings(lu, dk)).sum())
        if mem is not None:
            out["mem_p"] += sgn * float((lu.share * lu.player_id.map(mem[0]).fillna(0.0)).sum())
            out["mem_t"] += sgn * mem[1].get(team, 0.0)
    if mem is None:
        out["mem_p"] = out["mem_t"] = None
    return out


def margin(P: dict, ff: float, sched: float, tank: float, x: dict) -> float | None:
    """The anchored margin from the frozen stack; None without the memory pieces."""
    if x is None or x.get("mem_p") is None:
        return None
    s = P["stack"]
    return float(s[0] + s[1] * ff + s[2] * sched + s[3] * tank + s[4] * x["blind_av"]
                 + s[5] * (x["mem_p"] + x["mem_t"]))


def mark(an_m: float | None, m_line: float | None, booked_gap: float | None, P: dict) -> tuple:
    """(push, flag): the anchored gap from the line, signed toward the booked arm's side.
    'agrees' at P['agree_at'] or more, 'half' at half of it, 'not' below."""
    if an_m is None or m_line is None or not booked_gap:
        return None, None
    push = (an_m - m_line) * (1.0 if booked_gap > 0 else -1.0)
    return push, "agrees" if push >= P["agree_at"] else "half" if push >= P["agree_at"] / 2 else "not"


# ----------------------------------------------------------------------------------------------
# live wiring: frames from the database, this season's closes from the odds log
# ----------------------------------------------------------------------------------------------
def frames(con, day: dt.date) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(player-game rows, ratings) the method needs to price games on `day`."""
    lo = day - dt.timedelta(days=MAX_AGE_DAYS + 5)
    pg = con.execute("""SELECT p.game_id, p.player_id, p.team_id, p.seconds, g.game_date, g.is_home,
            g.season FROM player_game_stats p JOIN nba_games g USING (game_id, team_id)
        WHERE p.game_id LIKE '002%' AND p.seconds > 0 AND g.game_date >= ? AND g.game_date <= ?""",
                     [lo, day - dt.timedelta(days=2)]).fetchdf()
    dk = con.execute("""SELECT player_id, date, dpm FROM darko_history
        WHERE dpm IS NOT NULL AND date >= ? AND date <= ? ORDER BY date""",
                     [lo - dt.timedelta(days=1100), day - dt.timedelta(days=2)]).fetchdf()
    pg["game_date"] = pd.to_datetime(pg.game_date).astype(NS)
    dk["date"] = pd.to_datetime(dk.date).astype(NS)
    pg["player_id"] = pg.player_id.astype("int64")
    dk["player_id"] = dk.player_id.astype("int64")
    pg["is_home"] = pg.is_home.astype(bool)
    nh = pg.drop_duplicates(["game_id", "team_id"]).groupby("game_id").is_home.agg(["sum", "count"])
    pg = pg[pg.game_id.isin(nh[(nh["sum"] == 1) & (nh["count"] == 2)].index)].copy()   # neutral sites
    pg["share"] = shares(pg)
    return pg, dk


def season_closes(con, season: str, upto: dt.date, snapshots, consensus, name2id: dict) -> dict:
    """{game_id: closing home margin} for `season` games dated `upto` or earlier, from the raw odds
    log (last snapshot before tip with two or more books; the EARLY view's own definition of the
    close). Cached in CLOSES; only days with a game still missing are parsed again."""
    try:
        cache = json.loads(CLOSES.read_text())
    except Exception:  # noqa: BLE001 -- first run
        cache = {}
    games = con.execute("""SELECT h.game_id, h.game_date, h.team_id, a.team_id FROM nba_games h
        JOIN nba_games a USING (game_id) WHERE h.season = ? AND h.game_id LIKE '002%' AND h.is_home
          AND NOT a.is_home AND h.game_date <= ?""", [season, upto]).fetchall()
    stale = upto - dt.timedelta(days=4)            # a close still missing after this stays missing
    miss = [g for g in games if g[0] not in cache]
    if miss:
        days = sorted({str(g[1] + dt.timedelta(days=k)) for g in miss for k in (-1, 0, 1)})
        found = {}                    # a game listed under two tip times: the later quote wins
        for (hn, an, tip), s in snapshots(days).items():
            pre = [x for x in s if x[0] < tip and len(x[2]) >= 2]
            key = (str(tip.astimezone(ZoneInfo("America/New_York")).date()), name2id.get(hn),
                   name2id.get(an))
            if pre and (key not in found or pre[-1][0] > found[key][0]):
                found[key] = (pre[-1][0], consensus(pre[-1][2]))
        for gid, gd, h, a in miss:
            v = found.get((str(gd), h, a))
            if v is not None or gd < stale:
                cache[gid] = None if v is None else v[1]
        CLOSES.write_text(json.dumps(cache))
    return {k: v for k, v in cache.items() if v is not None and k in {g[0] for g in games}}


def first_stage_residuals(con, season: str, day: dt.date, pg: pd.DataFrame, dk: pd.DataFrame,
                          closes: dict, model, P: dict) -> pd.Series:
    """game_id -> close minus what ratings x actual shares, schedule and tank explain. Earlier
    seasons come from the frozen backtest file; this season is computed from the live tables."""
    y = pd.read_csv(Y_HIST, dtype={"game_id": str}).set_index("game_id").y
    cur = pg[(pg.season == season) & pg.game_id.isin(closes)].copy()
    if cur.empty:
        return y
    cur["v"] = cur.share * ratings(cur, dk)
    act = cur.groupby(["game_id", "is_home"]).v.sum().unstack()
    act = act[True] - act[False]
    tm = cur.drop_duplicates(["game_id", "team_id"])
    home = tm[tm.is_home].set_index("game_id").team_id
    away = tm[~tm.is_home].set_index("game_id").team_id
    date = tm.drop_duplicates("game_id").set_index("game_id").game_date
    played = {(int(t), d) for t, d in con.execute("""SELECT team_id, game_date FROM nba_games
        WHERE game_id LIKE '002%' AND season = ?""", [season]).fetchall()}
    f, out = P["first_stage"], {}
    for gid in act.index:
        d = date[gid].date()
        h, a = int(home[gid]), int(away[gid])
        prev = d - dt.timedelta(days=1)
        c = model.margin_components(h, a, None, None, d, (h, prev) in played, (a, prev) in played)
        out[gid] = closes[gid] - (f[0] + f[1] * act[gid] + f[2] * c["sched"] + f[3] * c["tank"])
    return pd.concat([y[~y.index.isin(out)], pd.Series(out, dtype=float)])


def price(con, season: str, day: dt.date, games: list, outs: dict, pieces: dict, model,
          snapshots, consensus, name2id: dict) -> dict:
    """{(home_id, away_id): dict(m, blind_av, mem)} for `games` = [(home_id, away_id)] on `day`.
    `outs[(h, a)]` = {team: {player: chance out}}, `pieces[(h, a)]` = the blind model's pieces."""
    P = params()
    pg, dk = frames(con, day)
    closes = season_closes(con, season, day - dt.timedelta(days=2), snapshots, consensus, name2id)
    y = first_stage_residuals(con, season, day, pg, dk, closes, model, P)
    t = pd.Timestamp(day)
    mem = memory(pg, y, t, P["lam_p"], P["lam_t"], P["half_life"])
    res = {}
    for h, a in games:
        o, c = outs.get((h, a), {}), pieces.get((h, a))
        x = tonight(pg, dk, mem, t, season, h, a, o.get(h, {}), o.get(a, {}))
        m = margin(P, c["ff"], c["sched"], c["tank"], x) if c is not None else None
        if m is not None:
            res[(h, a)] = dict(m=m, blind_av=x["blind_av"], mem=x["mem_p"] + x["mem_t"],
                               n_closes=len(closes))
    return res
