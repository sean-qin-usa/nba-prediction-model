"""Recovered from the session of 2026-11-16/17 (run from the repo root). Reads the repaired frames."""
import json, numpy as np, pandas as pd
T=pd.read_csv('data/d266_totals_walkforward.csv.gz'); T=T[(T.pred.abs()>=2)&(T.res!=0)].copy()
T['won']=(np.sign(T.pred)*T.res)>0; T=T.sort_values(['season','game_date'])
p=T.won.mean(); b=0.909; fk=(p*b-(1-p))/b
print(f"bets {len(T)} | cover {p:.4f} | full Kelly stake {100*fk:.2f}% of bankroll per bet | per-bet return sd at 1 unit {np.where(T.won,b,-1).std():.3f}")
# honest Kelly: fraction from PRIOR seasons' cover rate only (first test season uses 52.4%+2pp guess = quarter of nothing -> start at pooled prior of 54%)
seas=sorted(T.season.unique()); out={}
def run(mult, honest):
    rows=[]
    for i,s in enumerate(seas):
        d=T[T.season==s]
        if honest:
            prior=T[T.season.isin(seas[:i])].won; pp=prior.mean() if len(prior)>=200 else 0.54
            f=max((pp*b-(1-pp))/b,0)*mult
        else: f=fk*mult
        bank=1.0; peak=1.0; dd=0.0
        for _,day in d.groupby('game_date'):
            ff=min(f, 0.25/len(day))            # never more than 25% of bankroll at risk in one night
            bank*=1+ff*np.where(day.won,b,-1.0).sum(); peak=max(peak,bank); dd=max(dd,1-bank/peak)
        rows.append((s,len(d),bank-1,dd,f))
    return pd.DataFrame(rows,columns=['season','bets','ret','dd','f'])
pd.set_option('display.width',200)
for lab,mult in (("full Kelly",1.0),("half Kelly",0.5),("quarter Kelly",0.25)):
    for honest in (False,True):
        r=run(mult,honest); g=(1+r.ret).prod()**(1/len(r))-1
        key=f"{lab}{' (stake set from earlier seasons only)' if honest else ' (stake from the pooled cover rate)'}"
        out[key]=dict(mean=float(r.ret.mean()),median=float(r.ret.median()),sd=float(r.ret.std(ddof=1)),worst=float(r.ret.min()),best=float(r.ret.max()),losing=int((r.ret<0).sum()),avg_dd=float(r.dd.mean()),max_dd=float(r.dd.max()),geo=float(g),stake=float(r.f.mean()))
        print(f"{key:58} season return mean {100*r.ret.mean():+6.1f}% median {100*r.ret.median():+6.1f}% sd {100*r.ret.std(ddof=1):5.1f}% | worst {100*r.ret.min():+6.1f}% best {100*r.ret.max():+6.1f}% | losing {int((r.ret<0).sum())}/14 | drawdown avg {100*r.dd.mean():.0f}% max {100*r.dd.max():.0f}% | compound {100*g:+.1f}%/season | stake {100*r.f.mean():.2f}%")
r=run(0.25,True); print(r.assign(ret=(100*r.ret).round(1),dd=(100*r.dd).round(0),f=(100*r.f).round(2)).to_string(index=False))
# flat 1% of a fixed bankroll for reference
fl=T.assign(pnl=np.where(T.won,b,-1.0)).groupby('season').pnl.sum()*0.01
out['flat 1% of starting bankroll']=dict(mean=float(fl.mean()),sd=float(fl.std(ddof=1)),worst=float(fl.min()),best=float(fl.max()),losing=int((fl<0).sum()))
print(f"flat 1% of starting bankroll per bet: season return mean {100*fl.mean():+.1f}% sd {100*fl.std(ddof=1):.1f}% worst {100*fl.min():+.1f}% best {100*fl.max():+.1f}% losing {(fl<0).sum()}/14")
x=fl.drop('2024-25'); print(f"   without 2024-25: mean {100*x.mean():+.1f}% sd {100*x.std(ddof=1):.1f}%")
out['kelly_full_stake']=float(fk); out['cover']=float(p); out['bets']=int(len(T))
json.dump(out,open('data/d271_kelly.json','w'),indent=1)
