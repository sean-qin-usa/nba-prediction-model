"""Recovered from the session of 2026-11-16/17 (run from the repo root). Reads the repaired frames."""
import sys, json, numpy as np, pandas as pd, duckdb
sys.path.insert(0,'.')
from nbapred.market import totals as tt
S="data/session_inputs"
T=pd.read_csv('data/d266_totals_walkforward.csv.gz'); A=pd.read_csv(f"{S}/replay/d266_preds.csv",dtype={'game_id':str}).rename(columns={'v1':'pred'})
for d in (T,A):
    d['game_date']=pd.to_datetime(d.game_date); d['day']=(d.game_date-d.groupby('season').game_date.transform('min')).dt.days; d['mon']=d.game_date.dt.month
    d['bet']=(d.pred.abs()>=2)&(d.res!=0); d['won']=(np.sign(d.pred)*d.res)>0
cv=lambda x: f"{100*x.won.mean():.1f}% (n={len(x)})" if len(x) else "n=0"
from math import erf, sqrt
Phi=lambda z: 0.5*(1+erf(z/sqrt(2)))
print("1. DOES COVER RISE WITH THE GAP AS THE MODEL ITSELF IMPLIES? expected = P(result beats line | gap, outcome sd)")
for name,d,sd,bands in (("totals",T,18.0,((2,3),(3,4),(4,99))),("spread",A,12.6,((2,2.5),(2.5,3),(3,99)))):
    for lo,hi in bands:
        x=d[d.bet&(d.pred.abs()>=lo)&(d.pred.abs()<hi)]; print(f"   {name} gap {lo}-{hi if hi<99 else '+'}: mean gap {x.pred.abs().mean():.2f} | implied {100*Phi(x.pred.abs().mean()/sd):.1f}% | actual {cv(x)}")
print("2. SPREADS EARLY: is the model more right per point, or just disagreeing more?")
for lab,ms in (("Oct-Nov",A.mon.isin((10,11))),("Dec-Mar",A.mon.isin((12,1,2,3))),("Apr",A.mon==4)):
    x=A[ms]; sl=np.polyfit(x.edge,x.res,1)[0]; print(f"   {lab:8} games {len(x):5} | sd of model-vs-opener gap {x.edge.std():.2f} pts | share of games that become bets {100*x.bet.mean():.1f}% | points of result per point of gap {sl:+.3f} | cover on bets {cv(x[x.bet])}")
print("3. SPREADS IN APRIL: who is the model backing?")
c=duckdb.connect(f"{S}/replay/snap5.duckdb",read_only=True)
g=c.execute("select season,team_abbrev t,game_date,wl from nba_games where game_id like '002%' and season>='2012-13' and season<='2025-26' and wl is not null").fetchdf().drop_duplicates(['t','game_date'])
g['game_date']=pd.to_datetime(g.game_date); g=g.sort_values(['season','t','game_date']); g['w']=(g.wl=='W').astype(float)
g['wp']=g.groupby(['season','t']).w.transform(lambda s: s.shift(1).expanding().mean()); wp={(r.t,r.game_date):r.wp for r in g.itertuples()}
A['wp_h']=[wp.get((h,d),np.nan) for h,d in zip(A.home,A.game_date)]; A['wp_a']=[wp.get((a,d),np.nan) for a,d in zip(A.away,A.game_date)]
A['wp_side']=np.where(A.pred>0,A.wp_h,A.wp_a); A['wp_opp']=np.where(A.pred>0,A.wp_a,A.wp_h)
ap=A[A.bet&(A.mon==4)]; ot=A[A.bet&(A.mon!=4)]
for lab,x in (("April",ap),("rest of season",ot)):
    print(f"   {lab:15} model backs a team under .400: {cv(x[x.wp_side<.4])} | backs a team .400-.600: {cv(x[(x.wp_side>=.4)&(x.wp_side<.6)])} | backs a team over .600: {cv(x[x.wp_side>=.6])} | AGAINST a team over .600: {cv(x[x.wp_opp>=.6])}")
cap=pd.read_csv('data/capstone_2019_26.csv',dtype={'game_id':str}); cap['game_id']=cap.game_id.str.zfill(10); A['game_id']=A.game_id.str.zfill(10)
m=A.merge(cap[['game_id','eo_home','eo_away']],on='game_id',how='inner'); m['eo']=m.eo_home+m.eo_away
print("   expected absences per game (both teams), 2019-26:",{k:round(v,2) for k,v in m.groupby(np.where(m.mon==4,'April','other')).eo.mean().items()},"| April bets, absences 3+:",cv(m[m.bet&(m.mon==4)&(m.eo>=3)]),"| under 3:",cv(m[m.bet&(m.mon==4)&(m.eo<3)]))
print("4. TOTALS: what drives the bets, by month (frozen coefficients; contribution = coefficient x standardized feature)")
co=tt.coefficients(); X=(T[co['features']].to_numpy(float)-np.array(co['mu']))/np.array(co['sd'])*np.array(co['beta']); C=pd.DataFrame(X,columns=co['features'],index=T.index)
T['sig']=C.sum(1); T['dom']=C.abs().idxmax(1)
print("   intercept (the model's standing lean to the over):",round(co['intercept'],2),"pts")
b=T[T.bet]
print("   share of games with team ratings available: Oct-Nov",round((T[T.mon.isin((10,11))].e_model!=0).mean(),2),"| Dec+",round((T[~T.mon.isin((10,11))].e_model!=0).mean(),2))
print("   Oct-Nov bets, ratings not yet available:",cv(b[b.mon.isin((10,11))&(b.e_model==0)]),"| available:",cv(b[b.mon.isin((10,11))&(b.e_model!=0)]))
print("   cover by the feature that contributed most to the bet:",{k:cv(v) for k,v in b.groupby('dom')})
for lab,ms in (("Oct-Nov",(10,11)),("Dec-Jan",(12,1)),("Feb",(2,)),("Mar",(3,)),("Apr",(4,))):
    x=b[b.mon.isin(ms)]; print(f"   {lab:8} mean |contribution|:",{k:round(C.loc[x.index,k].abs().mean(),2) for k in ['z_mkt','lg_bias','over5','last_over','rest_sum','e_model']},"| mean |lg_bias| raw",round(x.lg_bias.abs().mean(),2))
print("5. UNDERS vs OVERS: an under has to outweigh the standing lean")
for lab,x in (("overs",b[b.pred>0]),("unders",b[b.pred<0])):
    print(f"   {lab:7} mean signal from the features alone {x.sig.mean():+.2f} pts (|.| {x.sig.abs().mean():.2f}) | cover {cv(x)}")
print("   overs whose features alone reach 2+:",cv(b[(b.pred>0)&(b.sig>=2)]),"| overs that need the lean to reach 2:",cv(b[(b.pred>0)&(b.sig<2)]))
