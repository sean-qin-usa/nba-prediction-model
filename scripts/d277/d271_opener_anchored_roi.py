"""Recovered from the session of 2026-11-16/17 (run from the repo root). Reads the repaired frames."""
import numpy as np, pandas as pd
T=pd.read_csv('data/d266_totals_walkforward.csv.gz'); T['resc']=T.total-T.close_total
P=T.pred.to_numpy(); ro=T.res.to_numpy(); rc=T.resc.to_numpy(); mv=np.sign(P)*T.move.to_numpy(); ns=T.season.nunique()
def line(lab,ms,r,sized=False):
    ms=ms&(r!=0); w=(np.sign(P[ms])*r[ms])>0; st=np.minimum(np.abs(P[ms])/2,2.5) if sized else np.ones(ms.sum()); pnl=np.where(w,0.909,-1.0)*st
    by=pd.Series(pnl,index=T.season[ms]).groupby(level=0).sum()
    g=np.random.default_rng(3); idx=g.integers(0,len(w),(3000,len(w))); roi=pnl[idx].sum(1)/st[idx].sum(1)
    print(f"  {lab:52} {len(w):5} bets ({len(w)/ns:3.0f}/season) cover {100*w.mean():.1f}% ROI {100*pnl.sum()/st.sum():+5.1f}% [{100*np.percentile(roi,2.5):+.1f},{100*np.percentile(roi,97.5):+.1f}] | {pnl.sum()/ns:+5.1f} u/season | losing seasons {(by<0).sum()}/{ns}")
big=np.abs(P)>=2
print("TOTALS, 2012-26 walk-forward, -110")
line("current rule if we always get the opener",big,ro)
line("  same, sized by gap",big,ro,True)
print(" what the opener bet was worth, by what the line did next:")
line("  line then stayed within 1 point",big&(np.abs(mv)<1),ro)
line("  line then moved 1+ our way",big&(mv>=1),ro)
line("  line then moved 1+ against us",big&(mv<=-1),ro)
print(" ANCHORED RULE, worst case for timing: we arrive late and bet only if still within 1 point of the opener (priced at the close)")
line("  flat",big&(np.abs(mv)<1),rc)
line("  sized by gap",big&(np.abs(mv)<1),rc,True)
line("  gap 3+ only",(np.abs(P)>=3)&(np.abs(mv)<1),rc)
print(" what the anchored rule refuses (late, line already moved; priced at the close):")
line("  moved with us",big&(mv>=1),rc); line("  moved against us",big&(mv<=-1),rc)
print(" share of 2+ bets by what the line did: stayed",round((big&(np.abs(mv)<1)).sum()/big.sum(),2),"| our way",round((big&(mv>=1)).sum()/big.sum(),2),"| against",round((big&(mv<=-1)).sum()/big.sum(),2))
