#!/usr/bin/env python3
"""D265: the props engine against real player-points lines, for the first time.

As-of replay: tables as of the morning of the game, reports as published by the quote's
snapshot, rates with before=game date. Same per-player path as predict_today.py.
Usage: props_vs_line.py --db SNAPSHOT --out DIR --date YYYY-MM-DD
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import re
import statistics
import sys
import warnings
from pathlib import Path
from zoneinfo import ZoneInfo

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parent.parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
ET = ZoneInfo("America/New_York")
SUFFIX = re.compile(r"\s+(jr|sr|ii|iii|iv|v)$")


def key(name: str) -> str:
    from nbapred.availability import norm_name
    return SUFFIX.sub("", norm_name(name))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--date", required=True)
    a = ap.parse_args()
    import duckdb
    import numpy as np
    from d263_season_backfill import catalog
    from nba_api.stats.static import teams as T
    from nbapred.availability import assemble
    from nbapred.config import RAW_ODDS
    from nbapred.engine import starout
    from nbapred.engine.props import player_rates_from_stats, prop_prob, simulate_player
    from nbapred.model.composition import CompositionModel

    d = dt.date.fromisoformat(a.date)
    name2id = {t["full_name"]: t["id"] for t in T.get_teams()}
    recs = []
    for f in (RAW_ODDS / f"{d}.jsonl", RAW_ODDS / f"{d + dt.timedelta(days=1)}.jsonl"):
        if f.exists():
            for line in f.read_text().splitlines():
                try:
                    r = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if r.get("kind") == "props":
                    tip = dt.datetime.fromisoformat(r["data"]["commence_time"].replace("Z", "+00:00"))
                    snap = dt.datetime.fromisoformat(r["snapshot_ts"])
                    if tip.astimezone(ET).date() == d and snap < tip:
                        recs.append((snap, tip, r["data"]))
    if not recs:
        print(a.date, 0, flush=True)
        return
    src = duckdb.connect(a.db, read_only=True)
    con = catalog(a.db, d)
    names = {}
    for pid, n in con.execute("SELECT player_id, first_name||' '||last_name FROM nba_players").fetchall():
        names[key(n)] = int(pid)
    comp = CompositionModel(con, before=d)
    abbrev = dict(con.execute("""SELECT team_id, arg_max(team_abbrev, game_date) FROM nba_games
        WHERE game_id LIKE '002%' GROUP BY 1""").fetchall())
    usage_w, positions = starout.load_usage_weights(), starout.load_positions()
    out = []
    for snap, tip, ev in recs:
        h, aw = name2id.get(ev["home_team"]), name2id.get(ev["away_team"])
        g = src.execute("""SELECT game_id FROM nba_games WHERE game_date = ? AND team_id = ?
            AND is_home AND game_id LIKE '002%'""", [d, h]).fetchone()
        if not g:
            continue
        gid = g[0]
        box = {int(p): (int(t), pts, sec) for p, t, pts, sec in src.execute(
            "SELECT player_id, team_id, pts, seconds FROM player_game_stats WHERE game_id = ?",
            [gid]).fetchall()}
        av = assemble(con, d, [(gid, h, aw)], comp, abbrev, view="post", as_of=snap)
        ctxs = {}
        quotes = collections.defaultdict(dict)       # player -> book -> {point, Over, Under}
        for b in ev.get("bookmakers", []):
            for m in b["markets"]:
                if m["key"] != "player_points":
                    continue
                for o in m["outcomes"]:
                    q = quotes[o["description"]].setdefault(b["key"], {})
                    q["point"] = o["point"]
                    q[o["name"]] = o["price"]
        for player, bk in quotes.items():
            full = {k: v for k, v in bk.items() if "Over" in v and "Under" in v}
            if len(full) < 2:
                continue
            line = statistics.mode(v["point"] for v in full.values())
            at = {k: v for k, v in full.items() if v["point"] == line}
            if len(at) < 2:
                continue
            p_mkt = statistics.median((1 / v["Over"]) / (1 / v["Over"] + 1 / v["Under"]) for v in at.values())
            pid = names.get(key(player))
            rec = dict(game_date=a.date, game_id=gid, player=player, pid=pid, line=line, n_books=len(at),
                       p_mkt=p_mkt, best_over=max(v["Over"] for v in at.values()),
                       best_under=max(v["Under"] for v in at.values()),
                       lead_h=(tip - snap).total_seconds() / 3600)
            if pid is None or pid not in comp.players or comp.players[pid]["team_id"] not in (h, aw):
                rec["skip"] = "unmatched" if pid is None else "not on roster"
                out.append(rec)
                continue
            tid = comp.players[pid]["team_id"]
            if tid not in ctxs:
                t_outs = {int(p) for p in av["hard"][gid].get(tid, set())}
                ctxs[tid] = (t_outs,
                             starout.team_context(con, tid, t_outs, d, weights=usage_w, positions=positions),
                             starout.roster_delta_context(con, tid, d, out_ids=t_outs, positions=positions))
            t_outs, ctx, rd = ctxs[tid]
            rates = player_rates_from_stats(con, pid, before=d)
            if not rates:
                rec["skip"] = "no rates"
                out.append(rec)
                continue
            rates = starout.adjust_player_rates(rates, pid, ctx, positions)
            rates = starout.adjust_player_rates_rd(rates, pid, rd, positions)
            sim = simulate_player(rates, n=8000, seed=pid)["points"]
            rec.update(p_model=float(prop_prob(sim, line)["p_over"]), model_mean=float(np.mean(sim)),
                       listed_out=pid in t_outs, star_ctx=bool(ctx))
            if pid in box and box[pid][2] and box[pid][2] > 0:
                rec.update(pts=int(box[pid][1]), minutes=box[pid][2] / 60.0)
            out.append(rec)
    json.dump(out, open(f"{a.out}/props_{a.date}.json", "w"))
    print(a.date, len(out), sum("p_model" in r for r in out), flush=True)


if __name__ == "__main__":
    main()
