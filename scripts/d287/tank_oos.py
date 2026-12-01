"""D287b: the tanking term (designed on 2021-26, switched on only from 2020-21 in the shipped model) scored on
the seasons it was never built or run on. data/d281/tankall_* is the model with TANK_SEASON_FLOOR=2007-08;
its tanking coefficient in each season is fitted on earlier seasons only."""
import glob, numpy as np, pandas as pd
def load(tag):
    c = pd.concat([pd.read_csv(f, dtype={"game_id": str}) for f in sorted(glob.glob(f"data/d281/{tag}_[0-9]_comp.csv"))]); c["game_id"] = c.game_id.str.zfill(10); return c[["game_id", "m_tank", "m_total"]]
g0 = pd.read_csv("data/session_inputs/replay/d266_frame.csv", dtype={"game_id": str}); g0["game_id"] = g0.game_id.str.zfill(10)
g0 = g0[["season", "game_id", "game_date", "open_margin", "close_margin", "margin_actual", "rest_diff", "abs_open", "res", "move"]]
seas = sorted(g0.season.unique()); TEST = [s for s in seas if s >= "2012-13"]
def score(g, m, label):
    d = g.assign(m=m); d["edge"] = d.m - d.open_margin; preds = []
    for s in TEST:
        tr = d[d.season < s]; te = d[d.season == s]; X = tr[["edge", "rest_diff", "abs_open"]].to_numpy(float); b = np.linalg.solve(X.T @ X + 3000 * np.eye(3), X.T @ tr.res.to_numpy(float)); preds.append(te.assign(pred=te[["edge", "rest_diff", "abs_open"]].to_numpy(float) @ b))
    t = pd.concat(preds); y = (t.margin_actual > 0).astype(float); L = lambda mm, sc: -(y * np.log(np.clip(1 / (1 + np.exp(-mm / sc)), 1e-6, 1)) + (1 - y) * np.log(np.clip(1 - 1 / (1 + np.exp(-mm / sc)), 1e-6, 1)))
    out = []
    for era, msk in (("2012-13..2019-20", t.season < "2020-21"), ("2020-21..2025-26", t.season >= "2020-21"), ("all 14", t.season.notna())):
        x = t[msk]; b2 = x[(x.pred.abs() >= 2) & (x.res != 0)]; w = np.sign(b2.pred) * b2.res > 0; b5 = x[(x.edge.abs() >= 5) & (x.res != 0)]; w5 = np.sign(b5.edge) * b5.res > 0
        out.append(f"{era}: gap-2 {100 * w.mean():.1f}% ({len(b2)}), {np.where(w, .909, -1).sum():+.0f}u, line value {(np.sign(b2.pred) * b2.move).mean():+.2f}; 5+ {100 * w5.mean():.1f}% ({len(b5)}); blind LL vs opener {1e4 * (L(x.m, 7.2) - L(x.open_margin, 6.96)).mean():+.0f}")
    print(f"{label:38}" + " | ".join(out)); return t
A = g0.merge(load("hybrid"), on="game_id"); B = g0.merge(load("tankall"), on="game_id")
print("tanking term as shipped: on from 2020-21 only"); score(A, A.m_total.to_numpy(), "  shipped"); score(A, (A.m_total - A.m_tank).to_numpy(), "  shipped, tanking term removed")
print("tanking term switched on in every season (coefficient from earlier seasons)"); tb = score(B, B.m_total.to_numpy(), "  with the tanking term"); tn = score(B, (B.m_total - B.m_tank).to_numpy(), "  without it")
print("\nlate-season games only (a tanking term is active), 2012-13..2019-20, the seasons it was never designed on:")
act = B[(B.m_tank != 0) & (B.season >= "2012-13") & (B.season < "2020-21")]; y = (act.margin_actual > 0).astype(float)
L = lambda mm: float((-(y * np.log(np.clip(1 / (1 + np.exp(-mm / 7.2)), 1e-6, 1)) + (1 - y) * np.log(np.clip(1 - 1 / (1 + np.exp(-mm / 7.2)), 1e-6, 1)))).mean())
print(f"   games {len(act)} | log loss with the term {L(act.m_total):.4f}, without {L(act.m_total - act.m_tank):.4f} | abs error {(act.margin_actual - act.m_total).abs().mean():.3f} vs {(act.margin_actual - act.m_total + act.m_tank).abs().mean():.3f}")
by = act.assign(d=(lambda d: None)).groupby("season")
for s, x in act.groupby("season"):
    yy = (x.margin_actual > 0).astype(float); l = lambda mm: float((-(yy * np.log(np.clip(1 / (1 + np.exp(-mm / 7.2)), 1e-6, 1)) + (1 - yy) * np.log(np.clip(1 - 1 / (1 + np.exp(-mm / 7.2)), 1e-6, 1)))).mean())
    print(f"   {s}: {len(x)} games, log loss change from the term {1e4 * (l(x.m_total) - l(x.m_total - x.m_tank)):+.0f}", end="")
    bb = tb[(tb.season == s) & (tb.game_id.isin(x.game_id)) & (tb.pred.abs() >= 2) & (tb.res != 0)]; print(f" | gap-2 bets among them {len(bb)}, cover {100 * (np.sign(bb.pred) * bb.res > 0).mean():.0f}%" if len(bb) else " | no bets")
for lab, lo, hi in (("2012-13..2019-20", "2012-13", "2019-20"), ("2020-21..2025-26", "2020-21", "2025-26")):
    x = tb[(tb.season >= lo) & (tb.season <= hi)].merge(B[["game_id", "m_tank"]].rename(columns={"m_tank": "tk"}), on="game_id"); b2 = x[(x.pred.abs() >= 2) & (x.res != 0)]; w = np.sign(b2.pred) * b2.res > 0; on = (b2.tk != 0).to_numpy()
    print(f"{lab}, gap-2 bets: late season (term active) {100 * w[on].mean():.1f}% ({int(on.sum())}) | rest of season {100 * w[~on].mean():.1f}% ({int((~on).sum())})")
