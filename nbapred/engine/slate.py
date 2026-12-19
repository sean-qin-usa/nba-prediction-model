"""Tonight's slate — the SHARED model-side assembly for the live entrypoints.

Extracted verbatim from scripts/predict_today.py (2026-07-31) so that the
daily human-readable printout and the paper-trade bet engine price tonight's
games through ONE code path: tank priming -> fit_production (which carries
the D73 tank term and the D84-A October bridge) -> injury-feed OUT sets +
departed filter -> b2b flags. Any live-parity fix lands here once.
"""
from __future__ import annotations

import datetime as dt

# ---------------------------------------------------------------------------
# D178 FIX 1 — THE GAME-TYPE FILTER, THE LIVE PATH'S LAST UNFILTERED HOLE.
# D172 audited every production consumer for `game_id LIKE '002%'` and found
# EXACTLY ONE that lacked it: this module — the LIVE path.  NBA game ids encode
# the game type in the first three characters:
#     001 preseason (incl. international exhibitions)   004 playoffs
#     002 REGULAR SEASON  <- the only thing this model is fit on and bets
#     003 All-Star weekend                              005 play-in
#     006 NBA Cup final (does not count toward standings)
# The spine carries 315 rows / 97 team codes that are not NBA franchises at all
# (167 All-Star, 148 international preseason).  Every backtest frame the model
# was fit and priced on is 002-only (`prod_by_season.py:111`,
# `ds_rt1_capstone.py`, `production.fit_schedule_layer`), so anything else
# reaching the live path is a live/backtest PARITY BREAK, not just noise.
# The filter is applied at BOTH chokepoints — `todays_games()` (the source) and
# `slate_context()` (so a caller supplying its own game list, or a monkeypatch,
# still cannot smuggle one in).
REGULAR_SEASON_PREFIX = "002"

GAME_TYPE = {"001": "preseason", "002": "regular season", "003": "all-star",
             "004": "playoffs", "005": "play-in", "006": "nba-cup-final"}


def is_regular_season(game_id) -> bool:
    """True iff `game_id` is an NBA REGULAR-SEASON game (prefix 002)."""
    return str(game_id).startswith(REGULAR_SEASON_PREFIX)


def filter_regular_season(games, where: str = "slate"):
    """Drop non-002 games from [(game_id, home_id, away_id)], REPORTING what
    was dropped (D171's teams.py law: report, never silently drop)."""
    keep, drop = [], []
    for g in games:
        (keep if is_regular_season(g[0]) else drop).append(g)
    for g in drop:
        gid = str(g[0])
        print(f"  [{where}] EXCLUDED non-regular-season game {gid} "
              f"({GAME_TYPE.get(gid[:3], 'unknown type')}) — the model is fit "
              f"and priced on 002 only (D178)")
    return keep


def todays_games():
    """[(game_id, home_team_id, away_team_id)] from the NBA scoreboard,
    REGULAR SEASON ONLY (D178 — the scoreboard returns preseason in early
    October and All-Star games in February);
    empty list offseason / on scoreboard failure (offseason-safe).

    D265: the day's first good answer is cached and reused when stats.nba.com
    stalls. The schedule does not change intraday, and before this a stall
    silently cost the engine the whole scan (107 times by 2026-11-05), which for
    the 25-minute pre-tip window means the game is never priced."""
    import json
    from pathlib import Path
    from nba_api.stats.endpoints import scoreboardv2
    today = dt.date.today().strftime("%Y-%m-%d")
    cache = (Path(__file__).resolve().parent.parent.parent / "data" / "raw"
             / "scoreboard_cache" / f"{today}.json")
    try:
        sb = scoreboardv2.ScoreboardV2(game_date=today, timeout=30)
        hdr = sb.game_header.get_data_frame()
        games = [(str(r.GAME_ID), int(r.HOME_TEAM_ID), int(r.VISITOR_TEAM_ID))
                 for r in hdr.itertuples()]
        if games:
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps(games))
    except Exception as e:  # noqa: BLE001
        if not cache.exists():
            print(f"scoreboard unavailable: {e}")
            return []
        games = [tuple(g) for g in json.loads(cache.read_text())]
        print(f"scoreboard unavailable, using today's cached schedule ({len(games)} games)")
    return filter_regular_season(games, where="scoreboard")


def non_regular_on(day: dt.date) -> set:
    """{(home_team_id, away_team_id)} of games on `day` that are NOT regular-season
    games (NBA Cup final, All-Star, play-in, playoffs), from the NBA scoreboard.

    For the views that take their slate from an odds feed, which lists every game with
    a price. The day's first good answer is cached. On a scoreboard failure with no
    cache this returns an empty set and says so: the views then price the game, and
    their settlement step voids any row whose game turns out not to be 002."""
    import json
    from pathlib import Path
    from nba_api.stats.endpoints import scoreboardv2
    cache = (Path(__file__).resolve().parent.parent.parent / "data" / "raw"
             / "scoreboard_cache" / f"ahead_{day}.json")
    try:
        sb = scoreboardv2.ScoreboardV2(game_date=day.strftime("%Y-%m-%d"), timeout=30)
        games = [(str(r.GAME_ID), int(r.HOME_TEAM_ID), int(r.VISITOR_TEAM_ID))
                 for r in sb.game_header.get_data_frame().itertuples()]
        if games:
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps(games))
    except Exception as e:  # noqa: BLE001
        if not cache.exists():
            print(f"scoreboard unavailable for {day}, game types not checked: {e}")
            return set()
        games = [tuple(g) for g in json.loads(cache.read_text())]
    return {(h, a) for gid, h, a in games if not is_regular_season(gid)}


def b2b_teams(con, day: dt.date) -> set:
    """{team_id} that played a REGULAR-SEASON game on `day` (i.e. are on a
    back-to-back for `day + 1`).  Extracted from `slate_context` by D178 so the
    game-type filter is directly testable: `production.fit_schedule_layer` and
    every backtest builder compute b2b off 002 rows only, so this must too."""
    return {r[0] for r in con.execute(
        "SELECT DISTINCT team_id FROM nba_games "
        "WHERE game_date = ? AND game_id LIKE '002%'", [day]).fetchall()}


def slate_context(con, season: str, games, today: dt.date | None = None,
                  view: str = "post", as_of=None):
    """Fit the production model for tonight and assemble per-game inputs.

    Returns dict with:
      model      fit_production Predictor (tank primed for tonight's slate)
      comp_view  CompositionModel as-of today (props / departed filter)
      outs       {game_id: {team_id: {player_id: P(out)}}} for the model (D263)
      hard_outs  {game_id: {team_id: set}} likely out, for the props printout
      star_outs  {team_id: set} players a report names as out, for star-out
      rest_diff  {game_id: home rest - away rest}, for the offset layer
      report_ts  freshest report used (None on the open view or with no report)
      b2b        {team_id playing yesterday}
      gp         {team_id: completed 002 games entering today} (window flags)
    """
    today = today or dt.date.today()
    # D178 FIX 1: second chokepoint — a caller that assembled its own game list
    # (or a test/monkeypatch of todays_games) cannot smuggle a preseason or
    # All-Star game into the tank priming, the model, or the bet engine.
    games = filter_regular_season(list(games), where="slate_context")
    # D73 tank term, live parity: prime the tank model with tonight's slate
    # (virtual team-date rows flow through the same composite construction the
    # backtest uses) BEFORE fit_production, which picks up the primed cache.
    from ..model.tanking import get_tank_model
    get_tank_model(con, virtual_games=[
        (season, tid, today) for _, hid, aid in games for tid in (hid, aid)])
    from ..model.production import fit_production
    model = fit_production(con, season, before=today)
    # D67 R1 live-parity fix: b2b flags from yesterday's schedule (PIT-known),
    # OUT sets from the official injury report (5PM PIT feed), departed-player
    # filter (most-recent team != this team -> not on this roster anymore).
    # D178 FIX 1: `game_id LIKE '002%'` — the b2b flag must mean what it meant
    # in the fit.  `production.fit_schedule_layer` (line 131) and every
    # backtest builder (`prod_by_season.py:111`, `ds_rt1_capstone.py`) compute
    # b2b off 002 rows only; without the filter the live path flagged a b2b off
    # a preseason or NBA Cup-final game and applied a coefficient that was
    # never fit on one.  MEASURED across the whole spine: 1 date (2025-12-17,
    # the day after the 2025 Cup final) x 2 teams would have been wrongly
    # flagged — small, but it is a parity break and it is free to close.
    yday = b2b_teams(con, today - dt.timedelta(days=1))
    # D263: availability comes from one module, so the live views and the season
    # backfill build it identically. See nbapred/availability.py.
    from ..availability import assemble, rest_diffs
    from ..model.composition import CompositionModel
    comp_view = CompositionModel(con, before=today)
    abbrev = dict(con.execute("""SELECT team_id, arg_max(team_abbrev, game_date)
        FROM nba_games WHERE game_id LIKE '002%' GROUP BY 1""").fetchall())
    av = assemble(con, today, games, comp_view, abbrev, view=view, as_of=as_of)
    from ..model.composition import talent_health
    health = talent_health(con, comp_view, {int(t) for _, h, a in games for t in (h, a)},
                           today)
    print("  " + health["line"])
    outs = av["outs"]
    gp = dict(con.execute("""
        SELECT team_id, count(*) FROM nba_games
        WHERE season = ? AND game_id LIKE '002%' AND wl IS NOT NULL
          AND game_date < ? GROUP BY 1""", [season, today]).fetchall())
    return dict(model=model, comp_view=comp_view, outs=outs, b2b=yday, gp=gp,
                hard_outs=av["hard"], star_outs=av["star"],
                report_ts=av["report_ts"], rest_diff=rest_diffs(con, today, games),
                talent_health=health)
