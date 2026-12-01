#!/usr/bin/env python3
"""D263: re-price the 2026-27 season so far through the corrected live stack.

THIS IS A BACKFILL, NOT A TRACK RECORD. It never writes bet_paper, which stays the
record of what actually ran. Each game is priced from what existed at that view's
time: tables are truncated to the morning of the date, and a report counts only if
its publication time precedes the view. No coefficient is refit, and the registered
rules are applied unchanged.

Prices the feeds can support:
  OPEN         Odds API multi-book h2h, else the earliest DraftKings line of the day
               (one book, so the D178 rule refuses to book it)
  POST_REPORT  DraftKings at the run time, 17:10 ET (13:10 for tips before 17:30)
  PRETIP       DraftKings 25 min before tip

Usage: d263_season_backfill.py --db SNAPSHOT --out DIR --date YYYY-MM-DD
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import warnings
from pathlib import Path
from zoneinfo import ZoneInfo

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import duckdb  # noqa: E402

SEASON = "2026-27"
ET = ZoneInfo("America/New_York")
FUTURE_BY_ID = ("player_game_stats", "lineup_stints", "possessions_v2", "game_officials",
                "game_inactives", "v3_predictions")


def catalog(db: str, d: dt.date):
    """Every table as it stood on the morning of `d`. Writes go nowhere."""
    con = duckdb.connect(":memory:")
    con.execute(f"ATTACH '{db}' AS src (READ_ONLY)")
    ds = f"DATE '{d}'"
    fut = f"(SELECT game_id FROM src.main.nba_games WHERE game_date >= {ds})"
    rule = {"nba_games": f"game_date < {ds}", "schedule_features": f"game_date < {ds}",
            "darko_dpm": f"snapshot_date <= {ds}", "darko_history": f"date < {ds}",
            "epm_history": f"asof_date < {ds}", "epm_history_daily": f"asof_date < {ds}",
            "ratings_2k": f"scrape_date <= {ds}", "state_shocks": f"event_date < {ds}",
            "player_states": f'"asof" < {ds}', "odds_market": f"game_date < {ds}",
            "odds_open": f"game_date < {ds}", "odds_hist_sbr": f"game_date < {ds}",
            "injury_reports_pit": f"report_date < {ds}",
            "injury_reports": f"game_date <= {ds}"}
    for t in FUTURE_BY_ID:
        rule[t] = f"game_id NOT IN {fut}"
    for (t,) in con.execute("""SELECT table_name FROM information_schema.tables
            WHERE table_catalog='src' AND table_schema='main'""").fetchall():
        w = rule.get(t)
        con.execute(f"CREATE VIEW {t} AS SELECT * FROM src.main.{t}" + (f" WHERE {w}" if w else ""))
    return con


def et(d: dt.date, h: int, m: int = 0) -> dt.datetime:
    return dt.datetime(d.year, d.month, d.day, h, m, tzinfo=ET)


def run(db: str, out_dir: str, ds: str, freeze_darko: bool = False) -> None:
    import bet_engine as be
    if freeze_darko:   # the talent table the live path actually had until D263
        from nbapred.model.composition import CompositionModel as CM
        orig = CM._darko_asof
        if freeze_darko == "vets":   # veterans frozen, newcomers current: isolates rookies
            CM._darko_asof = staticmethod(lambda con, before: {
                **orig(con, before), **orig(con, dt.date(2026, 8, 1))})
        else:
            CM._darko_asof = staticmethod(lambda con, before: orig(con, dt.date(2026, 8, 1)))
    from nba_api.stats.static import teams as T
    from nbapred import availability as av
    from nbapred.engine.slate import slate_context
    from nbapred.model.production import sigmoid
    from nbapred.model import tanking

    d = dt.date.fromisoformat(ds)
    id2name = {t["id"]: t["full_name"] for t in T.get_teams()}
    id2ab = {t["id"]: t["abbreviation"] for t in T.get_teams()}
    src = duckdb.connect(db, read_only=True)
    games = [(g, int(h), int(a)) for g, h, a in src.execute("""
        SELECT x.game_id, x.team_id, y.team_id FROM nba_games x JOIN nba_games y USING (game_id)
        WHERE x.game_date = ? AND x.game_id LIKE '002%' AND x.is_home AND NOT y.is_home
        ORDER BY 1""", [d]).fetchall()]
    results = {g: int(w == "W") for g, w in src.execute("""SELECT game_id, wl FROM nba_games
        WHERE game_date = ? AND is_home AND game_id LIKE '002%'""", [d]).fetchall()}
    src.close()
    quotes = be._jsonl_quotes([str(d), str(d - dt.timedelta(days=1))])
    days = [str(d), str(d + dt.timedelta(days=1))]
    espn = be.espn_quotes(days)

    def dk(h, a, before):
        rows = [q for q in espn if q[5] == h and q[6] == a and q[0] <= before
                and abs((q[4] - et(d, 20)).total_seconds()) < 16 * 3600]
        return be.market_snapshot(rows, h, a) if rows else None

    tanking._CACHE.clear()
    con = catalog(db, d)
    ctx = slate_context(con, SEASON, games, d, view="open")
    model, gp, yday, comp, rest = ctx["model"], ctx["gp"], ctx["b2b"], ctx["comp_view"], ctx["rest_diff"]
    abbrev = {int(t): a for t, a in id2ab.items()}
    coeffs = be.load_coeffs()
    rows, bets = [], []
    for gid, h, a in games:
        hn, an = id2name[h], id2name[a]
        close = dk(hn, an, et(d + dt.timedelta(days=1), 12))
        tip = be._as_utc(close["commence"])
        multi = be.market_snapshot(quotes, hn, an, before_ts=et(d, 14))
        early = multi
        if early is None:
            first = min(q[0] for q in espn if q[5] == hn and q[6] == an
                        and abs((q[4] - tip).total_seconds()) < 3600)
            early = dk(hn, an, first)
        post_at = et(d, 13, 10) if tip.astimezone(ET).hour + tip.astimezone(ET).minute / 60 < 17.5 \
            else et(d, 17, 10)
        pre_at = tip - dt.timedelta(minutes=be.PRETIP_WINDOW_MIN)
        views = [("OPEN", "open", et(d, 10), early),
                 ("POST_REPORT", "post", post_at, dk(hn, an, post_at) or early),
                 ("PRETIP", "post", pre_at, dk(hn, an, pre_at) or early)]
        rec = dict(game_id=gid, game_date=ds, home=id2ab[h], away=id2ab[a], y=results.get(gid),
                   p_close_dk=close["p_home"], tip=str(tip), rest_diff=rest.get(gid, 0))
        for kind, view, as_of, mkt in views:
            if kind == "POST_REPORT" and post_at >= tip:
                continue
            a_v = av.assemble(con, d, [(gid, h, a)], comp, abbrev, view=view, as_of=as_of)
            outs = a_v["outs"][gid]
            p_ship, m_blind, _ = be._offset_p(model, h, a, outs, d, yday, mkt, rest.get(gid, 0))
            k = kind.lower()
            rec.update({f"p_ship_{k}": p_ship, f"p_blind_{k}": float(sigmoid(m_blind / be.MODEL_SCALE)),
                        f"p_mkt_{k}": mkt["p_home"], f"n_books_{k}": mkt["n_books"],
                        f"eo_h_{k}": sum(outs.get(h, {}).values()),
                        f"eo_a_{k}": sum(outs.get(a, {}).values())})
            fav = h if mkt["p_home"] >= 0.5 else a
            fso = be.star_out_live(con, a_v["star"].get(fav, set()), d)
            fired = be.rules_fired(p_ship, mkt["p_home"], gp.get(h, 0), gp.get(a, 0), fso)
            booked = kind != "OPEN" or mkt["n_books"] >= be.MIN_BOOKS_OPEN
            pick = "home" if p_ship > 0.5 else "away"
            price = (mkt["best"].get(pick) or (None, None))[0]
            won = None if results.get(gid) is None else int((results[gid] == 1) == (pick == "home"))
            for rule in fired:
                pm_side = mkt["p_home"] if pick == "home" else 1 - mkt["p_home"]
                pc_side = close["p_home"] if pick == "home" else 1 - close["p_home"]
                bets.append(dict(game_id=gid, game_date=ds, home=id2ab[h], away=id2ab[a], view=kind,
                                 rule=rule, side=pick, p_side=p_ship if pick == "home" else 1 - p_ship,
                                 p_mkt_side=pm_side, price=price, booked=booked, won=won,
                                 pnl=(price - 1 if won else -1.0) if booked and price else 0.0,
                                 clv_close=pc_side - pm_side, fso=bool(fso), n_books=mkt["n_books"]))
        rows.append(rec)
    con.close()
    json.dump(dict(games=rows, bets=bets), open(f"{out_dir}/d263_{ds}.json", "w"), default=str)
    print(ds, len(rows), len(bets), flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--date", required=True)
    ap.add_argument("--freeze-darko", nargs="?", const="all", default=False,
                    choices=["all", "vets"])
    a = ap.parse_args()
    run(a.db, a.out, a.date, a.freeze_darko)
