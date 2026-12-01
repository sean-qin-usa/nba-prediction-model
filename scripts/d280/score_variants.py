"""D281: score the availability variants (data/d281/<name>_comp.csv, column m_total = market-blind margin)
against the repaired opening lines. Rule = the live day-before spread rule: model 5+ points from the opener."""
import numpy as np, pandas as pd, statsmodels.api as sm
H = pd.read_csv("data/ats19_frame_honest.csv.gz", dtype={"game_id": str}); H["game_id"] = H.game_id.str.zfill(10)
H = H[["game_id", "open_margin", "close_margin", "margin_actual"]].dropna()
V = [("blind", "no availability"), ("synthetic", "synthetic feed (box scores only)"), ("realfeed", "real report feed, as of the open"), ("inactives", "official inactives (30 min pre-tip)"), ("oracle", "perfect hindsight (ceiling)")]
D = {}
for k, _ in V:
    c = pd.read_csv(f"data/d281/{k}_comp.csv", dtype={"game_id": str}); c["game_id"] = c.game_id.str.zfill(10)
    d = c[["season", "game_id", "game_date", "m_total"]].merge(H, on="game_id"); d["e"] = d.m_total - d.open_margin; d["res"] = d.margin_actual - d.open_margin; d["move"] = d.close_margin - d.open_margin; D[k] = d
print("games per variant:", {k: len(d) for k, d in D.items()})
def stats(d, thr=5.0):
    b = d[(d.e.abs() >= thr) & (d.res != 0)]; w = np.sign(b.e) * b.res > 0; y = (d.margin_actual > 0).astype(float); p = np.clip(1 / (1 + np.exp(-d.m_total / 7.2)), 1e-6, 1 - 1e-6)
    f = sm.OLS(d.res, d[["e"]]).fit(cov_type="cluster", cov_kwds={"groups": d.season})
    return dict(bets=len(b), won=int(w.sum()), cover=100 * w.mean(), se=100 * np.sqrt(w.mean() * (1 - w.mean()) / len(b)), units=float(np.where(w, .909, -1).sum()), clv=float((np.sign(b.e) * b.move).mean()), trust=f.params.e, trust_se=f.bse.e,
                ll=float((-(y * np.log(p) + (1 - y) * np.log(1 - p))).mean()), mae=float((d.margin_actual - d.m_total).abs().mean()))
for lab, lo, hi in (("2012-13 to 2017-18 (no report feed existed)", "2012-13", "2017-18"), ("2018-19 to 2025-26", "2018-19", "2025-26"), ("all 14 seasons", "2012-13", "2025-26")):
    print(f"\n== {lab}")
    base = None
    for k, name in V:
        d = D[k]; d = d[(d.season >= lo) & (d.season <= hi)]; s = stats(d); base = base or s
        print(f"   {name:36} 5+ rule {s['won']}-{s['bets'] - s['won']} ({s['cover']:.1f}% +- {s['se']:.1f}) units {s['units']:+6.1f} line value {s['clv']:+.2f} | trust {s['trust']:.3f} +- {s['trust_se']:.3f} | log loss {s['ll']:.4f} ({1e4 * (s['ll'] - base['ll']):+.0f}) | abs error {s['mae']:.2f}")
print("\n== by season, 5+ rule cover (bets): blind | synthetic | real feed | inactives | oracle")
for sn in sorted(D["blind"].season.unique()):
    out = []
    for k, _ in V:
        d = D[k]; d = d[d.season == sn]; b = d[(d.e.abs() >= 5) & (d.res != 0)]; w = np.sign(b.e) * b.res > 0; out.append(f"{100 * w.mean():.0f}% ({len(b)})")
    print(f"   {sn}: " + " | ".join(out))
print("\n== paired, old seasons 2012-18: synthetic vs blind")
a = D["blind"]; s = D["synthetic"].set_index("game_id"); a = a[(a.season <= "2017-18")].set_index("game_id"); s = s.loc[a.index]
ba = (a.e.abs() >= 5) & (a.res != 0); bs = (s.e.abs() >= 5) & (s.res != 0); wa = np.sign(a.e) * a.res > 0; ws = np.sign(s.e) * s.res > 0
print(f"   bets in both {int((ba & bs).sum())} (cover {100 * ws[ba & bs].mean():.1f}%) | only with the synthetic feed {int((bs & ~ba).sum())} ({100 * ws[bs & ~ba].mean():.1f}%) | only without it {int((ba & ~bs).sum())} ({100 * wa[ba & ~bs].mean():.1f}%) | mean |margin change| {(s.m_total - a.m_total).abs().mean():.2f} pts")
y = (a.margin_actual > 0).astype(float); L = lambda m: -(y * np.log(np.clip(1 / (1 + np.exp(-m / 7.2)), 1e-6, 1)) + (1 - y) * np.log(np.clip(1 - 1 / (1 + np.exp(-m / 7.2)), 1e-6, 1)))
dd = (L(s.m_total) - L(a.m_total)); by = dd.groupby(a.season).mean(); print(f"   log loss synthetic minus blind: {1e4 * dd.mean():+.1f} x1e-4, season t {by.mean() / (by.std(ddof=1) / np.sqrt(len(by))):+.1f}, better in {int((by < 0).sum())}/{len(by)} seasons")
