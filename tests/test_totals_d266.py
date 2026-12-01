"""D266 totals offset: point-in-time features, fit/predict, view decisions."""
import datetime as dt
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from nbapred.market import totals as tt  # noqa: E402
import totals_view as tv  # noqa: E402

TEAMS = [f"T{i:02d}" for i in range(10)]


def season(n_days=40, seed=0):
    rng = np.random.default_rng(seed)
    games, tg = [], []
    for d in range(n_days):
        order = rng.permutation(TEAMS)
        for k in range(0, 10, 2):
            gid = f"g{d:03d}{k}"
            date = pd.Timestamp("2025-10-21") + pd.Timedelta(days=d)
            close = 220 + rng.normal(0, 4)
            games.append(dict(season="2025-26", game_id=gid, game_date=date, home=order[k],
                              away=order[k + 1], open_total=close + rng.normal(0, 2),
                              close_total=close, total=close + rng.normal(0, 15),
                              open_margin=rng.normal(0, 6)))
            tg += [dict(game_id=gid, team=order[k], game_date=date, season="2025-26"),
                   dict(game_id=gid, team=order[k + 1], game_date=date, season="2025-26")]
    return pd.DataFrame(games), pd.DataFrame(tg)


def test_features_do_not_see_the_future():
    g, tg = season()
    full = tt.add_features(g, tg).set_index("game_id")
    cut = g.game_date.sort_values().iloc[len(g) // 2]
    early_g, early_tg = g[g.game_date <= cut], tg[tg.game_date <= cut]
    part = tt.add_features(early_g, early_tg).set_index("game_id")
    last_day = part[part.game_date == cut].index
    for col in tt.FEATURES:
        assert np.allclose(full.loc[last_day, col], part.loc[last_day, col]), col


def test_unplayed_game_takes_no_part_in_ratings_but_is_priced():
    g, tg = season()
    up = g.iloc[[-1]].assign(game_id="UP", close_total=np.nan, total=np.nan,
                             game_date=g.game_date.max() + pd.Timedelta(days=1))
    tg2 = pd.concat([tg, pd.DataFrame([dict(game_id="UP", team=up.home.iloc[0], game_date=up.game_date.iloc[0], season="2025-26"),
                                        dict(game_id="UP", team=up.away.iloc[0], game_date=up.game_date.iloc[0], season="2025-26")])])
    f = tt.add_features(pd.concat([g, up]), tg2).set_index("game_id")
    assert np.isfinite(f.loc["UP", tt.FEATURES].to_numpy(float)).all()
    assert f.loc["UP", "e_model"] != 0.0            # ratings exist from earlier games


def test_fit_predict_recovers_a_planted_effect():
    g, tg = season(n_days=120, seed=3)
    f = tt.add_features(g, tg)
    f["total"] = f.open_total + 0.8 * f.z_mkt + np.random.default_rng(1).normal(0, 3, len(f))
    f["res"] = f.total - f.open_total
    co = tt.fit(f, ["2025-26", "2026-27"], 1)
    slope = dict(zip(co["features"], np.array(co["beta"]) / np.array(co["sd"])))
    # results- and close-implied gaps are near-collinear in this toy season, so the planted
    # effect is shared between them; the ridge shrinks the sum a little
    assert 0.3 < slope["z_mkt"] + slope["e_model"] < 0.9
    assert np.corrcoef(tt.predict(co, f), f.res)[0, 1] > 0.3


def test_view_decisions_and_settlement():
    assert tv.decide(2.4, 20) == ("T2", "over", 1.0)
    assert tv.decide(-2.4, 20) == ("T2", "under", 1.0)
    assert tv.decide(1.3, 20) == ("T1", "over", 0.0)
    assert tv.decide(3.0, 8) == ("LATE", "over", 0.0)
    w = tv.settle_one("under", 220.5, 1.91, 1.0, 214, 218.0)
    assert w["outcome"] == 1 and w["pnl"] == pytest.approx(0.91) and w["clv_pts"] == pytest.approx(2.5)
    assert tv.settle_one("over", 220.0, 1.91, 1.0, 220, None) == dict(outcome=None, pnl=0.0, clv_pts=None)
    assert tv.settle_one("over", 220.5, 1.91, 0.0, 200, 222.0) == dict(outcome=0, pnl=0.0, clv_pts=1.5)


def test_frozen_coefficients_load():
    co = tt.coefficients()
    assert co["features"] == tt.FEATURES and co["frozen_for"] == "2026-27"


def test_sized_stake_scales_with_gap_and_never_adds_a_bet():
    assert tv.sized_stake(2.0, 1.0) == 1.0
    assert tv.sized_stake(-3.0, 1.0) == 1.5
    assert tv.sized_stake(9.0, 1.0) == tv.SIZED_CAP
    assert tv.sized_stake(4.0, 0.0) == 0.0
