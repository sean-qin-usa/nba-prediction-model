#!/usr/bin/env python3
"""One evening look at tomorrow's spreads (D265). Cron, twice a night.

The main logger plans around tonight's tips, so on a night with no games it never polls
and tomorrow's first lines go unrecorded. This spends one credit (spreads only) unless
the logger has a snapshot from the last 40 minutes or credits are low. It writes to its
own folder so the logger stays the only writer of data/raw/odds/.
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from nbapred.config import ODDS_REGIONS, ODDS_SPORT, RAW_ODDS  # noqa: E402
from nbapred.ingest import odds_logger  # noqa: E402

OUT = RAW_ODDS.parent / "odds_early"
FRESH_MIN = 40
MIN_CREDITS = 120


def last_main_record() -> dict | None:
    files = sorted(RAW_ODDS.glob("*.jsonl"))
    for f in reversed(files[-2:]):
        last = None
        for line in f.read_text().splitlines():
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if rec.get("kind") in (None, "main"):
                last = rec
        if last:
            return last
    return None


def main() -> int:
    now = dt.datetime.now(dt.timezone.utc)
    last = last_main_record()
    if last:
        age = (now - dt.datetime.fromisoformat(last["snapshot_ts"])).total_seconds() / 60
        left = int((last.get("quota") or {}).get("requests_remaining") or 0)
        if age < FRESH_MIN:
            print(f"{now.isoformat()} early poll skipped: logger snapshot {age:.0f} min old")
            return 0
        if left < MIN_CREDITS:
            print(f"{now.isoformat()} early poll skipped: {left} credits left")
            return 0
    body, quota = odds_logger._get(
        f"/sports/{ODDS_SPORT}/odds",
        {"regions": ODDS_REGIONS, "markets": "spreads", "oddsFormat": "decimal"})
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / f"{now.date()}.jsonl").open("a") as fh:
        fh.write(json.dumps({"snapshot_ts": now.isoformat(), "kind": "main",
                             "target_kind": "early", "sport": ODDS_SPORT,
                             "regions": ODDS_REGIONS, "markets": "spreads",
                             "quota": quota, "data": body}) + "\n")
    print(f"{now.isoformat()} early poll: {len(body)} events, "
          f"{quota.get('requests_remaining')} credits left")
    return 0


if __name__ == "__main__":
    sys.exit(main())
