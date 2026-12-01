"""Recovered from the session of 2026-11-16/17 (run from the repo root). Reads the repaired frames."""
import numpy as np, pandas as pd
S="data/session_inputs"
T=pd.read_csv("data/d266_totals_walkforward.csv.gz"); T["mkt"]="totals"; A=pd.read_csv(f"{S}/replay/d266_preds.csv").rename(columns={"v1":"pred"}); A["mkt"]="spread"
def prep(d,e,n):
    d=d[(d.pred.abs()>=e[0])&(d.res!=0)].copy(); d["bucket"]=d.mkt+" "+pd.cut(d.pred.abs(),e+[99],labels=n,right=False).astype(str); d["won"]=(np.sign(d.pred)*d.res)>0; return d[["season","bucket","won","mkt"]]
B=pd.concat([prep(T,[2,3,4],["2-3","3-4","4+"]),prep(A,[2,2.5,3],["2-2.5","2.5-3","3+"])]); seas=sorted(B.season.unique()); b=0.909; BE=1/(1+b)
rows=[]
for i,s in enumerate(seas):
    if i<3: continue
    pr=B[B.season.isin(seas[:i])]; d=B[B.season==s]; r=dict(season=s)
    for k in sorted(B.bucket.unique()):
        v=pr[pr.bucket==k]; p=(v.won.sum()+BE*100)/(len(v)+100); on=p>BE; x=d[d.bucket==k]
        r[k]=f"{'ON ' if on else 'off'} {int(x.won.sum())}-{int((~x.won).sum())}"
    rows.append(r)
pd.set_option("display.width",250); print(pd.DataFrame(rows).to_string(index=False))
print("\nall-seasons cover by bucket:",{k:f"{100*v.won.mean():.1f}% (n={len(v)})" for k,v in B.groupby("bucket")})
print("games per season where the totals gap reaches 2+:",T[(T.pred.abs()>=2)].groupby("season").size().to_dict())
print("sd of (close - open) total by season:",T.groupby("season").move.std().round(2).to_dict())
print("sd of the totals model's prediction by season:",T.groupby("season").pred.std().round(2).to_dict())
