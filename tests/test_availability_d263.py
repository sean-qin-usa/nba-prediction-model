"""D263: live availability, ghost players, freshness guards, DARKO sync."""
import datetime as dt
import json
import sys
from pathlib import Path

import duckdb
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

from nbapred import availability as av  # noqa: E402
from nbapred.ingest import injury_report, odds_sched  # noqa: E402
from nbapred.model import absence  # noqa: E402

DAY = dt.date(2026, 11, 4)
PHI, DET = 1610612755, 1610612765
ET = injury_report.ET


class Comp:
    def __init__(self, players):
        self.players = players


def player(team, days_ago):
    return dict(team_id=team, last_played=DAY - dt.timedelta(days=days_ago),
                trail_min=30.0, talent=1.0)


@pytest.fixture
def con():
    c = duckdb.connect(":memory:")
    c.execute("""CREATE TABLE nba_players(player_id BIGINT, first_name VARCHAR, last_name VARCHAR)""")
    c.execute("""CREATE TABLE darko_dpm(snapshot_date DATE, nba_player_id BIGINT, player_name VARCHAR,
                 position VARCHAR, age DOUBLE, dpm DOUBLE, o_dpm DOUBLE, d_dpm DOUBLE, box_o_dpm DOUBLE,
                 box_d_dpm DOUBLE, onoff_o_dpm DOUBLE, onoff_d_dpm DOUBLE, ingest_ts TIMESTAMPTZ)""")
    c.execute("""CREATE TABLE injury_reports(report_ts TIMESTAMPTZ, ingest_ts TIMESTAMPTZ, game_date DATE,
                 matchup VARCHAR, team VARCHAR, player_name VARCHAR, status VARCHAR, reason VARCHAR, raw_file VARCHAR)""")
    c.execute("""CREATE TABLE injury_reports_pit(report_date DATE, edition VARCHAR, game_date DATE,
                 matchup VARCHAR, team VARCHAR, player VARCHAR, status VARCHAR, reason VARCHAR)""")
    c.execute("""CREATE TABLE nba_games(season VARCHAR, game_id VARCHAR, game_date DATE, team_id BIGINT,
                 team_abbrev VARCHAR, matchup VARCHAR, is_home BOOLEAN, wl VARCHAR, pts INTEGER, ingest_ts TIMESTAMPTZ)""")
    c.execute("""CREATE TABLE player_game_stats(game_id VARCHAR, team_id BIGINT, player_id BIGINT, seconds INTEGER)""")
    c.execute("""INSERT INTO nba_players VALUES (1,'Luka','Dončić'),(2,'Jamal','Mashburn'),(3,'Joel','Embiid')""")
    c.execute("""INSERT INTO darko_dpm(snapshot_date,nba_player_id,player_name) VALUES ('2026-11-04',9,'New Rookie')""")
    return c


def report(c, hour, minute, team, player, status, reason="Injury/Illness - Knee"):
    ts = dt.datetime(2026, 11, 4, hour, minute, tzinfo=ET)
    c.execute("INSERT INTO injury_reports VALUES (?,?,?,?,?,?,?,?,?)",
              [ts, ts, DAY, "PHI@DET", team, player, status, reason, "f.pdf"])


def test_accented_and_rookie_names_resolve(con):
    names = av.name_map(con)
    assert names[av.report_name("Doncic, Luka")] == 1
    assert names[av.report_name("Rookie, New")] == 9


def test_latest_edition_replaces_earlier_listing(con):
    report(con, 13, 0, "Philadelphia 76ers", "Embiid, Joel", "Out")
    report(con, 17, 0, "Philadelphia 76ers", "Mashburn, Jamal", "Questionable")
    later, _ = av.latest_reports(con, DAY, dt.datetime(2026, 11, 4, 18, 0, tzinfo=ET))
    assert set(later[PHI]) == {2}          # Embiid was cleared by the 5PM edition
    early, _ = av.latest_reports(con, DAY, dt.datetime(2026, 11, 4, 14, 0, tzinfo=ET))
    assert set(early[PHI]) == {3}          # and that report did not exist yet at 2PM


def test_report_after_as_of_is_invisible(con):
    report(con, 17, 0, "Philadelphia 76ers", "Embiid, Joel", "Out")
    r, ts = av.latest_reports(con, DAY, dt.datetime(2026, 11, 4, 16, 59, tzinfo=ET))
    assert r == {} and ts is None


def _assemble(con, players):
    games = [("g1", DET, PHI)]
    return av.assemble(con, DAY, games, Comp(players), {PHI: "PHI", DET: "DET"}, view="post",
                       as_of=dt.datetime(2026, 11, 4, 18, 0, tzinfo=ET))


def test_ghost_never_enters_outs_or_star(con):
    # Mashburn's last box row is for another franchise; his last real game is years old.
    con.execute("INSERT INTO nba_games(game_id,game_date,team_id) VALUES ('0020500009','2005-11-02',?)", [PHI])
    con.execute("INSERT INTO player_game_stats VALUES ('0020500009',?,2,0)", [PHI])
    a = _assemble(con, {2: dict(team_id=DET, last_played=dt.date(2004, 3, 7), trail_min=35., talent=0.),
                        3: player(PHI, 1)})
    assert a["outs"]["g1"][DET] == {} and a["star"].get(DET, set()) == set()
    assert absence.expected_out(a["outs"]["g1"][DET]) == 0.0


def test_recently_traded_player_is_out_but_not_a_star_injury(con):
    con.execute("INSERT INTO nba_games(game_id,game_date,team_id) VALUES ('0022600001','2026-11-03',?)", [PHI])
    con.execute("INSERT INTO player_game_stats VALUES ('0022600001',?,3,1800)", [PHI])
    a = _assemble(con, {3: player(DET, 2)})
    assert a["outs"]["g1"][DET] == {3: 1.0}
    assert 3 not in a["star"].get(DET, set())


def test_status_prices_use_measured_rates(con):
    report(con, 17, 0, "Philadelphia 76ers", "Embiid, Joel", "Questionable")
    a = _assemble(con, {3: player(PHI, 1)})
    q = av.coefficients()["status_dnp"]["Questionable"]
    assert a["outs"]["g1"][PHI][3] == pytest.approx(q)
    assert 3 not in a["star"][PHI]         # only a reported Out reads as star-out


def test_rest_diff_matches_d225_definition(con):
    con.execute("""INSERT INTO nba_games(game_id,game_date,team_id,team_abbrev) VALUES
                   ('0021','2026-11-03',?,'PHI'),('0022','2026-11-01',?,'DET')""", [PHI, DET])
    assert av.rest_diffs(con, DAY, [("g", DET, PHI)])["g"] == 3 - 1


def test_poller_uses_current_filename_and_window():
    assert "05_00PM" in injury_report.STAMPS and "05PM" not in injury_report.STAMPS
    calls = []
    orig = injury_report._fetch
    injury_report._fetch = lambda day, stamp, m: calls.append((day, stamp)) or 0
    try:
        injury_report.poll_once(dt.datetime(2026, 11, 4, 17, 5, tzinfo=ET))
    finally:
        injury_report._fetch = orig
    assert (DAY, "05_00PM") in calls and (DAY, "05_30PM") not in calls
    assert len(calls) <= 7


def test_open_keeps_h2h_when_budget_trims_intraday():
    tip = dt.datetime(2026, 11, 3, 0, 0, tzinfo=dt.timezone.utc)
    p = odds_sched.plan([tip], allowance=4, cost_core=1, cost_extra=2)
    assert next(t for t in p if t.kind == "open").extra is True
    p = odds_sched.plan([tip], allowance=2, cost_core=1, cost_extra=2)
    assert {t.kind for t in p} >= {"open", "close"}
    assert not any(t.extra for t in p)     # below OPEN+CLOSE+h2h, the markets go


def test_darko_board_decodes_and_is_admitted_after_its_through_date():
    import load_darko_live as ld
    from nbapred.model.composition import CompositionModel as CM
    blob = {"nodes": [None, {"type": "data", "data": [
        {"players": 1, "ratingsThrough": 9}, {"keys": 2, "values": 4},
        [3], "nba_id", [5], [6], 7, 2.5, "unused", "2026-11-04"]}]}
    # keys=['nba_id'], values=[[7]] exercises the index-indirection format
    d = ld.decode(blob)
    assert d["ratingsThrough"] == "2026-11-04"
    assert ld.columnar(d["players"]) == [{"nba_id": 7}]
    c = duckdb.connect(":memory:")
    c.execute("""CREATE TABLE darko_history(player_id BIGINT, date DATE, dpm DOUBLE, o_dpm DOUBLE,
        d_dpm DOUBLE, box_dpm DOUBLE, box_odpm DOUBLE, box_ddpm DOUBLE, x_minutes DOUBLE, age DOUBLE,
        PRIMARY KEY(player_id,date))""")
    c.execute("INSERT INTO darko_history(player_id,date,dpm) VALUES (1,'2026-07-26',1.0),(1,'2026-11-04',2.0)")
    assert CM._darko_asof(c, dt.date(2026, 11, 5))[1] == 2.0
    assert CM._darko_asof(c, dt.date(2026, 11, 4))[1] == 1.0


def test_bridge_weights_soft_availability():
    from nbapred.model.october_bridge import OctoberBridge as B
    b = B.__new__(B)
    b.contrib = {1: (PHI, 2.0), 2: (PHI, 1.0)}
    assert b.strength(PHI, {1: 0.5}) == pytest.approx(2.0)
    assert b.strength(PHI, {1}) == pytest.approx(1.0)
    assert b.strength(PHI) == pytest.approx(3.0)


def test_espn_quotes_only_pre_tip(tmp_path):
    import bet_engine as be
    def line(ts):
        return json.dumps({"snapshot_ts": ts, "event_id": "1", "date": "2026-11-05T00:00Z",
            "name": "PHI @ GS", "odds": [{"moneyline": {"home": {"close": {"odds": "-150"}},
                                          "away": {"close": {"odds": "+130"}}}}]},
                          separators=(",", ":"))
    f = tmp_path / "lines.jsonl"
    f.write_text(line("2026-11-04T23:30:00+00:00") + "\n" + line("2026-11-05T00:30:00+00:00") + "\n")
    q = be.espn_quotes(["2026-11-04", "2026-11-05"], path=f)
    assert len(q) == 2 and {x[10] for x in q} == {"Golden State Warriors", "Philadelphia 76ers"}
    assert all(x[0] < x[4] for x in q)


def test_unrated_talent_only_after_the_cutoff():
    from nbapred.model.composition import unrated_talent, UNRATED_DPM
    assert unrated_talent(dt.date(2026, 11, 4)) == UNRATED_DPM
    assert unrated_talent(dt.date(2025, 11, 4)) == 0.0   # certified cutoffs are unchanged
    assert unrated_talent(dt.date(2025, 11, 4), 3) == 0.0


def test_unrated_talent_follows_draft_slot():
    from nbapred.model.composition import unrated_talent, UNRATED_DPM
    d = dt.date(2026, 11, 4)
    assert unrated_talent(d, 2) > unrated_talent(d, 10) > unrated_talent(d, 25) > unrated_talent(d, 45)
    assert unrated_talent(d, float("nan")) == UNRATED_DPM
    assert unrated_talent(d, None) == UNRATED_DPM < -2.0


def test_talent_health_flags_a_dead_feed():
    from nbapred.model.composition import talent_health
    c = duckdb.connect(":memory:")
    c.execute("CREATE TABLE darko_history(player_id BIGINT, date DATE, dpm DOUBLE)")
    c.execute("INSERT INTO darko_history VALUES (1,'2026-07-26',1.0)")
    comp = Comp({1: player(PHI, 1), 2: player(PHI, 2)})
    comp.unrated = {2}
    h = talent_health(c, comp, {PHI}, DAY)
    assert not h["ok"] and "WARNING" in h["line"] and h["unrated_share"] == pytest.approx(0.5)
    c.execute("INSERT INTO darko_history VALUES (1,'2026-11-03',1.1)")
    comp.unrated = set()
    assert talent_health(c, comp, {PHI}, DAY)["ok"]


def test_tomorrows_repeat_matchup_cannot_price_tonight():
    import bet_engine as be
    utc = dt.timezone.utc
    tonight = dt.datetime(2026, 11, 5, 0, 0, tzinfo=utc)      # 7PM ET on the 4th
    tomorrow = dt.datetime(2026, 11, 6, 0, 0, tzinfo=utc)
    q = lambda tip: (dt.datetime(2026, 11, 4, 20, 0, tzinfo=utc), None, "espn", "1", tip, "H", "A",
                     "b", None, "h2h", "H", None, 1.5, None, "f")
    assert be._todays([q(tonight), q(tomorrow)], DAY) == [q(tonight)]
