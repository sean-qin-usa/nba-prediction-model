"""D267 PRE-DECLARED: for totals, is the close a better teacher than the final score?
Same features, same weighted ridge, same walk-forward as the D266 gate. Three fits:
  A  target = final - opener                         (the frozen D266 construction)
  B  target = close - opener                         (the line move: 6x less noise)
  C  B + a second ridge on (final - close) using the same features, shrunk 4x harder
Compared at the SAME number of bets: each season's top 15% by |prediction|.
ADOPT B or C as the next candidate only if its cover rate beats A in >= 10 of 14 seasons."""
import sys, numpy as np, pandas as pd
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
from nbapred.market import totals as tt
T0 = pd.read_csv(ROOT / "data" / "d266_totals_walkforward.csv.gz", dtype={"game_id": str})
import duckdb
DB = sys.argv[1]
f = pd.read_csv(ROOT / "data" / "ats19_frame_offset.csv.gz", dtype={"game_id": str}); f["game_id"] = f.game_id.str.zfill(10)
f = f.dropna(subset=["open_total", "close_total", "open_margin"]).drop_duplicates("game_id"); f = f[(f.open_total > 150) & (f.close_total > 150)]
c = duckdb.connect(DB, read_only=True)
pts = c.execute("""select h.game_id, h.pts + a.pts total from nba_games h join nba_games a using (game_id)
  where h.is_home and not a.is_home and h.game_id like '002%' and h.wl is not null""").fetchdf().drop_duplicates("game_id")
tg = c.execute("select game_id, team_abbrev team, game_date, season from nba_games where game_id like '002%' and season >= '2007-08' and season <= '2025-26'").fetchdf()
g = tt.add_features(f.merge(pts, on="game_id")[["season", "game_id", "game_date", "home", "away", "open_total", "close_total", "total", "open_margin"]], tg)
g["resc"] = g.total - g.close_total
seas = sorted(g.season.unique())
def fit(tr, i, y, lam):
    old = tt.RIDGE; tt.RIDGE = lam
    try: return tt.fit(tr.assign(res=tr[y]), seas, i)
    finally: tt.RIDGE = old
rows = []; allp = {k: [] for k in "ABC"}; keep = []
for i, sn in enumerate(seas):
    if i < 5: continue
    tr, te = g[g.season.isin(seas[:i])], g[g.season == sn]; keep.append(te)
    pA = tt.predict(fit(tr, i, "res", 400.0), te); pB = tt.predict(fit(tr, i, "move", 400.0), te)
    pC = pB + tt.predict(fit(tr, i, "resc", 1600.0), te)
    r = te.res.to_numpy(); mv = te.move.to_numpy(); row = dict(season=sn)
    for k, p in zip("ABC", (pA, pB, pC)):
        allp[k].append(p); thr = np.quantile(np.abs(p), 0.85); ms = (np.abs(p) >= thr) & (r != 0)
        w = (np.sign(p[ms]) * r[ms]) > 0; row[f"cov{k}"] = w.mean(); row[f"clv{k}"] = (np.sign(p[ms]) * mv[ms]).mean(); row[f"n{k}"] = int(ms.sum())
        row[f"mse{k}"] = ((r - p) ** 2).mean()
    rows.append(row)
O = pd.DataFrame(rows); pd.set_option("display.width", 220)
print(O[["season", "nA", "covA", "covB", "covC", "clvA", "clvB", "clvC"]].round(3).to_string(index=False))
se = lambda x: np.std(x, ddof=1) / np.sqrt(len(x))
for k in "ABC":
    print(f"{k}: top-15% cover mean {100 * O['cov' + k].mean():.1f}% | seasons above 52.4%: {(O['cov' + k] > .524).sum()}/14 | line captured {O['clv' + k].mean():+.2f}")
for k in "BC":
    d = O["cov" + k] - O.covA; dc = O["clv" + k] - O.clvA; dm = O["mse" + k] - O.mseA
    print(f"{k} minus A: cover {100 * d.mean():+.2f}pp (t {d.mean() / se(d):+.2f}), better in {(d > 0).sum()}/14 | line captured {dc.mean():+.2f} (t {dc.mean() / se(dc):+.2f}), better in {(dc > 0).sum()}/14 | squared error {dm.mean():+.3f} (t {dm.mean() / se(dm):+.2f})")
T = pd.concat(keep); r = T.res.to_numpy()
for k in "ABC":
    p = np.concatenate(allp[k])
    for q in (0.90, 0.80):
        thr = np.quantile(np.abs(p), q); ms = (np.abs(p) >= thr) & (r != 0); w = (np.sign(p[ms]) * r[ms]) > 0
        print(f"   {k} pooled top {int((1 - q) * 100)}%: {100 * w.mean():.1f}% ±{100 * np.sqrt(w.mean() * (1 - w.mean()) / len(w)):.1f} n={len(w)} overs {100 * (p[ms] > 0).mean():.0f}%")
