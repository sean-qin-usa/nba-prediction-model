#!/usr/bin/env python3
"""EARLY view (D265): paper bets against the first spread a game is offered at.

Separate from the F4 registry: own table (`early_paper`), own rule, nothing here feeds
or reads bet_paper. PAPER ONLY. Pre-registration: docs/EARLY_VIEW_PREREG.md.

A game is priced once, at the first snapshot inside its window that carries a spread
from at least MIN_BOOKS books:
    window = [17:00 ET the day before, tip - 12h]
The model is the market-blind margin with availability as published by then. The bet is
the model's side, at the book with the best number for that side.
    |model - line| >= 5 pts   BOOKED, flat 1 unit           (rule E5)
    3 <= |model - line| < 5   logged at stake 0             (shadow E3)
    otherwise                 logged at stake 0             (E0, for the dose-response)

  --scan            live: price any game newly inside its window (--dry: print only)
  --settle          results, cover, and line captured versus the close
  --report          scorecard
  --replay DATE     as-of replay of one past date against a DB snapshot (--db, --out);
                    writes JSON only

WALK-FORWARD ARM (D291, logged from 2026-11-25): the same pieces of the margin combined
with weights fitted on 2007-08..2025-26 (data/spread_piece_weights_wf.json, frozen for the
season) instead of summed. Columns m_wf, wf_*.

BOOKED ARM (D305, prereg amendment 3). Rows priced from 2026-12-11 on are BOOKED on the
walk-forward arm, because that is the model the published backtest scores: the E5/E3/E0
bucket, side, book, number, price and stake of a row are the walk-forward arm's, and `arm`
is 'wf'. The original summed-pieces arm is still computed for every game and stored in
dz_* (logged, never booked). Rows before the change have `arm` NULL and were booked on the
summed pieces; nothing in them is rewritten. If the weights file cannot be read the view
falls back to the summed pieces and marks the row 'design'.

ABSENCE MARK (D300, prereg amendment 2, logged from 2026-12-02, never booked, changes no
bet): each priced game also stores the weighted absence piece of the walk-forward margin
(abs_home, home points) and whether it pushes WITH or AGAINST that arm's disagreement with
the line (abs_push = abs_home * sign(m_wf - line); "against" at -0.5 or below, "with" at
+0.5 or above, "neutral" between). Scored separately in --report.

TANK ARM (D311, prereg amendment 5, logged from 2026-12-23; a separate paper tally, changes no
booked bet): each priced game also stores the tanking piece of the walk-forward margin
(tank_home, home points; exactly 0 until a team has played 55 games). When it is 2 points or
more the arm takes that piece's side at the best number in the same snapshot, flat 1 unit
(T2); 1 to 2 points is logged at stake 0 (T1). Columns tank_home, tk_*.

FAVOURITE ARM (D314, prereg amendment 6, logged from 2026-12-24; a separate paper tally, changes
no booked bet): when the walk-forward arm's side is a favourite laying 3 or more points at the
consensus line and its gap is 2 to 5 points, the arm takes that side at the walk-forward arm's own
best number (wf_side, wf_taken, wf_price), flat 1 unit (fv_bucket 'F2'). Every priced game also
stores gs_edge, the gap after the model is rescaled to the line's scale (logged only).

UNDERDOG MONEYLINE ARM (D314, prereg amendment 7, logged from 2026-12-24; a separate paper tally,
changes no booked bet): when the walk-forward arm's side is an underdog getting 3 or more points
and its gap is 3 points or more, the arm takes that side to win outright at the best moneyline
among the major sportsbooks in the free multi-book log (data/raw/an_lines, newest poll at most 15
minutes old), flat 1 unit (ml_bucket 'M3'); a gap of 2 to 3 is logged at stake 0 ('M2').
Columns ml_bucket, ml_book, ml_price, ml_med, ml_n, and ml_close_p (filled at settlement).

AGREEMENT MARK (D317, prereg amendment 8, logged from 2026-12-31, never booked, changes no bet):
each priced game also stores a market-anchored margin (scripts/anchored_mark.py: player and team
values learned from earlier closing lines, tonight's expected line-up) and whether it agrees with
the walk-forward arm's side: an_push is the anchored gap from the consensus line signed toward
that side; 'agrees' at 4.14 points or more, 'half' at 2.07 or more, 'not' below. Columns an_m,
an_bav, an_mem, an_push, an_flag. Scored separately in --report on the booked bets.

LEARNED ARM (D319, prereg amendment 9, logged from 2027-01-01, never booked, changes no bet): each
priced game also stores a learned piece (scripts/learned_piece.py: ridge plus boosted trees on
market-blind team and roster columns, taught by EARLIER seasons' closing lines, lp_dist, or by
earlier seasons' results, lp_res) and the line-up stack's margin without it (lp_base), with lp_dist
(lp_m) and with lp_res (lp_m_res). The arm takes lp_m's side at the best number in the same
snapshot: 'L5' at a gap of 4.55 points or more (the backtest's volume of the 5+ rule), 'L3' at
2.73 or more, 'L0' below; always stake 0. Columns lp_dist, lp_res, lp_base, lp_m, lp_m_res,
lp_bucket, lp_side, lp_book, lp_taken, lp_price. lp_m is not market-blind (closing lines of earlier
seasons taught it); lp_m_res is.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import statistics
import sys
import warnings
from pathlib import Path
from zoneinfo import ZoneInfo

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

from nbapred.config import RAW_ODDS  # noqa: E402

ET = ZoneInfo("America/New_York")
UTC = dt.timezone.utc
EARLY_ODDS = RAW_ODDS.parent / "odds_early"     # scripts/poll_early_lines.py
MIN_BOOKS = 2
MIN_LEAD_H = 12.0
WINDOW_OPENS_ET = 17          # the day before, after the 5PM injury report
BOOK_AT = 5.0
SHADOW_AT = 3.0
MAX_QUOTE_AGE_MIN = 45        # live only: do not book a price we could no longer get
REPORT_LAG_MIN = 10           # a report counts only if stamped this long before the quote
SEASON = "2026-27"

SCHEMA = """CREATE TABLE IF NOT EXISTS early_paper (
    booked_ts TIMESTAMPTZ, quote_ts TIMESTAMPTZ, game_date DATE, home VARCHAR, away VARCHAR,
    event_id VARCHAR, commence_ts TIMESTAMPTZ, lead_hours DOUBLE, n_books INTEGER,
    m_model DOUBLE, m_line DOUBLE, edge DOUBLE, bucket VARCHAR, side VARCHAR,
    book VARCHAR, taken_margin DOUBLE, price_decimal DOUBLE, stake_units DOUBLE,
    eo_home DOUBLE, eo_away DOUBLE, report_ts TIMESTAMPTZ, detail VARCHAR,
    m_close DOUBLE, clv_pts DOUBLE, margin_actual INTEGER, outcome INTEGER,
    pnl_units DOUBLE, settled_ts TIMESTAMPTZ,
    PRIMARY KEY (game_date, home, away))"""
COLS = ["booked_ts", "quote_ts", "game_date", "home", "away", "event_id", "commence_ts",
        "lead_hours", "n_books", "m_model", "m_line", "edge", "bucket", "side", "book",
        "taken_margin", "price_decimal", "stake_units", "eo_home", "eo_away", "report_ts",
        "detail", "m_wf", "wf_bucket", "wf_side", "wf_book", "wf_taken", "wf_price",
        "abs_home", "abs_push", "abs_flag",
        "arm", "dz_edge", "dz_bucket", "dz_side", "dz_book", "dz_taken", "dz_price",
        "tank_home", "tk_bucket", "tk_side", "tk_book", "tk_taken", "tk_price",
        "gs_edge", "fv_bucket", "ml_bucket", "ml_book", "ml_price", "ml_med", "ml_n",
        "an_m", "an_bav", "an_mem", "an_push", "an_flag",
        "lp_dist", "lp_res", "lp_base", "lp_m", "lp_m_res", "lp_bucket", "lp_side", "lp_book",
        "lp_taken", "lp_price"]
WF_COLS = (("m_wf", "DOUBLE"), ("wf_bucket", "VARCHAR"), ("wf_side", "VARCHAR"),
           ("wf_book", "VARCHAR"), ("wf_taken", "DOUBLE"), ("wf_price", "DOUBLE"),
           ("abs_home", "DOUBLE"), ("abs_push", "DOUBLE"), ("abs_flag", "VARCHAR"),
           ("arm", "VARCHAR"), ("dz_edge", "DOUBLE"), ("dz_bucket", "VARCHAR"), ("dz_side", "VARCHAR"),
           ("dz_book", "VARCHAR"), ("dz_taken", "DOUBLE"), ("dz_price", "DOUBLE"),
           ("tank_home", "DOUBLE"), ("tk_bucket", "VARCHAR"), ("tk_side", "VARCHAR"),
           ("tk_book", "VARCHAR"), ("tk_taken", "DOUBLE"), ("tk_price", "DOUBLE"),
           ("gs_edge", "DOUBLE"), ("fv_bucket", "VARCHAR"), ("ml_bucket", "VARCHAR"),
           ("ml_book", "VARCHAR"), ("ml_price", "DOUBLE"), ("ml_med", "DOUBLE"), ("ml_n", "INTEGER"),
           ("ml_close_p", "DOUBLE"), ("an_m", "DOUBLE"), ("an_bav", "DOUBLE"), ("an_mem", "DOUBLE"),
           ("an_push", "DOUBLE"), ("an_flag", "VARCHAR"), ("lp_dist", "DOUBLE"), ("lp_res", "DOUBLE"),
           ("lp_base", "DOUBLE"), ("lp_m", "DOUBLE"), ("lp_m_res", "DOUBLE"), ("lp_bucket", "VARCHAR"),
           ("lp_side", "VARCHAR"), ("lp_book", "VARCHAR"), ("lp_taken", "DOUBLE"),
           ("lp_price", "DOUBLE"))   # every column added after the first schema, in order
BOOK_ARM = "wf"               # D305: which arm a row books; "design" restores the summed pieces
ABS_AT = 0.5                  # points; frozen for 2026-27 (prereg amendment 2)
TANK_AT = 2.0                 # points of the tanking piece; frozen for 2026-27 (prereg amendment 5)
TANK_SHADOW_AT = 1.0
WF_WEIGHTS = ROOT / "data" / "spread_piece_weights_wf.json"
# FAVOURITE ARM and rescaled gap (D314, prereg amendment 6); frozen for 2026-27
FAV_LAY = 3.0                 # points the arm's side must be laying at the consensus line
FAV_AT = 2.0                  # gap from here up to BOOK_AT (5+ is already the booked rule)
GS_KAPPA, GS_A = 0.857, 0.31  # model margin = GS_A + GS_KAPPA x opener on 2012-26 (16,842 games)
# UNDERDOG MONEYLINE ARM (D314, prereg amendment 7); frozen for 2026-27
ML_GET = 3.0                  # points the arm's side must be getting at the consensus line
ML_AT = 3.0                   # gap for a 1-unit bet
ML_SHADOW_AT = 2.0            # gap 2 to 3: logged at stake 0
ML_MIN_BOOKS = 3
ML_MAX_FROM_MEDIAN = 0.06     # of implied probability; further from the books' median is a stale quote
# LEARNED ARM (D319, prereg amendment 9); frozen for 2026-27
LP_AT = 4.55                  # gap of the learned stack with the 5+ rule's volume on 2013-26 (1,062 of 15,605)
LP_SHADOW_AT = 2.73           # three fifths of it, as 3 is of 5
AN_LINES = ROOT / "data" / "raw" / "an_lines"      # scripts/poll_an_lines.py, every 10 minutes
AN_MAX_AGE_MIN = 15
AN_BOOKS = {68: "DraftKings", 69: "FanDuel", 75: "BetMGM", 123: "Caesars", 79: "bet365",
            2988: "Fanatics", 2724: "HardRock", 4620: "theScore", 71: "BetRivers"}
AN_FAMILY = {1929: 71, 873: 71, 1238: 71}          # Parx, Play Gun Lake, LeoVegas: BetRivers' supplier
AN_ABBREV = {"GS": "GSW", "NO": "NOP", "NY": "NYK", "SA": "SAS", "UTAH": "UTA", "WSH": "WAS",
             "PHO": "PHX"}
_AN_TS = re.compile(rb'\{"snapshot_ts":"([^"]+)"')
_AN_CACHE: dict = {}


def wf_weights() -> dict | None:
    try:
        return json.loads(WF_WEIGHTS.read_text())
    except Exception:  # noqa: BLE001 -- the side arm must never stop the registered one
        return None


def wf_margin(c: dict, w: dict) -> float:
    """Intercept + one weight per piece; `other` is the late-state and absence terms."""
    x = (c["ff"], c["comp"], c["sched"], c["tank"], c["late"] + c.get("absence", 0.0))
    return float(w["intercept"] + sum(wi * xi for wi, xi in zip(w["weights"], x)))


def abs_piece(c: dict, w: dict) -> float:
    """The absence piece of the walk-forward margin, in home points (weight times term)."""
    return float(w["weights"][4] * (c["late"] + c.get("absence", 0.0)))


def tank_piece(c: dict, w: dict) -> float:
    """The tanking piece of the walk-forward margin, in home points (weight times term)."""
    return float(w["weights"][3] * c["tank"])


def tank_choice(tank_home: float | None, books: dict) -> dict | None:
    """The tank arm's bet (D311): the tanking piece's own side at the best number for it.
    None when the piece is under the shadow threshold (always, before a team's 55th game)."""
    if tank_home is None or abs(tank_home) < TANK_SHADOW_AT:
        return None
    side = "home" if tank_home > 0 else "away"
    book, taken, price = best_number(side, books)
    return dict(bucket="T2" if abs(tank_home) >= TANK_AT else "T1", side=side, book=book,
                taken_margin=taken, price=price)


def rescaled_gap(m_wf: float | None, m_line: float | None) -> float | None:
    """The walk-forward margin put on the line's scale, minus the line (logged only)."""
    if m_wf is None or m_line is None:
        return None
    return (m_wf - GS_A) / GS_KAPPA - m_line


def fav_choice(w: dict | None) -> str | None:
    """'F2' when the walk-forward arm's side lays FAV_LAY or more and its gap is FAV_AT up to BOOK_AT."""
    if w is None:
        return None
    laying = w["m_line"] if w["side"] == "home" else -w["m_line"]
    return "F2" if laying >= FAV_LAY and FAV_AT <= abs(w["edge"]) < BOOK_AT else None


def _an_polls(day: str) -> list:
    """[(snapshot time, raw line)] of one day's multi-book log, oldest first."""
    if day not in _AN_CACHE:
        out, path = [], AN_LINES / f"{day}.jsonl"
        if path.exists():
            for raw in path.read_bytes().split(b"\n"):
                m = _AN_TS.match(raw[:90])
                if m:
                    try:
                        out.append((dt.datetime.fromisoformat(m.group(1).decode()), raw))
                    except ValueError:
                        pass
        _AN_CACHE[day] = out
    return _AN_CACHE[day]


def an_poll(at: dt.datetime, max_age_min: float = AN_MAX_AGE_MIN) -> dict | None:
    """The newest poll of the multi-book log at or before `at`, if it is at most `max_age_min`
    old. Never raises: with no usable poll the moneyline arm logs nothing for the game."""
    try:
        day = at.astimezone(ET).date()
        for d in (day, day - dt.timedelta(days=1)):
            for ts, raw in reversed(_an_polls(str(d))):
                if ts <= at:
                    return json.loads(raw) if (at - ts).total_seconds() <= max_age_min * 60 else None
    except Exception as ex:  # noqa: BLE001 -- side arm only
        print(f"[EARLY] multi-book log unreadable: {str(ex)[:100]}")
    return None


def _dec(american) -> float | None:
    try:
        a = float(american)
    except (TypeError, ValueError):
        return None
    return None if a == 0 else 1 + a / 100.0 if a > 0 else 1 + 100.0 / abs(a)


def ml_quotes(poll: dict | None, home: str, away: str, tip: dt.datetime) -> dict:
    """{book: (home decimal, away decimal)} for the major books' moneylines on this game."""
    out: dict = {}
    for g in (poll or {}).get("games", []):
        try:
            same = (AN_ABBREV.get(g["home"], g["home"]) == home
                    and AN_ABBREV.get(g["away"], g["away"]) == away
                    and abs((dt.datetime.fromisoformat(g["tip"]) - tip).total_seconds()) < 6 * 3600)
        except (KeyError, TypeError, ValueError):
            continue
        if not same:
            continue
        for bid, v in (g.get("books") or {}).items():
            try:
                b = AN_FAMILY.get(int(bid), int(bid))
            except ValueError:
                continue
            h, a = _dec(v.get("ml_h")), _dec(v.get("ml_a"))
            if b not in AN_BOOKS or AN_BOOKS[b] in out or h is None or a is None:
                continue
            if 1.0 < 1 / h + 1 / a < 1.10:           # a two-sided market with a book's margin
                out[AN_BOOKS[b]] = (h, a)
    return out


def ml_pick(quotes: dict, side: str) -> dict | None:
    """Best and median moneyline for `side` among the books within ML_MAX_FROM_MEDIAN of their
    median implied probability; `fair` is the median probability with each book's margin removed."""
    i = 0 if side == "home" else 1
    if len(quotes) < ML_MIN_BOOKS:
        return None
    mid = statistics.median(1 / q[i] for q in quotes.values())
    ok = {b: q for b, q in quotes.items() if abs(1 / q[i] - mid) <= ML_MAX_FROM_MEDIAN}
    if len(ok) < ML_MIN_BOOKS:
        return None
    book = max(ok, key=lambda b: ok[b][i])
    return dict(book=book, price=ok[book][i], med=statistics.median(q[i] for q in ok.values()),
                n=len(ok), fair=statistics.median((1 / q[i]) / (1 / q[0] + 1 / q[1]) for q in ok.values()))


def ml_choice(w: dict | None, quotes: dict) -> dict | None:
    """The underdog moneyline arm's bet (D314): the walk-forward arm's side to win outright, when
    that side is getting ML_GET or more points and the gap is ML_SHADOW_AT or more."""
    if w is None:
        return None
    getting = -w["m_line"] if w["side"] == "home" else w["m_line"]
    if getting < ML_GET or abs(w["edge"]) < ML_SHADOW_AT:
        return None
    p = ml_pick(quotes, w["side"])
    if p is None or p["fair"] >= 0.5:               # the log does not show this side as an underdog
        return None
    return dict(bucket="M3" if abs(w["edge"]) >= ML_AT else "M2", **p)


def ml_settle(side: str, price: float, margin: int, close_p: float | None = None) -> dict:
    """A 1-unit moneyline: won when the side wins outright. `value` is the bet's expected return
    at the closing no-margin probability (the low-noise read)."""
    won = int(margin > 0) if side == "home" else int(margin < 0)
    return dict(outcome=won, pnl=(price - 1) if won else -1.0,
                value=None if close_p is None else close_p * price - 1)


def an_mark(an: dict | None, w: dict | None) -> tuple:
    """(push, flag) of the agreement mark (D317): the anchored gap from the consensus line, signed
    toward the walk-forward arm's side; thresholds frozen in data/anchored_params.json."""
    if an is None or w is None:
        return None, None
    try:
        import anchored_mark as am
        return am.mark(an["m"], w["m_line"], w["edge"], am.params())
    except Exception:  # noqa: BLE001 -- side mark only
        return None, None


def lp_choice(lr: dict | None, books: dict) -> dict | None:
    """The learned arm's pick (D319): side of the learned stack's margin against the consensus
    line, at the best number for that side. Logged at stake 0 whatever the gap."""
    if lr is None or lr.get("m") is None or lr["m"] != lr["m"] or abs(lr["m"]) == float("inf"):
        return None                       # no margin, or not a number: no pick, no columns
    c = choose(lr["m"], books)
    a = abs(c["edge"])
    return dict(bucket="L5" if a >= LP_AT else "L3" if a >= LP_SHADOW_AT else "L0", side=c["side"],
                book=c["book"], taken_margin=c["taken_margin"], price=c["price"], edge=c["edge"])


def abs_mark(abs_home: float | None, gap: float | None) -> tuple:
    """(push, flag): the absence piece signed by the direction of `gap` (model - line)."""
    if abs_home is None or gap is None or gap == 0:
        return None, None
    push = abs_home if gap > 0 else -abs_home
    return push, "against" if push <= -ABS_AT else "with" if push >= ABS_AT else "neutral"


def _ts(s: str) -> dt.datetime:
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def spread_snapshots(days: list[str]) -> dict:
    """{(home_name, away_name, tip): [(snapshot_ts, event_id, {book: (home_point,
    home_price, away_price)})]} from the raw odds log, oldest first."""
    out: dict = {}
    paths = [folder / f"{d}.jsonl" for d in days for folder in (RAW_ODDS, EARLY_ODDS)]
    for path in paths:
        if not path.exists():
            continue
        for line in path.read_text().splitlines():
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if rec.get("kind") not in (None, "main") or not isinstance(rec.get("data"), list):
                continue
            snap = _ts(rec["snapshot_ts"])
            for ev in rec["data"]:
                books = {}
                for b in ev.get("bookmakers", []):
                    for m in b.get("markets", []):
                        if m.get("key") != "spreads":
                            continue
                        o = {x["name"]: x for x in m.get("outcomes", [])}
                        h, a = o.get(ev["home_team"]), o.get(ev["away_team"])
                        if h and a and h.get("point") is not None:
                            books[b["key"]] = (float(h["point"]), float(h["price"]),
                                               float(a["price"]))
                if books:
                    key = (ev["home_team"], ev["away_team"], _ts(ev["commence_time"]))
                    out.setdefault(key, []).append((snap, ev.get("id"), books))
    for v in out.values():
        v.sort(key=lambda x: x[0])
    return out


def window(tip: dt.datetime) -> tuple[dt.datetime, dt.datetime]:
    day_before = tip.astimezone(ET).date() - dt.timedelta(days=1)
    opens = dt.datetime(day_before.year, day_before.month, day_before.day,
                        WINDOW_OPENS_ET, tzinfo=ET)
    return opens, tip - dt.timedelta(hours=MIN_LEAD_H)


def first_in_window(snaps: list, tip: dt.datetime):
    lo, hi = window(tip)
    for snap, ev, books in snaps:
        if lo <= snap <= hi and len(books) >= MIN_BOOKS:
            return snap, ev, books
    return None


def consensus_margin(books: dict) -> float:
    """Home margin the market expects: minus the median home spread."""
    return -statistics.median(p for p, _, _ in books.values())


def best_number(side: str, books: dict) -> tuple:
    """(book, taken margin, price) of the best number on offer for `side`."""
    if side == "home":      # most points for the home side, then the best price
        book, (pt, hp, _ap) = max(books.items(), key=lambda kv: (kv[1][0], kv[1][1]))
        return book, -pt, hp            # home must win by more than `taken`
    # the away side gets -home_point; want home_point smallest
    book, (pt, _hp, ap) = min(books.items(), key=lambda kv: (kv[1][0], -kv[1][2]))
    return book, -pt, ap                # home must win by less than `taken`


def choose(m_model: float, books: dict) -> dict:
    """Side, bucket and the best number for that side."""
    m_line = consensus_margin(books)
    edge = m_model - m_line
    side = "home" if edge > 0 else "away"
    book, taken, price = best_number(side, books)
    a = abs(edge)
    bucket = "E5" if a >= BOOK_AT else "E3" if a >= SHADOW_AT else "E0"
    return dict(m_line=m_line, edge=edge, side=side, book=book, taken_margin=taken,
                price=price, bucket=bucket, stake=1.0 if bucket == "E5" else 0.0)


def settle_one(side: str, taken: float, price: float, stake: float, margin: int,
               m_close: float | None) -> dict:
    """outcome 1 win / 0 loss / None push. clv_pts > 0 means the close moved our way."""
    diff = (margin - taken) if side == "home" else (taken - margin)
    outcome = None if diff == 0 else int(diff > 0)
    pnl = 0.0 if outcome is None or not stake else stake * (price - 1) if outcome else -stake
    clv = None if m_close is None else (m_close - taken if side == "home" else taken - m_close)
    return dict(outcome=outcome, pnl=pnl, clv_pts=clv)


def price_games(con, day: dt.date, games: list, quote_ts: dict, played_prev: set) -> dict:
    """{(home_id, away_id): (model margin, expected outs home, away, report_ts, m_wf, abs_home,
    tank_home, anchored, learned)}; `anchored` is the market-anchored model's dict or None (D317),
    `learned` the learned piece's dict or None (D319).
    `games` = [(key, home_id, away_id)]; `played_prev` = teams that play the day before.
    Each game sees only reports stamped REPORT_LAG_MIN before ITS OWN quote, so the
    model never knows more than the price it is compared with."""
    from nbapred.availability import assemble
    from nbapred.model.composition import CompositionModel
    from nbapred.model.production import fit_production
    from nbapred.model.tanking import get_tank_model
    get_tank_model(con, virtual_games=[(SEASON, t, day) for _, h, a in games for t in (h, a)])
    model = fit_production(con, SEASON, before=day)
    comp = CompositionModel(con, before=day)
    wf = wf_weights()
    abbrev = dict(con.execute("""SELECT team_id, arg_max(team_abbrev, game_date)
        FROM nba_games WHERE game_id LIKE '002%' GROUP BY 1""").fetchall())
    out, outs, parts = {}, {}, {}
    for key, h, a in games:
        as_of = quote_ts[key] - dt.timedelta(minutes=REPORT_LAG_MIN)
        av = assemble(con, day, [(key, h, a)], comp, abbrev, view="post", as_of=as_of)
        o = av["outs"][key]
        m = model.margin(h, a, o.get(h), o.get(a), day, h in played_prev, a in played_prev)
        try:
            pieces = model.margin_components(h, a, o.get(h), o.get(a), day,
                                             h in played_prev, a in played_prev)
            m_wf, ab, tk = wf_margin(pieces, wf), abs_piece(pieces, wf), tank_piece(pieces, wf)
            outs[(h, a)], parts[(h, a)] = o, pieces
        except Exception:  # noqa: BLE001 -- side arms only
            m_wf = ab = tk = None
        out[(h, a)] = (float(m), sum(o.get(h, {}).values()), sum(o.get(a, {}).values()),
                       av["report_ts"], m_wf, ab, tk)
    try:                                  # D317: market-anchored margin, logged only
        import anchored_mark as am
        an = am.price(con, SEASON, day, list(parts), outs, parts, model, spread_snapshots,
                      consensus_margin, _teams()[0])
    except Exception as ex:  # noqa: BLE001 -- side mark only; never stops the booked arm
        print(f"[EARLY] anchored mark not computed: {type(ex).__name__}: {str(ex)[:120]}")
        an = {}
    try:                                  # D319: learned piece, logged only
        import learned_piece as lpm
        lrn = lpm.price(con, SEASON, day, list(parts), outs, parts, played_prev)
    except Exception as ex:  # noqa: BLE001 -- side arm only; never stops the booked arm
        print(f"[EARLY] learned piece not computed: {type(ex).__name__}: {str(ex)[:120]}")
        lrn = {}
    return {k: v + (an.get(k), lrn.get(k)) for k, v in out.items()}


def _teams():
    from nba_api.stats.static import teams as T
    t = T.get_teams()
    return ({x["full_name"]: x["id"] for x in t}, {x["id"]: x["abbreviation"] for x in t})


def _row(now, snap, ev, tip, books, c, priced, home_ab, away_ab, poll=None) -> list:
    m, eo_h, eo_a, rts, m_wf, ab, tk, an, lr = priced
    t = tank_choice(tk, books)
    try:
        lc = lp_choice(lr, books)
    except Exception:  # noqa: BLE001 -- side arm only
        lc = None
    w = choose(m_wf, books) if m_wf is not None else None
    try:
        ml = ml_choice(w, ml_quotes(poll, home_ab, away_ab, tip))
    except Exception:  # noqa: BLE001 -- side arm only
        ml = None
    push, flag = abs_mark(ab, w["edge"] if w else None)
    an_push, an_flag = an_mark(an, w)
    booked_wf = BOOK_ARM == "wf" and w is not None
    b = w if booked_wf else c                    # the arm this row books (D305)
    return [now, snap, tip.astimezone(ET).date(), home_ab, away_ab, ev, tip,
            (tip - snap).total_seconds() / 3600, len(books), m, b["m_line"], b["edge"],
            b["bucket"], b["side"], b["book"], b["taken_margin"], b["price"], b["stake"],
            eo_h, eo_a, rts, "stack=D305" if booked_wf else "stack=D265", m_wf] + (
                [w["bucket"], w["side"], w["book"], w["taken_margin"], w["price"]] if w
                else [None] * 5) + [ab, push, flag] + (
                ["wf", c["edge"], c["bucket"], c["side"], c["book"], c["taken_margin"], c["price"]]
                if booked_wf else ["design"] + [None] * 6) + [tk] + (
                [t["bucket"], t["side"], t["book"], t["taken_margin"], t["price"]] if t
                else [None] * 5) + [rescaled_gap(m_wf, w["m_line"]) if w else None, fav_choice(w)] + (
                [ml["bucket"], ml["book"], ml["price"], ml["med"], ml["n"]] if ml else [None] * 5) + (
                [an["m"], an["blind_av"], an["mem"], an_push, an_flag] if an else [None] * 5) + (
                [lr.get("dist"), lr.get("res"), lr.get("base"), lr.get("m"), lr.get("m_res"),
                 lc["bucket"], lc["side"], lc["book"], lc["taken_margin"], lc["price"]]
                if lc else [None] * 10)


def scan(dry: bool = False) -> int:
    """`dry` prints what would be logged and writes nothing."""
    import bet_engine as be
    now = dt.datetime.now(UTC)
    today = now.astimezone(ET).date()
    days = [str(today + dt.timedelta(days=k)) for k in (-2, -1, 0, 1)]
    snaps = spread_snapshots(days)
    name2id, id2ab = _teams()
    con = be._connect(read_only=True)
    try:
        have = {(str(r[0]), r[1], r[2]) for r in con.execute(
            "SELECT game_date, home, away FROM early_paper").fetchall()}
    except Exception:  # noqa: BLE001 -- first run
        have = set()
    todo = []
    for (hn, an, tip), s in snaps.items():
        h, a = name2id.get(hn), name2id.get(an)
        gd = tip.astimezone(ET).date()
        if h is None or a is None or (str(gd), id2ab[h], id2ab[a]) in have:
            continue
        lo, hi = window(tip)
        snap, ev, books = s[-1]
        age = (now - snap).total_seconds() / 60
        if not (lo <= now <= hi) or len(books) < MIN_BOOKS or age > MAX_QUOTE_AGE_MIN:
            continue
        todo.append((gd, h, a, tip, snap, ev, books))
    if not todo:
        con.close()
        print(f"[EARLY] nothing newly in window ({len(have)} games on record)")
        return 0
    rows = []
    poll = an_poll(now)          # moneylines for the underdog arm; None when the log has no fresh poll
    from nbapred.engine.slate import non_regular_on
    for gd in sorted({t[0] for t in todo}):
        # Regular season only, as in the backtest and the moneyline engine (D178, D306).
        skip = non_regular_on(gd)
        for t in todo:
            if t[0] == gd and (t[1], t[2]) in skip:
                print(f"  [EARLY] {id2ab[t[2]]}@{id2ab[t[1]]} {gd} is not a regular-season "
                      f"game, not priced")
        batch = [t for t in todo if t[0] == gd and (t[1], t[2]) not in skip]
        if not batch:
            continue
        prev = gd - dt.timedelta(days=1)
        played_prev = {r[0] for r in con.execute("""SELECT DISTINCT team_id FROM nba_games
            WHERE game_date = ? AND game_id LIKE '002%'""", [prev]).fetchall()}
        for (hn, an, tip) in snaps:      # the schedule itself, when results are not in yet
            if tip.astimezone(ET).date() == prev:
                played_prev |= {name2id.get(hn), name2id.get(an)}
        priced = price_games(con, gd, [((h, a), h, a) for _, h, a, *_ in batch],
                             {(h, a): snap for _, h, a, _t, snap, *_ in batch}, played_prev)
        for _gd, h, a, tip, snap, ev, books in batch:
            c = choose(priced[(h, a)][0], books)
            rows.append(_row(now, snap, ev, tip, books, c, priced[(h, a)], id2ab[h], id2ab[a], poll))
            r_ = rows[-1]
            print(f"  [EARLY] {id2ab[a]}@{id2ab[h]} {gd} {r_[31]} arm: model "
                  f"{(r_[22] if r_[31] == 'wf' else r_[9]):+.1f} line "
                  f"{r_[10]:+.1f} edge {r_[11]:+.1f} -> {r_[12]} {r_[13]} "
                  f"{r_[15]:+.1f} @{r_[16]:.2f} {r_[14]} k={len(books)} "
                  f"lead {(tip - snap).total_seconds() / 3600:.0f}h"
                  + (f" | summed pieces {r_[9]:+.1f} -> {r_[33]} {r_[34]}" if r_[31] == "wf" else
                     "" if r_[22] is None else f" | wf {r_[22]:+.1f} -> {r_[23]} {r_[24]}")
                  + ("" if rows[-1][30] is None else
                     f" | absences {rows[-1][29]:+.2f} {rows[-1][30]}")
                  + ("" if r_[39] is None else
                     f" | tank {r_[38]:+.2f} -> {r_[39]} {r_[40]} {r_[42]:+.1f} @{r_[43]:.2f}")
                  + ("" if r_[45] is None else f" | favourite arm {r_[45]} {r_[24]} {r_[26]:+.1f}")
                  + ("" if r_[46] is None else
                     f" | underdog moneyline {r_[46]} {r_[24]} @{r_[48]:.2f} {r_[47]} "
                     f"(median {r_[49]:.2f}, k={r_[50]})")
                  + ("" if r_[51] is None else
                     f" | anchored {r_[51]:+.1f} push {r_[54]:+.1f} {r_[55]}")
                  + ("" if r_[59] is None else
                     f" | learned {r_[59]:+.1f} (piece {r_[56]:+.2f}) -> {r_[61]} {r_[62]}"))
    con.close()
    if dry:
        print(f"[EARLY] DRY RUN: {len(rows)} games priced, "
              f"{sum(r[17] > 0 for r in rows)} would be booked, nothing written")
        return len(rows)
    w = be._write_retry()
    w.execute(SCHEMA)
    _ensure_cols(w)
    w.executemany("INSERT OR IGNORE INTO early_paper (" + ",".join(COLS) + ") VALUES ("
                  + ",".join("?" * len(COLS)) + ")", rows)
    w.close()
    print(f"[EARLY] logged {len(rows)} games, {sum(r[17] > 0 for r in rows)} booked"
          + (f", {sum(r[39] == 'T2' for r in rows)} in the tank arm"
             if any(r[39] for r in rows) else "")
          + f", {sum(r[45] == 'F2' for r in rows)} in the favourite arm, "
            f"{sum(r[46] == 'M3' for r in rows)} in the underdog moneyline arm"
          + ("" if poll is not None else " (no fresh multi-book poll: no moneylines)")
          + f"; agreement mark on {sum(r[55] is not None for r in rows)}"
          + f"; learned arm on {sum(r[61] is not None for r in rows)}")
    return len(rows)


def _ensure_cols(w) -> None:
    for col, typ in WF_COLS:
        w.execute(f"ALTER TABLE early_paper ADD COLUMN IF NOT EXISTS {col} {typ}")


def ml_close_prob(home: str, away: str, tip: dt.datetime, side: str) -> float | None:
    """No-margin probability of `side` at the major books in the last poll that still lists the
    game (the log drops a game at its scheduled tip), at most an hour before tip. None when the
    log has none."""
    try:
        for back in range(0, 60, 10):
            at = tip - dt.timedelta(minutes=back, seconds=1)
            p = ml_pick(ml_quotes(an_poll(at), home, away, tip), side)
            if p is not None:
                return float(p["fair"])
    except Exception:  # noqa: BLE001 -- side arm only
        pass
    return None


def settle() -> int:
    import bet_engine as be
    today = dt.datetime.now(ET).date()
    con = be._connect(read_only=True)
    try:
        open_rows = con.execute("""SELECT game_date, home, away, side, taken_margin,
            price_decimal, stake_units, commence_ts FROM early_paper
            WHERE settled_ts IS NULL AND game_date < ?""", [today]).fetchall()
    except Exception:  # noqa: BLE001
        open_rows = []
    if not open_rows:
        con.close()
        print("[EARLY] nothing to settle")
        return 0
    name2id, id2ab = _teams()
    ab2name = {id2ab[i]: n for n, i in name2id.items()}
    days = sorted({str(r[0] + dt.timedelta(days=k)) for r in open_rows for k in (-1, 0, 1)})
    snaps = spread_snapshots(days)
    ups, voids = [], []
    for gd, home, away, side, taken, price, stake, tip in open_rows:
        res = con.execute("""SELECT max(CASE WHEN is_home THEN pts END),
                max(CASE WHEN NOT is_home THEN pts END) FROM nba_games
            WHERE game_date = ? AND game_id LIKE '002%' AND wl IS NOT NULL
              AND matchup LIKE ?""", [gd, f"%{away}%{home}%"]).fetchone()
        if not res or res[0] is None or res[1] is None:
            res = con.execute("""SELECT max(CASE WHEN h.is_home THEN h.pts END), max(a.pts)
                FROM nba_games h JOIN nba_games a USING (game_id)
                WHERE h.game_date = ? AND h.game_id LIKE '002%' AND h.wl IS NOT NULL
                  AND h.is_home AND NOT a.is_home AND h.team_abbrev = ? AND a.team_abbrev = ?""",
                              [gd, home, away]).fetchone()
        if not res or res[0] is None or res[1] is None:
            # Played, but not as a regular-season game (NBA Cup final, playoffs): outside
            # the games the rule is defined on, so the row is voided, never graded (D306).
            if con.execute("""SELECT count(*) FROM nba_games WHERE game_date = ?
                    AND game_id NOT LIKE '002%' AND wl IS NOT NULL
                    AND team_abbrev IN (?, ?)""", [gd, home, away]).fetchone()[0] >= 2:
                voids.append([dt.datetime.now(UTC), gd, home, away])
            continue
        margin = int(res[0] - res[1])
        m_close = None
        for (hn, an, t), s in snaps.items():
            if hn == ab2name.get(home) and an == ab2name.get(away) and \
                    abs((t - tip).total_seconds()) < 12 * 3600:
                pre = [x for x in s if x[0] < t and len(x[2]) >= MIN_BOOKS]
                if pre:
                    m_close = consensus_margin(pre[-1][2])
        r = settle_one(side, taken, price, stake, margin, m_close)
        ups.append([m_close, r["clv_pts"], margin, r["outcome"], r["pnl"],
                    dt.datetime.now(UTC), gd, home, away])
    con.close()
    if ups:
        w = be._write_retry()
        w.executemany("""UPDATE early_paper SET m_close=?, clv_pts=?, margin_actual=?,
            outcome=?, pnl_units=?, settled_ts=? WHERE game_date=? AND home=? AND away=?""", ups)
        w.close()
    if voids:
        w = be._write_retry()
        _ensure_cols(w)
        w.executemany("""UPDATE early_paper SET bucket='VOID', stake_units=0, pnl_units=0,
            wf_bucket=NULL, dz_bucket=NULL, abs_flag=NULL, tk_bucket=NULL, fv_bucket=NULL,
            ml_bucket=NULL, an_flag=NULL, lp_bucket=NULL, settled_ts=?,
            detail = detail || ' | void: not a regular-season game'
            WHERE game_date=? AND home=? AND away=?""", voids)
        w.close()
        print(f"[EARLY] voided {len(voids)} (not regular-season games)")
    print(f"[EARLY] settled {len(ups)}/{len(open_rows)}")
    _settle_ml_close(be, today)
    return len(ups)


def _settle_ml_close(be, today) -> None:
    """Underdog moneyline arm: store the closing no-margin probability of each bet's side."""
    con = be._connect(read_only=True)
    try:
        todo = con.execute("""SELECT game_date, home, away, wf_side, commence_ts FROM early_paper
            WHERE ml_bucket IS NOT NULL AND ml_close_p IS NULL AND game_date < ?
              AND game_date >= ?""", [today, today - dt.timedelta(days=3)]).fetchall()
    except Exception:  # noqa: BLE001 -- columns not added yet
        todo = []
    con.close()
    ups = [[p, gd, home, away] for gd, home, away, side, tip in todo
           if (p := ml_close_prob(home, away, tip, side)) is not None]
    if ups:
        w = be._write_retry()
        w.executemany("UPDATE early_paper SET ml_close_p=? WHERE game_date=? AND home=? AND away=?", ups)
        w.close()
        print(f"[EARLY] closing moneyline probability stored for {len(ups)}/{len(todo)}")


def report() -> None:
    import bet_engine as be
    con = be._connect(read_only=True)
    try:
        rows = con.execute("""SELECT bucket, count(*), count(outcome),
            avg(outcome), sum(pnl_units), sum(stake_units) FILTER (WHERE settled_ts IS NOT NULL),
            avg(clv_pts), count(clv_pts), avg(lead_hours), avg(n_books)
            FROM early_paper GROUP BY 1 ORDER BY 1 DESC""").fetchall()
    except Exception:  # noqa: BLE001
        rows = []
    try:
        split = con.execute("""SELECT CASE WHEN arm = 'wf' THEN 'walk-forward weights (from 2026-12-11)'
                ELSE 'summed pieces (to 2026-12-10)' END, count(*), count(outcome), sum(outcome),
            sum(pnl_units), avg(clv_pts), count(clv_pts) FROM early_paper WHERE bucket = 'E5'
            GROUP BY 1 ORDER BY 1""").fetchall()
        dz = con.execute("""SELECT dz_side, dz_taken, dz_price, margin_actual, m_close FROM early_paper
            WHERE arm = 'wf' AND dz_bucket = 'E5'""").fetchall()
    except Exception:  # noqa: BLE001 -- columns not added yet
        split, dz = [], []
    try:
        arm = con.execute("""SELECT bucket, side, wf_bucket, wf_side, wf_taken, wf_price,
            margin_actual, m_close FROM early_paper WHERE m_wf IS NOT NULL""").fetchall()
    except Exception:  # noqa: BLE001 -- columns not added yet
        arm = []
    try:
        mark = con.execute("""SELECT abs_flag, abs_home, m_wf, m_line, m_close, margin_actual,
            wf_side, wf_taken, wf_price, bucket, side, taken_margin, price_decimal, edge
            FROM early_paper WHERE abs_home IS NOT NULL AND m_wf IS NOT NULL""").fetchall()
    except Exception:  # noqa: BLE001 -- columns not added yet
        mark = []
    try:
        tank = con.execute("""SELECT tk_bucket, tk_side, tk_taken, tk_price, margin_actual, m_close,
            bucket, side, tank_home FROM early_paper WHERE tk_bucket IS NOT NULL""").fetchall()
        tank_n = con.execute("""SELECT count(*), count(*) FILTER (WHERE tank_home <> 0)
            FROM early_paper WHERE tank_home IS NOT NULL AND bucket <> 'VOID'""").fetchone()
    except Exception:  # noqa: BLE001 -- columns not added yet
        tank, tank_n = [], (0, 0)
    try:
        fav = con.execute("""SELECT fv_bucket, wf_side, wf_taken, wf_price, margin_actual, m_close,
            gs_edge, wf_bucket, m_wf, m_line FROM early_paper
            WHERE gs_edge IS NOT NULL AND bucket <> 'VOID'""").fetchall()
        mlr = con.execute("""SELECT ml_bucket, wf_side, ml_price, ml_med, margin_actual, ml_close_p,
            wf_bucket, wf_taken, wf_price, m_close FROM early_paper
            WHERE ml_bucket IS NOT NULL AND bucket <> 'VOID'""").fetchall()
    except Exception:  # noqa: BLE001 -- columns not added yet
        fav, mlr = [], []
    try:
        anc = con.execute("""SELECT an_flag, an_push, bucket, side, taken_margin, price_decimal,
            margin_actual, m_close, wf_side, wf_taken, wf_price, m_line, an_m FROM early_paper
            WHERE an_flag IS NOT NULL AND bucket <> 'VOID'""").fetchall()
    except Exception:  # noqa: BLE001 -- columns not added yet
        anc = []
    try:
        lrn = con.execute("""SELECT lp_bucket, lp_side, lp_taken, lp_price, margin_actual, m_close,
            lp_m, lp_m_res, lp_base, m_wf, m_line, wf_bucket, wf_side FROM early_paper
            WHERE lp_bucket IS NOT NULL AND bucket <> 'VOID'""").fetchall()
    except Exception:  # noqa: BLE001 -- columns not added yet
        lrn = []
    con.close()
    print("EARLY VIEW (D265). PAPER. Primary read: line captured vs the close, in points.")
    print("Cover rate needs several seasons; do not judge the rule on it this year.")
    print(f"{'bucket':7}{'games':>6}{'graded':>7}{'cover%':>8}{'PnL(u)':>8}{'staked':>7}"
          f"{'CLVpts':>8}{'n_clv':>6}{'lead_h':>7}{'books':>6}")
    for b, n, ng, cov, pnl, st, clv, nc, lead, k in rows:
        print(f"{b:7}{n:6}{ng:7}{(100 * cov if cov is not None else float('nan')):8.1f}"
              f"{(pnl or 0):8.2f}{(st or 0):7.1f}{(clv if clv is not None else float('nan')):8.2f}"
              f"{nc:6}{lead:7.1f}{k:6.1f}")
    print("BOOKED E5 BETS BY ARM (D305: booked on the walk-forward weights from 2026-12-11)")
    for lab, n, ng, won, pnl, clv, nc in split:
        print(f"  {lab:40} bets {n:3}  settled {int(won or 0)}-{ng - int(won or 0)}  {(pnl or 0):+.2f}u  "
              f"line captured {(clv if clv is not None else float('nan')):+.2f} pts (n={nc})")
    if dz:
        d = [settle_one(r[0], r[1], r[2], 1.0, r[3], r[4]) for r in dz if r[3] is not None]
        cl = [x["clv_pts"] for x in d if x["clv_pts"] is not None]
        print(f"  summed pieces since the change (logged, not booked): {len(dz)} at 5+, settled "
              f"{sum(x['outcome'] == 1 for x in d)}-{sum(x['outcome'] == 0 for x in d)}, line captured "
              f"{(sum(cl) / len(cl) if cl else float('nan')):+.2f} pts (n={len(cl)})")
    _report_wf(arm)
    _report_abs(mark)
    _report_tank(tank, tank_n)
    _report_fav(fav)
    _report_ml(mlr)
    _report_anchored(anc)
    _report_learned(lrn)


def _report_learned(lrn: list) -> None:
    """LEARNED ARM (D319, amendment 9). Declared read, once, at the end of the regular season: mean
    absolute error of lp_m against lp_base on the same games, then line captured on the L5 picks.
    Logged only; interim figures decide nothing."""
    if not lrn:
        return
    done = [r for r in lrn if r[4] is not None]
    print(f"LEARNED ARM (D319, logged since 2027-01-01, never booked). {len(lrn)} games priced, "
          f"{len(done)} settled")
    if done:
        def mae(i):
            v = [abs(r[4] - r[i]) for r in done if r[i] is not None]
            return sum(v) / len(v) if v else float("nan")
        print(f"  mean absolute error on the settled games: line-up stack {mae(8):.2f}, with the piece "
              f"taught by closing lines {mae(6):.2f}, taught by results {mae(7):.2f}; booked "
              f"walk-forward arm {mae(9):.2f}; consensus line at pricing {mae(10):.2f}; close "
              f"{mae(5):.2f}")
    print(f"  {'bucket':8}{'games':>6}{'settled':>9}{'units':>8}{'CLVpts':>8}{'n':>4}{'same side as booked arm':>25}")
    for b in ("L5", "L3", "L0"):
        g = [r for r in lrn if r[0] == b]
        x = [settle_one(r[1], r[2], r[3], 1.0, r[4], r[5]) for r in g if r[4] is not None]
        cl = [v["clv_pts"] for v in x if v["clv_pts"] is not None]
        same = sum(r[1] == r[12] for r in g)
        print(f"  {b:8}{len(g):6}{sum(v['outcome'] == 1 for v in x):>6}-{sum(v['outcome'] == 0 for v in x):<2}"
              f"{sum(v['pnl'] for v in x):+8.2f}{(sum(cl) / len(cl) if cl else float('nan')):+8.2f}{len(cl):4}"
              f"{same:>18} of {len(g)}")


def _report_anchored(anc: list) -> None:
    """AGREEMENT MARK (D317, amendment 8). Declared read: line captured against the close on the
    booked 5+ bets, 'agrees' against the rest. Logged only; win-loss needs seasons."""
    if not anc:
        return
    print("AGREEMENT MARK (D317, logged since 2026-12-31, never booked). Market-anchored model "
          f"beside the booked arm: {len(anc)} games marked")
    print(f"  {'mark':8}{'games':>6}{'booked 5+':>10}{'settled':>9}{'units':>8}{'CLVpts':>8}{'n':>4}"
          f"{'all games: cover%':>19}{'CLVpts':>8}{'n':>5}")
    for flag in ("agrees", "half", "not"):
        g = [r for r in anc if r[0] == flag]
        b = [settle_one(r[3], r[4], r[5], 1.0, r[6], r[7]) for r in g
             if r[2] == "E5" and r[6] is not None]
        cb = [x["clv_pts"] for x in b if x["clv_pts"] is not None]
        a = [settle_one(r[8], r[9], r[10], 1.0, r[6], r[7]) for r in g
             if r[6] is not None and r[8] is not None]
        ca = [x["clv_pts"] for x in a if x["clv_pts"] is not None]
        na = sum(x["outcome"] is not None for x in a)
        print(f"  {flag:8}{len(g):6}{sum(r[2] == 'E5' for r in g):10}"
              f"{sum(x['outcome'] == 1 for x in b):>6}-{sum(x['outcome'] == 0 for x in b):<2}"
              f"{sum(x['pnl'] for x in b):+8.2f}{(sum(cb) / len(cb) if cb else float('nan')):+8.2f}{len(cb):4}"
              f"{(100 * sum(x['outcome'] == 1 for x in a) / na if na else float('nan')):19.1f}"
              f"{(sum(ca) / len(ca) if ca else float('nan')):+8.2f}{len(ca):5}")


def _report_fav(fav: list) -> None:
    """FAVOURITE ARM (D314, amendment 6). Its own paper tally at flat 1 unit; the booked E5 arm
    is not changed by it. Declared read: line captured against the close."""
    if not fav:
        return
    g = [r for r in fav if r[0] == "F2"]
    d = [settle_one(r[1], r[2], r[3], 1.0, r[4], r[5]) for r in g if r[4] is not None]
    cl = [x["clv_pts"] for x in d if x["clv_pts"] is not None]
    print(f"FAVOURITE ARM (D314, logged since 2026-12-24; its own tally, not in the booked arm): "
          f"{len(fav)} games logged")
    print(f"  favourite laying 3+, gap 2 to 5, 1 unit   bets {len(g):3}  settled "
          f"{sum(x['outcome'] == 1 for x in d)}-{sum(x['outcome'] == 0 for x in d)}  "
          f"{sum(x['pnl'] for x in d):+.2f}u  line captured "
          f"{(sum(cl) / len(cl) if cl else float('nan')):+.2f} pts (n={len(cl)})")
    # rescaled gap at 5+, logged only; graded at the walk-forward arm's number when the side is the same
    rs = [r for r in fav if abs(r[6]) >= BOOK_AT]
    same = [r for r in rs if (r[6] > 0) == (r[1] == "home")]
    d = [settle_one(r[1], r[2], r[3], 1.0, r[4], r[5]) for r in same if r[4] is not None]
    cl = [x["clv_pts"] for x in d if x["clv_pts"] is not None]
    print(f"  rescaled gap 5+ (logged only)             games {len(rs):3}  settled "
          f"{sum(x['outcome'] == 1 for x in d)}-{sum(x['outcome'] == 0 for x in d)}  line captured "
          f"{(sum(cl) / len(cl) if cl else float('nan')):+.2f} pts (n={len(cl)})  "
          f"also a walk-forward E5: {sum(r[7] == 'E5' for r in rs)}")


def _report_ml(mlr: list) -> None:
    """UNDERDOG MONEYLINE ARM (D314, amendment 7). Its own paper tally at flat 1 unit. Declared
    read: the bets' value at the closing no-margin probability; win-loss needs seasons."""
    if not mlr:
        return
    print("UNDERDOG MONEYLINE ARM (D314, logged since 2026-12-24; its own tally, not in the booked arm):")
    for b, lab in (("M3", "gap 3+, 1 unit"), ("M2", "gap 2 to 3, stake 0")):
        g = [r for r in mlr if r[0] == b]
        d = [ml_settle(r[1], r[2], r[4], r[5]) for r in g if r[4] is not None]
        dm = [ml_settle(r[1], r[3], r[4]) for r in g if r[4] is not None]
        sp = [settle_one(r[1], r[7], r[8], 1.0, r[4], r[9]) for r in g if r[4] is not None]
        val = [x["value"] for x in d if x["value"] is not None]
        print(f"  {lab:20} bets {len(g):3}  settled {sum(x['outcome'] for x in d)}-"
              f"{sum(1 - x['outcome'] for x in d)}  {sum(x['pnl'] for x in d):+.2f}u at the best book "
              f"({sum(x['pnl'] for x in dm):+.2f}u at the median)  value at the close "
              f"{(100 * sum(val) / len(val) if val else float('nan')):+.1f}% a unit (n={len(val)})  "
              f"same bets on the spread {sum(x['pnl'] for x in sp):+.2f}u  "
              f"also a booked-rule 5+: {sum(r[6] == 'E5' for r in g)}")


def _report_tank(tank: list, tank_n: tuple) -> None:
    """TANK ARM (D311, amendment 5). Its own paper tally at flat 1 unit; the booked E5 arm
    above is not changed by it. Declared read: line captured against the close."""
    if not tank_n or not tank_n[0]:
        return
    print(f"TANK ARM (D311, logged since 2026-12-23; its own tally, not in the booked arm): "
          f"{tank_n[0]} games logged, tanking piece non-zero in {tank_n[1]} "
          f"(it is 0 until a team's 55th game)")
    for b, lab in (("T2", "2+ points, 1 unit"), ("T1", "1 to 2 points, stake 0")):
        g = [r for r in tank if r[0] == b]
        d = [settle_one(r[1], r[2], r[3], 1.0, r[4], r[5]) for r in g if r[4] is not None]
        cl = [x["clv_pts"] for x in d if x["clv_pts"] is not None]
        same = sum(r[6] == "E5" and r[7] == r[1] for r in g)
        opp = sum(r[6] == "E5" and r[7] != r[1] for r in g)
        print(f"  {lab:24} bets {len(g):3}  settled {sum(x['outcome'] == 1 for x in d)}-"
              f"{sum(x['outcome'] == 0 for x in d)}  {sum(x['pnl'] for x in d):+.2f}u  line captured "
              f"{(sum(cl) / len(cl) if cl else float('nan')):+.2f} pts (n={len(cl)})  "
              f"also a booked E5 bet: {same} same side, {opp} opposite")


def _report_abs(mark: list) -> None:
    """ABSENCE MARK (D300, amendment 2). Declared read: points of line move, and of result,
    per point of the walk-forward gap, in games where the absence piece pushes with the gap
    against games where it pushes against it. Logged only."""
    if not mark:
        return
    print("ABSENCE MARK (D300, logged since 2026-12-02, never booked). Walk-forward arm's side, "
          "all priced games:")
    print(f"  {'absences':9}{'games':>6}{'closed':>7}{'move/pt':>8}{'graded':>7}{'result/pt':>10}"
          f"{'cover%':>8}{'CLVpts':>8}{'at 3+':>6}{'cover%':>8}{'reg E5':>7}")
    for flag in ("against", "neutral", "with"):
        g = [r for r in mark if r[0] == flag]
        gap = lambda r: r[2] - r[3]                                        # noqa: E731
        cl = [r for r in g if r[4] is not None]
        gr = [r for r in g if r[5] is not None]
        sl = lambda rows, k: (sum(gap(r) * (r[k] - r[3]) for r in rows)   # noqa: E731
                              / sum(gap(r) ** 2 for r in rows)) if rows else float("nan")
        st = [settle_one(r[6], r[7], r[8], 1.0, r[5], r[4]) for r in gr]
        cov = lambda xs: (100 * sum(x["outcome"] == 1 for x in xs)        # noqa: E731
                          / max(1, sum(x["outcome"] is not None for x in xs)))
        clv = [x["clv_pts"] for x in st if x["clv_pts"] is not None]
        big = [x for x, r in zip(st, gr) if abs(gap(r)) >= SHADOW_AT]
        # the REGISTERED arm's own booked bets, marked by its own side
        reg = [r for r in mark if r[9] == "E5" and r[5] is not None
               and abs_mark(r[1], r[13])[1] == flag]
        rs = [settle_one(r[10], r[11], r[12], 1.0, r[5], r[4]) for r in reg]
        print(f"  {flag:9}{len(g):6}{len(cl):7}{sl(cl, 4):8.2f}{len(gr):7}{sl(gr, 5):10.2f}"
              f"{cov(st):8.1f}{(sum(clv) / len(clv) if clv else float('nan')):8.2f}"
              f"{len(big):6}{cov(big):8.1f}"
              f"{sum(x['outcome'] == 1 for x in rs):>5}-{sum(x['outcome'] == 0 for x in rs)}")


def _report_wf(arm: list) -> None:
    """WALK-FORWARD ARM (D291): what the E5 rule would have booked with the pieces
    re-weighted. Logged only; the registered arm above is the one that is read."""
    if not arm:
        return
    e5 = [r for r in arm if r[2] == "E5"]
    done = [settle_one(r[3], r[4], r[5], 1.0, r[6], r[7]) for r in e5 if r[6] is not None]
    won = sum(x["outcome"] == 1 for x in done); lost = sum(x["outcome"] == 0 for x in done)
    clv = [x["clv_pts"] for x in done if x["clv_pts"] is not None]
    both = sum(r[0] == "E5" and r[1] == r[3] for r in e5)
    print(f"WALK-FORWARD ARM over its whole log (D291, since 2026-11-25; booked from 2026-12-11): {len(arm)} games, "
          f"{len(e5)} at 5+ ({both} also booked by the registered arm, "
          f"{sum(r[0] == 'E5' for r in arm)} registered E5 in the same games)")
    print(f"  settled {won}-{lost}, {sum(x['pnl'] for x in done):+.2f}u, line captured "
          f"{(sum(clv) / len(clv) if clv else float('nan')):+.2f} pts (n={len(clv)})")


def replay(ds: str, db: str, out_dir: str) -> None:
    """As-of replay: tables as they stood the morning of the day before, reports and
    lines as published by the first snapshot in the window."""
    import duckdb
    from d263_season_backfill import catalog
    from nbapred.model import tanking
    d = dt.date.fromisoformat(ds)
    name2id, id2ab = _teams()
    snaps = spread_snapshots([str(d + dt.timedelta(days=k)) for k in (-2, -1, 0, 1)])
    src = duckdb.connect(db, read_only=True)
    res = {(int(h), int(a)): int(hp - ap) for h, a, hp, ap in src.execute("""
        SELECT x.team_id, y.team_id, x.pts, y.pts FROM nba_games x JOIN nba_games y USING (game_id)
        WHERE x.game_date = ? AND x.game_id LIKE '002%' AND x.is_home AND NOT y.is_home""",
                                                                            [d]).fetchall()}
    played_prev = {int(r[0]) for r in src.execute("""SELECT DISTINCT team_id FROM nba_games
        WHERE game_date = ? AND game_id LIKE '002%'""", [d - dt.timedelta(days=1)]).fetchall()}
    src.close()
    picked = []
    for (hn, an, tip), s in snaps.items():
        h, a = name2id.get(hn), name2id.get(an)
        if tip.astimezone(ET).date() != d or (h, a) not in res:
            continue
        f = first_in_window(s, tip)
        if f:
            pre = [x for x in s if x[0] < tip and len(x[2]) >= MIN_BOOKS]
            morning = [x for x in pre if (tip - x[0]).total_seconds() / 3600 >= 6]
            picked.append((h, a, tip, f, consensus_margin(pre[-1][2]),
                           consensus_margin(morning[-1][2]) if morning else None))
    rows = []
    if picked:
        tanking._CACHE.clear()
        con = catalog(db, d - dt.timedelta(days=1))
        con.execute(f"""CREATE OR REPLACE VIEW injury_reports AS
            SELECT * FROM src.main.injury_reports WHERE game_date <= DATE '{d}'""")
        priced = price_games(con, d, [((h, a), h, a) for h, a, *_ in picked],
                             {(h, a): f[0] for h, a, _t, f, *_ in picked}, played_prev)
        con.close()
        for h, a, tip, (snap, ev, books), m_close, m_morning in picked:
            c = choose(priced[(h, a)][0], books)
            r = settle_one(c["side"], c["taken_margin"], c["price"], c["stake"], res[(h, a)], m_close)
            if priced[(h, a)][4] is not None:      # D291 side arm, replayed beside the registered one
                cw = choose(priced[(h, a)][4], books)
                rw = settle_one(cw["side"], cw["taken_margin"], cw["price"], cw["stake"], res[(h, a)], m_close)
                r = {**r, "m_wf": priced[(h, a)][4], **{f"wf_{k}": v for k, v in {**cw, **rw}.items()}}
                push, flag = abs_mark(priced[(h, a)][5], cw["edge"])
                r = {**r, "abs_home": priced[(h, a)][5], "abs_push": push, "abs_flag": flag}
                tc = tank_choice(priced[(h, a)][6], books)
                r = {**r, "tank_home": priced[(h, a)][6]}
                if tc:
                    rt = settle_one(tc["side"], tc["taken_margin"], tc["price"], 1.0, res[(h, a)], m_close)
                    r = {**r, **{f"tk_{k}": v for k, v in {**tc, **rt}.items()}}
                r = {**r, "gs_edge": rescaled_gap(priced[(h, a)][4], cw["m_line"]), "fv_bucket": fav_choice(cw)}
                an = priced[(h, a)][7]
                if an:
                    ap_, af_ = an_mark(an, cw)
                    r = {**r, "an_m": an["m"], "an_bav": an["blind_av"], "an_mem": an["mem"],
                         "an_push": ap_, "an_flag": af_}
                lq = lp_choice(priced[(h, a)][8], books)
                if lq:
                    rl = settle_one(lq["side"], lq["taken_margin"], lq["price"], 1.0, res[(h, a)], m_close)
                    r = {**r, **{f"lp_{k}": v for k, v in priced[(h, a)][8].items()},
                         **{f"lp_{k}": v for k, v in {**lq, **rl}.items()}}
                mc = ml_choice(cw, ml_quotes(an_poll(snap), id2ab[h], id2ab[a], tip))
                if mc:
                    rm = ml_settle(cw["side"], mc["price"], res[(h, a)],
                                   ml_close_prob(id2ab[h], id2ab[a], tip, cw["side"]))
                    r = {**r, **{f"ml_{k}": v for k, v in {**mc, **rm}.items()}}
            rows.append(dict(game_date=ds, home=id2ab[h], away=id2ab[a], quote_ts=str(snap),
                             lead_hours=(tip - snap).total_seconds() / 3600, n_books=len(books),
                             m_model=priced[(h, a)][0], m_close=m_close, m_morning=m_morning,
                             margin=res[(h, a)], eo_home=priced[(h, a)][1],
                             eo_away=priced[(h, a)][2], report_ts=str(priced[(h, a)][3]),
                             **c, **r))
    json.dump(rows, open(f"{out_dir}/early_{ds}.json", "w"), default=str)
    print(ds, len(rows), sum(r["bucket"] == "E5" for r in rows), flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scan", action="store_true")
    ap.add_argument("--dry", action="store_true", help="with --scan: print, write nothing")
    ap.add_argument("--settle", action="store_true")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--replay", metavar="DATE")
    ap.add_argument("--db")
    ap.add_argument("--out")
    a = ap.parse_args()
    if a.replay:
        replay(a.replay, a.db, a.out)
    if a.scan:
        scan(dry=a.dry)
    if a.settle:
        settle()
    if a.report:
        report()


if __name__ == "__main__":
    main()
