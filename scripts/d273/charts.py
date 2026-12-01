"""Charts for the public strategies and engine pages. Static PNGs, light surface."""
import sys, numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from math import erf, sqrt
S, OUT = sys.argv[1], sys.argv[2]
SURF, INK, INK2, MUTED, GRID, AXIS = "#fcfcfb", "#0b0b0b", "#52514e", "#898781", "#e1e0d9", "#c3c2b7"
BLUE, ORANGE = "#2a78d6", "#eb6834"          # spread, totals: fixed by market on every chart
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "figure.facecolor": SURF, "axes.facecolor": SURF, "savefig.facecolor": SURF,
                     "axes.edgecolor": AXIS, "axes.labelcolor": INK2, "xtick.color": MUTED, "ytick.color": MUTED, "text.color": INK, "axes.titlesize": 11, "axes.titleweight": "bold"})
def style(ax, grid="y"):
    for s in ("top", "right", "left"): ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(AXIS); ax.grid(axis=grid, color=GRID, linewidth=1); ax.set_axisbelow(True); ax.tick_params(length=0)
def breakeven(ax, horiz=True, x=None):
    if horiz: ax.axhline(52.4, color=INK2, linewidth=1)
    else: ax.axvline(52.4, color=INK2, linewidth=1)
T = pd.read_csv("data/d266_totals_walkforward.csv.gz"); A = pd.read_csv(f"{S}/replay/d266_preds.csv").rename(columns={"v1": "pred"})
for d in (T, A):
    d["mon"] = pd.to_datetime(d.game_date).dt.month; d["bet"] = (d.pred.abs() >= 2) & (d.res != 0); d["won"] = (np.sign(d.pred) * d.res) > 0
Phi = lambda z: 0.5 * (1 + erf(z / sqrt(2)))
# 1. cover by gap, actual against what the model implies
fig, axes = plt.subplots(1, 2, figsize=(8.6, 3.6), sharey=True)
for ax, (name, d, sd, bands, col) in zip(axes, (("Spread rule", A, 12.6, ((2, 2.5), (2.5, 3), (3, 99)), BLUE), ("Totals rule", T, 18.0, ((2, 3), (3, 4), (4, 99)), ORANGE))):
    labs, act, imp, ns = [], [], [], []
    for lo, hi in bands:
        x = d[d.bet & (d.pred.abs() >= lo) & (d.pred.abs() < hi)]; labs.append(f"{lo}–{hi}" if hi < 99 else f"{lo}+"); act.append(100 * x.won.mean()); imp.append(100 * Phi(x.pred.abs().mean() / sd)); ns.append(len(x))
    xs = np.arange(len(labs)); ax.bar(xs, np.array(act) - 48, bottom=48, width=0.32, color=col, label="Actual cover rate")
    ax.scatter(xs, imp, marker="_", s=900, color=INK, linewidths=2, zorder=3, label="Implied by the model")
    for x_, a, m_ in zip(xs, act, imp): ax.text(x_, max(a, m_) + 0.7, f"{a:.1f}%", ha="center", va="bottom", color=INK, fontsize=10)
    breakeven(ax); ax.set_xticks(xs); ax.set_xticklabels([f"{l}\n{n:,} bets" for l, n in zip(labs, ns)]); ax.set_xlabel("Model's gap from the opening line, points"); ax.set_title(name, loc="left"); ax.set_ylim(48, 69); style(ax)
    ax.legend(frameon=False, loc="upper left", fontsize=9)
axes[0].set_ylabel("Bets won, %"); axes[0].text(0.5, 52.6, "break-even 52.4%", ha="center", va="bottom", color=INK2, fontsize=8)
fig.suptitle("Win rate by size of gap", x=0.01, ha="left", fontsize=12, fontweight="bold"); fig.tight_layout(rect=(0, 0, 1, 0.94)); fig.savefig(f"{OUT}/strategy_cover_by_gap.png", dpi=160); plt.close(fig)
# 2. cover by month
MON = [("Oct–Nov", (10, 11)), ("Dec", (12,)), ("Jan", (1,)), ("Feb", (2,)), ("Mar", (3,)), ("Apr", (4,))]
fig, ax = plt.subplots(figsize=(8.6, 3.8)); xs = np.arange(len(MON))
for name, d, col, dy in (("Spread rule", A, BLUE, 0), ("Totals rule", T, ORANGE, 0)):
    v = [100 * d[d.bet & d.mon.isin(ms)].won.mean() for _, ms in MON]
    ax.plot(xs, v, color=col, linewidth=2, marker="o", markersize=8, markeredgecolor=SURF, markeredgewidth=2, label=name, solid_capstyle="round")
    ax.text(xs[-1] + 0.12, v[-1], f"{name.split()[0]} {v[-1]:.1f}%", va="center", color=INK, fontsize=9); ax.text(xs[0] - 0.12, v[0], f"{v[0]:.1f}%", va="center", ha="right", color=INK, fontsize=9)
breakeven(ax); ax.text(6.05, 52.55, "break-even 52.4%", ha="right", va="bottom", color=INK2, fontsize=8)
ax.set_xticks(xs); ax.set_xticklabels([m for m, _ in MON]); ax.set_xlim(-0.75, 6.1); ax.set_ylim(47, 65); ax.set_ylabel("Bets won, %"); style(ax); ax.legend(frameon=False, loc="upper center", ncol=2, fontsize=9)
ax.set_title("Win rate by month", loc="left"); fig.tight_layout(); fig.savefig(f"{OUT}/strategy_cover_by_month.png", dpi=160); plt.close(fig)
# 3. totals: where the line was when the bet was placed
T["rc"] = T.total - T.close_total; mv = np.sign(T.pred) * T.move; big = (T.pred.abs() >= 2) & (T.rc != 0); w = (np.sign(T.pred) * T.rc) > 0
rows = [("Within 1 point of the opener", big & (mv.abs() < 1)), ("Moved 1+ points with the model", big & (mv >= 1)), ("Moved 1+ points against the model", big & (mv <= -1))]
fig, ax = plt.subplots(figsize=(8.6, 2.6)); ys = np.arange(len(rows))[::-1]
vals = [100 * w[m].mean() for _, m in rows]; ns = [int(m.sum()) for _, m in rows]
ax.barh(ys, np.array(vals) - 44, left=44, height=0.34, color=ORANGE)
for y, v, n in zip(ys, vals, ns): ax.text(v + 0.25, y, f"{v:.1f}%  ({n:,} bets)", va="center", color=INK, fontsize=10)
breakeven(ax, horiz=False); ax.text(52.5, 2.42, "break-even 52.4%", color=INK2, fontsize=8, va="bottom")
ax.set_yticks(ys); ax.set_yticklabels([r for r, _ in rows], color=INK2); ax.set_xlim(44, 62); ax.set_ylim(-0.5, 2.75); ax.set_xlabel("Bets won, %, priced at the closing line"); style(ax, grid="x")
ax.set_title("Totals win rate by line movement", loc="left"); fig.tight_layout(); fig.savefig(f"{OUT}/totals_line_moved.png", dpi=160); plt.close(fig)
# 4. engine: season return, every choice learned from earlier seasons (one panel, for the front page)
E = pd.read_csv("data/d274_full_engine.csv"); xs = np.arange(len(E)); labs = [s[2:] for s in E.season]; NEUT = "#6b6a66"
fig, ax = plt.subplots(figsize=(8.6, 4.2)); v = 100 * E.ret; ax.bar(xs, v, width=0.5, color=BLUE); ax.axhline(0, color=AXIS, linewidth=1, zorder=1)
med = float(np.median(v)); ax.axhline(med, color=INK2, linewidth=1, linestyle=(0, (4, 3)), zorder=1); ax.text(len(E) + 0.85, med + 8, f"median {med:+.0f}%", color=INK2, fontsize=9, va="bottom", ha="right")
for x_, val in zip(xs, v): ax.text(x_, val + 8 if val >= 0 else val - 8, (f"{val:+,.0f}%" if abs(val) >= 1 else f"{val:+.1f}%"), ha="center", va="bottom" if val >= 0 else "top", color=INK, fontsize=9, zorder=4, bbox=dict(facecolor=SURF, edgecolor="none", pad=1.0))
ax.set_xticks(xs); ax.set_xticklabels(labs, fontsize=9); ax.set_ylim(min(-45, v.min() * 1.9), v.max() * 1.14); ax.set_xlim(-0.6, len(E) + 0.9); ax.set_ylabel("Return on bankroll at quarter Kelly, %"); style(ax); ax.spines["bottom"].set_visible(False)
ax.set_title("Season return, totals and spreads", loc="left"); fig.tight_layout(); fig.savefig(f"{OUT}/engine_by_season.png", dpi=160); plt.close(fig)
# 4b. why recent seasons are larger: bets by type and return per unit staked (engine page only)
fig, axs = plt.subplots(2, 1, figsize=(8.6, 5.2), sharex=True, gridspec_kw=dict(hspace=0.4))
ax = axs[0]; ax.bar(xs, E.bets_totals, width=0.5, color=ORANGE, label="Totals bets"); ax.bar(xs, E.bets_spread, width=0.5, bottom=E.bets_totals + 4, color=BLUE, label="Spread bets")
for x_, a_, b_ in zip(xs, E.bets_totals, E.bets_spread): ax.text(x_, a_ + b_ + 16, f"{a_ + b_}", ha="center", va="bottom", color=INK, fontsize=9)
ax.set_ylim(0, (E.bets_totals + E.bets_spread).max() * 1.22); ax.set_title("Bets placed each season", loc="left", fontsize=10); ax.legend(frameon=False, loc="upper left", ncol=2, fontsize=9); style(ax)
ax = axs[1]; r = 100 * E.roi; ax.bar(xs, r, width=0.5, color=NEUT); ax.axhline(0, color=AXIS, linewidth=1, zorder=1)
for x_, val in zip(xs, r): ax.text(x_, val + 0.8 if val >= 0 else val - 0.8, f"{val:+.0f}%", ha="center", va="bottom" if val >= 0 else "top", color=INK, fontsize=9)
ax.set_ylim(min(-6, r.min() * 2.4), r.max() * 1.22); ax.set_title("Return per unit staked", loc="left", fontsize=10); style(ax); ax.spines["bottom"].set_visible(False)
ax.set_xticks(xs); ax.set_xticklabels(labs, fontsize=9); ax.set_xlim(-0.6, len(E) + 0.9)
fig.suptitle("Bets and return per unit, by season", x=0.012, ha="left", fontsize=12, fontweight="bold"); fig.subplots_adjust(top=0.87, left=0.07, right=0.985, bottom=0.07)
fig.savefig(f"{OUT}/engine_bets_and_roi.png", dpi=160); plt.close(fig)
# 4c. front page: return per unit staked each season, which stake sizing and compounding do not inflate
fig, ax = plt.subplots(figsize=(8.6, 4.0)); r = 100 * E.roi; ax.bar(xs, r, width=0.5, color=BLUE); ax.axhline(0, color=AXIS, linewidth=1, zorder=1)
medr = float(np.median(r)); ax.axhline(medr, color=INK2, linewidth=1, linestyle=(0, (4, 3)), zorder=1); ax.text(len(E) + 0.85, medr + 0.35, f"median {medr:+.1f}%", color=INK2, fontsize=9, va="bottom", ha="right")
for x_, val, n_ in zip(xs, r, E.bets): ax.text(x_, val + 0.45 if val >= 0 else val - 0.45, f"{val:+.1f}%", ha="center", va="bottom" if val >= 0 else "top", color=INK, fontsize=9, zorder=4, bbox=dict(facecolor=SURF, edgecolor="none", pad=1.0))
ax.set_xticks(xs); ax.set_xticklabels([f"{l}\n{n_} bets" for l, n_ in zip(labs, E.bets)], fontsize=8.5); ax.set_ylim(min(-3, r.min() * 2.4), r.max() * 1.2); ax.set_xlim(-0.6, len(E) + 0.9); ax.set_ylabel("Return per unit staked, %"); style(ax); ax.spines["bottom"].set_visible(False)
ax.set_title("Return per unit staked, totals and spreads", loc="left"); fig.tight_layout(); fig.savefig(f"{OUT}/engine_per_unit.png", dpi=160); plt.close(fig)
print("ok", [round(x, 1) for x in vals], round(med, 1))
