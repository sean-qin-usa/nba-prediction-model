"""Recovered from the session of 2026-11-16/17 (run from the repo root). Reads the repaired frames."""
import sys, numpy as np, pandas as pd, duckdb
sys.path.insert(0,'.')
from nbapred.market import totals as tt
S="data/session_inputs"
cv=lambda x: f"{100*x.won.mean():.1f}% (n={len(x)})" if len(x) else "n=0"
# rebuild walk-forward WITH per-fold intercepts so 'features alone' is exact, plus the holdout
f=pd.read_csv('data/ats19_frame_offset.csv.gz',dtype={'game_id':str}); f['game_id']=f.game_id.str.zfill(10)
f=f.dropna(subset=['open_total','close_total','open_margin']).drop_duplicates('game_id'); f=f[(f.open_total>150)&(f.close_total>150)]
c=duckdb.connect(f"{S}/replay/snap5.duckdb",read_only=True)
pts=c.execute("select h.game_id,h.pts+a.pts total from nba_games h join nba_games a using(game_id) where h.is_home and not a.is_home and h.game_id like '002%' and h.wl is not null").fetchdf().drop_duplicates('game_id')
tg=c.execute("select game_id,team_abbrev team,game_date,season from nba_games where game_id like '002%' and season>='2007-08' and season<='2025-26'").fetchdf()
g=tt.add_features(f.merge(pts,on='game_id')[['season','game_id','game_date','home','away','open_total','close_total','total','open_margin']],tg)
seas=sorted(g.season.unique()); parts=[]
def contrib(co,te):
    X=(te[co['features']].to_numpy(float)-np.array(co['mu']))/np.array(co['sd'])*np.array(co['beta']); return pd.DataFrame(X,columns=co['features'],index=te.index)
for i,sn in enumerate(seas):
    if i<5: continue
    te=g[g.season==sn].copy(); co=tt.fit(g[g.season.isin(seas[:i])],seas,i); C=contrib(co,te); te['sig']=C.sum(1); te['pred']=te.sig+co['intercept']; te['icpt']=co['intercept']; te['dom']=C.abs().idxmax(1); parts.append(te)
T=pd.concat(parts)
H=g[g.season.isin(seas[:5])].copy(); co=tt.fit(g[~g.season.isin(seas[:5])].assign(season='x'),['x','y'],1); C=contrib(co,H); H['sig']=C.sum(1); H['pred']=H.sig+co['intercept']; H['icpt']=co['intercept']; H['dom']=C.abs().idxmax(1)
for d in (T,H):
    d['mon']=pd.to_datetime(d.game_date).dt.month
    d['won']=(np.sign(d.pred)*d.res)>0; d['bet']=(d.pred.abs()>=2)&(d.res!=0)
    d['won_s']=(np.sign(d.sig)*d.res)>0; d['bet_s']=(d.sig.abs()>=2)&(d.res!=0)
print("intercept by fold (2012-26):",np.round(T.groupby('season').icpt.first().to_numpy(),2),"| holdout fit:",round(H.icpt.iloc[0],2))
for name,d in (("2012-26 walk-forward",T),("2007-12 HOLDOUT",H)):
    b=d[d.bet]; ns=d.season.nunique()
    lean=b[(b.sig.abs()<2)]; own=b[b.sig.abs()>=2]
    s=d[d.bet_s]; bs=s.assign(pnl=np.where(s.won_s,0.909,-1.0)).groupby('season').pnl.sum()
    print(f"{name}: current rule {cv(b)} | bets the features reach alone {cv(own)} | bets that only qualify with the standing lean {cv(lean)}")
    print(f"   FEATURES-ONLY RULE (|features| >= 2, either side): {100*s.won_s.mean():.1f}% n={len(s)} ({len(s)/ns:.0f}/season) ROI {100*np.where(s.won_s,0.909,-1.0).mean():+.1f}% winning seasons {(bs>0).sum()}/{ns} | overs {100*s[s.sig>0].won_s.mean():.1f}% (n={(s.sig>0).sum()}) unders {100*s[s.sig<0].won_s.mean():.1f}% (n={(s.sig<0).sum()})")
    for lab,ms in (("Oct-Nov",(10,11)),("Dec-Jan",(12,1)),("Feb",(2,)),("Mar",(3,)),("Apr",(4,))):
        x=b[b.mon.isin(ms)]; y=s[s.mon.isin(ms)]
        print(f"      {lab:8} current {cv(x)} | of those, lean-only share {100*(x.sig.abs()<2).mean():.0f}% | features-only rule {100*y.won_s.mean():.1f}% (n={len(y)})")
b=T[T.bet]; print("cover by the feature contributing most (2012-26):"); 
for k,v in b.groupby('dom'): print(f"      {k:14} {cv(v)}")
fb=T[T.bet&(T.mon==2)]; print("FEBRUARY bets: both teams long-rested (rest_sum >= 10, i.e. after the All-Star break):",cv(fb[fb.rest_sum>=10]),"| other February:",cv(fb[fb.rest_sum<10]))
hb=H[H.bet&(H.mon==2)]; print("   holdout February: long-rested",cv(hb[hb.rest_sum>=10]),"| other",cv(hb[hb.rest_sum<10]))
ab=T[T.bet&(T.mon==4)]; print("APRIL bets by side:",{k:cv(v) for k,v in ab.groupby(np.where(ab.pred>0,'over','under'))},"| mean (final - opener) all April games:",round(T[T.mon==4].res.mean(),2),"vs other months",round(T[T.mon!=4].res.mean(),2))
T[['season','game_id','game_date','home','away','open_total','close_total','total','res','move','sig','icpt','pred','dom','mon']].to_csv('data/d272_totals_decomp.csv.gz',index=False)
