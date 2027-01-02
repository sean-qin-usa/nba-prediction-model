#!/usr/bin/env python3
"""LEARNED PIECE (D318/D319; EARLY view prereg amendment 9). Logged only.

One more piece for the line-up stack: a ridge plus boosted trees on market-blind team and roster
columns (season-to-date record, margin, pace and four-factor rates for and against, last season's
margin, rest; on the expected line-up the rating sum and its offence, defence and box-score parts,
the top players, age, concentration, value expected out, rookies' share), fitted to what the
linear pieces leave of

  dist      EARLIER seasons' closing lines   (no price of this season, and no price as an input)
  dist_res  earlier seasons' results         (the fully market-blind control)

and antisymmetrised (home and away swapped, half the difference). Every result, box score and
rating this module reads is dated two days or more before the game; availability and the schedule
are tonight's. The blind model's own pieces (four factors, schedule, tank, other) are passed in
by the view from its current fit, which reads every game before the game's date: for a game first
priced on game day they can hold the night before, exactly as the booked arm's margin does. The
ratings are point-in-time only while darko_history keeps each day's pull as pulled
(`load_darko_live.py --backfill-season` rewrites the season with restated values). The margin is
the frozen line-up stack with the piece added:

  margin = s0 + s . (four factors, schedule, tank, ratings x expected line-up, other, piece)

`dist` was taught by market prices, so that margin is NOT the market-blind model; neither margin
books a bet. Constants and fitted learners are frozen in data/learned_params.json and
data/learned_models.pkl (scripts/d319/freeze_learned.py), fitted on seasons through 2025-26.

`team_features` is the whole feature method and takes plain frames, so the parity check
(scripts/d319/parity_learned.py) runs the code the live view runs against the backtest's file.
"""
from __future__ import annotations

import datetime as dt
import json
import pickle
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
PARAMS = ROOT / "data" / "learned_params.json"
MODELS = ROOT / "data" / "learned_models.pkl"
NS = "datetime64[ns]"
BOX = ["pts", "fga", "fgm", "fg3a", "fg3m", "fta", "oreb", "dreb", "tov"]
LIN = ["m_ff", "blind_av", "m_sched", "m_tank", "m_other"]          # the first stage
ANTI = ["m_ff", "blind_av", "m_tank", "m_other"]                    # game pieces that flip with the sides
STACK = ["m_ff", "m_sched", "m_tank", "blind_av", "m_other"]        # the line-up stack (D318 harness)
K = 8.0                                                             # pseudo-games of shrinkage
RIDGE, LEAVES, ROUNDS = 100.0, 8, 400                               # chosen on 2009-13 (D318 wildcard)


def params() -> dict:
    return json.loads(PARAMS.read_text())


def models() -> dict:
    with open(MODELS, "rb") as f:
        return pickle.load(f)


# ----------------------------------------------------------------------------------------------
# features: one row per team-game, everything dated two days or more before the game
# ----------------------------------------------------------------------------------------------
def team_features(pg: pd.DataFrame, dk: pd.DataFrame, po: pd.DataFrame,
                  cg0: pd.Series | None = None, first_season: str | None = None) -> pd.DataFrame:
    """`pg`: player-game rows (game_id, player_id, team_id, seconds > 0, the BOX columns,
    game_date, is_home, season), games to be priced included as rows with no box score.
    `dk`: ratings (player_id, date, dpm, o_dpm, d_dpm, box_dpm, age), sorted by date.
    `po`: chance out (game_date, player_id, p_out). `cg0`: career games played before `pg` starts.
    Returns the team-game features, keyed by game_id and team_id."""
    nh = pg.drop_duplicates(["game_id", "team_id"]).groupby("game_id").is_home.agg(["sum", "count"])
    pg = pg[pg.game_id.isin(nh[(nh["sum"] == 1) & (nh["count"] == 2)].index)].copy()
    # career games dated two days or more before (count of earlier games, strict on t-1)
    pg = pg.sort_values(["player_id", "game_date"]).reset_index(drop=True)
    pg["cg"] = pg.groupby("player_id").cumcount()
    if cg0 is not None:
        pg["cg"] = pg.cg + pg.player_id.map(cg0).fillna(0).astype(int)
    prev_date = pg.groupby("player_id").game_date.shift(1)
    pg["cg"] = pg.cg - ((pg.game_date - prev_date).dt.days == 1).astype(int)   # yesterday's game is not known
    if first_season is not None:
        pg = pg[pg.season >= first_season].reset_index(drop=True)

    # ---------- team-game box and season-to-date results, dated t-2 or earlier ----------
    B = BOX
    tb = pg.groupby(["game_id", "team_id", "game_date", "season", "is_home"], as_index=False)[B].sum()
    opp = tb[["game_id", "team_id"] + B].rename(columns={k: "o_" + k for k in B}).rename(columns={"team_id": "opp_id"})
    tb = tb.merge(opp, on="game_id")
    tb = tb[tb.team_id != tb.opp_id].sort_values(["team_id", "game_date"]).reset_index(drop=True)
    tb["margin"] = tb.pts - tb.o_pts
    tb["win"] = (tb.margin > 0).astype(float)
    tb["m2"] = tb.margin ** 2
    tb["poss"] = 0.5 * ((tb.fga + 0.44 * tb.fta - tb.oreb + tb.tov) + (tb.o_fga + 0.44 * tb.o_fta - tb.o_oreb + tb.o_tov))
    tb["n"] = 1.0
    tb["k"] = tb.groupby("team_id").cumcount()
    tb["ks"] = tb.groupby(["team_id", "season"]).cumcount()
    tb["rest"] = (tb.game_date - tb.groupby("team_id").game_date.shift(1)).dt.days
    tb["b2b"] = (tb.rest == 1).astype(int)
    tb.loc[tb.ks == 0, "rest"] = 7
    tb["rest"] = tb.rest.clip(upper=7)
    S = ["n", "margin", "win", "m2", "poss"] + B + ["o_" + k for k in B if k != "pts"]
    cum = tb.groupby(["team_id", "season"])[S].cumsum()
    cum.columns = ["c_" + k for k in S]
    cum["team_id"] = tb.team_id
    cum["season"] = tb.season
    cum["kq"] = tb.ks
    tb["kq"] = tb.ks - 1 - tb.b2b                                   # last season game dated t-2 or earlier
    tb = tb.merge(cum, on=["team_id", "season", "kq"], how="left")
    c10 = cum.rename(columns={k: k + "_10" for k in cum.columns if k.startswith("c_")})[
        ["team_id", "season", "kq", "c_n_10", "c_margin_10"]]
    tb["kq10"] = tb.kq - 10
    tb = tb.merge(c10.rename(columns={"kq": "kq10"}), on=["team_id", "season", "kq10"], how="left")
    for k in [x for x in tb.columns if x.startswith("c_")]:
        tb[k] = tb[k].fillna(0.0)
    # league rates of the previous season (pseudo-counts), and the team's own previous-season margin
    lg = tb.groupby("season")[["poss", "fga", "fgm", "fg3a", "fg3m", "fta", "oreb", "dreb", "tov"]].mean()
    seasons = sorted(tb.season.unique())
    prev_s = {s: seasons[i - 1] for i, s in enumerate(seasons) if i > 0}
    L = tb.season.map(prev_s).map(lambda s: s if s in lg.index else np.nan)

    def lgv(col):
        return L.map(lg[col]).to_numpy()

    def ratio(num, den, lnum, lden):
        return (num + K * lnum) / (den + K * lden)

    f = pd.DataFrame({"game_id": tb.game_id, "team_id": tb.team_id, "is_home": tb.is_home,
                      "season": tb.season, "game_date": tb.game_date})
    f["gp"] = tb.c_n
    f["mar"] = tb.c_margin / (tb.c_n + K)
    f["winp"] = (tb.c_win + K / 2) / (tb.c_n + K)
    n10 = tb.c_n - tb.c_n_10
    f["mar10"] = (tb.c_margin - tb.c_margin_10) / (n10 + 3.0)
    f["msd"] = np.sqrt(np.clip((tb.c_m2 + K * 169.0) / (tb.c_n + K) - (tb.c_margin / (tb.c_n + K)) ** 2, 1.0, None))
    f["pace"] = ratio(tb.c_poss, tb.c_n, lgv("poss"), 1.0)
    f["fg3r"] = ratio(tb.c_fg3a, tb.c_fga, lgv("fg3a"), lgv("fga"))
    f["o_fg3r"] = ratio(tb.c_o_fg3a, tb.c_o_fga, lgv("fg3a"), lgv("fga"))
    f["efg"] = ratio(tb.c_fgm + 0.5 * tb.c_fg3m, tb.c_fga, lgv("fgm") + 0.5 * lgv("fg3m"), lgv("fga"))
    f["o_efg"] = ratio(tb.c_o_fgm + 0.5 * tb.c_o_fg3m, tb.c_o_fga, lgv("fgm") + 0.5 * lgv("fg3m"), lgv("fga"))
    f["fg3p"] = ratio(tb.c_fg3m, tb.c_fg3a, lgv("fg3m"), lgv("fg3a"))
    f["o_fg3p"] = ratio(tb.c_o_fg3m, tb.c_o_fg3a, lgv("fg3m"), lgv("fg3a"))
    f["tovr"] = ratio(tb.c_tov, tb.c_poss, lgv("tov"), lgv("poss"))
    f["o_tovr"] = ratio(tb.c_o_tov, tb.c_poss, lgv("tov"), lgv("poss"))
    f["orbr"] = ratio(tb.c_oreb, tb.c_oreb + tb.c_o_dreb, lgv("oreb"), lgv("oreb") + lgv("dreb"))
    f["o_orbr"] = ratio(tb.c_o_oreb, tb.c_o_oreb + tb.c_dreb, lgv("oreb"), lgv("oreb") + lgv("dreb"))
    f["ftr"] = ratio(tb.c_fta, tb.c_fga, lgv("fta"), lgv("fga"))
    f["o_ftr"] = ratio(tb.c_o_fta, tb.c_o_fga, lgv("fta"), lgv("fga"))
    pm = tb.groupby(["team_id", "season"]).margin.mean().rename("mar_prev").reset_index()
    pm["season"] = pm.season.map({v: k for k, v in prev_s.items()})
    f = f.merge(pm.dropna(subset=["season"]), on=["team_id", "season"], how="left")
    f["mar_prev"] = f.mar_prev.fillna(0.0)
    f["rest"] = tb.rest.to_numpy()
    f["b2b"] = tb.b2b.to_numpy()
    f["sday"] = (f.game_date - f.groupby("season").game_date.transform("min")).dt.days

    # ---------- roster features on the expected line-up (as scripts/d316/market_players.py) ----------
    def asof(frame, cols, defaults):
        x = frame[["player_id", "game_date"]].copy()
        x["t"] = (x.game_date - pd.Timedelta(days=1)).astype(NS)
        x = x.reset_index().sort_values("t")
        m = pd.merge_asof(x, dk.rename(columns={"date": "t"}), on="t", by="player_id",
                          allow_exact_matches=False).set_index("index").reindex(frame.index)
        out = {k: m[k].fillna(v).to_numpy() for k, v in zip(cols, defaults)}
        out["norate"] = m.dpm.isna().to_numpy().astype(float)
        return out

    tg = tb[["game_id", "team_id", "game_date", "season", "is_home", "k", "b2b"]]
    pk = pg.merge(tg[["game_id", "team_id", "k"]], on=["game_id", "team_id"])[
        ["team_id", "player_id", "seconds", "k", "season"]]
    rows = []
    for lag in (1, 2, 3):
        m = tg.copy()
        m["ks"] = m.k - lag - m.b2b
        rows.append(m.merge(pk.rename(columns={"k": "ks", "season": "season_p"}), on=["team_id", "ks"]))
    prev = pd.concat(rows)
    prev = prev[prev.season_p == prev.season]
    nv = prev.groupby(["game_id", "team_id", "player_id", "game_date", "season", "is_home"],
                      as_index=False).seconds.sum()
    nv = nv.merge(po, on=["game_date", "player_id"], how="left")
    nv["p_out"] = nv.p_out.fillna(0.0).clip(0, 1)
    for k, v in asof(nv, ["dpm", "o_dpm", "d_dpm", "box_dpm", "age"], [-2.0, -1.0, -1.0, -2.0, 26.0]).items():
        nv[k] = v
    # career games known two days before: last value strictly before t-1
    cgt = pg[["player_id", "game_date", "cg"]].sort_values("game_date").rename(columns={"game_date": "t"})
    cgt["cg"] = cgt.cg + 1.0                                        # games played through that date
    x = nv[["player_id", "game_date"]].copy()
    x["t"] = (x.game_date - pd.Timedelta(days=1)).astype(NS)
    x = x.reset_index().sort_values("t")
    nv["cg"] = pd.merge_asof(x, cgt, on="t", by="player_id", allow_exact_matches=False).set_index(
        "index").cg.reindex(nv.index).fillna(0.0).to_numpy()
    key = ["game_id", "team_id"]
    nv["s0"] = 5.0 * nv.seconds / nv.groupby(key).seconds.transform("sum")
    nv["e"] = nv.seconds * (1 - nv.p_out)
    tot = nv.groupby(key).e.transform("sum")
    nv = nv[tot > 0].copy()
    nv["share"] = 5.0 * nv.e / tot[tot > 0]
    nv["c"] = nv.share * nv.dpm
    g = nv.groupby(key)
    by = [nv.game_id, nv.team_id]
    r = pd.DataFrame({
        "rs": g.c.sum(), "os": (nv.share * nv.o_dpm).groupby(by).sum(),
        "ds": (nv.share * nv.d_dpm).groupby(by).sum(), "boxs": (nv.share * nv.box_dpm).groupby(by).sum(),
        "age": (nv.share * nv.age).groupby(by).sum() / 5.0, "top1c": g.c.max(),
        "neg": (nv.share * nv.dpm.clip(upper=0)).groupby(by).sum(),
        "hhi": ((nv.share / 5.0) ** 2).groupby(by).sum(),
        "lost_sh": (nv.p_out * nv.s0).groupby(by).sum(),
        "lost_val": (nv.p_out * nv.s0 * nv.dpm).groupby(by).sum(),
        "rook": (nv.share * (nv.cg < 41)).groupby(by).sum() / 5.0,
        "norate": (nv.share * nv.norate).groupby(by).sum() / 5.0})
    r["top3c"] = nv.sort_values("c", ascending=False).groupby(key).c.apply(lambda v: v.iloc[:3].sum())
    r["best"] = nv[nv.share >= 0.5].groupby(key).dpm.max()
    r["best"] = r.best.fillna(r.top1c)
    return f.merge(r.reset_index(), on=key, how="left")


def feature_names(f: pd.DataFrame) -> list:
    return [k for k in f.columns if k not in ("game_id", "team_id", "is_home", "season", "game_date", "sday")]


# ----------------------------------------------------------------------------------------------
# the learner: ridge on the antisymmetric columns, then trees on what it leaves
# ----------------------------------------------------------------------------------------------
def columns(T: list) -> list:
    return ["h_" + k for k in T] + ["a_" + k for k in T] + ["d_" + k for k in T] + ANTI + ["sday"]


def design(d: pd.DataFrame, T: list) -> tuple[np.ndarray, np.ndarray]:
    """(X, X with the sides swapped) for game rows holding h_*, a_*, the ANTI pieces and sday."""
    x = pd.DataFrame({**{"h_" + k: d["h_" + k] for k in T}, **{"a_" + k: d["a_" + k] for k in T},
                      **{"d_" + k: d["h_" + k] - d["a_" + k] for k in T},
                      **{k: d[k] for k in ANTI}, "sday": d["sday"]})
    y = pd.DataFrame({**{"h_" + k: d["a_" + k] for k in T}, **{"a_" + k: d["h_" + k] for k in T},
                      **{"d_" + k: d["a_" + k] - d["h_" + k] for k in T},
                      **{k: -d[k] for k in ANTI}, "sday": d["sday"]})
    C = columns(T)
    return x[C].to_numpy(float), y[C].to_numpy(float)


def fit_learner(X: np.ndarray, Xs: np.ndarray, y: np.ndarray, T: list) -> dict:
    """Ridge (RIDGE) on the standardised antisymmetric columns, then gradient-boosted trees on what
    the ridge leaves; both orientations of every game."""
    from sklearn.ensemble import HistGradientBoostingRegressor
    C = columns(T)
    ix = [i for i, k in enumerate(C) if k.startswith("d_") or k in ANTI]
    XX, yy = np.vstack([X, Xs]), np.r_[y, -y]
    Z = XX[:, ix]
    sd = Z.std(0) + 1e-9
    Z = Z / sd
    b = np.linalg.solve(Z.T @ Z + RIDGE * np.eye(Z.shape[1]), Z.T @ yy)
    g = HistGradientBoostingRegressor(max_leaf_nodes=LEAVES, max_iter=ROUNDS, learning_rate=0.03,
                                      min_samples_leaf=60, l2_regularization=1.0, random_state=0)
    g.fit(XX, yy - Z @ b)
    return dict(ix=ix, sd=sd, b=b, gbm=g)


def predict(m: dict, X: np.ndarray, Xs: np.ndarray) -> np.ndarray:
    """The antisymmetrised piece: half of f(x) minus f(x with the sides swapped)."""
    def f(A):
        return (A[:, m["ix"]] / m["sd"]) @ m["b"] + m["gbm"].predict(A)
    return 0.5 * (f(X) - f(Xs))


def first_stage(d: pd.DataFrame, y: np.ndarray) -> np.ndarray:
    """Least-squares weights of y on 1 + LIN."""
    A = np.column_stack([np.ones(len(d)), d[LIN].to_numpy(float)])
    return np.linalg.lstsq(A, y, rcond=None)[0]


# ----------------------------------------------------------------------------------------------
# live wiring
# ----------------------------------------------------------------------------------------------
def _prev_season(season: str) -> str:
    y = int(season[:4]) - 1
    return f"{y}-{(y + 1) % 100:02d}"


def frames(con, season: str, day: dt.date, fill_box: bool = True) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series]:
    """(player-game rows of this season and the last dated day-2 or earlier, ratings dated day-2 or
    earlier, career games before that). `fill_box=False` is the backtest's own treatment of an
    empty box-score rating (the parity check uses it)."""
    first = _prev_season(season)
    valid = """(SELECT game_id FROM nba_games WHERE game_id LIKE '002%' GROUP BY 1
                HAVING sum(CASE WHEN is_home THEN 1 ELSE 0 END) = 1 AND count(*) = 2)"""
    pg = con.execute(f"""SELECT p.game_id, p.player_id, p.team_id, p.seconds, p.fga, p.fgm, p.fg3a,
            p.fg3m, p.fta, p.oreb, p.dreb, p.tov, p.pts, g.game_date, g.is_home, g.season
        FROM player_game_stats p JOIN nba_games g USING (game_id, team_id)
        WHERE p.game_id LIKE '002%' AND p.seconds > 0 AND g.season >= ? AND g.game_date <= ?""",
                     [first, day - dt.timedelta(days=2)]).fetchdf()
    cg0 = con.execute(f"""SELECT p.player_id, count(*) n FROM player_game_stats p
        JOIN nba_games g USING (game_id, team_id)
        WHERE p.game_id LIKE '002%' AND p.seconds > 0 AND g.season >= '2000-01' AND g.season < ?
          AND p.game_id IN {valid} GROUP BY 1""", [first]).fetchdf()
    dk = con.execute("""SELECT player_id, date, dpm, o_dpm, d_dpm, box_dpm, age FROM darko_history
        WHERE dpm IS NOT NULL AND date >= '2005-06-01' AND date <= ? ORDER BY date""",
                     [day - dt.timedelta(days=2)]).fetchdf()
    pg["game_date"] = pd.to_datetime(pg.game_date).astype(NS)
    dk["date"] = pd.to_datetime(dk.date).astype(NS)
    pg["player_id"] = pg.player_id.astype("int64")
    dk["player_id"] = dk.player_id.astype("int64")
    pg["is_home"] = pg.is_home.astype(bool)
    # the live pulls leave the box-score rating empty on some rows (2% in 2026; 0.01% in the
    # history the learner was fitted on): carry the player's last one forward
    if fill_box:
        dk["box_dpm"] = dk.groupby("player_id").box_dpm.ffill()
    return pg, dk, cg0.set_index(cg0.player_id.astype("int64")).n


def with_tonight(pg: pd.DataFrame, season: str, day: dt.date, games: list, played_prev: set) -> pd.DataFrame:
    """`pg` plus one empty row per side for each game to be priced, and one for the game a side
    plays the day before (so rest and the two-day rule see the schedule, not last night's result)."""
    t, y = pd.Timestamp(day), pd.Timestamp(day) - pd.Timedelta(days=1)
    pg = pg[pg.game_date < y]
    zero = {k: 0 for k in BOX}
    rows = []
    for h, a in games:
        for team, home in ((h, True), (a, False)):
            rows.append(dict(game_id=f"LIVE{h}_{a}", player_id=-int(team), team_id=int(team), seconds=1,
                             game_date=t, is_home=home, season=season, **zero))
    for team in sorted({int(x) for g in games for x in g} & {int(x) for x in played_prev if x is not None}):
        for tid, home in ((team, True), (-team, False)):
            rows.append(dict(game_id=f"PREV{team}", player_id=-abs(tid) - (0 if home else 10 ** 9),
                             team_id=tid, seconds=1, game_date=y, is_home=home, season=season, **zero))
    add = pd.DataFrame(rows)
    add["game_date"] = add.game_date.astype(NS)
    out = pd.concat([pg, add[pg.columns]], ignore_index=True)
    out["is_home"] = out.is_home.astype(bool)
    out["player_id"] = out.player_id.astype("int64")
    return out


def game_rows(f: pd.DataFrame, T: list, games: list, pieces: dict) -> pd.DataFrame:
    """One row per game to be priced: h_*, a_*, sday and the blind model's pieces."""
    rows = []
    for h, a in games:
        c = pieces.get((h, a))
        g = f[f.game_id == f"LIVE{h}_{a}"]
        hm, aw = g[g.team_id == h], g[g.team_id == a]
        if c is None or len(hm) != 1 or len(aw) != 1:
            continue
        hm, aw = hm.iloc[0], aw.iloc[0]
        row = {"home": h, "away": a, "sday": float(hm.sday), "m_ff": float(c["ff"]),
               "m_sched": float(c["sched"]), "m_tank": float(c["tank"]),
               "m_other": float(c["late"] + c.get("absence", 0.0)),
               "blind_av": float(hm.rs - aw.rs)}
        row.update({"h_" + k: float(hm[k]) for k in T})
        row.update({"a_" + k: float(aw[k]) for k in T})
        rows.append(row)
    return pd.DataFrame(rows)


def margins(P: dict, M: dict, d: pd.DataFrame) -> pd.DataFrame:
    """dist, res and the three margins (line-up stack alone, with dist, with dist_res) per row."""
    X, Xs = design(d, P["features"])
    out = d[["home", "away"]].copy()
    out["dist"] = predict(M["dist"], X, Xs)
    out["res"] = predict(M["dist_res"], X, Xs)
    s = d[STACK].to_numpy(float)
    for col, key, piece in (("base", "stack_base", None), ("m", "stack_dist", "dist"), ("m_res", "stack_res", "res")):
        w = np.asarray(P[key], float)
        out[col] = w[0] + s @ w[1:6] + (w[6] * out[piece].to_numpy() if piece else 0.0)
    return out


def price(con, season: str, day: dt.date, games: list, outs: dict, pieces: dict, played_prev: set) -> dict:
    """{(home_id, away_id): dict(dist, res, base, m, m_res)} for `games` = [(home_id, away_id)] on
    `day`. `outs[(h, a)]` = {team: {player: chance out}}; `pieces[(h, a)]` = the blind model's pieces."""
    P, M = params(), models()
    pg, dk, cg0 = frames(con, season, day)
    po = pd.DataFrame([dict(game_date=pd.Timestamp(day), player_id=int(p), p_out=float(v))
                       for g in games for tm in outs.get(g, {}).values() for p, v in (tm or {}).items()],
                      columns=["game_date", "player_id", "p_out"])
    po["game_date"] = po.game_date.astype(NS)
    po["player_id"] = po.player_id.astype("int64")
    po = po.groupby(["game_date", "player_id"], as_index=False).p_out.max()
    f = team_features(with_tonight(pg, season, day, games, played_prev), dk, po, cg0)
    d = game_rows(f, P["features"], games, pieces)
    if d.empty:
        return {}
    ok = d[LIN + ["h_rs", "a_rs"]].notna().all(axis=1) & np.isfinite(design(d, P["features"])[0][:, M["dist"]["ix"]]).all(axis=1)
    d = d[ok.to_numpy()].reset_index(drop=True)
    if d.empty:
        return {}
    r = margins(P, M, d)
    r = r[np.isfinite(r[["dist", "res", "base", "m", "m_res"]].to_numpy(float)).all(axis=1)]
    return {(int(x.home), int(x.away)): dict(dist=float(x.dist), res=float(x.res), base=float(x.base),
                                             m=float(x.m), m_res=float(x.m_res)) for x in r.itertuples()}
