#!/usr/bin/env python3
"""The live DARKO feed (D263): darko.app -> darko_history, the table the model reads.

Why not the Google Sheet: `load_darko.py` has archived the same 530 players with the
same values every day since 2026-07-26. That sheet is dead. No player has moved in it
and no 2026-27 rookie is on it.

  (default)          One request for the whole board. Each row is dated
                     `ratingsThrough`, so production's `date < before` admits it on the
                     next game day, once those results are in the rating.
  --backfill-season  One page per player who has appeared this season. Run once after
                     an outage. Rows carry the site's own game dates.

Raw payloads are archived per pull because DARKO RESTATES ITS HISTORY: a value here
can differ from the same date fetched months later (mean |diff| 0.29 against the July
cache). The archive is what was actually knowable that day. Network before lock.
"""
from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import random
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

import duckdb  # noqa: E402
import pandas as pd  # noqa: E402
import requests  # noqa: E402

DB = REPO / "data" / "nba.duckdb"
ARCHIVE = REPO / "data" / "raw" / "darko_live"
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:127.0) Gecko/20100101 Firefox/127.0"}
BASE = "https://www.darko.app"
FIRST_LIVE_DATE = "2026-07-27"       # rows on or before the last scrape stay untouched
SEASON_PREFIX = "00226"
FIELDS = ("dpm", "o_dpm", "d_dpm", "box_dpm", "box_odpm", "box_ddpm", "x_minutes", "age")


def decode(blob: dict) -> dict:
    """SvelteKit's `__data.json`: a flat array whose containers hold indices into it."""
    data = [n for n in blob["nodes"] if n and n.get("type") == "data"][-1]["data"]

    def dec(i):
        if isinstance(i, int) and i < 0:
            return None
        v = data[i]
        if isinstance(v, list):
            return [dec(x) for x in v]
        if isinstance(v, dict):
            return {k: dec(x) for k, x in v.items()}
        return v
    return {k: dec(v) for k, v in data[0].items()}


def columnar(block: dict) -> list[dict]:
    """{'keys': [...], 'values': [col, col, ...]} -> row dicts."""
    return [dict(zip(block["keys"], row)) for row in zip(*block["values"])]


def fetch_json(path: str) -> dict:
    r = requests.get(f"{BASE}{path}", headers=UA, timeout=60)
    r.raise_for_status()
    return r.json()


def archive(tag: str, payload) -> None:
    ARCHIVE.mkdir(parents=True, exist_ok=True)
    now = dt.datetime.now(dt.timezone.utc)
    with gzip.open(ARCHIVE / f"{now.date()}_{tag}.jsonl.gz", "at") as fh:
        fh.write(json.dumps({"fetched_ts": now.isoformat(), "data": payload}) + "\n")


def _row(pid, date, rec) -> list:
    return [int(pid), date] + [rec.get(f) for f in FIELDS]


def board_rows() -> list[list]:
    d = decode(fetch_json("/__data.json"))
    through = d["ratingsThrough"]
    players = columnar(d["players"])
    archive("board", {"ratingsThrough": through, "players": players})
    print(f"board: {len(players)} players, ratings through {through}", flush=True)
    return [_row(p["nba_id"], through, p) for p in players if p.get("dpm") is not None]


def season_rows(pids: list[int], pause: float) -> list[list]:
    rows, bad = [], 0
    for i, pid in enumerate(pids):
        try:
            hist = columnar(decode(fetch_json(f"/player/{pid}/__data.json"))["history"])
        except (requests.RequestException, KeyError, ValueError, TypeError) as e:
            bad += 1
            print(f"  player {pid} failed: {e}", flush=True)
            time.sleep(pause)
            continue
        recent = [h for h in hist
                  if h["date"] >= FIRST_LIVE_DATE and not h.get("future_game")]
        archive("pages", {"player_id": pid, "rows": recent})
        rows += [_row(pid, h["date"], h) for h in recent if h.get("dpm") is not None]
        if (i + 1) % 50 == 0:
            print(f"  {i + 1}/{len(pids)} pages, {len(rows)} rows, {bad} failed", flush=True)
        time.sleep(pause + random.uniform(0, 0.5))
    print(f"pages: {len(pids)} players, {len(rows)} rows, {bad} failed", flush=True)
    return rows


def write(rows: list[list], clear_after: str | None = None) -> None:
    df = pd.DataFrame(rows, columns=["player_id", "date", *FIELDS])
    df["date"] = pd.to_datetime(df["date"]).dt.date
    df = df[df["date"] >= dt.date.fromisoformat(FIRST_LIVE_DATE)]
    df = df.drop_duplicates(["player_id", "date"], keep="last")
    for i in range(30):
        try:
            w = duckdb.connect(str(DB))
            break
        except duckdb.IOException as e:
            if "lock" not in str(e).lower() or i == 29:
                raise
            time.sleep(20)
    if clear_after:
        w.execute("DELETE FROM darko_history WHERE date > ?", [clear_after])
    w.register("_d", df)
    w.execute("""INSERT OR REPLACE INTO darko_history
        (player_id, date, dpm, o_dpm, d_dpm, box_dpm, box_odpm, box_ddpm, x_minutes, age)
        SELECT player_id, date, dpm, o_dpm, d_dpm, box_dpm, box_odpm, box_ddpm, x_minutes, age
        FROM _d""")
    print("darko_history now through", w.execute("SELECT max(date) FROM darko_history").fetchone()[0],
          f"({len(df)} rows written)", flush=True)
    w.close()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--backfill-season", action="store_true")
    ap.add_argument("--pause", type=float, default=1.5)
    a = ap.parse_args()
    if a.backfill_season:
        con = duckdb.connect(str(DB), read_only=True)
        pids = [int(r[0]) for r in con.execute(
            "SELECT DISTINCT player_id FROM player_game_stats WHERE game_id LIKE ? AND seconds > 0",
            [SEASON_PREFIX + "%"]).fetchall()]
        con.close()
        rows = season_rows(pids, a.pause) + board_rows()
        write(rows, clear_after="2026-07-26")
    else:
        write(board_rows())


if __name__ == "__main__":
    main()
