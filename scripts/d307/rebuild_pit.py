"""D307: rebuild injury_reports_pit from the archived 5pm report PDFs with the parser fixed in D306
(a NOT YET SUBMITTED line no longer hides the game date that opens the next day's block).
Replaces every row up to the table's own last report date; later rows, if any, are left alone.
usage: scripts/d307/rebuild_pit.py <database> [--dry]      Parsing is done before the database is opened for writing."""
import sys, time, re
from pathlib import Path
from multiprocessing import Pool
R = Path(__file__).resolve().parent.parent.parent; sys.path.insert(0, str(R))
import duckdb, pandas as pd
from nbapred.ingest.injury_pdf import parse_pdf
def one(f):
    try: return parse_pdf(f)
    except Exception as e: return [dict(_bad=f.name, _err=str(e)[:80])]
def connect(db, ro):
    for _ in range(60):
        try: return duckdb.connect(db, read_only=ro)
        except duckdb.IOException: time.sleep(10)
    sys.exit("database locked")
if __name__ == "__main__":
    db, dry = sys.argv[1], "--dry" in sys.argv
    files = [f for f in sorted((R / "data/raw/injury_reports").glob("Injury-Report_*.pdf")) if re.search(r"_05(_00)?PM\.pdf$", f.name)]
    with Pool(6) as p: rows = [r for rs in p.map(one, files, chunksize=20) for r in rs]
    bad = [r for r in rows if "_bad" in r]; assert not bad, bad[:3]
    df = pd.DataFrame(rows); df["game_date"] = pd.to_datetime(df.game_date, format="%m/%d/%Y", errors="coerce").dt.date; df["report_date"] = pd.to_datetime(df.report_date).dt.date
    df = df.dropna(subset=["game_date"]).drop_duplicates(subset=["report_date", "edition", "game_date", "team", "player"])
    assert set(df.edition) == {"05PM"}, set(df.edition)
    c = connect(db, True); old = c.execute("select * from injury_reports_pit").df(); c.close()
    cut = old.report_date.max(); new = df[df.report_date <= cut.date() if hasattr(cut, "date") else df.report_date <= cut]
    old["report_date"] = pd.to_datetime(old.report_date).dt.date; old["game_date"] = pd.to_datetime(old.game_date).dt.date
    k = ["report_date", "edition", "game_date", "team", "player", "status"]
    m = old[k].merge(new[k], how="outer", indicator=True)
    print(f"{db}: files {len(files)} | old rows {len(old)} new rows {len(new)} | unchanged {int((m._merge == 'both').sum())} | only old {int((m._merge == 'left_only').sum())} | only new {int((m._merge == 'right_only').sum())} | report days old {old.report_date.nunique()} new {new.report_date.nunique()} | next-day rows old {int((old.game_date > old.report_date).sum())} new {int((new.game_date > new.report_date).sum())}")
    if dry: sys.exit(0)
    w = connect(db, False); w.register("_new", new); w.execute("begin")
    w.execute("delete from injury_reports_pit where report_date <= ?", [cut])
    w.execute("insert into injury_reports_pit select report_date, edition, game_date, matchup, team, player, status, reason from _new")
    w.execute("commit"); n = w.execute("select count(*) from injury_reports_pit").fetchone()[0]; w.close(); print("written; table rows", n)
