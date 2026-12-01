"""Recovered from the session of 2026-11-16/17 (run from the repo root). Reads the repaired frames."""
import sys, numpy as np, pandas as pd, duckdb
sys.path.insert(0,'.')
from nbapred.market import totals as tt
S="data/session_inputs"
T=pd.read_csv('data/d266_totals_walkforward.csv.gz'); A=pd.read_csv(f"{S}/replay/d266_preds.csv").rename(columns={'v1':'pred'})
# totals holdout 2007-12 (fit on 2012-26)
f=pd.read_csv('data/ats19_frame_offset.csv.gz',dtype={'game_id':str}); f['game_id']=f.game_id.str.zfill(10)
f=f.dropna(subset=['open_total','close_total','open_margin']).drop_duplicates('game_id'); f=f[(f.open_total>150)&(f.close_total>150)]
c=duckdb.connect(f"{S}/replay/snap5.duckdb",read_only=True)
pts=c.execute("select h.game_id,h.pts+a.pts total from nba_games h join nba_games a using(game_id) where h.is_home and not a.is_home and h.game_id like '002%' and h.wl is not null").fetchdf().drop_duplicates('game_id')
tg=c.execute("select game_id,team_abbrev team,game_date,season from nba_games where game_id like '002%' and season>='2007-08' and season<='2025-26'").fetchdf()
g=tt.add_features(f.merge(pts,on='game_id')[['season','game_id','game_date','home','away','open_total','close_total','total','open_margin']],tg)
seas=sorted(g.season.unique()); H=g[g.season.isin(seas[:5])].copy(); H['pred']=tt.predict(tt.fit(g[~g.season.isin(seas[:5])].assign(season='x'),['x','y'],1),H)
for d in (T,A,H):
    d['game_date']=pd.to_datetime(d.game_date); d['day']=(d.game_date-d.groupby('season').game_date.transform('min')).dt.days; d['mon']=d.game_date.dt.month
    d['bet']=(d.pred.abs()>=2)&(d.res!=0); d['won']=(np.sign(d.pred)*d.res)>0; d['pnl']=np.where(d.won,0.909,-1.0)
def row(lab,x,ns):
    if len(x)<15: return f"  {lab:22} n={len(x)} (too few)"
    by=x.groupby('season').pnl.sum(); se=np.sqrt(x.won.mean()*(1-x.won.mean())/len(x))
    return f"  {lab:22} {len(x):4} bets ({len(x)/ns:4.1f}/season) cover {100*x.won.mean():5.1f}% ±{100*se:.1f} ROI {100*x.pnl.mean():+5.1f}% | winning seasons {(by>0).sum()}/{by.size}"
MON=[("Oct-Nov",(10,11)),("Dec",(12,)),("Jan",(1,)),("Feb",(2,)),("Mar",(3,)),("Apr",(4,))]
for name,d in (("TOTALS rule, 2012-26 walk-forward",T),("TOTALS rule, 2007-12 holdout",H),("SPREAD rule, 2012-26 walk-forward",A)):
    b=d[d.bet & ~d.season.isin(['2019-20','2020-21'])] if False else d[d.bet]; ns=d.season.nunique(); print(name); print(row("whole season",b,ns))
    for lab,ms in MON: print(row(lab,b[b.mon.isin(ms)],ns))
print("TOTALS 2012-26, other cuts")
b=T[T.bet]; ns=14
for lab,ms in (("overs",b.pred>0),("unders",b.pred<0),("gap 2-3",b.pred.abs()<3),("gap 3-4",(b.pred.abs()>=3)&(b.pred.abs()<4)),("gap 4+",b.pred.abs()>=4),("opening total low third",b.open_total<=T.open_total.quantile(.33)),("opening total high third",b.open_total>=T.open_total.quantile(.67)),
               ("either team on back-to-back",b.n_b2b>=1),("both rested",b.n_b2b==0),("close spread (<4)",b.abs_spread<4),("big spread (9+)",b.abs_spread>=9)):
    print(row(lab,b[ms],ns))
print("SPREAD 2012-26, other cuts")
b=A[A.bet]; fav=np.sign(b.pred)==np.sign(b.open_margin)
for lab,ms in (("model on favourite",fav),("model on underdog",~fav),("model on home",b.pred>0),("model on away",b.pred<0),("gap 2-2.5",b.pred.abs()<2.5),("gap 2.5+",b.pred.abs()>=2.5),("close spread (<4)",b.open_margin.abs()<4),("big spread (9+)",b.open_margin.abs()>=9)):
    print(row(lab,b[ms],14))
# both rules by era
for name,d in (("TOTALS",T),("SPREAD",A)):
    b=d[d.bet]; print(name,"by era:",{k:f"{100*v.won.mean():.1f}% ({len(v)})" for k,v in b.groupby(np.where(b.season<'2017-18','2012-17',np.where(b.season<'2022-23','2017-22','2022-26')))})
