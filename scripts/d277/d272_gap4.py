"""Recovered from the session of 2026-11-16/17 (run from the repo root). Reads the repaired frames."""
import sys, numpy as np, pandas as pd, duckdb
sys.path.insert(0,'.')
from nbapred.market import totals as tt
S="data/session_inputs"
T=pd.read_csv('data/d266_totals_walkforward.csv.gz')
f=pd.read_csv('data/ats19_frame_offset.csv.gz',dtype={'game_id':str}); f['game_id']=f.game_id.str.zfill(10)
f=f.dropna(subset=['open_total','close_total','open_margin']).drop_duplicates('game_id'); f=f[(f.open_total>150)&(f.close_total>150)]
c=duckdb.connect(f"{S}/replay/snap5.duckdb",read_only=True)
pts=c.execute("select h.game_id,h.pts+a.pts total from nba_games h join nba_games a using(game_id) where h.is_home and not a.is_home and h.game_id like '002%' and h.wl is not null").fetchdf().drop_duplicates('game_id')
tg=c.execute("select game_id,team_abbrev team,game_date,season from nba_games where game_id like '002%' and season>='2007-08' and season<='2025-26'").fetchdf()
g=tt.add_features(f.merge(pts,on='game_id')[['season','game_id','game_date','home','away','open_total','close_total','total','open_margin']],tg)
seas=sorted(g.season.unique()); H=g[g.season.isin(seas[:5])].copy(); H['pred']=tt.predict(tt.fit(g[~g.season.isin(seas[:5])].assign(season='x'),['x','y'],1),H)
def show(lab,d,thr):
    x=d[(d.pred.abs()>=thr)&(d.res!=0)]; w=(np.sign(x.pred)*x.res)>0; pnl=np.where(w,0.909,-1.0); by=pd.Series(pnl,index=x.season).groupby(level=0).agg(['sum','size'])
    g_=np.random.default_rng(2); idx=g_.integers(0,len(w),(4000,len(w))); cv=w.to_numpy()[idx].mean(1)
    print(f"{lab:34} {len(x):4} bets ({len(x)/d.season.nunique():4.1f}/season) cover {100*w.mean():.1f}% [{100*np.percentile(cv,2.5):.0f},{100*np.percentile(cv,97.5):.0f}] ROI {100*pnl.mean():+.1f}% | units/season {pnl.sum()/d.season.nunique():+.1f} | losing seasons {(by['sum']<0).sum()}/{len(by)} | line moved our way {(np.sign(x.pred)*x.move).mean():+.1f}")
    return x.assign(w=w)
for thr in (2,3,4,5):
    x=show(f"2012-26, gap {thr}+",T,thr)
x=show("2012-26, gap 4+",T,4); print("   by season (wins-losses):",{s:f"{int(v.w.sum())}-{int((~v.w).sum())}" for s,v in x.groupby('season')})
show("2012-26, gap 4+, without 2024-25",T[T.season!='2024-25'],4)
show("2007-12 HOLDOUT, gap 3+",H,3); show("2007-12 HOLDOUT, gap 4+",H,4)
x=T[(T.pred.abs()>=4)&(T.res!=0)]; mv=np.sign(x.pred)*x.move; w=(np.sign(x.pred)*x.res)>0
print("gap 4+: line later moved 1+ our way in",f"{100*(mv>=1).mean():.0f}% of bets; average move {mv.mean():+.1f} pts; share of bets from 2023-26: {100*(x.season>='2023-24').mean():.0f}%")
