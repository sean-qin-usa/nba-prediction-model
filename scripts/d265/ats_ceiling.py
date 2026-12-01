"""What is better availability worth against the OPENING spread?
Same model, three information tiers, all scored against the same opener:
  as-of-open (soft P(out), the honest opener-time tier), same-day reports (5PM + inactives),
  oracle (who actually played: a CEILING, never a model result)."""
import numpy as np, pandas as pd
R = "."
f = pd.read_csv(f"{R}/data/ats19_frame_offset.csv.gz", dtype={"game_id": str}).dropna(subset=["open_margin", "close_margin", "margin_actual"])
f["game_id"] = f.game_id.str.zfill(10)
lg = lambda p: np.log(np.clip(p, 1e-6, 1 - 1e-6) / (1 - np.clip(p, 1e-6, 1 - 1e-6)))
tiers = {"as-of-open": "capstone_pergame_soft.csv", "same-day report": "capstone_pergame.csv", "ORACLE who played": "capstone_pergame_oracle_ceiling.csv"}
for k, fn in tiers.items():
    c = pd.read_csv(f"{R}/data/{fn}", dtype={"game_id": str}); c["game_id"] = c.game_id.str.zfill(10)
    f = f.merge(c[["game_id", "p_us"]].rename(columns={"p_us": k}), on="game_id", how="inner")
    f[k] = 7.2 * lg(f[k])
print("games", len(f), "seasons", sorted(f.season.unique()))
r_open = f.margin_actual - f.open_margin; r_close = f.margin_actual - f.close_margin
def cover(e, r, m):
    m = m & (r != 0); w = (np.sign(e[m]) * r[m]) > 0
    return f"{100 * w.mean():.1f}% ±{100 * np.sqrt(w.mean() * (1 - w.mean()) / len(w)):.1f} (n={len(w)})"
for k in tiers:
    e = f[k] - f.open_margin
    print(f"\n{k}: sd of disagreement with opener {e.std():.2f}")
    for lo, hi in ((3, 5), (5, 99)):
        m = (e.abs() >= lo) & (e.abs() < hi)
        print(f"   {lo}-{'+' if hi == 99 else hi} pts: at the OPENER {cover(e, r_open, m)} | same games at the CLOSE {cover(e, r_close, m)} | line moved our way {(np.sign(e) * (f.close_margin - f.open_margin))[m].mean():+.2f}")
    for top in (0.10,):
        thr = e.abs().quantile(1 - top); m = e.abs() >= thr
        print(f"   top 10% by size: at the OPENER {cover(e, r_open, m)}")
# steam confirmation: opener flag, then did the line come toward us?
e = f["as-of-open"] - f.open_margin; mv = np.sign(e) * (f.close_margin - f.open_margin)
print("\nFLAGGED AT THE OPENER (3+ pts, as-of-open tier), paying the CLOSE:")
for lab, m in (("line then moved toward the model by 1+", mv >= 1), ("line barely moved (<1 either way)", mv.abs() < 1), ("line moved AWAY by 1+", mv <= -1)):
    print(f"   {lab:40} {cover(e, r_close, (e.abs() >= 3) & m)}")
full = pd.read_csv(f"{R}/data/ats19_frame_offset.csv.gz", dtype={"game_id": str}).dropna(subset=["m_us_blind", "open_margin", "close_margin", "margin_actual"]); full = full[full.season >= "2012-13"]
e = full.m_us_blind - full.open_margin; mv = np.sign(e) * (full.close_margin - full.open_margin); rc = full.margin_actual - full.close_margin
print("same, 2012-26 frame (n=%d):" % len(full))
for lab, m in (("line then moved toward the model by 1+", mv >= 1), ("line barely moved (<1 either way)", mv.abs() < 1), ("line moved AWAY by 1+", mv <= -1)):
    mm = (e.abs() >= 3) & m & (rc != 0); w = (np.sign(e[mm]) * rc[mm]) > 0
    print(f"   {lab:40} {100 * w.mean():.1f}% ±{100 * np.sqrt(w.mean() * (1 - w.mean()) / len(w)):.1f} (n={len(w)})")
