"""D275b: do the bets win more in PERIODS of roster change?
  debut_share  share of a team's minutes over its last 5 games played by players whose first game for the
               team this season was within its last 10 games (trades, signings, call-ups, long-injury returns)
  churn        1 - overlap between who played the last 5 games and the 10 before (minute shares)
Both use only games before the one being bet. Defined from a team's 16th game on."""
import duckdb, numpy as np, pandas as pd, sys
from collections import defaultdict
S=sys.argv[1]
c=duckdb.connect('data/nba.duckdb',read_only=True)
pg=c.execute("""select g.season, p.game_id, g.game_date, p.team_id, p.player_id, p.seconds from player_game_stats p
  join (select distinct season, game_id, game_date, team_id from nba_games) g using (game_id, team_id)
  where p.game_id like '002%' and p.seconds>0 and g.season>='2012-13' and g.season<='2025-26'""").df()
side=c.execute("select distinct game_id, team_id, is_home from nba_games where game_id like '002%'").df()
rows=[]
for (s,t),d in pg.groupby(['season','team_id']):
    games=d[['game_id','game_date']].drop_duplicates().sort_values('game_date').game_id.tolist()
    by={g:x.set_index('player_id').seconds.to_dict() for g,x in d.groupby('game_id')}
    debut={}
    for i,g in enumerate(games):
        if i>=15:
            last5=defaultdict(float); prev10=defaultdict(float)
            for gg in games[i-5:i]:
                for p,v in by[gg].items(): last5[p]+=v
            for gg in games[i-15:i-5]:
                for p,v in by[gg].items(): prev10[p]+=v
            t5=sum(last5.values()); t10=sum(prev10.values())
            deb=sum(v for p,v in last5.items() if debut[p]>=i-10)/t5
            ch=1-sum(min(last5[p]/t5,prev10.get(p,0)/t10) for p in last5)
            rows.append((s,g,t,i+1,deb,ch))
        for p in by[g]: debut.setdefault(p,i)
F=pd.DataFrame(rows,columns=['season','game_id','team_id','gnum','debut','churn']).merge(side,on=['game_id','team_id'])
h=F[F.is_home][['game_id','debut','churn']].add_prefix('h_').rename(columns={'h_game_id':'game_id'}); a=F[~F.is_home][['game_id','debut','churn']].add_prefix('a_').rename(columns={'a_game_id':'game_id'})
G=h.merge(a,on='game_id')
DL={'2012-13':'2013-02-21','2013-14':'2014-02-20','2014-15':'2015-02-19','2015-16':'2016-02-18','2016-17':'2017-02-23','2017-18':'2018-02-08','2018-19':'2019-02-07','2019-20':'2020-02-06','2020-21':'2021-03-25','2021-22':'2022-02-10','2022-23':'2023-02-09','2023-24':'2024-02-08','2024-25':'2025-02-06','2025-26':'2026-02-05'}
def se(p,n): return 100*np.sqrt(p*(1-p)/max(n,1))
def line(lbl,d):
    n=len(d); p=d.won.mean() if n else float('nan'); print(f"   {lbl:52} {100*p:5.1f}% ± {se(p,n):3.1f}  n={n}")
import statsmodels.api as sm
for name,path in (('spread',f'{S}/replay/d266_preds.csv'),('totals','data/d266_totals_walkforward.csv.gz')):
    d=pd.read_csv(path,dtype={'game_id':str}).rename(columns={'v1':'pred'}); d['game_id']=d.game_id.str.zfill(10); d=d[d.season>='2012-13'].merge(G,on='game_id',how='left')
    d['game_date']=pd.to_datetime(d.game_date); d['dl']=pd.to_datetime(d.season.map(DL)); d['since']=(d.game_date-d.dl).dt.days
    d['debut']=d.h_debut+d.a_debut; d['debut_max']=d[['h_debut','a_debut']].max(axis=1); d['churn']=d.h_churn+d.a_churn; d['churn_max']=d[['h_churn','a_churn']].max(axis=1); d['gap']=d.pred.abs()
    b=d[(d.gap>=2)&(d.res!=0)].copy(); b['won']=(np.sign(b.pred)*b.res>0).astype(float)
    print(f"\n================ {name}: {len(b)} bets, cover {100*b.won.mean():.1f}%  (measures defined for {b.churn.notna().sum()} bets, team game 16+)")
    print(" A. calendar periods around the trade deadline")
    line("28 days before the deadline", b[(b.since>=-28)&(b.since<0)]); line("0-21 days after the deadline", b[(b.since>=0)&(b.since<=21)]); line("22-45 days after", b[(b.since>21)&(b.since<=45)])
    x=d[(d.since>=0)&(d.since<=21)]; y=d[(d.since>=-28)&(d.since<0)]
    print(f"      share of games bet: before {100*(y.gap>=2).mean():.1f}%, after {100*(x.gap>=2).mean():.1f}% | result per point of gap: before {np.polyfit(y.pred,y.res,1)[0]:+.2f}, after {np.polyfit(x.pred,x.res,1)[0]:+.2f}")
    print(" B. a team in the game has newly arrived players (share of its last-5-game minutes from players who debuted for it within 10 games)")
    for lo,hi,lab in ((-1,0.0001,'none'),(0.0001,0.10,'under 10%'),(0.10,0.25,'10-25%'),(0.25,9,'25%+')): line(f"larger of the two teams: {lab}", b[(b.debut_max>=lo)&(b.debut_max<hi)])
    k=d.debut_max.notna()
    for lo,hi,lab in ((-1,0.0001,'none'),(0.0001,0.10,'under 10%'),(0.10,9,'10%+')):
        x=d[k&(d.debut_max>=lo)&(d.debut_max<hi)]; print(f"      {lab:10} games {len(x):5} | share bet {100*(x.gap>=2).mean():4.1f}% | sd of gap {x.pred.std():.2f} | result per point of gap {np.polyfit(x.pred,x.res,1)[0]:+.2f}")
    print(" C. rotation churn (last 5 games vs the 10 before), thirds of all games")
    q=d.churn.quantile([1/3,2/3]).values
    for lab,m in (('low',b.churn<=q[0]),('middle',(b.churn>q[0])&(b.churn<=q[1])),('high',b.churn>q[1])): line(f"{lab} churn", b[m])
    for lab,m in (('low',d.churn<=q[0]),('middle',(d.churn>q[0])&(d.churn<=q[1])),('high',d.churn>q[1])):
        x=d[m]; print(f"      {lab:7} mean churn {x.churn.mean():.2f} | share bet {100*(x.gap>=2).mean():4.1f}% | sd of gap {x.pred.std():.2f} | result per point of gap {np.polyfit(x.pred,x.res,1)[0]:+.2f}")
    top=d.churn.quantile(0.9); line("top 10% churn", b[b.churn>top])
    bb=b.dropna(subset=['churn','debut']); X=sm.add_constant(pd.DataFrame({'gap':bb.gap,'churn':bb.churn,'debut':bb.debut})); m=sm.Logit(bb.won,X).fit(disp=0); print(m.summary2().tables[1].round(3).to_string())
    if name=='spread':
        b['sgn']=np.sign(b.pred); b['ch_like']=np.where(b.sgn>0,b.h_churn,b.a_churn); b['ch_fade']=np.where(b.sgn>0,b.a_churn,b.h_churn)
        b['db_like']=np.where(b.sgn>0,b.h_debut,b.a_debut); b['db_fade']=np.where(b.sgn>0,b.a_debut,b.h_debut)
        print(" D. which side the model takes"); line("backs the team with more churn", b[b.ch_like>b.ch_fade]); line("backs the team with less churn", b[b.ch_like<b.ch_fade])
        line("backs a team with new arrivals (10%+), other has none", b[(b.db_like>=0.10)&(b.db_fade<0.02)]); line("fades a team with new arrivals (10%+), own has none", b[(b.db_fade>=0.10)&(b.db_like<0.02)])
