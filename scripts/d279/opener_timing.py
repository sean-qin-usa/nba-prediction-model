"""D279: when do DraftKings' NBA totals first appear in the ESPN feed, how soon do we see them, and how
fast do they move? Reads data/raw/espn/lines.jsonl (every poll of every event). Run from the repo root."""
import json, datetime as dt, numpy as np, pandas as pd
from zoneinfo import ZoneInfo
ET = ZoneInfo("America/New_York"); rows = []
num = lambda s: float(str(s).replace("o", "").replace("u", "")) if s not in (None, "") else np.nan
with open("data/raw/espn/lines.jsonl") as fh:
    for line in fh:
        try: d = json.loads(line)
        except Exception: continue
        if d.get("date", "") < "2026-10-20": continue
        snap = dt.datetime.fromisoformat(d["snapshot_ts"]); tip = dt.datetime.fromisoformat(d["date"].replace("Z", "+00:00"))
        if snap >= tip: continue
        o = (d.get("odds") or [None])[0] or {}; tot = o.get("total") or {}
        try: op = num(((tot.get("over") or {}).get("open") or {}).get("line"))
        except Exception: op = np.nan
        rows.append(dict(ev=d["event_id"], name=d["name"], snap=snap, tip=tip, total=o.get("overUnder"), opener=op, book=(o.get("provider") or {}).get("name")))
P = pd.DataFrame(rows); P["has"] = P.total.notna(); print("polls of pre-tip events:", len(P), "| events:", P.ev.nunique(), "| with a total:", int(P.has.sum()), "| books:", P.book.value_counts().to_dict())
G = []
for ev, g in P.sort_values("snap").groupby("ev"):
    h = g[g.has]
    if h.empty: continue
    f = h.iloc[0]; before = g[(~g.has) & (g.snap < f.snap)]
    gap = (f.snap - before.snap.max()).total_seconds() / 60 if len(before) else np.nan      # width of the window in which the total was posted
    op = h.opener.dropna().iloc[-1] if h.opener.notna().any() else np.nan
    ch = h[h.total != f.total]; t_change = (ch.snap.iloc[0] - f.snap).total_seconds() / 60 if len(ch) else np.nan
    def at(mins):
        x = h[h.snap <= f.snap + dt.timedelta(minutes=mins)]; return x.total.iloc[-1]
    G.append(dict(ev=ev, name=f["name"], tip=f.tip, gdate=f.tip.astimezone(ET).date(), first_ts=f.snap.astimezone(ET), lead_h=(f.tip - f.snap).total_seconds() / 3600, first=f.total, opener=op, close=h.total.iloc[-1],
                  seen_empty_before=len(before) > 0, post_window_min=gap, min_to_first_change=t_change, n_polls=len(h), mv1h=abs(at(60) - f.total), mv3h=abs(at(180) - f.total), polls_first_hour=int((h.snap <= f.snap + dt.timedelta(minutes=60)).sum())))
G = pd.DataFrame(G); G["hour"] = G.first_ts.dt.hour + G.first_ts.dt.minute / 60; G["at_opener"] = G["first"] == G.opener; G["day_before"] = G.first_ts.dt.date < G.gdate
pd.set_option("display.width", 220)
for lab, m in (("Oct 20 - Nov 4 (game-day polling only)", G.gdate < dt.date(2026, 11, 5)), ("Nov 5 - Nov 19 (evening polls added)", (G.gdate >= dt.date(2026, 11, 5)) & (G.gdate < dt.date(2026, 11, 20))), ("Nov 20 on (overnight polls added)", G.gdate >= dt.date(2026, 11, 20))):
    x = G[m]
    if x.empty: continue
    print(f"\n== {lab}: {len(x)} games")
    print(f"   first seen: median {x.lead_h.median():.1f}h before tip | seen the day before {100 * x.day_before.mean():.0f}% | first line == stated opener {100 * x.at_opener.mean():.0f}% | mean |first - opener| {(x['first'] - x.opener).abs().mean():.2f} | mean |opener - close| {(x.opener - x.close).abs().mean():.2f} | mean |first - close| {(x['first'] - x.close).abs().mean():.2f}")
    print("   hour of day (ET) we first saw a total:", x.assign(h=x.hour.round().astype(int) % 24).groupby("h").size().to_dict())
    w = x[x.seen_empty_before]
    print(f"   games we watched BEFORE a total existed: {len(w)} | then first total == opener {100 * w.at_opener.mean():.0f}% | posting window we could resolve: median {w.post_window_min.median():.0f} min")
    if len(w): print("   posting time (ET hour) for those:", w.assign(h=w.hour.round().astype(int) % 24).groupby("h").size().to_dict())
x = G[G.gdate >= dt.date(2026, 11, 5)]
print(f"\n== how fast the total moves once we see it (Nov 5 on, {len(x)} games; polls in the first hour: median {x.polls_first_hour.median():.0f})")
print(f"   changed within 30 min {100 * (x.min_to_first_change <= 30).mean():.0f}% | within 1h {100 * (x.min_to_first_change <= 60).mean():.0f}% | within 3h {100 * (x.min_to_first_change <= 180).mean():.0f}% | never before tip {100 * x.min_to_first_change.isna().mean():.0f}%")
print(f"   mean |move| after 1h {x.mv1h.mean():.2f}, after 3h {x.mv3h.mean():.2f}, to the close {(x['first'] - x.close).abs().mean():.2f}")
a = x[x.at_opener]; b = x[~x.at_opener & x.opener.notna()]
print(f"   first look WAS the opener ({len(a)}): changed within 30 min {100 * (a.min_to_first_change <= 30).mean():.0f}%, within 1h {100 * (a.min_to_first_change <= 60).mean():.0f}%; mean move to close {(a['first'] - a.close).abs().mean():.2f}")
print(f"   first look was NOT the opener ({len(b)}): already {(b['first'] - b.opener).abs().mean():.2f} pts from it; {100 * ((b['first'] - b.opener).abs() >= 2).mean():.0f}% by 2+ pts; of the opener-to-close move, share already gone {100 * ((b['first'] - b.opener).abs().sum() / (b.opener - b.close).abs().sum()):.0f}%")
print("\nstated-opener oddities, Nov 5 on: |opener - first| >= 6:", x[(x['first'] - x.opener).abs() >= 6][["gdate", "name", "opener", "first", "close"]].to_string(index=False))
G.to_csv("data/d279_opener_timing.csv", index=False)
