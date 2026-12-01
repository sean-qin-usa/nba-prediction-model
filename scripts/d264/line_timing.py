import glob, json, math, statistics as st, datetime as dt, numpy as np, pandas as pd, duckdb
S = "data/scratch"; R = "."
from nba_api.stats.static import teams as T
n2a = {t["full_name"]: t["abbreviation"] for t in T.get_teams()}
ts = lambda s: dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
snaps = {}
for f in sorted(glob.glob(f"{R}/data/raw/odds/2026-1*.jsonl")):
    for l in open(f):
        try: d = json.loads(l)
        except Exception: continue
        if d.get("kind") != "main": continue
        s = ts(d["snapshot_ts"])
        for e in d.get("data") or []:
            tip = ts(e["commence_time"])
            v = [-o["point"] for b in e.get("bookmakers", []) for m in b["markets"] if m["key"] == "spreads"
                 for o in m["outcomes"] if o["name"] == e["home_team"] and o.get("point") is not None]
            if len(v) >= 3 and s < tip:
                k = (n2a.get(e["home_team"]), n2a.get(e["away_team"]), (tip - dt.timedelta(hours=5)).date().isoformat())
                snaps.setdefault(k, []).append(((tip - s).total_seconds() / 3600, st.median(v)))
mk = pd.read_csv(f"{S}/replay/market.csv", dtype={"game_id": str})
G = pd.read_csv(f"{S}/replay/d263_season_corrected.csv", dtype={"game_id": str}).set_index("game_id")
lg = lambda p: math.log(p / (1 - p))
rows = []
for r in mk.itertuples():
    q = sorted(snaps.get((r.home, r.away, str(r.game_date)), []), reverse=True)
    if not q: continue
    def at(h):   # latest snapshot at least h hours before tip
        c = [m for lead, m in q if lead >= h]
        return c[-1] if c else None
    rows.append(dict(game_id=r.game_id, y=r.y, margin=r.hp - r.ap, first_lead=q[0][0], m_first=q[0][1], m24=at(22), m10=at(6), m_close=q[-1][1],
                     m_blind=7.2 * lg(G.p_blind_open[r.game_id])))
D = pd.DataFrame(rows)
ll = lambda y, m: float(np.mean([-(a * math.log(1 / (1 + math.exp(-b / 6.96))) + (1 - a) * math.log(1 - 1 / (1 + math.exp(-b / 6.96)))) for a, b in zip(y, m)]))
print("games", len(D), "| first seen, hours before tip: median", round(D.first_lead.median(), 1), "p10", round(D.first_lead.quantile(.1), 1), "p90", round(D.first_lead.quantile(.9), 1))
v = D.dropna(subset=["m24", "m10"])
print(f"WHEN THE LINE LEARNS (n={len(v)}, 9-book spread log-loss): first seen {ll(v.y, v.m_first):.4f} | day before {ll(v.y, v.m24):.4f} | game-day morning {ll(v.y, v.m10):.4f} | close {ll(v.y, v.m_close):.4f}")
tot = (v.m_close - v.m_first).abs().mean()
print(f"  average absolute move, points: first->day before {(v.m24 - v.m_first).abs().mean():.2f} | day before->morning {(v.m10 - v.m24).abs().mean():.2f} | morning->close {(v.m_close - v.m10).abs().mean():.2f} | first->close {tot:.2f}")
import statsmodels.api as sm
for lab, a in (("first seen", "m_first"), ("day before", "m24"), ("game-day morning", "m10")):
    e = v.m_blind - v[a]; mv = v.m_close - v[a]
    f = sm.OLS(mv, sm.add_constant(e)).fit(cov_type="HC1")
    big = e.abs() >= 3; r = ((v.margin - v[a]) * np.sign(e))[big]; r = r[r != 0]
    print(f"  model vs {lab:16} line: move toward model, slope {f.params.iloc[1]:+.3f} ± {f.bse.iloc[1]:.3f} | points gained when 3+ apart {(np.sign(e) * mv)[big].mean():+.2f} (n={int(big.sum())}) | cover {100 * (r > 0).mean():.0f}%")
print("DraftKings moneyline log-loss, all 121: true opener", 0.5893, "| close", 0.5648)
