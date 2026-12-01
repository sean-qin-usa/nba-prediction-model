"""Official NBA injury report capture (PIT-critical, non-reconstructible).

The league publishes PDFs at
  https://ak-static.cms.nba.com/referee/injury/Injury-Report_{YYYY-MM-DD}_{HH}{AM|PM}.pdf
periodically on game days (ET timestamps). Off-season: nothing exists (the CDN
403s on missing keys). This poller probes plausible stamps for today/yesterday
(ET), archives any PDF it hasn't seen, and records a capture manifest line.

Parsing PDF -> injury_reports rows is deferred until we hold a real 2026-27
sample (layout changes season to season); capture must not wait on parsing.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
from zoneinfo import ZoneInfo

import requests

from ..config import RAW

log = logging.getLogger("injury_report")

RAW_INJ = RAW / "injury_reports"
RAW_INJ.mkdir(parents=True, exist_ok=True)

URL_TMPL = "https://ak-static.cms.nba.com/referee/injury/Injury-Report_{date}_{stamp}.pdf"
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:127.0) Gecko/20100101 Firefox/127.0"}
ET = ZoneInfo("America/New_York")
# Since 2026-01-01 the file is `_05_00PM`, published every 15 min. We keep the :00 and
# :30 editions from 9AM to 11:30PM ET: enough to always hold a recent pre-tip report
# without archiving 96 PDFs a day. The old `_05PM` form has returned 403 ever since,
# which is how this poller captured nothing for all of 2026-27 (D263).
def _stamp(h24: int, m: int) -> str:
    ap = "AM" if h24 < 12 else "PM"
    h = h24 % 12 or 12
    return f"{h:02d}_{m:02d}{ap}"


STAMPS = [_stamp(h, m) for h in range(9, 24) for m in (0, 30)]
_STAMP_TIMES = {_stamp(h, m): dt.time(h, m) for h in range(9, 24) for m in (0, 30)}
PROBE_BACK_HOURS = 3   # later polls stop re-requesting an edition that never appeared


def _fetch(day: dt.date, stamp: str, manifest) -> int:
    fname = f"Injury-Report_{day.isoformat()}_{stamp}.pdf"
    out = RAW_INJ / fname
    if out.exists():
        return 0
    url = URL_TMPL.format(date=day.isoformat(), stamp=stamp)
    try:
        r = requests.get(url, headers=UA, timeout=20)
    except requests.RequestException as e:
        log.warning("probe failed %s: %s", url, e)
        return 0
    if r.status_code != 200 or r.content[:4] != b"%PDF":
        return 0
    tmp = out.with_suffix(".tmp")
    tmp.write_bytes(r.content)
    os.replace(tmp, out)
    with manifest.open("a") as f:
        f.write(json.dumps({
            "file": fname, "url": url, "bytes": len(r.content),
            "ingest_ts": dt.datetime.now(dt.timezone.utc).isoformat(),
        }) + "\n")
    log.info("captured %s (%d bytes)", fname, len(r.content))
    return 1


def poll_once(now_et: dt.datetime | None = None) -> int:
    """Archive editions from the last few hours (ET). Returns #captured."""
    now_et = now_et or dt.datetime.now(ET)
    start = now_et - dt.timedelta(hours=PROBE_BACK_HOURS)
    manifest = RAW_INJ / "manifest.jsonl"
    captured = 0
    for day in sorted({start.date(), now_et.date()}):
        for stamp in STAMPS:
            when = dt.datetime.combine(day, _STAMP_TIMES[stamp], tzinfo=ET)
            if start <= when <= now_et:
                captured += _fetch(day, stamp, manifest)
    return captured


def backfill(first: dt.date, last: dt.date, pause: float = 0.2) -> int:
    """Fetch every kept edition for a date range, for recovering after an outage."""
    import time
    manifest = RAW_INJ / "manifest.jsonl"
    captured = 0
    day = first
    while day <= last:
        for stamp in STAMPS:
            captured += _fetch(day, stamp, manifest)
            time.sleep(pause)
        day += dt.timedelta(days=1)
    return captured
