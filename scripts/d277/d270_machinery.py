"""Recovered from the D270 audit (section 1): what the full model adds over a 20-line results rating. Run from the repo root."""
import glob, json, time, numpy as np, pandas as pd, duckdb, statsmodels.api as sm
S="data/session_inputs"
g=pd.read_csv(f"{S}/replay/d266_frame.csv",dtype={"game_id":str}); g["game_date"]=pd.to_datetime(g.game_date); g=g.sort_values(["game_date","game_id"])
def trailing(d,target,HL=30.0,LAM=3.0):
    teams=sorted(set(d.home)|set(d.away)); ix={t:i for i,t in enumerate(teams)}; n=len(teams)
    h=d.home.map(ix).to_numpy(); a=d.away.map(ix).to_numpy(); y=d[target].to_numpy(float); days=(d.game_date-d.game_date.min()).dt.days.to_numpy(float); out=np.full(len(d),np.nan)
    for day in np.unique(days):
        past=days<day
        if past.sum()<60: continue
        w=0.5**((day-days[past])/HL); X=np.zeros((past.sum(),n+1)); r=np.arange(past.sum()); X[r,h[past]]=1; X[r,a[past]]-=1; X[:,n]=1
        P=np.eye(n+1)*LAM; P[n,n]=1e-6; b=np.linalg.solve(X.T@(X*w[:,None])+P,X.T@(w*y[past])); cur=days==day; out[cur]=b[h[cur]]-b[a[cur]]+b[n]
    return out
g["m_srs"]=np.concatenate([trailing(d,"margin_actual") for _,d in g.groupby("season",sort=False)])
f=g[(g.season>="2012-13")&g.m_srs.notna()].copy(); f["e_srs"]=f.m_srs-f.open_margin
def ols(d,y,xs): return sm.OLS(d[y],sm.add_constant(d[xs])).fit(cov_type="cluster",cov_kwds={"groups":d.season})
print(f"1. WHAT THE MACHINERY BUYS. games {len(f)} (from ~week 3 of each season, 2012-26)")
print(f"   error vs final margin (MAE): opener {(f.margin_actual-f.open_margin).abs().mean():.3f} | close {(f.margin_actual-f.close_margin).abs().mean():.3f} | full model {(f.margin_actual-f.m_us_blind).abs().mean():.3f} | 20-line results rating {(f.margin_actual-f.m_srs).abs().mean():.3f}")
for lab,xs in (("full model alone",["edge"]),("simple rating alone",["e_srs"]),("both",["edge","e_srs"])):
    m=ols(f,"res",xs); print(f"   trust vs opener, {lab:20}:",{k:f"{m.params[k]:+.3f} (t {m.tvalues[k]:+.1f})" for k in xs})
r=f.res.to_numpy()
for lab,col in (("full model","edge"),("simple rating","e_srs")):
    v=f[col].to_numpy(); thr=np.quantile(np.abs(v),.90); ms=(np.abs(v)>=thr)&(r!=0); w=(np.sign(v[ms])*r[ms])>0; by=f[ms].assign(w=w).groupby("season").w.mean()
    print(f"   top 10% disagreements vs opening spread, {lab:14}: {100*w.mean():.1f}% ±{100*np.sqrt(w.mean()*(1-w.mean())/len(w)):.1f} n={len(w)} ({(by>.524).sum()}/{len(by)} seasons)")
print("   corr(full model margin, simple rating):",round(np.corrcoef(f.m_us_blind,f.m_srs)[0,1],3))
