import numpy as np, pandas as pd
pd.set_option('display.width',220)
from scipy import stats
L=pd.read_csv('league.csv')
def se(p,n): return 100*np.sqrt(p*(1-p)/max(n,1))
def line(lbl,d): 
    n=len(d); p=d.won.mean() if n else np.nan; print(f"   {lbl:44} {100*p:5.1f}% ± {se(p,n):3.1f}  n={n}")
for name in ('spread','totals'):
    d=pd.read_csv(f'{name}.csv'); d=d[d.season>='2012-13'].copy(); d['game_date']=pd.to_datetime(d.game_date)
    d['turn']=d.h_turn_td+d.a_turn_td; d['turn_max']=d[['h_turn_td','a_turn_td']].max(axis=1); d['turn_s']=d.h_turn_season+d.a_turn_season
    d['early']=d.game_date.dt.month.isin([10,11]); d['gap']=d.pred.abs()
    b=d[(d.gap>=2)&(d.res!=0)].copy(); b['won']=(np.sign(b.pred)*b.res>0).astype(float)
    print(f"\n================ {name}: {len(d)} games, {len(b)} bets, cover {100*b.won.mean():.1f}%")
    # A. season level
    s=b.groupby('season').agg(bets=('won','size'),cover=('won','mean')).reset_index().merge(d.groupby('season').agg(sd_pred=('pred','std'),bet_rate=('gap',lambda x:(x>=2).mean())).reset_index(),on='season').merge(L,on='season')
    s['abs_d_total']=s.d_total.abs(); s['units']=s.bets*(s.cover*1.909-1)
    print(s.round(3).to_string(index=False))
    for y in ('cover','units','bets','sd_pred'):
        for x in ('lg_turn','abs_d_total','d_total'):
            r,p=stats.spearmanr(s[x],s[y]); print(f"   season-level spearman {y:8} vs {x:12}: {r:+.2f} (p={p:.2f}, n={len(s)})")
    # B. game level
    q=d.turn.quantile([1/3,2/3]).values; d['tt']=np.where(d.turn<=q[0],'low',np.where(d.turn<=q[1],'mid','high')); b['tt']=d.loc[b.index,'tt']
    print(" by combined roster turnover to date (terciles of all games):")
    for t in ('low','mid','high'):
        x=d[d.tt==t]; sl=np.polyfit(x.pred,x.res,1)[0]; y=b[b.tt==t]
        print(f"   {t:5} turnover {x.turn.mean():.2f} | sd of model gap {x.pred.std():.2f} | share of games bet {100*(x.gap>=2).mean():4.1f}% | result per point of gap {sl:+.2f} | cover {100*y.won.mean():.1f}% ± {se(y.won.mean(),len(y)):.1f} n={len(y)}")
    print(" early (Oct-Nov) vs later, by turnover:")
    for e in (True,False):
        for t in ('low','mid','high'): line(f"{'Oct-Nov' if e else 'Dec-Apr'} {t}", b[(b.early==e)&(b.tt==t)])
    # logistic: won ~ gap + turn + early
    import statsmodels.api as sm
    X=sm.add_constant(pd.DataFrame({'gap':b.gap,'turn':b.turn,'early':b.early.astype(float)})); m=sm.Logit(b.won,X).fit(disp=0); print(m.summary2().tables[1].round(3).to_string())
    if name=='spread':
        # which side does the model take
        b['sgn']=np.sign(b.pred)  # + = model likes home vs opener
        b['t_like']=np.where(b.sgn>0,b.h_turn_td,b.a_turn_td); b['t_fade']=np.where(b.sgn>0,b.a_turn_td,b.h_turn_td)
        b['pd_like']=np.where(b.sgn>0,b.h_last_pd,b.a_last_pd); b['pd_fade']=np.where(b.sgn>0,b.a_last_pd,b.h_last_pd)
        b['rk_like']=np.where(b.sgn>0,b.h_rook_td,b.a_rook_td)
        print(" which team the model sides with:")
        line("backs the team with MORE turnover", b[b.t_like>b.t_fade]); line("backs the team with LESS turnover", b[b.t_like<b.t_fade])
        line("backs the team that was WORSE last season", b[b.pd_like<b.pd_fade]); line("backs the team that was BETTER last season", b[b.pd_like>b.pd_fade])
        for e in (True,False):
            x=b[b.early==e]; lab='Oct-Nov' if e else 'Dec-Apr'
            line(f"{lab}: backs worse-last-season team", x[x.pd_like<x.pd_fade]); line(f"{lab}: backs better-last-season team", x[x.pd_like>x.pd_fade])
            line(f"{lab}: backs more-turnover team", x[x.t_like>x.t_fade]); line(f"{lab}: backs less-turnover team", x[x.t_like<x.t_fade])
        print(f"   share of bets backing the worse-last-season team: {100*(b.pd_like<b.pd_fade).mean():.0f}% | backing the more-turnover team: {100*(b.t_like>b.t_fade).mean():.0f}% | backing the favourite: {100*(np.sign(b.pred)==np.sign(b.open_margin)).mean():.0f}%")
        line("backs the favourite", b[np.sign(b.pred)==np.sign(b.open_margin)]); line("backs the underdog", b[np.sign(b.pred)!=np.sign(b.open_margin)])
        # team's own turnover level on backed team
        for lo,hi in ((0,.25),(.25,.45),(.45,1.01)): line(f"backed team's turnover {lo:.2f}-{hi:.2f}", b[(b.t_like>=lo)&(b.t_like<hi)]); 
        for lo,hi in ((0,.25),(.25,.45),(.45,1.01)): line(f"faded team's turnover {lo:.2f}-{hi:.2f}", b[(b.t_fade>=lo)&(b.t_fade<hi)])
