#!/usr/bin/env python3
"""Daily talent for players the DARKO sheet omits, this season's rookies above all (D263).

The sheet carries a fixed 530 players with none of the 2026-27 rookies. darko.app serves
them, but only recent rows, so a missed day cannot be recovered later. Rows are dated by
the site and read through production's `date < before`.
"""
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import duckdb  # noqa: E402

from nbapred.config import DB_PATH  # noqa: E402
from nbapred.db import connect  # noqa: E402
from nbapred.ingest.darko_history import load_players  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
SEASON_PREFIX = "00226"


def main() -> None:
    con = duckdb.connect(str(DB_PATH), read_only=True)
    ids = [int(r[0]) for r in con.execute("""
        SELECT DISTINCT player_id FROM player_game_stats
        WHERE game_id LIKE ? AND seconds > 0 AND player_id NOT IN (
            SELECT nba_player_id FROM darko_dpm
            WHERE snapshot_date = (SELECT max(snapshot_date) FROM darko_dpm))""",
                                          [SEASON_PREFIX + "%"]).fetchall()]
    con.close()
    print("darko pages:", len(ids), load_players(connect, ids, force=True))


if __name__ == "__main__":
    main()
