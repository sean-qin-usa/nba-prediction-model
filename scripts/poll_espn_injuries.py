#!/usr/bin/env python3
"""Archive ESPN's public injury feed (D263). Capture only; no model reads it yet.

The official report says who is out. These notes also carry beat-writer text such
as minutes restrictions and back-to-back plans, which no other feed here records
and which cannot be recovered later. One gzip per poll, appended to a daily file.
"""
from __future__ import annotations

import datetime as dt
import gzip
import json
import sys
from pathlib import Path

import requests

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "data" / "raw" / "espn_injuries"
URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/injuries"
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:127.0) Gecko/20100101 Firefox/127.0"}


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    r = requests.get(URL, headers=UA, timeout=30)
    r.raise_for_status()
    body = r.json()
    now = dt.datetime.now(dt.timezone.utc)
    with gzip.open(OUT / f"{now.date()}.jsonl.gz", "at") as fh:
        fh.write(json.dumps({"snapshot_ts": now.isoformat(), "data": body}) + "\n")
    n = sum(len(t.get("injuries", [])) for t in body.get("injuries", []))
    print(f"{now.isoformat()} espn injuries: {n} players")
    return 0


if __name__ == "__main__":
    sys.exit(main())
