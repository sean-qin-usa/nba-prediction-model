"""D281: does the injury feed explain why the spread rule is better in 2019-26 than in 2012-19?
Control on disk: data/ats19_frame.csv.gz prices EVERY season with empty out-sets (no availability);
data/ats19_frame_honest.csv.gz adds as-of-open availability where a feed exists (2018-19 on).
Same games, same repaired opening lines, only the availability input differs."""
import numpy as np, pandas as pd, statsmodels.api as sm
H = pd.read_csv("data/ats19_frame_honest.csv.gz", dtype={"game_id": str}); B = pd.read_csv("data/ats19_frame.csv.gz", dtype={"game_id": str})
H["game_id"] = H.game_id.str.zfill(10); B["game_id"] = B.game_id.str.zfill(10)
m = H[["season", "game_id", "game_date", "m_us", "open_margin", "close_margin", "margin_actual"]].merge(B[["game_id", "m_us"]].rename(columns={"m_us": "m_noavail"}), on="game_id").dropna(subset=["open_margin", "close_margin", "margin_actual", "m_us", "m_noavail"])
m["d"] = (m.m_us - m.m_noavail).abs(); print("games", len(m)); print("mean |margin with feed - margin without| by season:", m.groupby("season").d.mean().round(2).to_dict())
m = m[m.season >= "2012-13"].copy(); m["res"] = m.margin_actual - m.open_margin; m["move"] = m.close_margin - m.open_margin
def rule(d, col, thr=5.0):
    e = d[col] - d.open_margin; b = d[(e.abs() >= thr) & (d.res != 0)]; eb = e[b.index]; w = np.sign(eb) * b.res > 0
    return f"{int(w.sum())}-{int((~w).sum())} ({100 * w.mean():.1f}% +- {100 * np.sqrt(w.mean() * (1 - w.mean()) / len(w)):.1f}), line value {(np.sign(eb) * b.move).mean():+.2f}"
def trust(d, col):
    e = d[col] - d.open_margin; f = sm.OLS(d.res, pd.DataFrame({"e": e})).fit(cov_type="cluster", cov_kwds={"groups": d.season}); return f"{f.params.e:.3f} +- {f.bse.e:.3f}"
def ll(d, col, s=7.2):
    y = (d.margin_actual > 0).astype(float); p = np.clip(1 / (1 + np.exp(-d[col] / s)), 1e-6, 1 - 1e-6); return float((-(y * np.log(p) + (1 - y) * np.log(1 - p))).mean())
feed = m.season >= "2018-19"
for lab, d in (("2012-13..2017-18 (no feed exists)", m[~feed]), ("2018-19..2025-26 (feed exists)", m[feed])):
    print(f"\n== {lab}: {len(d)} games")
    for nm, col in (("without availability", "m_noavail"), ("with availability   ", "m_us")):
        print(f"   {nm}: 5+ point rule {rule(d, col)} | trust {trust(d, col)} | log loss {ll(d, col):.4f} (opener {ll(d, 'open_margin', 6.96):.4f})")
d = m[feed]; e1 = d.m_us - d.open_margin; e0 = d.m_noavail - d.open_margin; b1 = (e1.abs() >= 5) & (d.res != 0); b0 = (e0.abs() >= 5) & (d.res != 0)
w = lambda e, k: (np.sign(e[k]) * d.res[k] > 0)
print(f"\n2018-26 bets: both versions {int((b1 & b0).sum())} ({100 * w(e1, b1 & b0).mean():.1f}%) | only with availability {int((b1 & ~b0).sum())} ({100 * w(e1, b1 & ~b0).mean():.1f}%) | only without {int((~b1 & b0).sum())} ({100 * w(e0, ~b1 & b0).mean():.1f}%)")
print("by season, 5+ rule cover: without / with availability")
for s, g in d.groupby("season"):
    def c(col):
        e = g[col] - g.open_margin; k = (e.abs() >= 5) & (g.res != 0); return f"{100 * (np.sign(e[k]) * g.res[k] > 0).mean():.0f}% ({int(k.sum())})"
    print(f"   {s}: {c('m_noavail')} / {c('m_us')}")
