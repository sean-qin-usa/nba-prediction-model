#!/usr/bin/env python3
"""Add players the static nba_api list has not picked up yet (D263).

`sync_static_players_teams` rebuilds nba_players from a list bundled with the package,
so this season's newcomers are missing and injury-report names cannot resolve to them.
Box scores carry both id and name. Run after the daily pull, which wipes the table.
"""
from __future__ import annotations

import datetime as dt
import json
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

import duckdb  # noqa: E402

DB = REPO / "data" / "nba.duckdb"
BOX = REPO / "data" / "raw" / "nba_api" / "boxscoretraditionalv3"
SINCE = dt.datetime(2026, 9, 1).timestamp()


def box_names() -> dict:
    names = {}
    for f in BOX.glob("*.json"):
        if f.stat().st_mtime < SINCE:
            continue
        try:
            d = json.loads(f.read_text())
            b = (d.get("response") or d)["boxScoreTraditional"]
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
        if not str(b.get("gameId", "")).startswith("002"):
            continue
        for side in ("homeTeam", "awayTeam"):
            for p in b[side]["players"]:
                names[int(p["personId"])] = (p.get("firstName", ""), p.get("familyName", ""))
    return names


def main() -> None:
    names = box_names()
    for i in range(30):
        try:
            w = duckdb.connect(str(DB))
            break
        except duckdb.IOException as e:
            if "lock" not in str(e).lower() or i == 29:
                raise
            time.sleep(20)
    have = {r[0] for r in w.execute("SELECT player_id FROM nba_players").fetchall()}
    now = dt.datetime.now(dt.timezone.utc)
    rows = [(p, f"{a} {b}".strip(), a, b, True, now)
            for p, (a, b) in names.items() if p not in have and (a or b)]
    if rows:
        w.executemany("INSERT INTO nba_players VALUES (?,?,?,?,?,?)", rows)
    w.close()
    print(f"sync players: {len(names)} in box scores, {len(rows)} added", flush=True)


if __name__ == "__main__":
    main()
