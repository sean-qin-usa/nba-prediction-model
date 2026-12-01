"""Who is expected to play tonight — the live availability feed (D263).

Live and the backtests had drifted apart here. Backtests pass the composition leg
soft probabilities restricted to the 12-day roster window; live passed a hard set
that also held every player whose last box row was for another team, retired
players included. `absence.term` counts a hard set with len(), so those ghosts
moved the margin on every game.

Two views, matching what is knowable when each one prices:
  open  as-of-open P(out) from the last report BEFORE game day (D201 features and
        coefficients). Today's reports are not used.
  post  the team's latest report published by `as_of` speaks for tonight: Out is
        1.0, other statuses take their measured no-play rate, an unlisted player
        is available. A team with no report yet falls back to the open view.

KNOWN GAP, inherited from the D201 artifact: it only holds a row for a player who
is listed on a report FOR that game date, so its membership carries same-day
information the open view cannot have. Live therefore uses a carry-forward window
as its candidate set, which can include a player the artifact would have omitted.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import unicodedata
from pathlib import Path

import numpy as np

_ROOT = Path(__file__).resolve().parent.parent
COEF_PATH = _ROOT / "data" / "p_out_coefs_2026-27.json"

STATUSES = ["Out", "Doubtful", "Questionable", "Probable", "Available"]
ROSTER_DAYS = 12          # = composition.ROSTER_DAYS
CARRY_DAYS = 7            # a listing older than this no longer implies doubt
STAR_P = 0.5              # open view: P(out) that counts as out for star-out

_COEF: dict | None = None


def coefficients() -> dict:
    """Frozen for the season: fitted on prior seasons only, never refit mid-season."""
    global _COEF
    if _COEF is None:
        _COEF = json.load(open(COEF_PATH))
    return _COEF


def norm_name(name) -> str:
    """Lowercase, accent-free, no periods or apostrophes. The PDFs write
    'Doncic, Luka' while nba_players writes 'Dončić'."""
    s = unicodedata.normalize("NFKD", str(name))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", re.sub(r"[.']", "", s)).strip().lower()


def report_name(player) -> str:
    """'Last, First' -> normalized 'first last'."""
    parts = str(player).split(",")
    return norm_name(f"{parts[1]} {parts[0]}") if len(parts) > 1 else norm_name(player)


def name_map(con) -> dict:
    """{normalized name: player_id}. DARKO names fill the rookies that the static
    nba_players list has not picked up yet."""
    out = {}
    for pid, n in con.execute(
            "SELECT player_id, first_name||' '||last_name FROM nba_players").fetchall():
        out[norm_name(n)] = int(pid)
    for pid, n in con.execute("""SELECT DISTINCT nba_player_id, player_name
                                 FROM darko_dpm WHERE player_name IS NOT NULL""").fetchall():
        out.setdefault(norm_name(n), int(pid))
    return out


def latest_reports(con, day: dt.date, as_of=None, names: dict | None = None):
    """Each team's most recent same-day report published by `as_of`.
    Returns ({team_id: {player_id: (status, reason)}}, freshest report_ts)."""
    from .teams import team_id_for
    as_of = as_of or dt.datetime.now(dt.timezone.utc)
    rows = con.execute("""SELECT team, player_name, status, reason, report_ts
        FROM injury_reports WHERE game_date = ? AND report_ts <= ?""",
                       [day, as_of]).fetchall()
    names = names if names is not None else name_map(con)
    newest: dict = {}
    for team, _p, _s, _r, ts in rows:
        newest[team] = max(ts, newest.get(team, ts))
    out: dict = {}
    for team, player, status, reason, ts in rows:
        tid = team_id_for(team)
        if tid is None or ts != newest[team]:
            continue
        team_rows = out.setdefault(tid, {})
        pid = names.get(report_name(player))
        if pid is not None and status in STATUSES:
            team_rows[pid] = (status, reason)
    return out, (max(newest.values()) if newest else None)


def team_rest(con, day: dt.date) -> dict:
    """{team_abbrev: days since the previous regular-season game, capped at 7}."""
    rows = con.execute("""SELECT team_abbrev, max(game_date) FROM nba_games
        WHERE game_id LIKE '002%' AND game_date < ? GROUP BY 1""", [day]).fetchall()
    return {t: min((day - d).days, 7) for t, d in rows}


def rest_diffs(con, day: dt.date, games) -> dict:
    """{game_id: home rest minus away rest}, the offset layer's rest feature
    (D225's definition). Live used to pass 0 here while the fit did not."""
    rows = con.execute("""SELECT team_id, max(game_date) FROM nba_games
        WHERE game_id LIKE '002%' AND game_date < ? GROUP BY 1""", [day]).fetchall()
    last = {int(t): d for t, d in rows}

    def rest(t):
        return min((day - last[t]).days, 7) if t in last else 7
    return {g: rest(int(h)) - rest(int(a)) for g, h, a in games}


def soft_prior(con, day: dt.date, names: dict | None = None) -> dict:
    """{team_abbrev: {player_id: P(out)}} from reports published before `day`,
    using the D201 feature construction and the frozen coefficients."""
    import pandas as pd
    from . import teams as T
    r = pd.DataFrame(con.execute("""SELECT report_date, game_date, team, player, status
        FROM injury_reports_pit WHERE report_date < ?
        ORDER BY report_date""", [day]).fetchall(),
                     columns=["rd", "gd", "team", "player", "status"])
    if r.empty:
        return {}
    amap, _ = T.resolve_map(sorted(r["team"].unique()))
    r["team"] = r["team"].map(amap)
    names = names if names is not None else name_map(con)
    r["pid"] = r["player"].map(report_name).map(names)
    r = r.dropna(subset=["team", "pid"])
    r["pid"] = r["pid"].astype(int)
    r["rd"] = pd.to_datetime(r["rd"]).dt.date
    # A candidate is still listed as of his team's last game. Someone who dropped off
    # the report for that game has been cleared, however recent his listing was.
    cut = day - dt.timedelta(days=CARRY_DAYS)
    last_game = dict(con.execute("""SELECT team_abbrev, max(game_date) FROM nba_games
        WHERE game_id LIKE '002%' AND game_date < ? GROUP BY 1""", [day]).fetchall())
    newest = r.groupby(["team", "pid"], as_index=False)["rd"].max()
    newest = newest[[d >= cut and d >= last_game.get(t, cut)
                     for t, d in zip(newest["team"], newest["rd"])]]
    r = r.merge(newest[["team", "pid"]], on=["team", "pid"])
    rest = team_rest(con, day)
    w = np.asarray(coefficients()["w"], float)
    out: dict = {}
    for (team, pid), g in r.groupby(["team", "pid"], sort=False):
        seq = g["status"].tolist()
        so = sq = 0
        for s in reversed(seq):
            if s != "Out":
                break
            so += 1
        for s in reversed(seq):
            if s not in ("Questionable", "Doubtful"):
                break
            sq += 1
        x = [float(seq[-1] == s) for s in STATUSES] + [
            (day - g["rd"].iloc[-1]).days, so, sq, rest.get(team, 7)]
        z = float(w[0] + np.dot(w[1:], x))
        out.setdefault(team, {})[pid] = 1.0 / (1.0 + np.exp(-np.clip(z, -30, 30)))
    return out


def assemble(con, day: dt.date, games, comp_view, abbrev: dict, view: str = "post",
             as_of=None) -> dict:
    """Per-game availability for one view.

    Returns dict(outs={game: {team: {player: P(out)}}}, hard={game: {team: set}},
    star={team: set}, report_ts=...). `star` holds only players a report names as
    out, so a departed player can never read as a star injury. That matches the
    inactive-list definition the star-out rule was backtested on.
    """
    assert view in ("open", "post")
    names = name_map(con)
    reports, report_ts = ({}, None) if view == "open" else \
        latest_reports(con, day, as_of, names)
    prior = soft_prior(con, day, names)
    rates = coefficients()["status_dnp"]
    last_team = dict(con.execute("""
        SELECT player_id, arg_max(s.team_id, g.game_date) FROM player_game_stats s
        JOIN nba_games g ON g.game_id = s.game_id AND g.team_id = s.team_id
        WHERE s.game_id LIKE '002%' GROUP BY player_id""").fetchall())
    outs, hard, star = {}, {}, {}
    for gid, hid, aid in games:
        outs[gid], hard[gid] = {}, {}
        for t in (int(hid), int(aid)):
            rot = {p for p, i in comp_view.players.items()
                   if i["team_id"] == t and (day - i["last_played"]).days <= ROSTER_DAYS}
            if t in reports:
                listed = {p: (1.0 if s == "Out" else float(rates[s]))
                          for p, (s, _r) in reports[t].items()}
                star[t] = {p for p, (s, _r) in reports[t].items() if s == "Out"}
                # Two-way players on G League assignment are not in the rotation
                # and would only inflate the absence count in the week-1 bridge.
                g_league = {p for p, (_s, r) in reports[t].items()
                            if "g league" in str(r).lower()}
            else:
                listed = dict(prior.get(abbrev.get(t), {}))
                star[t] = {p for p, v in listed.items() if v >= STAR_P}
                g_league = set()
            # Week 1 has no live rotation yet; the October bridge prices the team
            # from its preseason roster and still reads the listed absences.
            keep = rot if rot else set(listed) - g_league
            d = {p: v for p, v in listed.items() if p in keep}
            # Traded away but still inside the old team's 12-day window.
            d.update({p: 1.0 for p in rot if last_team.get(p, t) != t})
            outs[gid][t] = d
            hard[gid][t] = {p for p, v in d.items() if v >= STAR_P}
    return dict(outs=outs, hard=hard, star=star, report_ts=report_ts)
