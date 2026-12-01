#!/usr/bin/env python3
"""D299 - tables for the rewritten August pages, from the reruns of both arms on today's frames.
Reads data/wf_perbet_{BNOW,ANOW}.json (blind, offset). Read-only."""
import json, sys
from pathlib import Path
from collections import defaultdict
import numpy as np
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / "scripts"))
import oc_capacity as oc
PB = {a: json.load(open(ROOT / "data" / f"wf_perbet_{t}.json")) for a, t in (("blind", "BNOW"), ("offset", "ANOW"))}
def sel(arm, tier, lo, hi="2025-26"):
    return [b for b in PB[arm][tier] if lo <= b["season"] <= hi and b["keep"]]
def summ(bets):
    by = defaultdict(list)
    for b in bets: by[b["season"]].append(b["ev"])
    roi = {s: 100 * float(np.mean(v)) for s, v in sorted(by.items())}; u = {s: float(np.sum(v)) for s, v in by.items()}
    ci = oc.cluster_mean_t(np.array(list(roi.values())))
    tot = sum(u.values())
    return dict(n=len(bets), roi=100 * tot / len(bets), units=tot, per=roi, ci=(ci["lo"], ci["hi"]), mean=ci["mean"],
                pos=sum(v > 0 for v in u.values()), K=len(roi), best=max(u.values()) / tot if tot > 0 else float("nan"))
out = {}
print("tiers:", list(PB["blind"].keys()))
for lo, lab in (("2023-24", "2023-26"), ("2019-20", "2019-26"), ("2012-13", "2012-26")):
    print(f"\n== {lab}")
    for tier in ("k=1 raw", "k=2 raw", "k=5 raw", "k=9 raw", "k=9 +haircut"):
        r = {a: summ(sel(a, tier, lo)) for a in PB}; out[f"{lab}|{tier}"] = r
        print(f"{tier:13s} blind {r['blind']['roi']:+6.2f}% / {r['blind']['units']:+6.1f}u n={r['blind']['n']}   offset {r['offset']['roi']:+6.2f}% / {r['offset']['units']:+6.1f}u n={r['offset']['n']}   delta {r['offset']['roi'] - r['blind']['roi']:+.2f}")
    for a in PB:
        r = out[f"{lab}|k=9 raw"][a]
        print(f"  {a:6s} k=9: per-season {' / '.join(f'{v:+.2f}' for v in r['per'].values())}  pos {r['pos']}/{r['K']}  best-season share {100 * r['best']:.0f}%  mean {r['mean']:+.2f} CI [{r['ci'][0]:+.2f},{r['ci'][1]:+.2f}]")
        r1 = out[f"{lab}|k=1 raw"][a]
        print(f"  {a:6s} k=1: per-season {' / '.join(f'{v:+.2f}' for v in r1['per'].values())}  pos {r1['pos']}/{r1['K']}  mean {r1['mean']:+.2f} CI [{r1['ci'][0]:+.2f},{r1['ci'][1]:+.2f}]")
# nesting (D205): shared games, same side?, daily correlation, blend
for lo, lab in (("2023-24", "2023-26"), ("2019-20", "2019-26")):
    B = {b["gid"]: b for b in sel("blind", "k=9 raw", lo)}; O = {b["gid"]: b for b in sel("offset", "k=9 raw", lo)}
    sh = sorted(set(B) & set(O))
    eb = np.array([B[g]["ev"] for g in sh]); eo = np.array([O[g]["ev"] for g in sh])
    same = float(np.mean(np.sign(eb) == np.sign(eo))); corr = float(np.corrcoef(eb, eo)[0, 1]) if len(sh) > 2 else float("nan")
    days = sorted({b["date"] for b in list(B.values()) + list(O.values())})
    db = defaultdict(float); do = defaultdict(float)
    for b in B.values(): db[b["date"]] += b["ev"]
    for b in O.values(): do[b["date"]] += b["ev"]
    x = np.array([db[d] for d in days]); y = np.array([do[d] for d in days]); z = 0.5 * x + 0.5 * y
    print(f"\n== nesting {lab}: blind {len(B)} bets, offset {len(O)} bets, shared {len(sh)} ({100 * len(sh) / len(O):.0f}% of offset); same result sign {100 * same:.1f}%, per-bet corr {corr:+.3f}; daily corr {np.corrcoef(x, y)[0, 1]:+.3f}")
    for nm, v, n in (("blind", x, len(B)), ("50/50", z, (len(B) + len(O)) / 2), ("offset", y, len(O))):
        print(f"   {nm:6s} daily mean {v.mean():+.4f}u sd {v.std(ddof=1):.3f}  mean/sd x100 {100 * v.mean() / v.std(ddof=1):.1f}  total {v.sum():+.1f}u")
# Sharpe basis (D183), k=9 raw
for a in PB:
    for lo, lab in (("2019-20", "2019-26"), ("2012-13", "2012-26")):
        bets = sel(a, "k=9 raw", lo); S = len({b["season"] for b in bets})
        d = defaultdict(float)
        for b in bets: d[b["date"]] += b["ev"]
        p = np.array(list(d.values())); e = np.array([b["ev"] for b in bets])
        print(f"sharpe {a:6s} {lab}: sessions/yr {len(p) / S:.0f} per-session {p.mean() / p.std(ddof=1):+.4f} -> {p.mean() / p.std(ddof=1) * np.sqrt(len(p) / S):.2f} | trades/yr {len(e) / S:.0f} per-trade {e.mean() / e.std(ddof=1):+.4f} -> {e.mean() / e.std(ddof=1) * np.sqrt(len(e) / S):.2f} | win days {100 * (p > 0).mean():.0f}% maxDD {(np.cumsum(p[np.argsort(sorted(d))]) - np.maximum.accumulate(np.cumsum(p[np.argsort(sorted(d))]))).min():.1f}u")
json.dump(out, open(ROOT / "data" / "d299" / "tables.json", "w"), indent=1, default=float)
