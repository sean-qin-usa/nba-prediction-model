"""Roster-turnover and league-change measures per team-game, joined to the walk-forward bets."""
import duckdb, numpy as np, pandas as pd, sys
S=sys.argv[1]
c=duckdb.connect('data/nba.duckdb',read_only=True)
pg=c.execute("""select g.season, p.game_id, g.game_date, p.team_id, p.player_id, p.seconds
  from player_game_stats p join (select distinct season, game_id, game_date, team_id from nba_games) g using (game_id, team_id)
  where p.game_id like '002%' and p.seconds>0""").df()
gm=c.execute("select distinct season, game_id, game_date, team_id, is_home, pts from nba_games where game_id like '002%'").df()
seas=sorted(pg.season.unique()); prev={s:seas[i-1] for i,s in enumerate(seas) if i}
# who played for which team last season
last=pg.groupby(['season','team_id','player_id']).seconds.sum().reset_index()
last['season']=last.season.map({v:k for k,v in prev.items()}); last=last.dropna(subset=['season'])[['season','team_id','player_id']].assign(ret=1)
anyl=pg.groupby(['season','player_id']).seconds.sum().reset_index(); anyl['season']=anyl.season.map({v:k for k,v in prev.items()}); anyl=anyl.dropna(subset=['season'])[['season','player_id']].assign(vet=1)
pg=pg.merge(last,on=['season','team_id','player_id'],how='left').merge(anyl,on=['season','player_id'],how='left')
pg['new']=pg.ret.isna().astype(float)*pg.seconds; pg['rook']=pg.vet.isna().astype(float)*pg.seconds
tg=pg.groupby(['season','game_id','game_date','team_id']).agg(sec=('seconds','sum'),new=('new','sum'),rook=('rook','sum')).reset_index().sort_values(['team_id','game_date'])
g=tg.groupby(['season','team_id'])
for k in ('sec','new','rook'): tg['c_'+k]=g[k].cumsum()-tg[k]
tg['turn_td']=np.where(tg.c_sec>0,tg.c_new/tg.c_sec.replace(0,np.nan),tg.new/tg.sec)      # to date, excluding this game
tg['rook_td']=np.where(tg.c_sec>0,tg.c_rook/tg.c_sec.replace(0,np.nan),tg.rook/tg.sec)
ts=tg.groupby(['season','team_id']).agg(sec=('sec','sum'),new=('new','sum'),rook=('rook','sum')).reset_index(); ts['turn_season']=ts.new/ts.sec
tg=tg.merge(ts[['season','team_id','turn_season']],on=['season','team_id'])
tg['gnum']=tg.groupby(['season','team_id']).cumcount()+1
# last season's point differential per team (what a results-anchored prior would use)
gm2=gm.merge(gm[['game_id','team_id','pts']].rename(columns={'team_id':'opp','pts':'opp_pts'}),on='game_id'); gm2=gm2[gm2.team_id!=gm2.opp]
pdiff=gm2.assign(d=gm2.pts-gm2.opp_pts).groupby(['season','team_id']).d.mean().reset_index(); pdiff['season']=pdiff.season.map({v:k for k,v in prev.items()}); pdiff=pdiff.dropna().rename(columns={'d':'last_pd'})
tg=tg.merge(pdiff,on=['season','team_id'],how='left')
side=gm[['game_id','team_id','is_home']]
tg=tg.merge(side,on=['game_id','team_id'])
h=tg[tg.is_home][['game_id','turn_td','turn_season','rook_td','last_pd','gnum']].add_prefix('h_').rename(columns={'h_game_id':'game_id'})
a=tg[~tg.is_home][['game_id','turn_td','turn_season','rook_td','last_pd','gnum']].add_prefix('a_').rename(columns={'a_game_id':'game_id'})
G=h.merge(a,on='game_id'); G['game_id']=G.game_id.astype(str)
# league by season
lg=ts.groupby('season').apply(lambda d:(d.new.sum()/d.sec.sum())).rename('lg_turn').reset_index()
tot=gm.groupby(['season','game_id']).pts.sum().reset_index().groupby('season').pts.mean().rename('lg_total').reset_index(); tot['d_total']=tot.lg_total.diff()
lg=lg.merge(tot,on='season'); lg.to_csv(f'{S}/why/league.csv',index=False)
A=pd.read_csv(f'{S}/replay/d266_preds.csv',dtype={'game_id':str}).rename(columns={'v1':'pred'}); T=pd.read_csv('data/d266_totals_walkforward.csv.gz',dtype={'game_id':str})
print('spread cols ok', len(A), 'totals', len(T), list(T.columns)[:30])
for n,d in (('spread',A),('totals',T)):
    d['game_id']=d.game_id.str.zfill(10); m=d.merge(G,on='game_id',how='left'); print(n,'matched',m.h_turn_td.notna().mean().round(3)); m.to_csv(f'{S}/why/{n}.csv',index=False)
print(lg.tail(16).round(3).to_string(index=False))
