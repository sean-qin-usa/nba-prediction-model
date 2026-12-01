#!/usr/bin/env python3
"""Parse newly archived injury PDFs into the DB (D263). Cron, right after the poller.

Every edition goes to `injury_reports` with its publication time, for the live path
to take the latest one. Only the 05:00 PM edition goes to `injury_reports_pit`,
because that table's consumers (tank model, D201 features, backtests) assume one
evening report per day. Parsing happens with no DB connection open.

Usage: load_injury_reports.py [--since YYYY-MM-DD]
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
import time
from pathlib import Path
from zoneinfo import ZoneInfo

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

import duckdb  # noqa: E402
import pandas as pd  # noqa: E402

from nbapred.ingest.injury_pdf import parse_pdf  # noqa: E402

DB = REPO / "data" / "nba.duckdb"
RAW = REPO / "data" / "raw" / "injury_reports"
LOADED = RAW / "loaded_d263.txt"
ET = ZoneInfo("America/New_York")
SEASON_START = "2026-10-01"
NAME = re.compile(r"Injury-Report_(\d{4}-\d{2}-\d{2})_(\d{2})(?:_(\d{2}))?([AP]M)\.pdf$")


def report_ts(fname: str) -> dt.datetime | None:
    """Publication time from the filename, which is stamped in ET."""
    m = NAME.search(fname)
    if not m:
        return None
    d, hh, mm, ap = m.groups()
    t = dt.datetime.strptime(f"{d} {hh}:{mm or '00'} {ap}", "%Y-%m-%d %I:%M %p")
    return t.replace(tzinfo=ET)


def write_retry():
    for i in range(30):
        try:
            return duckdb.connect(str(DB))
        except duckdb.IOException as e:
            if "lock" not in str(e).lower():
                raise
            print(f"writer lock held, retry {i + 1}/30 in 20s", flush=True)
            time.sleep(20)
    raise RuntimeError("writer lock held too long")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default=SEASON_START)
    a = ap.parse_args()
    done = set(LOADED.read_text().split()) if LOADED.exists() else set()
    new = []
    for f in sorted(RAW.glob("Injury-Report_*.pdf")):
        m = NAME.search(f.name)
        if m and m.group(1) >= a.since and f.name not in done:
            new.append(f)
    if not new:
        print("injury load: nothing new")
        return
    rows, bad, parsed = [], [], []
    for f in new:
        try:
            ts = report_ts(f.name)
            for r in parse_pdf(f):
                rows.append({**r, "report_ts": ts, "raw_file": f.name})
            parsed.append(f.name)
        except Exception as e:  # noqa: BLE001 -- report it, keep the rest of the batch
            bad.append(f.name)
            print(f"PARSE FAILED {f.name}: {e}", flush=True)
    now = dt.datetime.now(dt.timezone.utc)
    w = write_retry()
    if rows:
        df = pd.DataFrame(rows)
        df["gd"] = pd.to_datetime(df["game_date"], format="%m/%d/%Y", errors="coerce").dt.date
        df = df.dropna(subset=["gd"]).drop_duplicates(
            subset=["raw_file", "gd", "team", "player"])
        df["ingest_ts"] = now
        w.register("_new", df)
        w.execute("""DELETE FROM injury_reports WHERE raw_file IN
                     (SELECT DISTINCT raw_file FROM _new)""")
        w.execute("""INSERT INTO injury_reports
            SELECT report_ts, ingest_ts, gd, matchup, team, player, status, reason, raw_file
            FROM _new""")
        ev = df[df["raw_file"].str.endswith("_05_00PM.pdf")]
        if len(ev):
            w.register("_ev", ev)
            w.execute("""DELETE FROM injury_reports_pit WHERE edition = '05PM'
                AND report_date IN (SELECT DISTINCT report_date::DATE FROM _ev)""")
            w.execute("""INSERT INTO injury_reports_pit
                SELECT report_date::DATE, '05PM', gd, matchup, team, player, status, reason
                FROM _ev""")
    w.close()
    with LOADED.open("a") as fh:
        fh.write("\n".join(parsed) + "\n")
    print(f"injury load: {len(parsed)} files, {len(rows)} rows, {len(bad)} failed", flush=True)


if __name__ == "__main__":
    main()
