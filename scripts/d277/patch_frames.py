"""D277 step 2: carry the repaired opening lines (data/derived/odds_open.csv, rebuilt after the
alternate-line fix in build_nba_open_close.py) into the model frames, without replaying the model.
The blind model margin does not use the market, so only opener-derived columns change.
  data/ats19_frame_honest.csv.gz        open_margin, open_spread, open_total, close_*, edge, edge696
  data/session_inputs/replay/pvt_frame.csv and d266_frame.csv   the same, plus Tr, z, B, abs_open, res, move
Run from the repo root, then d204_offset_frame.py, d277/gate.py and d266/totals_gate.py."""
import numpy as np, pandas as pd
K = ["game_date", "home", "away"]; OC = ["open_margin", "open_spread", "open_total", "close_margin", "close_spread", "close_total"]
n = pd.read_csv("data/derived/odds_open.csv")[K + OC].drop_duplicates(K)
def same(a, b): return (a == b) | (a.isna() & b.isna())
def refresh(f):
    f = f.copy(); f["_d"] = pd.to_datetime(f.game_date).dt.strftime("%Y-%m-%d")
    m = f[["_d", "home", "away"]].rename(columns={"_d": "game_date"}).merge(n, on=K, how="left")
    hit = m.open_margin.notna().to_numpy(); ch = np.zeros(len(f), bool)
    for c in OC:
        new = np.where(hit, m[c].to_numpy(), f[c].to_numpy()); ch |= ~same(pd.Series(new), f[c].reset_index(drop=True)).to_numpy(); f[c] = new
    return f.drop(columns="_d"), ch
# honest frame
p = "data/ats19_frame_honest.csv.gz"; h = pd.read_csv(p)
assert np.allclose(h.edge696, h.m_us696 - h.open_margin, equal_nan=True)
# `edge` in this frame is stale for some seasons (m_us was replaced after it was written; d204 recomputes it), so shift it by the opener change only
h2, ch = refresh(h); h2["edge"] = h.edge - (h2.open_margin - h.open_margin); h2["edge696"] = h2.m_us696 - h2.open_margin
print(f"honest frame: {int(ch.sum())} games changed, by season {h2[ch].season.value_counts().to_dict()}"); h2.to_csv(p, index=False, compression="gzip")
# spread frames
for name in ("pvt_frame", "d266_frame"):
    p = f"data/session_inputs/replay/{name}.csv"; f = pd.read_csv(p, dtype={"game_id": str})
    assert np.allclose(f.edge, f.m_us_blind - f.open_margin) and np.allclose(f.Tr, f.edge - f.P) and np.allclose(f.B, f.Tr - f.z) and np.allclose(f.abs_open, f.open_margin.abs())
    assert np.allclose(f.res, f.margin_actual - f.open_margin) and np.allclose(f.move, f.close_margin - f.open_margin) and np.allclose(f.z, np.where(f.m_mr != 0, f.m_mr - f.open_margin, 0.0))
    assert np.allclose(f.edge696, f.m_us696 - f.open_margin, equal_nan=True)
    g, ch = refresh(f)
    g["edge"] = g.m_us_blind - g.open_margin; g["Tr"] = g.edge - g.P; g["z"] = np.where(g.m_mr != 0, g.m_mr - g.open_margin, 0.0); g["B"] = g.Tr - g.z
    g["abs_open"] = g.open_margin.abs(); g["res"] = g.margin_actual - g.open_margin; g["move"] = g.close_margin - g.open_margin; g["edge696"] = g.m_us696 - g.open_margin
    g["gap_close"] = g.m_us_blind - g.close_margin
    print(f"{name}: {int(ch.sum())} games changed, by season {g[ch].season.value_counts().to_dict()}"); g.to_csv(p, index=False)
