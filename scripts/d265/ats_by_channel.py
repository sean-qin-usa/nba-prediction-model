"""Is the opening-spread result an injury-information artifact? Split the 5+ bucket by how
much of the disagreement could come from availability the opener may not have had."""
import numpy as np, pandas as pd
R = "."
f = pd.read_csv(f"{R}/data/ats19_frame_offset.csv.gz", dtype={"game_id": str}).dropna(subset=["m_us_blind", "open_margin", "close_margin", "margin_actual"])
cap = pd.read_csv(f"{R}/data/capstone_2019_26.csv", dtype={"game_id": str})[["game_id", "eo_home", "eo_away", "n_out_home", "n_out_away"]]
f = f.merge(cap, on="game_id", how="inner")
f["e"] = f.m_us_blind - f.open_margin
f["r"] = (f.margin_actual - f.open_margin) * np.sign(f.e)
f["mv"] = (f.close_margin - f.open_margin) * np.sign(f.e)
f["d_out"] = (f.eo_home - f.eo_away).abs()
f["tot_out"] = f.eo_home + f.eo_away
print("seasons", f.season.min(), f.season.max(), "games", len(f))
def line(lab, m):
    v = f[m & (f.r != 0)]; w = (v.r > 0)
    se = np.sqrt(w.mean() * (1 - w.mean()) / max(len(w), 1))
    by = v.assign(w=w).groupby("season").w.mean()
    print(f"  {lab:46} n={len(v):4} cover {100*w.mean():5.1f}% ± {100*se:.1f} | line moved our way {v.mv.mean():+.2f} pts | seasons >52.4%: {(by > .524).sum()}/{len(by)}")
big = f.e.abs() >= 5
print("5+ POINT DISAGREEMENT AT THE OPEN, 2019-26")
line("all", big)
line("no expected absences on either side (<0.25)", big & (f.tot_out < 0.25))
line("absences about equal (diff < 0.5)", big & (f.d_out < 0.5))
line("absences unequal (diff 0.5+)", big & (f.d_out >= 0.5))
line("absences very unequal (diff 1.5+)", big & (f.d_out >= 1.5))
line("without 2024-25", big & (f.season != "2024-25"))
line("without 2024-25, absences about equal", big & (f.season != "2024-25") & (f.d_out < 0.5))
print("3-5 POINTS")
mid = (f.e.abs() >= 3) & (f.e.abs() < 5)
line("all", mid); line("absences about equal", mid & (f.d_out < 0.5)); line("absences unequal", mid & (f.d_out >= 0.5))
print("BY MONTH, 5+:")
f["mon"] = pd.to_datetime(f.game_date).dt.month
for lab, ms in (("Oct-Nov", (10, 11)), ("Dec-Jan", (12, 1)), ("Feb-Apr", (2, 3, 4))):
    line(lab, big & f.mon.isin(ms))
print("SIDE, 5+:"); fav_side = np.sign(f.e) == np.sign(f.open_margin)
line("model likes the favourite more than the line", big & fav_side); line("model likes the underdog", big & ~fav_side)
line("model side is HOME", big & (f.e > 0)); line("model side is AWAY", big & (f.e < 0))
