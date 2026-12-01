"""D293: the availability control (D281) on the published model: every game priced by today's scorer, tanking
term on throughout, and the pieces combined with the walk-forward weights of the main backtest
(data/d291/wf_weights_by_season.json), so only what the model knows about who plays differs between rows.
Rule = the live day-before spread rule: market-blind model 5+ points from the opening spread."""
import json, os, numpy as np, pandas as pd
PFX = os.environ.get("VARIANT_PREFIX", "v3")      # v3 = priced as of the evening before (D295); v2 = with the night before known (D293)
W = json.load(open("data/d291/wf_weights_by_season.json")); P = ["m_ff", "m_comp", "m_sched", "m_tank", "m_other"]
H = pd.read_csv("data/ats19_frame_honest.csv.gz", dtype={"game_id": str}); H["game_id"] = H.game_id.str.zfill(10); H = H[["game_id", "open_margin", "close_margin", "margin_actual"]].dropna()
V = [("blind", "nothing"), ("synthetic", "synthetic feed"), ("realfeed", "report feed, as of the open"), ("inactives", "official inactives"), ("oracle", "perfect hindsight")]; D = {}
for k, _ in V:
    c = pd.read_csv(f"data/d281/{PFX}_{k}_comp.csv", dtype={"game_id": str}); c["game_id"] = c.game_id.str.zfill(10); c["m_other"] = c.m_total - (c.m_ff + c.m_comp + c.m_sched + c.m_tank)
    c["m"] = [W[s][0] + float(np.dot(W[s][1:], r)) for s, r in zip(c.season, c[P].to_numpy(float))]
    d = c[["season", "game_id", "m", "m_total"]].merge(H, on="game_id"); d["e"] = d.m - d.open_margin; d["res"] = d.margin_actual - d.open_margin; d["move"] = d.close_margin - d.open_margin; D[k] = d
print("games per variant:", {k: len(d) for k, d in D.items()})
def st(d):
    b = d[(d.e.abs() >= 5) & (d.res != 0)]; w = np.sign(b.e) * b.res > 0; return f"{100 * w.mean():.1f}% ({len(b)}, line value {(np.sign(b.e) * b.move).mean():+.2f})"
for k, name in V:
    d = D[k]; print(f"{name:30} 2012-18 {st(d[d.season <= '2017-18'])} | 2018-26 {st(d[d.season >= '2018-19'])} | all {st(d)}")
