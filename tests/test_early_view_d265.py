"""D265 early view: side selection, best number, settlement, window."""
import datetime as dt
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import early_view as ev  # noqa: E402

# book: (home_point, home_price, away_price)
BOOKS = {"a": (-4.5, 1.91, 1.91), "b": (-4.0, 1.87, 1.95), "c": (-5.0, 1.95, 1.87)}


def test_consensus_is_home_margin():
    assert ev.consensus_margin(BOOKS) == 4.5


def test_home_side_takes_fewest_points_to_cover():
    c = ev.choose(10.0, BOOKS)          # model likes home by 10 vs line 4.5
    assert (c["side"], c["book"], c["taken_margin"], c["bucket"], c["stake"]) == ("home", "b", 4.0, "E5", 1.0)
    assert c["edge"] == pytest.approx(5.5)


def test_away_side_takes_most_points():
    c = ev.choose(1.0, BOOKS)           # model likes home by only 1: away +5 at book c
    assert (c["side"], c["book"], c["taken_margin"], c["price"]) == ("away", "c", 5.0, 1.87)
    assert c["bucket"] == "E3" and c["stake"] == 0.0
    assert ev.choose(3.0, BOOKS)["bucket"] == "E0"


def test_settlement_cover_push_and_clv():
    w = ev.settle_one("home", 4.0, 1.9, 1.0, 7, 5.5)
    assert w["outcome"] == 1 and w["pnl"] == pytest.approx(0.9) and w["clv_pts"] == pytest.approx(1.5)
    assert ev.settle_one("home", 4.0, 1.9, 1.0, 4, None) == dict(outcome=None, pnl=0.0, clv_pts=None)
    l = ev.settle_one("away", 5.0, 1.87, 1.0, 9, 6.0)
    assert l["outcome"] == 0 and l["pnl"] == -1.0 and l["clv_pts"] == pytest.approx(-1.0)
    assert ev.settle_one("away", 5.0, 1.87, 0.0, 2, 3.0) == dict(outcome=1, pnl=0.0, clv_pts=2.0)


def test_window_is_day_before_5pm_to_twelve_hours_out():
    tip = dt.datetime(2026, 11, 7, 0, 30, tzinfo=dt.timezone.utc)      # 7:30PM ET on the 6th
    lo, hi = ev.window(tip)
    assert lo.astimezone(ev.ET).strftime("%m-%d %H:%M") == "11-05 17:00"
    assert hi == tip - dt.timedelta(hours=12)
    mk = lambda h, k: (lo + dt.timedelta(hours=h), "e", dict(list(BOOKS.items())[:k]))
    snaps = [mk(-1, 3), mk(1, 1), mk(2, 2), mk(3, 3)]
    assert ev.first_in_window(snaps, tip)[0] == lo + dt.timedelta(hours=2)   # first with 2+ books
    assert ev.first_in_window([mk(-1, 3), mk(30, 3)], tip) is None
