"""Structural checks on this season's price panel: how big is the vig once you shop,
does a no-model outlier strategy work, and does the model see line moves coming."""
import glob, json, math, statistics as st, datetime as dt
import numpy as np, pandas as pd, statsmodels.api as sm
S = "data/scratch"
R = "."
from nba_api.stats.static import teams as T
n2a = {t["full_name"]: t["abbreviation"] for t in T.get_teams()}
US = {"draftkings", "fanduel", "betmgm", "betrivers"}
ts = lambda s: dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
first = {}
for f in sorted(glob.glob(f"{R}/data/raw/odds/2026-1*.jsonl")):
    for l in open(f):
        try: d = json.loads(l)
        except Exception: continue
        if d.get("kind") != "main" or "h2h" not in d.get("markets", ""): continue
        snap = ts(d["snapshot_ts"])
        for e in d.get("data") or []:
            tip = ts(e["commence_time"])
            if snap >= tip or (tip - snap).total_seconds() > 20 * 3600: continue
            k = (n2a.get(e["home_team"]), n2a.get(e["away_team"]), (tip - dt.timedelta(hours=5)).date().isoformat())
            if k in first: continue
            books = {}
            for b in e.get("bookmakers", []):
                for m in b["markets"]:
                    if m["key"] != "h2h": continue
                    o = {("h" if x["name"] == e["home_team"] else "a"): x["price"] for x in m["outcomes"]}
                    if len(o) == 2 and min(o.values()) > 1: books[b["key"]] = o
            if len(books) >= 2: first[k] = books
mk = pd.read_csv(f"{S}/replay/market.csv", dtype={"game_id": str})
mk["k"] = list(zip(mk.home, mk.away, mk.game_date.astype(str)))
rows, bets = [], []
for r in mk.itertuples():
    b = first.get(r.k)
    if not b: continue
    for tag, sub in (("all9", b), ("us4", {x: v for x, v in b.items() if x in US})):
        if len(sub) < 2: continue
        fair = st.median([(1 / v["h"]) / (1 / v["h"] + 1 / v["a"]) for v in b.values()])   # fair from the full panel
        hold = st.mean([1 / v["h"] + 1 / v["a"] - 1 for v in sub.values()])
        bh = max(sub.items(), key=lambda x: x[1]["h"]); ba = max(sub.items(), key=lambda x: x[1]["a"])
        rows.append(dict(tag=tag, game_id=r.game_id, n=len(sub), hold_one_book=hold,
                         hold_shopped=1 / bh[1]["h"] + 1 / ba[1]["a"] - 1))
        for side, bk, dec, p in (("h", bh[0], bh[1]["h"], fair), ("a", ba[0], ba[1]["a"], 1 - fair)):
            won = int((r.y == 1) == (side == "h"))
            pc = r.p_dk_close if side == "h" else 1 - r.p_dk_close
            bets.append(dict(tag=tag, game_id=r.game_id, book=bk, ev=dec * p - 1, won=won,
                             pnl=dec - 1 if won else -1.0, clv=pc - p, fav=p > .5))
Rw, B = pd.DataFrame(rows), pd.DataFrame(bets)
def boot(d, n=4000, seed=7):
    d = np.asarray(d, float); g = np.random.default_rng(seed)
    m = d[g.integers(0, len(d), (n, len(d)))].mean(1); return d.mean(), np.percentile(m, 2.5), np.percentile(m, 97.5)
print("VIG AT THE OPEN, moneyline")
for tag, v in Rw.groupby("tag"):
    print(f"  {tag}: games {len(v)} books {v.n.mean():.1f} | one book {100*v.hold_one_book.mean():.2f}% | best price each side {100*v.hold_shopped.mean():.2f}% "
          f"| games where shopped hold < 0 (pure arb): {100*(v.hold_shopped<0).mean():.0f}%")
print("\nNO-MODEL OUTLIER BETS: best price vs the panel's fair value (EV = price x fair - 1)")
for tag, v in B.groupby("tag"):
    for thr in (0.0, 0.01, 0.02):
        q = v[v.ev > thr]
        if len(q) < 8: continue
        r, c = boot(q.pnl), boot(q.clv)
        print(f"  {tag} EV>{thr:.2f}: bets {len(q):3} ({q.game_id.nunique()} games) claimed EV {100*q.ev.mean():+.2f}% | ROI {100*r[0]:+.1f}% [{100*r[1]:+.1f},{100*r[2]:+.1f}] "
              f"| CLV {c[0]:+.4f} [{c[1]:+.4f},{c[2]:+.4f}] | favourites {100*q.fav.mean():.0f}%")
    q = v[v.ev > 0]; print("     best-price book share:", (q.book.value_counts(normalize=True).round(2).head(6)).to_dict())
G = pd.read_csv(f"{S}/replay/d263_season_corrected.csv", dtype={"game_id": str})
lg = lambda p: np.log(p / (1 - p))
G["move"] = lg(G.p_close_dk) - lg(G.p_mkt_open)
print("\nDOES THE MODEL SEE THE LINE MOVE COMING? close-minus-open on model-minus-open (logit), n =", len(G))
for nm, col in (("blind", "p_blind_open"), ("shipped", "p_ship_open")):
    x = lg(G[col]) - lg(G.p_mkt_open)
    f = sm.OLS(G.move, sm.add_constant(x)).fit(cov_type="HC1")
    print(f"  {nm:8} slope {f.params.iloc[1]:+.3f} ± {f.bse.iloc[1]:.3f}  corr {np.corrcoef(x, G.move)[0,1]:+.3f}  | sd(move) {G.move.std():.3f} sd(disagreement) {x.std():.3f}")
print("  open->close improvement in log-loss this season: 9-book spread", 0.5726, "->", 0.5625)
