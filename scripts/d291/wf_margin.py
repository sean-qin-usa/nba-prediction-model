"""D291: the market-blind spread margin with WALK-FORWARD piece weights. The model's margin is the sum of five
pieces (four factors, composition, schedule, tanking, other = late-season state + absence term). Here each
season from 2012-13 on gets an intercept and one multiplier per piece, fitted by least squares on the final
margin over all EARLIER seasons (equal weight); 2007-12 keep the plain sum. The tanking term is on in every
season (component output `clean`, D293; `tankall`, D287, lacked 936 games). Also writes the weights for 2026-27, fitted on every season through
2025-26, to data/spread_piece_weights_wf.json for the live side arm. Run from the repo root; then
`python3 scripts/d282/rebuild_frames.py honest data/d291/wf_margin.csv` and the rest of the D282 chain."""
import glob, json, os, numpy as np, pandas as pd
TAG = os.environ.get("TAG", "lag")        # component output of the season scorer; `lag` = every game priced as of the evening before (D295); `clean` = with the night before known (D293)
P = ["m_ff", "m_comp", "m_sched", "m_tank", "m_other"]
C = pd.concat([pd.read_csv(f, dtype={"game_id": str}) for f in sorted(glob.glob(f"data/d281/{TAG}_[0-9]_comp.csv"))]); C["game_id"] = C.game_id.str.zfill(10); C = C.drop_duplicates("game_id")
C["m_other"] = C.m_total - (C.m_ff + C.m_comp + C.m_sched + C.m_tank)
g0 = pd.read_csv("data/session_inputs/replay/d266_frame.csv", dtype={"game_id": str}); g0["game_id"] = g0.game_id.str.zfill(10)
K = g0[["season", "game_id", "margin_actual"]].merge(C[["game_id"] + P], on="game_id")                       # games the weights are fitted on
def weights(tr): return np.linalg.lstsq(np.column_stack([np.ones(len(tr)), tr[P].to_numpy(float)]), tr.margin_actual.to_numpy(float), rcond=None)[0]
C["m_wf"] = C.m_total.astype(float); W = {}
for s in sorted(x for x in C.season.unique() if x >= "2012-13"):
    w = weights(K[K.season < s]); W[s] = w; i = (C.season == s).to_numpy(); C.loc[i, "m_wf"] = w[0] + C.loc[i, P].to_numpy(float) @ w[1:]
C["p_us"] = 1 / (1 + np.exp(-C.m_wf / 7.2)); C[["season", "game_id", "m_total", "m_wf", "p_us"]].to_csv("data/d291/wf_margin.csv", index=False)
w = weights(K)
# The 2026-27 weights are FROZEN for the live side arm (prereg amendment 1). They are rewritten only on request.
if os.environ.get("WRITE_LIVE_WEIGHTS", "0") == "1": json.dump(dict(fitted_on=f"{K.season.min()} to {K.season.max()}", games=int(len(K)), pieces=["ff", "comp", "sched", "tank", "other"], intercept=float(w[0]), weights=[float(x) for x in w[1:]]), open("data/spread_piece_weights_wf.json", "w"), indent=1)
json.dump({k: [float(x) for x in v] for k, v in W.items()}, open("data/d291/wf_weights_by_season.json", "w"), indent=1)
print(f"games {len(C)} | mean |walk-forward - plain sum| from 2012-13: {(C.m_wf - C.m_total)[C.season >= '2012-13'].abs().mean():.2f} points")
for s, v in W.items(): print(" ", s, np.round(v, 3))
print("  2026-27", np.round(w, 3), "(live file rewritten only with WRITE_LIVE_WEIGHTS=1)")
