"""D275d: the bets on the specific teams whose rosters changed.
  rebuilt team   top quarter of team-seasons by offseason turnover = share of its first-10-game minutes
                 played by players who were not on the team last season
  traded team    in the 30 days after the trade deadline, a team whose newly arrived players (debut for the
                 team after the deadline) play 10%+ of its minutes in that window"""
import duckdb, numpy as np, pandas as pd, sys
S=sys.argv[1]
c=duckdb.connect('data/nba.duckdb',read_only=True)
pg=c.execute("""select g.season, p.game_id, g.game_date, p.team_id, p.player_id, p.seconds from player_game_stats p
  join (select distinct season, game_id, game_date, team_id from nba_games) g using (game_id, team_id)
  where p.game_id like '002%' and p.seconds>0 and g.season>='2011-12' and g.season<='2025-26'""").df()
side=c.execute("select distinct game_id, team_id, is_home from nba_games where game_id like '002%'").df()
seas=sorted(pg.season.unique()); nxt={s:seas[i+1] for i,s in enumerate(seas[:-1])}
last=pg.groupby(['season','team_id','player_id']).seconds.sum().reset_index(); last['season']=last.season.map(nxt); last=last.dropna(subset=['season'])[['season','team_id','player_id']].assign(ret=1)
pg=pg.merge(last,on=['season','team_id','player_id'],how='left'); pg=pg[pg.season>='2012-13'].copy(); pg['game_date']=pd.to_datetime(pg.game_date)
gl=pg[['season','team_id','game_id','game_date']].drop_duplicates().sort_values(['season','team_id','game_date']); gl['gnum']=gl.groupby(['season','team_id']).cumcount()+1
pg=pg.merge(gl[['game_id','team_id','gnum']],on=['game_id','team_id'])
f10=pg[pg.gnum<=10]; off=(f10[f10.ret.isna()].groupby(['season','team_id']).seconds.sum()/f10.groupby(['season','team_id']).seconds.sum()).fillna(0).rename('off_turn').reset_index()
off['rebuilt']=off.off_turn>=off.off_turn.quantile(0.75); off['stable']=off.off_turn<=off.off_turn.quantile(0.25)
print(f"offseason turnover: quartiles {off.off_turn.quantile([.25,.5,.75]).round(2).tolist()} | rebuilt teams {int(off.rebuilt.sum())} of {len(off)} team-seasons")
DL={'2012-13':'2013-02-21','2013-14':'2014-02-20','2014-15':'2015-02-19','2015-16':'2016-02-18','2016-17':'2017-02-23','2017-18':'2018-02-08','2018-19':'2019-02-07','2019-20':'2020-02-06','2020-21':'2021-03-25','2021-22':'2022-02-10','2022-23':'2023-02-09','2023-24':'2024-02-08','2024-25':'2025-02-06','2025-26':'2026-02-05'}
pg['dl']=pd.to_datetime(pg.season.map(DL)); deb=pg.groupby(['season','team_id','player_id']).game_date.min().rename('debut').reset_index(); pg=pg.merge(deb,on=['season','team_id','player_id'])
w=pg[(pg.game_date>=pg.dl)&(pg.game_date<=pg.dl+pd.Timedelta(days=30))]; arr=(w[w.debut>=w.dl-pd.Timedelta(days=3)].groupby(['season','team_id']).seconds.sum()/w.groupby(['season','team_id']).seconds.sum()).fillna(0).rename('arr_share').reset_index()
arr['traded']=arr.arr_share>=0.10; print(f"deadline: traded teams {int(arr.traded.sum())} of {len(arr)} team-seasons (median new-arrival share among them {arr[arr.traded].arr_share.median():.2f})")
T=off.merge(arr,on=['season','team_id'],how='left')
def se(p,n): return 100*np.sqrt(p*(1-p)/max(n,1))
def line(lbl,d):
    n=len(d); p=d.won.mean() if n else float('nan'); print(f"   {lbl:58} {100*p:5.1f}% ± {se(p,n):4.1f}  n={n}")
def acc(lbl,x): print(f"      {lbl:34} games {len(x):5} | share bet {100*(x.gap>=2).mean():4.1f}% | sd of gap {x.pred.std():.2f} | result per point of gap {np.polyfit(x.pred,x.res,1)[0]:+.2f}")
for name,path in (('spread',f'{S}/replay/d266_preds.csv'),('totals','data/d266_totals_walkforward.csv.gz')):
    d=pd.read_csv(path,dtype={'game_id':str}).rename(columns={'v1':'pred'}); d['game_id']=d.game_id.str.zfill(10); d=d[d.season>='2012-13']
    for pre,flag in (('h',True),('a',False)):
        x=side[side.is_home==flag][['game_id','team_id']].merge(gl[['game_id','team_id','gnum']],on=['game_id','team_id']); d=d.merge(x.rename(columns={'team_id':pre+'_tid','gnum':pre+'_gnum'}),on='game_id',how='left')
        d=d.merge(T.rename(columns={'team_id':pre+'_tid'}).add_prefix(pre+'_').rename(columns={pre+'_season':'season',pre+'_'+pre+'_tid':pre+'_tid'}),on=['season',pre+'_tid'],how='left')
    d['game_date']=pd.to_datetime(d.game_date); d['since']=(d.game_date-pd.to_datetime(d.season.map(DL))).dt.days; d['gap']=d.pred.abs()
    d['early']=(d.h_gnum<=20)&(d.a_gnum<=20); d['any_reb']=d.h_rebuilt|d.a_rebuilt; d['post']=(d.since>=0)&(d.since<=30); d['any_tr']=d.h_traded.fillna(False)|d.a_traded.fillna(False)
    b=d[(d.gap>=2)&(d.res!=0)].copy(); b['won']=(np.sign(b.pred)*b.res>0).astype(float)
    print(f"\n================ {name}: {len(b)} bets, cover {100*b.won.mean():.1f}%")
    print(" REBUILT TEAMS (offseason), first 20 games of the season"); e=b[b.early]
    line("game involves a rebuilt team", e[e.any_reb]); line("no rebuilt team in the game", e[~e.any_reb]); line("both teams in the stable quarter or middle, none rebuilt", e[~e.any_reb])
    acc("rebuilt team involved", d[d.early&d.any_reb]); acc("no rebuilt team", d[d.early&~d.any_reb])
    print(" REBUILT TEAMS, whole season"); line("game involves a rebuilt team", b[b.any_reb]); line("no rebuilt team in the game", b[~b.any_reb])
    print(" TRADED TEAMS, 30 days after the deadline"); p=b[b.post]
    line("game involves a traded team", p[p.any_tr]); line("no traded team in the game", p[~p.any_tr]); acc("traded team involved", d[d.post&d.any_tr]); acc("no traded team", d[d.post&~d.any_tr])
    if name=='spread':
        for lab,x,hf,af in (("first 20 games, rebuilt",e,'h_rebuilt','a_rebuilt'),("whole season, rebuilt",b,'h_rebuilt','a_rebuilt'),("30 days post-deadline, traded",p,'h_traded','a_traded')):
            x=x.copy(); hh=x[hf].fillna(False).astype(bool); aa=x[af].fillna(False).astype(bool); like=np.where(x.pred>0,hh,aa); fade=np.where(x.pred>0,aa,hh)
            line(f"{lab}: model BACKS the changed team", x[like&~fade]); line(f"{lab}: model FADES the changed team", x[fade&~like])
    else:
        for lab,x,k in (("first 20 games, rebuilt team involved",e[e.any_reb],None),("30 days post-deadline, traded team involved",p[p.any_tr],None)):
            line(f"{lab}: overs", x[x.pred>0]); line(f"{lab}: unders", x[x.pred<0])

# D275e: one continuous test of the only asymmetry above. Does a spread bet win more when the team the
# model BACKS changed more than the team it fades? No thresholds.
import statsmodels.api as sm
d=pd.read_csv(f'{S}/replay/d266_preds.csv',dtype={'game_id':str}).rename(columns={'v1':'pred'}); d['game_id']=d.game_id.str.zfill(10); d=d[d.season>='2012-13']
for pre,flag in (('h',True),('a',False)):
    x=side[side.is_home==flag][['game_id','team_id']]; d=d.merge(x.rename(columns={'team_id':pre+'_tid'}),on='game_id',how='left')
    d=d.merge(off[['season','team_id','off_turn']].rename(columns={'team_id':pre+'_tid','off_turn':pre+'_off'}),on=['season',pre+'_tid'],how='left')
b=d[(d.pred.abs()>=2)&(d.res!=0)].copy(); b['won']=(np.sign(b.pred)*b.res>0).astype(float); b['gap']=b.pred.abs()
b['diff']=np.where(b.pred>0,b.h_off-b.a_off,b.a_off-b.h_off); b['fav']=(np.sign(b.pred)==np.sign(b.open_margin)).astype(float)
print("\n================ D275e: spread bets, win ~ gap + (offseason turnover of backed team - faded team)")
for cols in (['gap','diff'],['gap','diff','fav']):
    m=sm.Logit(b.won,sm.add_constant(b[cols])).fit(disp=0); print(m.summary2().tables[1].round(3).to_string())
q=b['diff'].quantile([.25,.5,.75]).values
for lab,mm in (("backed team changed much less (bottom quarter)",b['diff']<=q[0]),("second quarter",(b['diff']>q[0])&(b['diff']<=q[1])),("third quarter",(b['diff']>q[1])&(b['diff']<=q[2])),("backed team changed much more (top quarter)",b['diff']>q[2])): line(lab,b[mm])
h1=b[b.season<='2018-19']; h2=b[b.season>'2018-19']
for lab,x in (("2012-19",h1),("2019-26",h2)):
    m=sm.Logit(x.won,sm.add_constant(x[['gap','diff']])).fit(disp=0); print(f"   {lab}: diff coef {m.params['diff']:+.2f} (p={m.pvalues['diff']:.2f}), n={len(x)}")
# all games, not only bets: does the model's gap carry more when it favours the changed team?
d['diff']=np.where(d.pred>0,d.h_off-d.a_off,d.a_off-d.h_off); d['y']=np.sign(d.pred)*d.res; d['g']=d.pred.abs()
for lab,mm in (("model leans to the team that changed less",d['diff']<-0.1),("similar",d['diff'].abs()<=0.1),("model leans to the team that changed more",d['diff']>0.1)):
    x=d[mm&(d.g>0)]; print(f"      {lab:44} games {len(x):5} | result per point of gap {(x.y*x.g).sum()/(x.g**2).sum():+.2f}")
