"""D279b: this season's moneyline log loss against DraftKings' stated OPENING moneyline (ESPN feed),
next to the 10am market, the close and the model. Games Oct 20 - Nov 15 (the two replay files)."""
import json, datetime as dt, numpy as np, pandas as pd
from zoneinfo import ZoneInfo
ET = ZoneInfo("America/New_York"); AB = {"GS": "GSW", "NO": "NOP", "NY": "NYK", "SA": "SAS", "UTAH": "UTA", "WSH": "WAS", "PHO": "PHX"}
def imp(a):
    try: a = float(str(a).replace("+", "").replace("EVEN", "100"))
    except Exception: return np.nan
    return 100 / (a + 100) if a > 0 else -a / (-a + 100)
op = {}
with open("data/raw/espn/lines.jsonl") as fh:
    for line in fh:
        try: d = json.loads(line); o = d["odds"][0]; ml = o["moneyline"]
        except Exception: continue
        if d.get("date", "") < "2026-10-20": continue
        if "@" not in d.get("name", ""): continue
        tip = dt.datetime.fromisoformat(d["date"].replace("Z", "+00:00")); aw, hm = [AB.get(x.strip(), x.strip()) for x in d["name"].split("@")]
        h, a = imp(((ml.get("home") or {}).get("open") or {}).get("odds")), imp(((ml.get("away") or {}).get("open") or {}).get("odds"))
        if h == h and a == a: op[(str(tip.astimezone(ET).date()), hm, aw)] = h / (h + a)
P = "../nba-prediction-model/data/season_2026_27/"
m = pd.concat([pd.read_csv(P + "moneyline_by_view.csv").assign(per="Oct 20 - Nov 4"), pd.read_csv(P + "forward/moneyline_by_view.csv").assign(per="Nov 5 - Nov 15")], ignore_index=True)
m["p_dk_open"] = [op.get((d, h, a), np.nan) for d, h, a in zip(m.game_date, m.home, m.away)]
print("games", len(m), "| with a stated opening moneyline", int(m.p_dk_open.notna().sum())); m = m.dropna(subset=["p_dk_open"])
ll = lambda p, y: -(y * np.log(np.clip(p, 1e-6, 1 - 1e-6)) + (1 - y) * np.log(np.clip(1 - p, 1e-6, 1 - 1e-6)))
cols = [("DraftKings stated opening moneyline", "p_dk_open"), ("market at 10am game day", "p_mkt_open"), ("market 25 min before tip", "p_mkt_pretip"), ("model, shipped (line + correction), 10am", "p_ship_open"), ("model, market-blind, 10am", "p_blind_open"), ("model, market-blind, pre-tip", "p_blind_pretip")]
rng = np.random.default_rng(0)
for per, g in list(m.groupby("per", sort=False)) + [("ALL", m)]:
    y = g.home_win.to_numpy(float); base = ll(g.p_dk_open.to_numpy(), y); print(f"\n== {per}: {len(g)} games")
    for lab, c in cols:
        if c not in g or g[c].isna().all(): continue
        k = g[c].notna().to_numpy(); l = ll(g[c].to_numpy()[k], y[k]); d = l - base[k]; idx = rng.integers(0, len(d), (4000, len(d))); bs = d[idx].mean(1)
        print(f"   {lab:42} log loss {l.mean():.4f} | vs opening moneyline {d.mean():+.4f} ({np.percentile(bs, 2.5):+.4f}, {np.percentile(bs, 97.5):+.4f}) | picks winner {100 * ((g[c].to_numpy()[k] > .5) == (y[k] > .5)).mean():.1f}%")
print("\nmean |p_dk_open - p_mkt_10am|:", round((m.p_dk_open - m.p_mkt_open).abs().mean(), 4), "| corr(model shipped - opener, outcome - opener):", round(np.corrcoef(m.p_ship_open - m.p_dk_open, m.home_win - m.p_dk_open)[0, 1], 3), "| blind:", round(np.corrcoef(m.p_blind_open - m.p_dk_open, m.home_win - m.p_dk_open)[0, 1], 3))
