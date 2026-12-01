"""D268: what raises ROI on the chosen games without touching the models?
Walk-forward predictions only (sides: shipped offset; totals: D266). -110 unless stated."""
import sys, numpy as np, pandas as pd, duckdb
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
from nbapred.market import totals as tt
S = sys.argv[1]
A = pd.read_csv(f"{S}/replay/d266_preds.csv", dtype={"game_id": str}).rename(columns={"v1": "pred"})
T = pd.read_csv(ROOT / "data" / "d266_totals_walkforward.csv.gz", dtype={"game_id": str})
for d in (A, T):
    d["game_date"] = pd.to_datetime(d.game_date); d["day"] = (d.game_date - d.groupby("season").game_date.transform("min")).dt.days
def tab(d, lo, hi=99, price=1.909, extra=None, wt=None):
    ms = (d.pred.abs() >= lo) & (d.pred.abs() < hi) & (d.res != 0)
    if extra is not None: ms &= extra
    x = d[ms]; w = (np.sign(x.pred) * x.res) > 0; st = np.ones(len(x)) if wt is None else wt(x.pred.abs())
    pnl = np.where(w, price - 1, -1.0) * np.asarray(st); by = pd.Series(pnl, index=x.season).groupby(level=0).sum()
    return f"{len(x):5} bets ({len(x) / d.season.nunique():3.0f}/season) cover {100 * w.mean():.1f}% ROI {100 * pnl.sum() / st.sum():+5.1f}% | {pnl.sum() / d.season.nunique():+5.1f} units/season | losing seasons {(by < 0).sum()}/{d.season.nunique()}"
print("THRESHOLD: fewer, better bets or more, thinner ones")
for lab, d, grid in (("SIDES ", A, (1.5, 2.0, 2.5, 3.0)), ("TOTALS", T, (1.5, 2.0, 2.5, 3.0, 4.0))):
    for thr in grid: print(f"  {lab} gap >= {thr}: {tab(d, thr)}")
    for lo, hi in ((1.5, 2.0), (2.0, 2.5), (2.5, 3.0), (3.0, 99)): print(f"  {lab} band {lo}-{hi if hi < 99 else '+'}: {tab(d, lo, hi)}")
print("\nPRICE, both rules at gap >= 2:")
for lab, pr in (("-115", 1.870), ("-110", 1.909), ("-105", 1.952), ("even -100", 2.0)):
    n = 0; u = 0
    for d in (A, T):
        x = d[(d.pred.abs() >= 2) & (d.res != 0)]; w = (np.sign(x.pred) * x.res) > 0; n += len(x); u += np.where(w, pr - 1, -1.0).sum()
    print(f"  {lab:10} ROI {100 * u / n:+.1f}%")
print("  half a point better number is worth about 1.5pp of cover: +3pp of ROI")
print("\nSTAKE in proportion to the gap (1 unit at 2 points), gap >= 2:")
for lab, d in (("SIDES ", A), ("TOTALS", T)): print(f"  {lab} flat: {tab(d, 2.0)}\n  {lab} sized: {tab(d, 2.0, wt=lambda a: np.minimum(a / 2.0, 2.5))}")
print("\nTOTALS BY DAY OF SEASON, gap >= 2 (2012-26 walk-forward; seen after the gate):")
for lo, hi in ((0, 45), (45, 75), (75, 400)): print(f"  days {lo}-{hi}: {tab(T, 2.0, extra=(T.day >= lo) & (T.day < hi))}")
# confirm the day-of-season pattern on the untouched 2007-12 holdout before believing it
f = pd.read_csv(ROOT / "data" / "ats19_frame_offset.csv.gz", dtype={"game_id": str}); f["game_id"] = f.game_id.str.zfill(10)
f = f.dropna(subset=["open_total", "close_total", "open_margin"]).drop_duplicates("game_id"); f = f[(f.open_total > 150) & (f.close_total > 150)]
c = duckdb.connect(f"{S}/replay/snap5.duckdb", read_only=True)
pts = c.execute("select h.game_id, h.pts + a.pts total from nba_games h join nba_games a using (game_id) where h.is_home and not a.is_home and h.game_id like '002%' and h.wl is not null").fetchdf().drop_duplicates("game_id")
tg = c.execute("select game_id, team_abbrev team, game_date, season from nba_games where game_id like '002%' and season >= '2007-08' and season <= '2025-26'").fetchdf()
g = tt.add_features(f.merge(pts, on="game_id")[["season", "game_id", "game_date", "home", "away", "open_total", "close_total", "total", "open_margin"]], tg)
seas = sorted(g.season.unique()); te = g[g.season.isin(seas[:5])].copy()
te["pred"] = tt.predict(tt.fit(g[~g.season.isin(seas[:5])].assign(season="x"), ["x", "y"], 1), te)
te["day"] = (te.game_date - te.groupby("season").game_date.transform("min")).dt.days
print("SAME SPLIT ON THE 2007-12 HOLDOUT (never used to find it):")
for lo, hi in ((0, 45), (45, 75), (75, 400)): print(f"  days {lo}-{hi}: {tab(te, 2.0, extra=(te.day >= lo) & (te.day < hi))}")
print("SIDES BY DAY OF SEASON, gap >= 2:")
for lo, hi in ((0, 45), (45, 75), (75, 400)): print(f"  days {lo}-{hi}: {tab(A, 2.0, extra=(A.day >= lo) & (A.day < hi))}")
