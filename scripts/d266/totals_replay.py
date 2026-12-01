"""D266: the frozen totals model on 2026-27 so far. DraftKings totals from the ESPN feed:
its stated opener, the first line our poller saw, and the last line before tip.
Features see only games played before each date. Small sample: a sanity check."""
import json, sys, datetime as dt
import numpy as np, pandas as pd, duckdb
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
from nbapred.market import totals as tt
AB = {"GS": "GSW", "NO": "NOP", "NY": "NYK", "SA": "SAS", "UTAH": "UTA", "WSH": "WAS", "PHO": "PHX"}
num = lambda s: float(str(s).lstrip("ouOU+")) if s not in (None, "") else np.nan
ev = {}
with open(ROOT / "data" / "raw" / "espn" / "lines.jsonl") as fh:
    for line in fh:
        if not line.startswith('{"snapshot_ts":"2026-1'): continue
        try:
            d = json.loads(line); o = d["odds"][0]
            snap = dt.datetime.fromisoformat(d["snapshot_ts"]); tip = dt.datetime.fromisoformat(d["date"].replace("Z", "+00:00"))
            aw, hm = [AB.get(x.strip(), x.strip()) for x in d["name"].split("@")]
            cur = o.get("overUnder"); tot = o.get("total") or {}; ps = o.get("pointSpread") or {}
            opn = num(((tot.get("over") or {}).get("open") or {}).get("line"))
            sp_open = num(((ps.get("home") or {}).get("open") or {}).get("line"))
        except Exception:
            continue
        if snap >= tip or cur is None: continue
        k = (hm, aw, (tip - dt.timedelta(hours=5)).date().isoformat())
        e = ev.setdefault(k, dict(first_ts=snap, first=float(cur), opener=opn, sp_open=sp_open, tip=tip))
        e["close"] = float(cur); e["close_ts"] = snap
        if not np.isnan(opn): e["opener"] = opn
        if not np.isnan(sp_open): e["sp_open"] = sp_open
c = duckdb.connect(sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "data" / "nba.duckdb"), read_only=True)
g = c.execute("""select h.game_id, h.game_date, h.team_abbrev home, a.team_abbrev away, h.pts + a.pts total, h.season
  from nba_games h join nba_games a using (game_id) where h.is_home and not a.is_home and h.game_id like '00226%' and h.wl is not null""").fetchdf().drop_duplicates("game_id")
tg = c.execute("select game_id, team_abbrev team, game_date, season from nba_games where game_id like '00226%'").fetchdf()
g["k"] = list(zip(g.home, g.away, g.game_date.astype(str).str[:10]))
for col in ("opener", "first", "close", "sp_open"):
    g[col] = [ev.get(k, {}).get(col, np.nan) for k in g.k]
g["lead_first_h"] = [((ev[k]["tip"] - ev[k]["first_ts"]).total_seconds() / 3600 if k in ev else np.nan) for k in g.k]
g = g.dropna(subset=["opener", "first", "close"]); g["open_margin"] = -g.sp_open.fillna(0.0)
co = tt.coefficients(); out = {}
for ref in ("opener", "first"):
    f = tt.add_features(g.assign(open_total=g[ref], close_total=g.close)[["season", "game_id", "game_date", "home", "away", "open_total", "close_total", "total", "open_margin"]], tg)
    f["pred"] = tt.predict(co, f); out[ref] = f
    r = f.res.to_numpy(); P = f.pred.to_numpy(); rc = (f.total - f.close_total).to_numpy()
    print(f"\nREFERENCE = DraftKings {ref} | games {len(f)} | mean |close - {ref}| {f.move.abs().mean():.2f} pts | games with trailing ratings {(f.e_model != 0).sum()}")
    print(f"   squared error: {ref} {np.mean(r ** 2):.1f} | model {np.mean((r - P) ** 2):.1f} | close {np.mean(rc ** 2):.1f}")
    for thr in (1.0, 2.0, 3.0):
        ms = (np.abs(P) >= thr) & (r != 0); w = (np.sign(P[ms]) * r[ms]) > 0
        if ms.sum() == 0: continue
        clv = np.sign(P[ms]) * f.move.to_numpy()[ms]
        print(f"   |prediction| >= {thr}: {int(w.sum())}-{int((~w).sum())} ({100 * w.mean():.0f}%) overs {100 * (P[ms] > 0).mean():.0f}% | line moved our way {clv.mean():+.2f} pts (se {clv.std(ddof=1) / np.sqrt(len(clv)):.2f})")
    sl = np.polyfit(P, f.move.to_numpy(), 1)[0]; print(f"   line move per point of prediction: {sl:+.2f} | corr {np.corrcoef(P, f.move)[0, 1]:+.2f}")
print("\nhours before tip when our poller first saw a total: median", round(g.lead_first_h.median(), 1), "| p10", round(g.lead_first_h.quantile(.1), 1), "| p90", round(g.lead_first_h.quantile(.9), 1))
out["first"].to_csv(ROOT / "data" / "d266_totals_replay_2026-27.csv", index=False)
