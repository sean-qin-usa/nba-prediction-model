"""D304: the headline result, defined as the rule the live day-before view runs.

RULE. Bet the side of the market-blind spread model when it is 5 or more points from the opening spread;
flat 1 unit at -110. The model's pieces carry walk-forward weights (each season weighted from earlier seasons)
and every game is priced on evening-before information. This is the frame behind the published corrected-gap
rule (`v1`, |v1| >= 2): the correction is 0.998 correlated with the blind gap, and its 826 bets are a subset
of this rule's 1,133.

WHY THIS ONE. It is graded three ways: at the opener, at the closing line (no line value at all), and with a
cap on how much line movement a bet may capture. A rule we would run has to survive the second and third,
because an opener is not always there to be bet. The totals rule is put through the same test for contrast.

    python3 scripts/d304/headline.py [charts_dir]
Reads data/session_inputs/replay/d266_preds.csv and data/d295/totals_walkforward_lagged.csv.gz."""
import sys, numpy as np, pandas as pd
PRICE, BE = 1.909, 52.4
sp = pd.read_csv("data/session_inputs/replay/d266_preds.csv", dtype={"game_id": str}); sp = sp[sp.season >= "2012-13"]
S = sp[sp.edge.abs() >= 5].assign(sg=lambda d: np.sign(d.edge), O=lambda d: d.open_margin, C=lambda d: d.close_margin, A=lambda d: d.margin_actual)
tt = pd.read_csv("data/d295/totals_walkforward_lagged.csv.gz"); tt = tt[tt.season >= "2012-13"]
T = tt[tt.pred.abs() >= 2].assign(sg=lambda d: np.sign(d.pred), O=lambda d: d.open_total, C=lambda d: d.close_total, A=lambda d: d.total)

def graded(d, how):
    """won (1/0/nan for a push) and units at flat stakes, for a fill rule: 'open', 'close', or a cap in points."""
    if how == "open": fill = d.O
    elif how == "close": fill = d.C
    else: fill = np.where(d.sg * (d.C - d.O) > how, d.C - d.sg * how, d.O)
    r = d.sg * (d.A - fill); won = np.where(r == 0, np.nan, (r > 0).astype(float))
    return pd.DataFrame(dict(season=d.season.values, won=won, units=np.where(r == 0, 0.0, np.where(r > 0, PRICE - 1, -1.0)), clv=(d.sg * (d.C - fill)).values))

def line(d, how, lab):
    g = graded(d, how); x = g.dropna(subset=["won"]); w, n = int(x.won.sum()), len(x); p = w / n
    by = x.groupby("season").won.mean(); un = g.groupby("season").units.sum(); se = np.sqrt(p * (1 - p) / n)
    return (f"  {lab:34s} {w}-{n - w}  {100 * p:5.1f}% (se {100 * se:.1f})  per unit {100 * g.units.sum() / n:+5.1f}%  units {g.units.sum():+7.1f}  "
            f"line value {g.clv.mean():+.2f}  seasons above break-even {(by > BE / 100).sum()}/{len(by)}  winning seasons {(un > 0).sum()}/{len(un)}  "
            f"2012-21 {100 * x[x.season < '2021-22'].won.mean():.1f}%  2021-26 {100 * x[x.season >= '2021-22'].won.mean():.1f}%")

out = []
for name, d in (("SPREAD RULE: market-blind model 5+ points from the opening spread", S), ("TOTALS RULE: model 2+ points from the opening total", T)):
    out.append(f"{name}  ({len(d) / d.season.nunique():.0f} bets a season)")
    out.append(line(d, "open", "at the opening line")); out.append(line(d, 2, "at most 2 points of line movement")); out.append(line(d, 1, "at most 1 point of line movement")); out.append(line(d, "close", "at the closing line")); out.append("")
go, gc = graded(S, "open"), graded(S, "close")
tab = pd.DataFrame(dict(bets=go.groupby("season").won.count(), cover=100 * go.groupby("season").won.mean(), units=go.groupby("season").units.sum(),
                        cover_close=100 * gc.groupby("season").won.mean(), units_close=gc.groupby("season").units.sum()))
tab["per_unit"] = 100 * tab.units / tab.bets
out.append("SPREAD RULE BY SEASON (flat 1 unit at -110)"); out.append(tab.round(1).to_string())
out.append(f"\nall seasons: units {tab.units.sum():+.1f} at the opener, {tab.units_close.sum():+.1f} at the close; median season {tab.units.median():+.1f} / {tab.units_close.median():+.1f}; "
           f"worst {tab.units.min():+.1f} ({tab.units.idxmin()}) / {tab.units_close.min():+.1f} ({tab.units_close.idxmin()})")
rng = np.random.default_rng(0); ag = go.groupby("season").agg(u=("units", "sum"), n=("won", "count")); pick = rng.integers(0, len(ag), (5000, len(ag)))
bs = 100 * ag.u.to_numpy()[pick].sum(1) / ag.n.to_numpy()[pick].sum(1)
out.append(f"per unit at the opener, 95% interval resampling whole seasons: {np.percentile(bs, 2.5):+.1f}% to {np.percentile(bs, 97.5):+.1f}%; share of resamples above zero {np.mean(np.array(bs) > 0):.3f}")
txt = "\n".join(out); print(txt); open("data/d304/headline.txt", "w").write(txt + "\n"); tab.round(3).to_csv("data/d304/spread_rule_by_season.csv")

if len(sys.argv) > 1:
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    SURF, INK, INK2, MUTED, GRID, AXIS, BLUE = "#fcfcfb", "#0b0b0b", "#52514e", "#898781", "#e1e0d9", "#c3c2b7", "#2a78d6"
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "figure.facecolor": SURF, "axes.facecolor": SURF, "savefig.facecolor": SURF, "axes.edgecolor": AXIS,
                         "axes.labelcolor": INK2, "xtick.color": MUTED, "ytick.color": MUTED, "text.color": INK, "axes.titlesize": 12, "axes.titleweight": "bold"})
    fig, ax = plt.subplots(figsize=(9.8, 4.4)); xs = np.arange(len(tab))
    bars = ax.bar(xs, tab.units, width=0.62, color=BLUE, label="Bet at the opening line", zorder=2)
    ticks = ax.scatter(xs, tab.units_close, marker="_", s=520, color=INK, linewidths=2.2, zorder=3, label="Same bets at the closing line")
    ax.axhline(0, color=INK2, linewidth=1, zorder=1)
    for s in ("top", "right", "left", "bottom"): ax.spines[s].set_visible(False)
    ax.grid(axis="y", color=GRID, linewidth=1); ax.set_axisbelow(True); ax.tick_params(length=0)
    ax.set_xticks(xs); ax.set_xticklabels([f"{s[2:]}\n{u:+.1f}\n{int(n)} bets" for s, u, n in zip(tab.index, tab.units, tab.bets)], fontsize=8)
    for lab, u in zip(ax.get_xticklabels(), tab.units): lab.set_color(INK2)
    ax.set_ylabel("Units won, flat 1-unit stakes"); ax.set_ylim(min(tab.units.min(), tab.units_close.min()) - 2, max(tab.units.max(), tab.units_close.max()) + 4)
    ax.legend(handles=[bars, ticks], frameon=False, loc="upper left", fontsize=9, ncol=2); ax.set_title("Spread rule by season", loc="left")
    fig.tight_layout(); fig.savefig(f"{sys.argv[1]}/spread_rule_by_season.png", dpi=160); plt.close(fig); print("chart written")
