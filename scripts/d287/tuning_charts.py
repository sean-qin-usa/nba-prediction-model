"""D288: the engine's season returns under different TUNINGS of the spread model, for Sean to compare.
Schemes re-weight the model's five pieces (regression of the final margin on them) using only the stated
seasons; the tanking term is switched on in every season for all but the first. Totals bets are identical in
every scheme. Writes data/d288/*.png and data/d288/summary.csv. Run from the repo root."""
import sys, os, glob, numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
src = open("scripts/d273/full_engine.py").read(); pre = src[:src.index('print(f"candidates')]; sys.argv = ["x", "data/session_inputs"]; exec(pre)     # T, prep, fit, ENG, b
def comps(tag):
    c = pd.concat([pd.read_csv(f, dtype={"game_id": str}) for f in sorted(glob.glob(f"data/d281/{tag}_[0-9]_comp.csv"))]); c["game_id"] = c.game_id.str.zfill(10)
    c["m_other"] = c.m_total - (c.m_ff + c.m_comp + c.m_sched + c.m_tank); return c[["game_id", "m_ff", "m_comp", "m_sched", "m_tank", "m_other", "m_total"]]
g0 = pd.read_csv("data/session_inputs/replay/d266_frame.csv", dtype={"game_id": str}); g0["game_id"] = g0.game_id.str.zfill(10)
g0 = g0[["season", "game_id", "game_date", "open_margin", "close_margin", "margin_actual", "rest_diff", "abs_open", "res", "move"]]
H = g0.merge(comps("hybrid"), on="game_id"); K = g0.merge(comps(os.environ.get("TANK_TAG", "tankall")), on="game_id"); seas_all = sorted(K.season.unique()); TEST = [s for s in seas_all if s >= "2012-13"]; P = ["m_ff", "m_comp", "m_sched", "m_tank", "m_other"]
def weights(tr):
    X = np.column_stack([np.ones(len(tr)), tr[P].to_numpy(float)]); return np.linalg.lstsq(X, tr.margin_actual.to_numpy(float), rcond=None)[0]
def apply(w, te): return w[0] + te[P].to_numpy(float) @ w[1:]
def spread_preds(g, m):
    d = g.assign(m=m); d["edge"] = d.m - d.open_margin; out = []
    for s in TEST:
        tr = d[d.season < s]; te = d[d.season == s]; X = tr[["edge", "rest_diff", "abs_open"]].to_numpy(float); bb = np.linalg.solve(X.T @ X + 3000 * np.eye(3), X.T @ tr.res.to_numpy(float)); out.append(te.assign(pred=te[["edge", "rest_diff", "abs_open"]].to_numpy(float) @ bb))
    return pd.concat(out)
F = ENG["+all"]
def evaluate(A_s):
    Bx = pd.concat([prep(T, "totals"), prep(A_s, "spread")], ignore_index=True); Bx["gap_t"] = Bx.gap * Bx.tot; Bx["gap_s"] = Bx.gap * (1 - Bx.tot)
    for k in ("m_early", "m_feb", "m_mar", "m_apr"): Bx[k + "_t"] = Bx[k] * Bx.tot; Bx[k + "_s"] = Bx[k] * (1 - Bx.tot)
    ss = sorted(Bx.season.unique()); eng = {}; roi = {}
    for i, s in enumerate(ss):
        if i < 3: continue
        tr = Bx[Bx.season.isin(ss[:i])]; te = Bx[Bx.season == s].copy(); pf, _ = fit(tr[F].to_numpy(float), tr.won.to_numpy()); te["p"] = pf(te[F].to_numpy(float)); te["f"] = np.maximum((te.p * b - (1 - te.p)) / b, 0) * 0.25
        d = te[te.f > 0]; bank = 1.0; st = pr = 0.0
        for _, day in d.groupby("game_date"):
            f = day.f.to_numpy(); f = f * min(1.0, 0.25 / f.sum()); r = np.where(day.won > 0, b, -1.0); st += bank * f.sum(); pr += bank * (f * r).sum(); bank *= 1 + (f * r).sum()
        eng[s] = 100 * (bank - 1); roi[s] = 100 * pr / st if st else np.nan
    x = A_s[(A_s.pred.abs() >= 2) & (A_s.res != 0)]; t = T[(T.pred.abs() >= 2) & (T.res != 0)]
    us = pd.Series(np.where(np.sign(x.pred) * x.res > 0, .909, -1.0), index=x.season.to_numpy()).groupby(level=0).sum().reindex(TEST).fillna(0); ut = pd.Series(np.where(np.sign(t.pred) * t.res > 0, .909, -1.0), index=t.season.to_numpy()).groupby(level=0).sum().reindex(TEST).fillna(0)
    cov = 100 * (np.sign(x.pred) * x.res > 0).mean()
    return pd.Series(eng), us + ut, us, cov, len(x), pd.Series(roi)
S = {}
S["As designed (built on 2021-26)"] = evaluate(spread_preds(H, H.m_total.to_numpy()))
S["As designed, tanking term in every season"] = evaluate(spread_preds(K, K.m_total.to_numpy()))
m = np.full(len(K), np.nan)
for s in TEST: m[(K.season == s).to_numpy()] = apply(weights(K[K.season < s]), K[K.season == s])
S["Tuned on earlier seasons only"] = evaluate(spread_preds(K, np.where(np.isnan(m), K.m_total, m)))
pre22 = K[K.season < "2021-22"]; m = np.full(len(K), np.nan)
for s in TEST: m[(K.season == s).to_numpy()] = apply(weights(pre22[pre22.season != s]), K[K.season == s])
S["Tuned on seasons before 2021-22"] = evaluate(spread_preds(K, np.where(np.isnan(m), K.m_total, m)))
rng = np.random.default_rng(0); runs = []
for k in range(25):
    perm = rng.permutation(seas_all); Aset = set(perm[: len(seas_all) // 2]); ina = K.season.isin(Aset).to_numpy(); m = np.full(len(K), np.nan); m[~ina] = apply(weights(K[ina]), K[~ina]); m[ina] = apply(weights(K[~ina]), K[ina]); runs.append(evaluate(spread_preds(K, m)))
S["Tuned on random seasons (median of 25 splits)"] = (pd.concat([r[0] for r in runs], axis=1).median(1), pd.concat([r[1] for r in runs], axis=1).median(1), pd.concat([r[2] for r in runs], axis=1).median(1), float(np.mean([r[3] for r in runs])), float(np.mean([r[4] for r in runs])), pd.concat([r[5] for r in runs], axis=1).median(1))
rows = []
for name, (eng, flat, us, cov, n, roi) in S.items():
    rows.append(dict(scheme=name, spread_cover=cov, spread_bets=n, eng_median=eng.median(), eng_worst=eng.min(), eng_best=eng.max(), eng_losing=int((eng < 0).sum()), eng_best_over_median=eng.max() / eng.median(), flat_mean=flat.mean(), flat_worst=flat.min(), flat_best=flat.max(), flat_losing=int((flat < 0).sum()),
                     flat_mean_over_sd=flat.mean() / flat.std(ddof=1), roi_min=roi.min(), roi_max=roi.max()))
R = pd.DataFrame(rows); pd.set_option("display.width", 250); print(R.round(1).to_string(index=False)); R.to_csv("data/d288/summary.csv", index=False)
for name, (eng, flat, us, cov, n, roi) in S.items(): print(f"\n{name}\n  engine %: " + " ".join(f"{s[2:]}:{v:+.0f}" for s, v in eng.items()) + "\n  flat units (both rules): " + " ".join(f"{s[2:]}:{v:+.0f}" for s, v in flat.items()) + "\n  spread-rule units: " + " ".join(f"{s[2:]}:{v:+.0f}" for s, v in us.items()))
SURF, INK, INK2, MUTED, GRID, AXIS, BLUE, ORANGE = "#fcfcfb", "#0b0b0b", "#52514e", "#898781", "#e1e0d9", "#c3c2b7", "#2a78d6", "#eb6834"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "figure.facecolor": SURF, "axes.facecolor": SURF, "savefig.facecolor": SURF, "axes.edgecolor": AXIS, "axes.labelcolor": INK2, "xtick.color": MUTED, "ytick.color": MUTED, "text.color": INK})
def panel(ax, v, title, fmt, pad):
    xs = np.arange(len(v)); ax.bar(xs, v.to_numpy(), width=0.55, color=BLUE); ax.axhline(0, color=AXIS, linewidth=1)
    for x_, val in zip(xs, v.to_numpy()): ax.text(x_, val + pad if val >= 0 else val - pad, fmt(val), ha="center", va="bottom" if val >= 0 else "top", fontsize=8, color=INK)
    for sp in ("top", "right", "left", "bottom"): ax.spines[sp].set_visible(False)
    ax.grid(axis="y", color=GRID, linewidth=1); ax.set_axisbelow(True); ax.tick_params(length=0); ax.set_xticks(xs); ax.set_xticklabels([s[2:] for s in v.index], fontsize=8); ax.set_title(title, loc="left", fontsize=9.5, fontweight="bold", linespacing=1.35)
for key, idx, ylab, fmt, pad, fname, sup in (("eng", 0, "Season return on bankroll, %", lambda x: f"{x:+.0f}%", 8, "engine_by_tuning.png", "Engine at quarter Kelly, by how the spread model was tuned (same scale in every panel)"),
                                           ("flat", 1, "Units won, 1 unit per bet", lambda x: f"{x:+.0f}", 1.2, "flat_by_tuning.png", "Both rules at flat stakes, units won per season, by how the spread model was tuned")):
    fig, axs = plt.subplots(len(S), 1, figsize=(8.8, 2.6 * len(S)), sharey=True); lo = min(v[idx].min() for v in S.values()); hi = max(v[idx].max() for v in S.values())
    for ax, (name, val) in zip(axs, S.items()):
        v = val[idx]; st = f"median {v.median():+.0f}, worst {v.min():+.0f}, best {v.max():+.0f}, losing seasons {int((v < 0).sum())} of {len(v)}"; panel(ax, v, f"{name}\n{st}", fmt, pad); ax.set_ylim(lo - 0.12 * (hi - lo), hi + 0.14 * (hi - lo))
    fig.suptitle(sup, x=0.012, ha="left", fontsize=12, fontweight="bold"); fig.supylabel(ylab, fontsize=9, color=INK2); fig.tight_layout(rect=(0.015, 0, 1, 0.975)); fig.savefig(f"data/d288/{fname}", dpi=150); plt.close(fig)
print("\nwrote data/d288/engine_by_tuning.png, flat_by_tuning.png, summary.csv")
