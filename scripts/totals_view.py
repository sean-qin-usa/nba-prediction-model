#!/usr/bin/env python3
"""TOTALS view (D266): paper over/unders against a total the first time it is seen.

Separate from the F4 registry and from the early spread view: own table
(`totals_paper`). PAPER ONLY. Pre-registration: docs/TOTALS_VIEW_PREREG.md.

Price source is DraftKings via the free ESPN feed (one book, no shopping). A game is
priced once, at the first poll that shows its total. The model is the frozen totals
offset (nbapred/market/totals.py), read against the line on screen.
    seen >= 12h before tip and |prediction| >= 2 points   BOOKED, flat 1 unit   (T2)
    seen >= 12h before tip, 1 to 2 points                 logged at stake 0     (T1)
    everything else                                       logged at stake 0     (T0 / LATE)

  --scan [--dry]   price any total newly on screen

LOOKING AHEAD (D303, 2026-12-09). The backtest bets the opening total, and totals post at any hour of
the day before (sometimes two days before). Until now nothing polled tomorrow's games between midnight
and 12:15pm ET, so a total posted in those hours was first seen after it had moved. Every scan now
polls ESPN for tomorrow and the day after first (at most once every 20 minutes). The rule itself is
unchanged: one price per game, at the first poll that shows its total.
  --settle         results and line captured versus the close
  --report         scorecard

BEST-NUMBER ARM (D309, 2026-12-20, prereg Amendment 5). Each newly priced game also stores the best
main total on the model's side among nine US sportsbooks in the free multi-book log, if that log has
a poll from the last 15 minutes. Logged only; the booked arm and its rule are unchanged.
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

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from nbapred.market import totals as tt  # noqa: E402

ET = ZoneInfo("America/New_York")
UTC = dt.timezone.utc
ESPN_LINES = ROOT / "data" / "raw" / "espn" / "lines.jsonl"
SEASON, SEASON_PREFIX, LINE_PREFIX = "2026-27", "00226", '{"snapshot_ts":"202'
SEASON_START = "2026-10-15"
MIN_LEAD_H = 12.0
BOOK_AT, SHADOW_AT = 2.0, 1.0
SIZED_CAP = 2.5               # D268 parallel arm: stake = gap / BOOK_AT, capped
MAX_QUOTE_AGE_MIN = 45
AHEAD_STATE = ROOT / "data" / "raw" / "espn" / "ahead_poll.json"
AHEAD_EVERY_MIN = 20
DEFAULT_PRICE = 1.909
ABBREV = {"GS": "GSW", "NO": "NOP", "NY": "NYK", "SA": "SAS", "UTAH": "UTA", "WSH": "WAS",
          "PHO": "PHX"}
# BEST-NUMBER ARM (D309, prereg Amendment 5): logged, never booked. The best main total on the
# model's side among nine US sportsbooks in the multi-book log (scripts/poll_an_lines.py).
AN_LINES = ROOT / "data" / "raw" / "an_lines"
BEST_BOOKS = {68: "DraftKings", 69: "FanDuel", 75: "BetMGM", 123: "Caesars", 79: "bet365",
              2988: "Fanatics", 2724: "HardRock", 4620: "theScore", 71: "BetRivers"}
BEST_FAMILY = {1929: 71, 873: 71, 1238: 71}     # Parx, Play Gun Lake, LeoVegas: BetRivers' supplier
BEST_MIN_PRICE = 1.80                           # -125 or better, so alternate lines are left out
BEST_MAX_AGE_MIN = 15
BEST_MAX_FROM_MEDIAN = 2.0                      # Amendment 6: further from the books' median is a stale quote

SCHEMA = """CREATE TABLE IF NOT EXISTS totals_paper (
    booked_ts TIMESTAMPTZ, quote_ts TIMESTAMPTZ, game_date DATE, home VARCHAR, away VARCHAR,
    commence_ts TIMESTAMPTZ, lead_hours DOUBLE, line DOUBLE, stated_opener DOUBLE,
    pred DOUBLE, bucket VARCHAR, side VARCHAR, price_decimal DOUBLE, stake_units DOUBLE,
    features VARCHAR, detail VARCHAR, pred_at_opener DOUBLE, stake_sized DOUBLE,
    pnl_sized DOUBLE, close_line DOUBLE, clv_pts DOUBLE, total_actual INTEGER,
    outcome INTEGER, pnl_units DOUBLE, settled_ts TIMESTAMPTZ, pred_refit DOUBLE,
    best_line DOUBLE, best_book VARCHAR, best_price DOUBLE, best_n INTEGER, best_ts TIMESTAMPTZ,
    PRIMARY KEY (game_date, home, away))"""
COLS = ["booked_ts", "quote_ts", "game_date", "home", "away", "commence_ts", "lead_hours",
        "line", "stated_opener", "pred", "bucket", "side", "price_decimal", "stake_units",
        "features", "detail", "pred_at_opener", "stake_sized", "pred_refit",
        "best_line", "best_book", "best_price", "best_n", "best_ts"]


def _num(s) -> float:
    try:
        return float(str(s).lstrip("ouOU+"))
    except (TypeError, ValueError):
        return float("nan")


def _dec(american) -> float:
    try:
        a = float(american)
    except (TypeError, ValueError):
        return DEFAULT_PRICE
    if a == 0:
        return DEFAULT_PRICE
    return 1 + a / 100 if a > 0 else 1 + 100 / abs(a)


def espn_totals(path=None, since: str = SEASON_START) -> dict:
    """{(home, away, game_date ET): {...}} from the ESPN line log, pre-tip snapshots only:
    first/latest/last-before-tip total, the opener DraftKings states, the opening spread,
    and the latest over/under prices."""
    out: dict = {}
    with open(path or ESPN_LINES) as fh:
        for line in fh:
            if not line.startswith(LINE_PREFIX) or line[16:26] < since:
                continue
            try:
                d = json.loads(line)
                o = d["odds"][0]
                snap = dt.datetime.fromisoformat(d["snapshot_ts"])
                tip = dt.datetime.fromisoformat(d["date"].replace("Z", "+00:00"))
                aw, hm = [ABBREV.get(x.strip(), x.strip()) for x in d["name"].split("@")]
                cur = o.get("overUnder")
            except (KeyError, IndexError, TypeError, ValueError, json.JSONDecodeError):
                continue
            if cur is None or snap >= tip:
                continue
            tot = o.get("total") or {}
            sp = o.get("pointSpread") or {}
            opener = _num(((tot.get("over") or {}).get("open") or {}).get("line"))
            sp_open = _num(((sp.get("home") or {}).get("open") or {}).get("line"))
            key = (hm, aw, tip.astimezone(ET).date())
            e = out.setdefault(key, dict(first_ts=snap, first=float(cur), opener=float("nan"),
                                         sp_open=float("nan")))
            e.update(tip=tip, last_ts=snap, last=float(cur),
                     over_price=_dec(((tot.get("over") or {}).get("close") or {}).get("odds")),
                     under_price=_dec(((tot.get("under") or {}).get("close") or {}).get("odds")))
            if opener == opener:
                e["opener"] = opener
            if sp_open == sp_open:
                e["sp_open"] = sp_open
    return out


def frame(con, ev: dict, upcoming: list) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Played games of the season with their DraftKings opener and close, plus the
    upcoming games to price (line on screen in place of the opener)."""
    g = con.execute(f"""SELECT h.game_id, h.game_date, h.team_abbrev home, a.team_abbrev away,
            h.pts + a.pts total, h.season
        FROM nba_games h JOIN nba_games a USING (game_id)
        WHERE h.is_home AND NOT a.is_home AND h.game_id LIKE '{SEASON_PREFIX}%'
          AND h.wl IS NOT NULL""").fetchdf().drop_duplicates("game_id")
    g["game_date"] = pd.to_datetime(g.game_date)
    keys = list(zip(g.home, g.away, g.game_date.dt.date))
    g["open_total"] = [ev.get(k, {}).get("opener", np.nan) for k in keys]
    first = [ev.get(k, {}).get("first", np.nan) for k in keys]
    g["open_total"] = g.open_total.fillna(pd.Series(first, index=g.index))
    g["close_total"] = [ev.get(k, {}).get("last", np.nan) for k in keys]
    g["open_margin"] = [-ev.get(k, {}).get("sp_open", 0.0) for k in keys]
    g["open_margin"] = g.open_margin.fillna(0.0)
    g = g.dropna(subset=["open_total", "close_total"])
    up = pd.DataFrame([dict(game_id=f"UP_{h}_{a}_{d}", game_date=pd.Timestamp(d), home=h, away=a,
                            total=np.nan, season=SEASON, open_total=e["last"], close_total=np.nan,
                            open_margin=-(e["sp_open"] if e["sp_open"] == e["sp_open"] else 0.0))
                       for (h, a, d), e in upcoming])
    games = pd.concat([g, up], ignore_index=True) if len(up) else g
    tg = con.execute(f"""SELECT game_id, team_abbrev team, game_date, season FROM nba_games
        WHERE game_id LIKE '{SEASON_PREFIX}%'""").fetchdf()
    # the schedule itself: games on screen that are not in nba_games yet still cost rest
    sched = [dict(game_id=f"UP_{h}_{a}_{d}", team=t, game_date=pd.Timestamp(d), season=SEASON)
             for (h, a, d), e in ev.items() if (h, a, d) not in set(keys) for t in (h, a)]
    tg = pd.concat([tg, pd.DataFrame(sched)], ignore_index=True) if sched else tg
    return games, tg


def decide(pred: float, lead_h: float) -> tuple[str, str, float]:
    side = "over" if pred > 0 else "under"
    a = abs(pred)
    if lead_h < MIN_LEAD_H:
        return "LATE", side, 0.0
    if a >= BOOK_AT:
        return "T2", side, 1.0
    return ("T1" if a >= SHADOW_AT else "T0"), side, 0.0


def sized_stake(gap: float, flat_stake: float, book_at: float = BOOK_AT) -> float:
    """Parallel arm (D268): the same bets, staked in proportion to the predicted gap.
    Zero whenever the flat arm is zero, so it never adds a bet."""
    return min(abs(gap) / book_at, SIZED_CAP) if flat_stake > 0 else 0.0


def settle_one(side: str, line: float, price: float, stake: float, total: int,
               close: float | None) -> dict:
    diff = (total - line) if side == "over" else (line - total)
    outcome = None if diff == 0 else int(diff > 0)
    pnl = 0.0 if outcome is None or not stake else stake * (price - 1) if outcome else -stake
    clv = None if close is None or close != close else \
        (close - line if side == "over" else line - close)
    return dict(outcome=outcome, pnl=pnl, clv_pts=clv)


def _migrate(w) -> None:
    for col in ("stake_sized", "pnl_sized", "pred_refit", "best_line", "best_price"):
        w.execute(f"ALTER TABLE totals_paper ADD COLUMN IF NOT EXISTS {col} DOUBLE")
    for col, typ in (("best_book", "VARCHAR"), ("best_n", "INTEGER"), ("best_ts", "TIMESTAMPTZ")):
        w.execute(f"ALTER TABLE totals_paper ADD COLUMN IF NOT EXISTS {col} {typ}")


def an_snapshot(now: dt.datetime) -> dict | None:
    """The newest poll in the multi-book log, if it is at most BEST_MAX_AGE_MIN minutes old.
    Never raises: with no usable snapshot the best-number columns stay empty."""
    try:
        for f in sorted(AN_LINES.glob("*.jsonl"))[-2:][::-1]:
            with open(f, "rb") as fh:
                fh.seek(0, 2)
                fh.seek(max(0, fh.tell() - 600_000))
                lines = [x for x in fh.read().split(b"\n") if x.strip()]
            for raw in lines[::-1]:
                try:
                    s = json.loads(raw)
                    age = (now - dt.datetime.fromisoformat(s["snapshot_ts"])).total_seconds() / 60
                except (ValueError, KeyError, TypeError):
                    continue                    # the first line of the tail may be cut
                return s if 0 <= age <= BEST_MAX_AGE_MIN else None
    except Exception as ex:  # noqa: BLE001
        print(f"[TOTALS] multi-book log unreadable: {str(ex)[:100]}")
    return None


def best_number(snap: dict | None, home: str, away: str, tip: dt.datetime, side: str,
                line: float, price: float) -> list:
    """[best_line, best_book, best_price, best_n, best_ts] for the model's side: the lowest main
    total for an over, the highest for an under, among BEST_BOOKS at BEST_MIN_PRICE or better
    and within BEST_MAX_FROM_MEDIAN points of those books' median, and never worse than the
    number the view itself saw (book 'view'). All None when the log has no snapshot for this scan."""
    if snap is None:
        return [None] * 5
    ts = dt.datetime.fromisoformat(snap["snapshot_ts"])
    over, cands = side == "over", {}
    for g in snap.get("games", []):
        try:
            same = (ABBREV.get(g["home"], g["home"]) == home and ABBREV.get(g["away"], g["away"]) == away
                    and abs((dt.datetime.fromisoformat(g["tip"]) - tip).total_seconds()) < 6 * 3600)
        except (KeyError, TypeError, ValueError):
            continue
        if not same:
            continue
        for bid, v in (g.get("books") or {}).items():
            b = BEST_FAMILY.get(int(bid), int(bid))
            tot, odds = v.get("tot"), v.get("tot_o" if over else "tot_u")
            if b not in BEST_BOOKS or tot is None or odds is None:
                continue
            px = _dec(odds)
            if px < BEST_MIN_PRICE:
                continue
            key = (float(tot) if over else -float(tot), -px)
            if b not in cands or key < cands[b][0]:
                cands[b] = (key, float(tot), px)
    if cands:       # Amendment 6: a number far from the other books is a quote left behind by a move
        med = float(np.median([c[1] for c in cands.values()]))
        cands = {b: c for b, c in cands.items() if abs(c[1] - med) <= BEST_MAX_FROM_MEDIAN}
    if not cands:
        return [line, "view", price, 0, ts]
    b, (_, tot, px) = min(cands.items(), key=lambda kv: kv[1][0])
    gain = (line - tot) if over else (tot - line)
    if gain > 0:
        return [tot, BEST_BOOKS[b], px, len(cands), ts]
    if gain == 0 and px > price:
        return [line, BEST_BOOKS[b], px, len(cands), ts]
    return [line, "view", price, len(cands), ts]


def _backfill_refit(w) -> int:
    """REFIT ARM (D278): the refitted coefficients applied to the inputs each row already
    stores. Fills rows logged before the arm existed; changes no other column."""
    co = tt.coefficients_refit()
    if co is None:
        return 0
    rows = w.execute("""SELECT game_date, home, away, features FROM totals_paper
        WHERE pred_refit IS NULL AND features IS NOT NULL""").fetchall()
    if not rows:
        return 0
    p = tt.predict(co, pd.DataFrame([json.loads(r[3]) for r in rows]))
    w.executemany("UPDATE totals_paper SET pred_refit=? WHERE game_date=? AND home=? AND away=?",
                  [[float(v), r[0], r[1], r[2]] for v, r in zip(p, rows)])
    return len(rows)


def poll_ahead(now: dt.datetime) -> int:
    """Poll ESPN for tomorrow and the day after, so a total is seen when it posts and not at the
    first scheduled poll of the afternoon. Skipped if done in the last AHEAD_EVERY_MIN minutes.
    Never raises: a failed poll leaves the scan to work from the log as before."""
    try:
        last = dt.datetime.fromisoformat(json.loads(AHEAD_STATE.read_text())["ts"])
        if (now - last).total_seconds() < AHEAD_EVERY_MIN * 60:
            return 0
    except (OSError, ValueError, KeyError):
        pass
    n = 0
    try:
        from nbapred.ingest.espn_lines import poll_once
        today = now.astimezone(ET).date()
        for k in (1, 2):
            n += poll_once((today + dt.timedelta(days=k)).strftime("%Y%m%d"))
        AHEAD_STATE.write_text(json.dumps({"ts": now.isoformat(), "events_with_odds": n}))
    except Exception as ex:  # noqa: BLE001
        print(f"[TOTALS] look-ahead poll failed: {str(ex)[:120]}")
    return n


def scan(dry: bool = False) -> int:
    import bet_engine as be
    now = dt.datetime.now(UTC)
    poll_ahead(now)
    ev = espn_totals()
    con = be._connect(read_only=True)
    try:
        have = {(r[1], r[2], r[0]) for r in con.execute(
            "SELECT game_date, home, away FROM totals_paper").fetchall()}
    except Exception:  # noqa: BLE001 -- first run
        have = set()
    upcoming = [(k, e) for k, e in ev.items()
                if e["tip"] > now and k not in have
                and (now - e["last_ts"]).total_seconds() / 60 <= MAX_QUOTE_AGE_MIN]
    if not upcoming:
        con.close()
        print(f"[TOTALS] nothing newly on screen ({len(have)} games on record)")
        return 0
    games, tg = frame(con, ev, upcoming)
    con.close()
    f = tt.add_features(games, tg)
    f["pred"] = tt.predict(tt.coefficients(), f)
    refit = tt.coefficients_refit()
    f["pred_refit"] = tt.predict(refit, f) if refit else np.nan     # D278: logged, never booked
    f = f[f.game_id.astype(str).str.startswith("UP_")].set_index("game_id")
    # HYPOTHETICAL, never booked: the same model against the opener DraftKings states,
    # which may be gone by the time a poll sees the game. It measures what latency costs.
    op = {f"UP_{h}_{a}_{d}": e["opener"] for (h, a, d), e in upcoming if e["opener"] == e["opener"]}
    g2 = games.copy()
    g2["open_total"] = [op.get(i, o) for i, o in zip(g2.game_id, g2.open_total)]
    f2 = tt.add_features(g2, tg)
    f2["pred"] = tt.predict(tt.coefficients(), f2)
    at_open = f2.set_index("game_id").pred
    snap = an_snapshot(now)
    rows = []
    for (h, a, d), e in upcoming:
        r = f.loc[f"UP_{h}_{a}_{d}"]
        lead = (e["tip"] - e["last_ts"]).total_seconds() / 3600
        bucket, side, stake = decide(float(r.pred), lead)
        price = e["over_price"] if side == "over" else e["under_price"]
        feats = json.dumps({k: round(float(r[k]), 3) for k in tt.FEATURES})
        rows.append([now, e["last_ts"], d, h, a, e["tip"], lead, e["last"], e["opener"],
                     float(r.pred), bucket, side, price, stake, feats, "stack=D266",
                     float(at_open[f"UP_{h}_{a}_{d}"]), sized_stake(float(r.pred), stake),
                     None if r.pred_refit != r.pred_refit else float(r.pred_refit)]
                    + best_number(snap, h, a, e["tip"], side, float(e["last"]), price))
        bl, bb = rows[-1][-5], rows[-1][-4]
        print(f"  [TOTALS] {a}@{h} {d} line {e['last']} (opened {e['opener']}) pred {r.pred:+.1f} "
              f"(vs opener {at_open[f'UP_{h}_{a}_{d}']:+.1f}, refit {r.pred_refit:+.1f}) -> {bucket} {side} "
              f"@{price:.2f} lead {lead:.0f}h"
              + ("" if bl is None else f" | best number {bl} {bb} ({rows[-1][-2]} books)"))
    if dry:
        print(f"[TOTALS] DRY RUN: {len(rows)} priced, {sum(x[13] > 0 for x in rows)} would be "
              f"booked, nothing written")
        return len(rows)
    w = be._write_retry()
    w.execute(SCHEMA)
    _migrate(w)
    w.executemany("INSERT OR IGNORE INTO totals_paper (" + ",".join(COLS) + ") VALUES ("
                  + ",".join("?" * len(COLS)) + ")", rows)
    _backfill_refit(w)
    w.close()
    print(f"[TOTALS] logged {len(rows)} games, {sum(x[13] > 0 for x in rows)} booked")
    return len(rows)


def settle() -> int:
    import bet_engine as be
    today = dt.datetime.now(ET).date()
    con = be._connect(read_only=True)
    try:
        open_rows = con.execute("""SELECT game_date, home, away, side, line, price_decimal,
            stake_units, coalesce(stake_sized, 0.0) FROM totals_paper
            WHERE settled_ts IS NULL AND game_date < ?""",
                                [today]).fetchall()
    except Exception:  # noqa: BLE001
        open_rows = []
    if not open_rows:
        con.close()
        print("[TOTALS] nothing to settle")
        return 0
    ev = espn_totals()
    ups = []
    for gd, home, away, side, line, price, stake, sized in open_rows:
        res = con.execute("""SELECT h.pts + a.pts FROM nba_games h JOIN nba_games a USING (game_id)
            WHERE h.game_date = ? AND h.game_id LIKE '002%' AND h.wl IS NOT NULL AND h.is_home
              AND NOT a.is_home AND h.team_abbrev = ? AND a.team_abbrev = ?""",
                          [gd, home, away]).fetchone()
        if not res or res[0] is None:
            continue
        close = ev.get((home, away, gd), {}).get("last")
        r = settle_one(side, line, price, stake, int(res[0]), close)
        ps = settle_one(side, line, price, sized, int(res[0]), close)["pnl"]
        ups.append([close, r["clv_pts"], int(res[0]), r["outcome"], r["pnl"], ps,
                    dt.datetime.now(UTC), gd, home, away])
    con.close()
    if ups:
        w = be._write_retry()
        _migrate(w)
        w.executemany("""UPDATE totals_paper SET close_line=?, clv_pts=?, total_actual=?,
            outcome=?, pnl_units=?, pnl_sized=?, settled_ts=?
            WHERE game_date=? AND home=? AND away=?""", ups)
        _backfill_refit(w)
        w.close()
    print(f"[TOTALS] settled {len(ups)}/{len(open_rows)}")
    return len(ups)


def report() -> None:
    import bet_engine as be
    con = be._connect(read_only=True)
    try:
        have = {r[0] for r in con.execute("""SELECT column_name FROM information_schema.columns
            WHERE table_name = 'totals_paper'""").fetchall()}
        sized = "sum(pnl_sized)" if "pnl_sized" in have else "NULL"   # table predates D268
        rows = con.execute(f"""SELECT bucket, count(*), count(outcome), avg(outcome),
            sum(pnl_units), avg(clv_pts), count(clv_pts), avg(lead_hours), {sized}
            FROM totals_paper GROUP BY 1 ORDER BY 1 DESC""").fetchall()
    except Exception:  # noqa: BLE001
        rows = []
    try:
        arm = con.execute("""SELECT pred, pred_refit, lead_hours, line, price_decimal, side,
            total_actual, close_line FROM totals_paper WHERE pred_refit IS NOT NULL""").fetchall()
    except Exception:  # noqa: BLE001 -- column not there yet
        arm = []
    try:
        best = con.execute("""SELECT pred, lead_hours, side, line, price_decimal, best_line,
            best_price, total_actual, close_line FROM totals_paper
            WHERE best_line IS NOT NULL""").fetchall()
    except Exception:  # noqa: BLE001 -- columns not there yet
        best = []
    con.close()
    print("TOTALS VIEW (D266). PAPER. Primary read: line captured vs the close, in points.")
    print(f"{'bucket':7}{'games':>6}{'graded':>7}{'cover%':>8}{'PnL(u)':>8}{'sized':>8}{'CLVpts':>8}"
          f"{'n_clv':>6}{'lead_h':>7}")
    for b, n, ng, cov, pnl, clv, nc, lead, ps in rows:
        print(f"{b:7}{n:6}{ng:7}{(100 * cov if cov is not None else float('nan')):8.1f}"
              f"{(pnl or 0):8.2f}{(ps or 0):8.2f}{(clv if clv is not None else float('nan')):8.2f}"
              f"{nc:6}{lead:7.1f}")
    if arm:
        _report_refit(arm)
    if best:
        _report_best(best)


def _report_best(best: list) -> None:
    """Best-number arm (D309, Amendment 5) against the view's own number, on the rows that carry
    both: same model, same side, same 12-hour rule; the gap is measured from the number taken."""
    gains = [(ln - bl) if side == "over" else (bl - ln) for _, _, side, ln, _, bl, _, _, _ in best]
    print(f"BEST-NUMBER ARM (D309, logged since 2026-12-20, never booked): {len(best)} games, a "
          f"better number at a major book on {sum(g > 0 for g in gains)}, mean gain "
          f"{sum(gains) / len(gains):+.2f} pts")
    print(f"{'number':8}{'bets':>6}{'graded':>7}{'won':>5}{'PnL(u)':>8}{'CLVpts':>8}")
    for lab, use_best in (("view's", False), ("best", True)):
        n = g = w = nc = 0
        pnl = clv = 0.0
        for (pred, lead, side, ln, px, bl, bp, total, close), gain in zip(best, gains):
            if lead < MIN_LEAD_H or abs(pred) + (gain if use_best else 0.0) < BOOK_AT:
                continue
            n += 1
            if total is None:
                continue
            r = settle_one(side, bl if use_best else ln, bp if use_best else px, 1.0, int(total), close)
            if r["outcome"] is not None:
                g += 1
                w += r["outcome"]
            pnl += r["pnl"]
            if r["clv_pts"] is not None:
                clv += r["clv_pts"]
                nc += 1
        print(f"{lab:8}{n:6}{g:7}{w:5}{pnl:8.2f}{(clv / nc if nc else float('nan')):8.2f}")


def _report_refit(arm: list) -> None:
    """Frozen coefficients against the D278 refit, same games, same line, same 2-point rule.
    A refit bet on the other side from the frozen one is priced at -110."""
    def tally(use_refit: bool):
        n = g = w = 0
        pnl = clv = 0.0
        nc = 0
        for pred, pr, lead, line, price, side, total, close in arm:
            p = pr if use_refit else pred
            if lead < MIN_LEAD_H or abs(p) < BOOK_AT:
                continue
            s = "over" if p > 0 else "under"
            n += 1
            if total is None:
                continue
            r = settle_one(s, line, price if s == side else DEFAULT_PRICE, 1.0, int(total), close)
            if r["outcome"] is not None:
                g += 1
                w += r["outcome"]
            pnl += r["pnl"]
            if r["clv_pts"] is not None:
                clv += r["clv_pts"]
                nc += 1
        return n, g, w, pnl, (clv / nc if nc else float("nan"))
    both = sum(1 for a in arm if a[2] >= MIN_LEAD_H and abs(a[0]) >= BOOK_AT and abs(a[1]) >= BOOK_AT)
    diff = sum(abs(a[0] - a[1]) for a in arm) / len(arm)
    print(f"REFIT ARM (D278): {len(arm)} games, predictions differ by {diff:.2f} pts on average")
    print(f"{'arm':8}{'bets':>6}{'graded':>7}{'won':>5}{'PnL(u)':>8}{'CLVpts':>8}")
    for lab, flag in (("frozen", False), ("refit", True)):
        n, g, w, pnl, clv = tally(flag)
        print(f"{lab:8}{n:6}{g:7}{w:5}{pnl:8.2f}{clv:8.2f}")
    print(f"bets in both arms: {both}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scan", action="store_true")
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--settle", action="store_true")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--backfill-refit", action="store_true",
                    help="D278: fill pred_refit for rows logged before the refit arm existed")
    a = ap.parse_args()
    if a.backfill_refit:
        import bet_engine as be
        w = be._write_retry()
        w.execute(SCHEMA)
        _migrate(w)
        print(f"[TOTALS] refit arm: filled {_backfill_refit(w)} rows")
        w.close()
    if a.scan:
        scan(dry=a.dry)
    if a.settle:
        settle()
    if a.report:
        report()


if __name__ == "__main__":
    main()
