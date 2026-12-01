import numpy as np, pandas as pd
b=0.909; fr=[]
for n in ('spread','totals'):
    d=pd.read_csv(f'{n}.csv'); d=d[(d.season>='2012-13')&(d.pred.abs()>=2)&(d.res!=0)].copy()
    d['won']=np.sign(d.pred)*d.res>0; d['mult']=np.minimum(d.pred.abs()/2,2.5); d['mkt']=n; fr.append(d[['season','game_date','mkt','won','mult']])
B=pd.concat(fr).sort_values('game_date'); print(len(B),'bets, avg stake multiple',B.mult.mean().round(2),'| bets per night: median',B.groupby('game_date').size().median(),'max',B.groupby('game_date').size().max())
def run(d,u,sized=True,cap=0.25):
    bank=1.0; peak=1.0; dd=0.0; path=[]
    for _,day in d.groupby('game_date'):
        f=u*(day.mult.to_numpy() if sized else np.ones(len(day))); f=f*min(1.0,cap/f.sum()); r=np.where(day.won,b,-1.0)
        bank*=1+(f*r).sum(); peak=max(peak,bank); dd=max(dd,1-bank/peak)
    return bank-1,dd
print("\nSized stakes (1x at a 2-point gap, up to 2.5x), share of CURRENT bankroll, both rules together, 14 seasons, each season starting fresh")
print(f"{'base unit':>9} {'median season':>14} {'mean':>8} {'worst season':>13} {'losing':>7} {'worst drawdown in a season':>27} {'median drawdown':>16} {'14-yr drawdown':>15}")
for u in (0.01,0.02,0.03,0.05,0.08,0.12):
    rs=[run(g,u) for _,g in B.groupby('season')]; ret=np.array([x[0] for x in rs]); dd=np.array([x[1] for x in rs]); _,ddall=run(B,u)
    print(f"{100*u:8.0f}% {100*np.median(ret):+13.1f}% {100*ret.mean():+7.1f}% {100*ret.min():+12.1f}% {int((ret<0).sum()):>4}/14 {100*dd.max():26.0f}% {100*np.median(dd):15.0f}% {100*ddall:14.0f}%")
print("\nwithout 2024-25:")
for u in (0.01,0.02,0.03,0.05):
    rs=[run(g,u) for s,g in B.groupby('season') if s!='2024-25']; ret=np.array([x[0] for x in rs]); print(f"  {100*u:.0f}%: median {100*np.median(ret):+.1f}% mean {100*ret.mean():+.1f}%")
print("\nper season at 1%, 3%, 5%:")
for s,g in B.groupby('season'): print(' ',s,len(g),' '.join(f"{100*run(g,u)[0]:+7.1f}% (dd {100*run(g,u)[1]:2.0f}%)" for u in (0.01,0.03,0.05)))
# losing streaks
w=B.won.to_numpy(); m=c=0
for x in w:
    c=0 if x else c+1; m=max(m,c)
print('longest losing run of bets:',m)
