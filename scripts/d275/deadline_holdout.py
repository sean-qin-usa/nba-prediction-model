"""D275c: the totals rule in the 3 weeks after the trade deadline, checked on the 2007-12 holdout
(model fitted on 2012-26 only, as in D267), and against the plain February effect."""
import sys, numpy as np, pandas as pd, duckdb
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent.parent; sys.path.insert(0, str(ROOT))
from nbapred.market import totals as tt
f = pd.read_csv(ROOT/"data"/"ats19_frame_offset.csv.gz", dtype={"game_id": str}); f["game_id"] = f.game_id.str.zfill(10)
f = f.dropna(subset=["open_total","close_total","open_margin"]).drop_duplicates("game_id"); f = f[(f.open_total>150)&(f.close_total>150)]
c = duckdb.connect(str(ROOT/"data"/"nba.duckdb"), read_only=True)
pts = c.execute("select h.game_id, h.pts+a.pts total from nba_games h join nba_games a using (game_id) where h.is_home and not a.is_home and h.game_id like '002%' and h.wl is not null").fetchdf().drop_duplicates("game_id")
tg = c.execute("select game_id, team_abbrev team, game_date, season from nba_games where game_id like '002%' and season>='2007-08' and season<='2025-26'").fetchdf()
g = tt.add_features(f.merge(pts,on="game_id")[["season","game_id","game_date","home","away","open_total","close_total","total","open_margin"]], tg)
seas = sorted(g.season.unique()); early = seas[:5]
co = tt.fit(g[~g.season.isin(early)].assign(season="x"), ["x","y"], 1); H = g[g.season.isin(early)].copy(); H["pred"] = tt.predict(co, H)
W = pd.read_csv(ROOT/"data"/"d266_totals_walkforward.csv.gz", dtype={"game_id": str})
DL = {'2007-08':'2008-02-21','2008-09':'2009-02-19','2009-10':'2010-02-18','2010-11':'2011-02-24','2011-12':'2012-03-15','2012-13':'2013-02-21','2013-14':'2014-02-20','2014-15':'2015-02-19','2015-16':'2016-02-18','2016-17':'2017-02-23','2017-18':'2018-02-08','2018-19':'2019-02-07','2019-20':'2020-02-06','2020-21':'2021-03-25','2021-22':'2022-02-10','2022-23':'2023-02-09','2023-24':'2024-02-08','2024-25':'2025-02-06','2025-26':'2026-02-05'}
def cut(lbl, d):
    n=len(d); p=d.won.mean() if n else float('nan'); print(f"   {lbl:46} {100*p:5.1f}% ± {100*np.sqrt(p*(1-p)/max(n,1)):3.1f}  n={n}")
for name, d in (("2012-26 walk-forward", W), ("2007-12 holdout", H)):
    d = d.copy(); d["game_date"] = pd.to_datetime(d.game_date); d["since"] = (d.game_date - pd.to_datetime(d.season.map(DL))).dt.days
    b = d[(d.pred.abs()>=2)&(d.res!=0)].copy(); b["won"] = (np.sign(b.pred)*b.res>0).astype(float); b["over"] = b.pred>0
    print(name, f"| all bets {100*b.won.mean():.1f}% n={len(b)}")
    cut("28 days before the deadline", b[(b.since>=-28)&(b.since<0)]); cut("0-21 days after the deadline", b[(b.since>=0)&(b.since<=21)]); cut("22-45 days after", b[(b.since>21)&(b.since<=45)])
    cut("   0-21 after: overs", b[(b.since>=0)&(b.since<=21)&b.over]); cut("   0-21 after: unders", b[(b.since>=0)&(b.since<=21)&~b.over])
    x = b[(b.since>=0)&(b.since<=21)]; by = x.groupby("season").won.agg(["mean","size"]); print("      by season:", {k[2:]: f"{100*m:.0f}% ({int(n)})" for k,(m,n) in by.iterrows()})
    feb = b[b.game_date.dt.month==2]; cut("February, before the deadline", feb[feb.since<0]); cut("February, after the deadline", feb[feb.since>=0])
    late = b[b.season.isin(['2020-21','2011-12'])]; cut("late-deadline seasons (Mar): 0-21 after", late[(late.since>=0)&(late.since<=21)]); cut("late-deadline seasons: February", late[late.game_date.dt.month==2])
    a = d[(d.since>=0)&(d.since<=21)]; o = d[(d.since<-28)|(d.since>45)]
    print(f"      mean (final - opener): post-deadline {a.res.mean():+.2f}, rest {o.res.mean():+.2f} | mean line move toward final: post {(-(a.res).abs()+(a.total-a.open_total).abs()).mean():.2f}")
