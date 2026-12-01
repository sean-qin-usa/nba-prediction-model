"""D289: tune the spread model's weights on RANDOM seasons drawn from before a cutoff, score everything out of
sample. Pool = seasons before the cutoff. The pool is split at random into two halves; each half is scored with
weights fitted on the other, and every season from the cutoff on is scored with weights fitted on the whole
pool, so those seasons are a forward holdout no tuning has seen. The tanking term is on in every season.
usage: python3 scripts/d287/random_pre.py [cutoff season, default 2023-24] [seed, default 2023]"""
import sys
_argv = sys.argv[:]; src2 = open("scripts/d287/tuning_charts.py").read(); exec(src2[:src2.index("S = {}")]); sys.argv = _argv
CUT = sys.argv[1] if len(sys.argv) > 1 else "2023-24"; SEED = int(sys.argv[2]) if len(sys.argv) > 2 else 2023
pool = [s for s in seas_all if s < CUT]; hold = [s for s in seas_all if s >= CUT]; w_all = weights(K[K.season.isin(pool)])
def one(seed):
    perm = np.random.default_rng(seed).permutation(pool); A = set(perm[: len(pool) // 2]); ina = K.season.isin(A).to_numpy(); inb = K.season.isin(pool).to_numpy() & ~ina; inh = K.season.isin(hold).to_numpy()
    m = np.full(len(K), np.nan); m[inb] = apply(weights(K[ina]), K[inb]); m[ina] = apply(weights(K[inb]), K[ina]); m[inh] = apply(w_all, K[inh]); return sorted(A), spread_preds(K, m)
A, preds = one(SEED); eng, flat, us, cov, n, roi = evaluate(preds)
print(f"cutoff {CUT}: pool of {len(pool)} seasons ({pool[0]}..{pool[-1]}), holdout {hold}\nseed {SEED}: half A = {[s[2:] for s in A]}")
print("weights fitted on the whole pool [const, four factors, composition, schedule, tanking, other]:", np.round(w_all, 2).tolist())
x = preds[(preds.pred.abs() >= 2) & (preds.res != 0)].copy(); x["w"] = np.sign(x.pred) * x.res > 0; x["h"] = x.season.isin(hold)
for lab, d in (("seasons before the cutoff (cross-fitted)", x[~x.h]), ("holdout seasons", x[x.h]), ("all 14", x)):
    p = d.w.mean(); print(f"   spread rule, {lab}: {int(d.w.sum())}-{int((~d.w).sum())} {100 * p:.1f}% +- {100 * np.sqrt(p * (1 - p) / len(d)):.1f}, {np.where(d.w, .909, -1).sum():+.1f} units, line value {(np.sign(d.pred) * d.move).mean():+.2f}")
print("   by season cover:", " ".join(f"{s[2:]}:{100 * v.w.mean():.0f}%({len(v)})" for s, v in x.groupby("season")))
print("engine %:", " ".join(f"{s[2:]}:{v:+.0f}" for s, v in eng.items()), f"| median {eng.median():+.0f} worst {eng.min():+.0f} best {eng.max():+.0f} losing {int((eng < 0).sum())}/11")
print("flat units, both rules:", " ".join(f"{s[2:]}:{v:+.0f}" for s, v in flat.items()), f"| median {flat.median():+.0f} worst {flat.min():+.0f} best {flat.max():+.0f} losing {int((flat < 0).sum())}/14")
print("return per unit staked, engine %:", " ".join(f"{s[2:]}:{v:+.0f}" for s, v in roi.items()))
runs = [evaluate(one(k)[1]) for k in range(60)] if "--fast" not in sys.argv else [(eng, flat, us, cov, n, roi)]
c = np.array([r[3] for r in runs]); em = np.array([r[0].median() for r in runs]); ew = np.array([r[0].min() for r in runs]); el = np.array([(r[0] < 0).sum() for r in runs]); fw = np.array([r[1].min() for r in runs])
print(f"\nhow typical is that draw? 60 other random splits: spread cover {c.mean():.1f}% [{np.percentile(c, 5):.1f}, {np.percentile(c, 95):.1f}] (this draw {cov:.1f}) | engine median {np.median(em):+.0f}% [{np.percentile(em, 5):+.0f}, {np.percentile(em, 95):+.0f}] (this {eng.median():+.0f}) | engine worst season {np.median(ew):+.0f}% [{np.percentile(ew, 5):+.0f}, {np.percentile(ew, 95):+.0f}] (this {eng.min():+.0f}) | splits with a losing engine season {int((el > 0).sum())}/60")
if "--chart" in sys.argv:
    SURF, INK, INK2, MUTED, GRID, AXIS, BLUE = "#fcfcfb", "#0b0b0b", "#52514e", "#898781", "#e1e0d9", "#c3c2b7", "#2a78d6"
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "figure.facecolor": SURF, "axes.facecolor": SURF, "savefig.facecolor": SURF, "axes.edgecolor": AXIS, "axes.labelcolor": INK2, "xtick.color": MUTED, "ytick.color": MUTED, "text.color": INK})
    def panel(ax, v, title, fmt, pad):
        xs = np.arange(len(v)); ax.bar(xs, v.to_numpy(), width=0.55, color=BLUE, zorder=2); ax.axhline(0, color=AXIS, linewidth=1, zorder=1)
        for x_, val in zip(xs, v.to_numpy()): ax.text(x_, val + pad if val >= 0 else val - pad, fmt(val), ha="center", va="bottom" if val >= 0 else "top", fontsize=8.5, color=INK, zorder=3)
        for sp in ("top", "right", "left", "bottom"): ax.spines[sp].set_visible(False)
        ax.grid(axis="y", color=GRID, linewidth=1); ax.set_axisbelow(True); ax.tick_params(length=0); ax.set_xticks(xs); ax.set_xticklabels([s[2:] for s in v.index], fontsize=8.5); ax.set_title(title, loc="left", fontsize=9.5, fontweight="bold", linespacing=1.35)
    fig, axs = plt.subplots(3, 1, figsize=(8.8, 9.2)); hs = {s[2:] for s in hold}
    def shade(ax, idx):
        k = [i for i, s in enumerate(idx) if s >= CUT]
        if k: ax.axvspan(k[0] - 0.5, k[-1] + 0.5, color="#f1efe6", zorder=0); ax.annotate("holdout: never used to tune", xy=((k[0] + k[-1]) / 2, 1.02), xycoords=("data", "axes fraction"), fontsize=8, color=INK2, va="bottom", ha="center")
    v = eng; panel(axs[0], v, f"Engine at quarter Kelly, season return on bankroll, %\nmedian {v.median():+.0f}, worst {v.min():+.0f}, best {v.max():+.0f}, losing seasons {int((v < 0).sum())} of {len(v)}", lambda q: f"{q:+.0f}%", 8); axs[0].set_ylim(min(-40, v.min() * 1.5), v.max() * 1.18); shade(axs[0], list(v.index))
    v = flat; panel(axs[1], v, f"Both rules at flat stakes, units won per season (1 unit per bet)\nmedian {v.median():+.0f}, worst {v.min():+.0f}, best {v.max():+.0f}, losing seasons {int((v < 0).sum())} of {len(v)}", lambda q: f"{q:+.0f}", 1.2); axs[1].set_ylim(v.min() * 1.6, v.max() * 1.22); shade(axs[1], list(v.index))
    v = roi; panel(axs[2], v, "Engine, return per unit staked, % (no compounding)\n ", lambda q: f"{q:+.0f}%", 0.6); axs[2].set_ylim(min(-6, v.min() * 2), v.max() * 1.25); shade(axs[2], list(v.index))
    fig.suptitle(f"Spread model tuned on random seasons before {CUT}, scored out of sample", x=0.012, ha="left", fontsize=12, fontweight="bold"); fig.tight_layout(rect=(0, 0, 1, 0.97)); fig.savefig(f"data/d288/random_before_{CUT}.png", dpi=150); plt.close(fig); print("wrote", f"data/d288/random_before_{CUT}.png")
