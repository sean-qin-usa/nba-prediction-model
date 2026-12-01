"""Totals offset (D266): a correction to the OPENING total.

    predicted (final total - opener) = intercept + coefs . features

Every feature is public when the total opens and uses only games played before that
day. There is no player model here. What it reads is how the market has been pricing
these two teams and the league lately, against the number it has just posted.

    e_model        where trailing RESULTS put this total, minus the opener
    z_mkt          where trailing CLOSING totals put it, minus the opener
    lg_bias        league-wide mean (final - close) over the last 30 days
    n_b2b          how many of the two teams played yesterday
    rest_sum       days of rest, both teams, each capped at 7
    last_over      (final - close) of each team's previous game, summed
    over5          each team's mean (final - close) over its last 5 games, summed
    abs_spread     size of the opening spread
    d_total_level  opener minus the season's average opener so far

GATE (D266, pre-declared, walk-forward 2012-26, each season fitted on earlier ones):
over/under at the opener on |prediction| >= 2 points covered 55.7% +- 1.0 on 2,477 bets,
above the 52.4% break-even in 12 of 14 seasons; squared error beat the opener in 13 of 14.
One code path serves the backtest, the season replay and the live view.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

FEATURES = ["e_model", "z_mkt", "lg_bias", "n_b2b", "rest_sum", "last_over", "over5",
            "abs_spread", "d_total_level"]
HALF_LIFE_DAYS = 30.0
TEAM_RIDGE = 3.0
MIN_PAST_GAMES = 30
LG_WINDOW_DAYS = 30
LG_MIN_GAMES = 40
SEASON_HALF_LIFE = 4.0
RIDGE = 400.0
COEF_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "totals_offset_coefs.json"
#: D278 refit arm: the same model fitted on the repaired 2024-25 openers. Read beside the
#: frozen fit by the paper view; it never replaces it.
REFIT_COEF_PATH = COEF_PATH.with_name("totals_offset_coefs_refit.json")


def _trailing(d: pd.DataFrame, target: str) -> np.ndarray:
    """Per-game value of `target` implied by opponent-adjusted team effects fitted on
    strictly earlier games of the same season. NaN until MIN_PAST_GAMES exist."""
    teams = sorted(set(d.home) | set(d.away))
    ix = {t: i for i, t in enumerate(teams)}
    n = len(teams)
    h, a = d.home.map(ix).to_numpy(), d.away.map(ix).to_numpy()
    y = d[target].to_numpy(float)
    days = (d.game_date - d.game_date.min()).dt.days.to_numpy(float)
    known = ~np.isnan(y)
    out = np.full(len(d), np.nan)
    for day in np.unique(days):
        past = (days < day) & known
        if past.sum() < MIN_PAST_GAMES:
            continue
        cur = days == day
        w = 0.5 ** ((day - days[past]) / HALF_LIFE_DAYS)
        X = np.zeros((past.sum(), n + 1))
        r = np.arange(past.sum())
        X[r, h[past]] += 1
        X[r, a[past]] += 1
        X[:, n] = 1
        pen = np.eye(n + 1) * TEAM_RIDGE
        pen[n, n] = 1e-6
        mu = np.average(y[past], weights=w)
        b = np.linalg.solve(X.T @ (X * w[:, None]) + pen, X.T @ (w * (y[past] - mu)))
        out[cur] = mu + b[h[cur]] + b[a[cur]] + b[n]
    return out



# D295: the EVENING-BEFORE variant. The opener posts the evening before, while that night's games are still
# being played, so a price taken then cannot know their results, closing totals or openers. `add_features`
# switches to this variant when called with lag_night=True or when TOTALS_LAG_NIGHT=1 is set (the backtests
# set it). The live view never sets it: it gets the same effect from what is in the database when it scans.
def _trailing_lagged(d, target):
    teams = sorted(set(d.home) | set(d.away)); ix = {t: i for i, t in enumerate(teams)}; n = len(teams)
    h, a = d.home.map(ix).to_numpy(), d.away.map(ix).to_numpy(); y = d[target].to_numpy(float)
    days = (d.game_date - d.game_date.min()).dt.days.to_numpy(float); known = ~np.isnan(y); out = np.full(len(d), np.nan)
    for day in np.unique(days):
        past = (days < day - 1) & known
        if past.sum() < MIN_PAST_GAMES: continue
        cur = days == day; w = 0.5 ** ((day - days[past]) / HALF_LIFE_DAYS); X = np.zeros((past.sum(), n + 1)); r = np.arange(past.sum())
        X[r, h[past]] += 1; X[r, a[past]] += 1; X[:, n] = 1; pen = np.eye(n + 1) * TEAM_RIDGE; pen[n, n] = 1e-6; mu = np.average(y[past], weights=w)
        b = np.linalg.solve(X.T @ (X * w[:, None]) + pen, X.T @ (w * (y[past] - mu))); out[cur] = mu + b[h[cur]] + b[a[cur]] + b[n]
    return out

def _add_features_lagged(games, team_games):
    f = games.copy(); f["game_date"] = pd.to_datetime(f.game_date); f = f.sort_values(["game_date", "game_id"]).reset_index(drop=True); f["over_close"] = f.total - f.close_total; parts = []
    for _s, d in f.groupby("season", sort=False):
        d = d.copy(); d["t_model"] = _trailing_lagged(d, "total"); d["t_mkt"] = _trailing_lagged(d, "close_total")
        days = (d.game_date - d.game_date.min()).dt.days.to_numpy(float); oc = d.over_close.to_numpy(); lb = np.zeros(len(d)); op = d.open_total.to_numpy(float); lvl = np.zeros(len(d))
        for day in np.unique(days):
            past = (days < day - 1) & (days >= day - LG_WINDOW_DAYS) & ~np.isnan(oc)
            if past.sum() >= LG_MIN_GAMES: lb[days == day] = oc[past].mean()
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


def add_features(games: pd.DataFrame, team_games: pd.DataFrame, lag_night: bool | None = None) -> pd.DataFrame:
    """`games`: one row per game with season, game_id, game_date, home, away, open_total,
    open_margin, and for games already played close_total and total (NaN otherwise).
    `team_games`: one row per (game_id, team) with season and game_date, covering every
    game in `games`; it supplies rest and each team's previous games."""
    if lag_night is None:
        lag_night = os.environ.get("TOTALS_LAG_NIGHT", "0") == "1"
    if lag_night:
        return _add_features_lagged(games, team_games)
    f = games.copy()
    f["game_date"] = pd.to_datetime(f.game_date)
    f = f.sort_values(["game_date", "game_id"]).reset_index(drop=True)
    f["over_close"] = f.total - f.close_total
    parts = []
    for _s, d in f.groupby("season", sort=False):
        d = d.copy()
        d["t_model"] = _trailing(d, "total")
        d["t_mkt"] = _trailing(d, "close_total")
        days = (d.game_date - d.game_date.min()).dt.days.to_numpy(float)
        oc = d.over_close.to_numpy()
        lb = np.zeros(len(d))
        for day in np.unique(days):
            past = (days < day) & (days >= day - LG_WINDOW_DAYS) & ~np.isnan(oc)
            if past.sum() >= LG_MIN_GAMES:
                lb[days == day] = oc[past].mean()
        d["lg_bias"] = lb
        # the season's average opener so far, from earlier days only
        daily = d.groupby("game_date").open_total.agg(["sum", "count"]).sort_index()
        prior = (daily["sum"].cumsum().shift(1) / daily["count"].cumsum().shift(1))
        d["d_total_level"] = (d.open_total - d.game_date.map(prior)).fillna(0.0)
        parts.append(d)
    f = pd.concat(parts)
    f["e_model"] = (f.t_model - f.open_total).fillna(0.0)
    f["z_mkt"] = (f.t_mkt - f.open_total).fillna(0.0)
    t = team_games.drop_duplicates(["game_id", "team"]).copy()
    t["game_date"] = pd.to_datetime(t.game_date)
    t = t.sort_values(["team", "game_date"])
    grp = t.groupby(["team", "season"])
    t["rest"] = (t.game_date - grp.game_date.shift(1)).dt.days.clip(upper=7).fillna(7)
    t["b2b"] = (t.rest == 1).astype(float)
    t = t.merge(f[["game_id", "over_close"]], on="game_id", how="left")
    grp = t.groupby(["team", "season"])
    t["last_over"] = grp.over_close.shift(1).fillna(0.0).clip(-40, 40)
    t["over5"] = grp.over_close.transform(
        lambda s: s.shift(1).rolling(5, min_periods=2).mean()).fillna(0.0)
    agg = t.groupby("game_id").agg(n_b2b=("b2b", "sum"), rest_sum=("rest", "sum"),
                                   last_over=("last_over", "sum"),
                                   over5=("over5", "sum")).reset_index()
    f = f.merge(agg, on="game_id", how="left")
    f["abs_spread"] = f.open_margin.abs()
    f["res"] = f.total - f.open_total
    f["move"] = f.close_total - f.open_total
    return f


def fit(train: pd.DataFrame, season_order: list[str], as_of_index: int) -> dict:
    """Weighted, standardized ridge on (final total - opener). `as_of_index` is the
    position in `season_order` of the season being predicted."""
    pos = {s: k for k, s in enumerate(season_order)}
    age = as_of_index - 1 - train.season.map(pos).to_numpy()
    w = 0.5 ** (age / SEASON_HALF_LIFE)
    X = train[FEATURES].to_numpy(float)
    mu = (w[:, None] * X).sum(0) / w.sum()
    sd = np.sqrt((w[:, None] * (X - mu) ** 2).sum(0) / w.sum())
    sd[sd == 0] = 1.0
    Z = np.column_stack([np.ones(len(X)), (X - mu) / sd])
    pen = RIDGE * np.eye(Z.shape[1])
    pen[0, 0] = 0.0
    b = np.linalg.solve(Z.T @ (Z * w[:, None]) + pen, Z.T @ (w * train.res.to_numpy(float)))
    return dict(features=FEATURES, mu=mu.tolist(), sd=sd.tolist(), beta=b[1:].tolist(),
                intercept=float(b[0]), n=int(len(train)))


def predict(coefs: dict, f: pd.DataFrame) -> np.ndarray:
    X = f[coefs["features"]].to_numpy(float)
    z = (X - np.asarray(coefs["mu"])) / np.asarray(coefs["sd"])
    return coefs["intercept"] + z @ np.asarray(coefs["beta"])


def coefficients() -> dict:
    """The frozen production fit (scripts/d266/totals_gate.py --freeze)."""
    return json.load(open(COEF_PATH))


def coefficients_refit() -> dict | None:
    """The D278 refit (scripts/d278/fit_refit_coefs.py), or None if it has not been written."""
    return json.load(open(REFIT_COEF_PATH)) if REFIT_COEF_PATH.exists() else None
