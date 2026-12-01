#!/usr/bin/env python3
"""D299 - equity charts for the rewritten backtest pages, from the reruns on today's frames.
usage: charts.py <public charts dir>.  Flat 1 unit per bet, k=9 raw tier, 2019-26."""
import json, sys, datetime as dt
from pathlib import Path
import numpy as np
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
ROOT = Path(__file__).resolve().parents[2]; OUT = Path(sys.argv[1])
SURF, INK, INK2, MUTED, GRID, AXIS = "#fcfcfb", "#0b0b0b", "#52514e", "#898781", "#e1e0d9", "#c3c2b7"
BLUE, GREY, RED = "#2a78d6", "#7d7c77", "#c2402c"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "figure.facecolor": SURF, "axes.facecolor": SURF, "savefig.facecolor": SURF,
                     "axes.edgecolor": AXIS, "axes.labelcolor": INK2, "xtick.color": MUTED, "ytick.color": MUTED, "text.color": INK, "axes.titlesize": 11, "axes.titleweight": "bold"})
def style(ax):
    for s in ("top", "right", "left"): ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(AXIS); ax.grid(axis="y", color=GRID, linewidth=1); ax.set_axisbelow(True); ax.tick_params(length=0)
TIER, FROM = "k=9 raw", "2019-20"
def load(tag):
    pb = json.load(open(ROOT / "data" / f"wf_perbet_{tag}.json"))[TIER]
    return sorted((b for b in pb if b["season"] >= FROM and b["keep"]), key=lambda b: (b["date"], b["gid"]))
def seq(tag, title, name):
    bets = load(tag); ev = np.array([b["ev"] for b in bets]); cum = np.cumsum(ev); n = len(ev)
    fig, ax = plt.subplots(figsize=(10.4, 3.9)); ax.axhline(0, color=INK2, linewidth=1); ax.plot(np.arange(1, n + 1), cum, color=BLUE, linewidth=2)
    seen = {}
    for i, b in enumerate(bets): seen.setdefault(b["season"], i)
    lo, hi = min(cum.min(), 0), cum.max(); ax.set_ylim(lo - 0.14 * (hi - lo), hi + 0.12 * (hi - lo))
    for s, i in seen.items():
        if i: ax.axvline(i + 0.5, color=AXIS, linewidth=1, linestyle=(0, (4, 3)))
        ax.text(i + 0.012 * n, lo - 0.10 * (hi - lo), s[2:], color=MUTED, fontsize=8.5, ha="left", va="bottom")
    dd = cum - np.maximum.accumulate(np.maximum(cum, 0)); j = int(np.argmin(dd))
    ax.plot([j + 1], [cum[j]], marker="v", ms=6, color=RED); ax.annotate(f"largest drawdown {dd.min():.1f}u", xy=(j + 1, cum[j]), xytext=(8, -14), textcoords="offset points", color=RED, fontsize=8.5)
    ax.annotate(f"{cum[-1]:+.1f}u", xy=(n, cum[-1]), xytext=(-4, 7), textcoords="offset points", ha="right", color=BLUE, fontsize=10, fontweight="bold")
    ax.set_xlim(0, n * 1.02); ax.set_xlabel(f"Bets in date order ({n} bets)"); ax.set_ylabel("Cumulative units"); ax.set_title(title, loc="left"); style(ax)
    fig.tight_layout(); fig.savefig(OUT / name, dpi=160); plt.close(fig); print(name, n, f"{cum[-1]:+.2f}u", f"dd {dd.min():.2f}u")
seq("BNOW", "Market-blind arm, 2019-26", "sim_report_equity.png")
seq("ANOW", "Corrected-line arm, 2019-26", "sim_report_equity_offset.png")
# both arms on one date axis
fig, ax = plt.subplots(figsize=(10.4, 3.9)); ax.axhline(0, color=INK2, linewidth=1)
for tag, col, lab, ls in (("BNOW", GREY, "Market-blind", (0, (5, 2))), ("ANOW", BLUE, "Corrected line", "-")):
    bets = load(tag); x = [dt.date.fromisoformat(b["date"]) for b in bets]; cum = np.cumsum([b["ev"] for b in bets])
    ax.step(x, cum, where="post", color=col, linewidth=2, linestyle=ls)
    ax.annotate(f"{lab} {cum[-1]:+.1f}u", xy=(x[-1], cum[-1]), xytext=(6, 6 if tag == "ANOW" else -12), textcoords="offset points", color=col, fontsize=9, fontweight="bold")
ax.set_xlim(dt.date(2019, 9, 1), dt.date(2027, 6, 1)); ax.set_ylabel("Cumulative units"); ax.set_title("Both arms, 2019-26, flat one unit a bet", loc="left"); style(ax)
fig.tight_layout(); fig.savefig(OUT / "review_equity.png", dpi=160); plt.close(fig); print("review_equity.png")
