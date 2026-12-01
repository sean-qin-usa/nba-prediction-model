"""Recovered from the session of 2026-11-16/17 (run from the repo root). Reads the repaired frames."""
import sys, time, numpy as np, pandas as pd, duckdb, statsmodels.api as sm
sys.path[:0]=['.','scripts']
from nbapred.market import totals as tt
def ols(d,y,xs): return sm.OLS(d[y],sm.add_constant(d[xs])).fit(cov_type="cluster",cov_kwds={"groups":d.season})
# ---- 1. do moves overshoot? 19 seasons
T=pd.read_csv('data/d266_totals_walkforward.csv.gz'); T['resc']=T.total-T.close_total
m=ols(T,'resc',['move']); print(f"TOTALS 2012-26 n={len(T)}: (final - close) per point of open->close move: {m.params['move']:+.4f} ± {m.bse['move']:.4f} (t {m.tvalues['move']:+.1f})")
def cov(side,r,ms,d):
    ms=ms&(r!=0); w=(side[ms]*r[ms])>0; by=d[ms].assign(w=w).groupby('season').w.mean(); return f"{100*w.mean():.1f}% ±{100*np.sqrt(w.mean()*(1-w.mean())/len(w)):.1f} n={len(w)} ({(by>.524).sum()}/{len(by)} seasons)"
mv=T.move.to_numpy(); rc=T.resc.to_numpy()
for lo,hi in ((2,4),(4,6),(6,99)): print(f"   fade totals moves of {lo}-{hi if hi<99 else '+'} at the close: {cov(-np.sign(mv),rc,(np.abs(mv)>=lo)&(np.abs(mv)<hi),T)}")
A=pd.read_csv('data/ats19_frame_offset.csv.gz').dropna(subset=['open_margin','close_margin','margin_actual']); A=A[A.season>='2012-13'].copy()
A['move']=A.close_margin-A.open_margin; A['resc']=A.margin_actual-A.close_margin
m=ols(A,'resc',['move']); print(f"SPREADS 2012-26 n={len(A)}: (final - close) per point of move: {m.params['move']:+.4f} ± {m.bse['move']:.4f} (t {m.tvalues['move']:+.1f})")
mv=A.move.to_numpy(); rc=A.resc.to_numpy()
for lo,hi in ((1.5,3),(3,99)): print(f"   fade spread moves of {lo}-{hi if hi<99 else '+'} at the close: {cov(-np.sign(mv),rc,(np.abs(mv)>=lo)&(np.abs(mv)<hi),A)}")
# model-conditional: move went AGAINST the totals model's call -> bet the model at the (better) close?
P=T.pred.to_numpy(); mvT=T.move.to_numpy(); rcT=T.resc.to_numpy()
for lab,ms in (("model 2+, line moved 1+ AGAINST it: bet model at close",(np.abs(P)>=2)&(np.sign(P)*mvT<=-1)),("model 2+, line moved 1+ WITH it: bet model at close",(np.abs(P)>=2)&(np.sign(P)*mvT>=1)),("model 2+, line unmoved (<1): bet model at close",(np.abs(P)>=2)&(np.abs(mvT)<1))):
    print(f"   {lab}: {cov(np.sign(P),rcT,ms,T)}")
