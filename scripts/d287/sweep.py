"""D290: a sweep over ways of choosing the tuning seasons for the spread model's weights. A ROBUSTNESS MAP,
not a search: the question is how far the result moves across reasonable designs, so the best cell is never
selected. For each design every one of the 14 test seasons is scored out of sample.
  cutoff     the pool is the seasons before it (2014-15 .. 2023-24, and 'none' = all 19 seasons)
  fraction   share of the pool drawn at random as the tuning set (1/3, 1/2, 2/3; 1 = whole pool)
  weighting  how seasons are weighted in the fit: equal; recent seasons heavier (half-life 8, 4, 2 seasons);
             older seasons heavier (half-life 4)
Seasons outside the tuning set are scored with its weights; seasons inside it with weights from the rest of
the pool (leave-one-season-out when the whole pool is used). Seasons from the cutoff on are a forward holdout.
Writes data/d288/sweep.csv and sweep_*.png."""
import sys, itertools, multiprocessing as mp
_argv = sys.argv[:]; src2 = open("scripts/d287/tuning_charts.py").read(); exec(src2[:src2.index("S = {}")]); sys.argv = _argv
pos = {s: i for i, s in enumerate(seas_all)}; Kpos = K.season.map(pos).to_numpy(); Xall = np.column_stack([np.ones(len(K)), K[P].to_numpy(float)]); yall = K.margin_actual.to_numpy(float)
t2 = T[(T.pred.abs() >= 2) & (T.res != 0)]; UT = pd.Series(np.where(np.sign(t2.pred) * t2.res > 0, .909, -1.0), index=t2.season.to_numpy()).groupby(level=0).sum().reindex(TEST).fillna(0)
def wfit(mask, cut_i, hl):
    w = np.ones(mask.sum()) if hl is None else 0.5 ** (((cut_i - 1 - Kpos[mask]) if hl > 0 else (Kpos[mask])) / abs(hl))
    X = Xall[mask]; return np.linalg.lstsq(X * np.sqrt(w)[:, None], yall[mask] * np.sqrt(w), rcond=None)[0]
def run(job):
    cut, frac, hl, seed, do_engine = job; cut_i = pos[cut] if cut != "none" else len(seas_all); pool = seas_all[:cut_i]; rng = np.random.default_rng(1000 * seed + cut_i)
    m = np.full(len(K), np.nan); inpool = Kpos < cut_i
    if frac >= 1:
        for s in pool:
            m[Kpos == pos[s]] = Xall[Kpos == pos[s]] @ wfit(inpool & (Kpos != pos[s]), cut_i, hl)
        m[~inpool] = Xall[~inpool] @ wfit(inpool, cut_i, hl) if (~inpool).any() else m[~inpool]
    else:
        k = max(3, int(round(frac * len(pool)))); S_ = set(rng.choice(len(pool), size=min(k, len(pool) - 3), replace=False).tolist()); ins = np.isin(Kpos, list(S_)); rest = inpool & ~ins
        w1 = wfit(ins, cut_i, hl); m[~ins] = Xall[~ins] @ w1; m[ins] = Xall[ins] @ wfit(rest, cut_i, hl)
    pr = spread_preds(K, m); x = pr[(pr.pred.abs() >= 2) & (pr.res != 0)]; w = (np.sign(x.pred) * x.res > 0).to_numpy(); hold = (x.season >= cut).to_numpy() if cut != "none" else np.zeros(len(x), bool)
    us = pd.Series(np.where(w, .909, -1.0), index=x.season.to_numpy()).groupby(level=0).sum().reindex(TEST).fillna(0); flat = us + UT
    out = dict(cutoff=cut, fraction=frac, weighting={None: "equal", 8: "recent, half-life 8", 4: "recent, half-life 4", 2: "recent, half-life 2", -4: "older heavier"}[hl], seed=seed, bets=len(x), cover=100 * w.mean(), units=float(us.sum()),
               hold_bets=int(hold.sum()), hold_cover=100 * w[hold].mean() if hold.any() else np.nan, pre_cover=100 * w[~hold].mean() if (~hold).any() else np.nan, best_season_share=float(us.max() / us.sum()) if us.sum() > 0 else np.nan,
               flat_worst=float(flat.min()), flat_losing=int((flat < 0).sum()), flat_cv=float(flat.std(ddof=1) / flat.mean()))
    if do_engine:
        eng, _, _, _, _, roi = evaluate(pr); out.update(eng_median=float(eng.median()), eng_worst=float(eng.min()), eng_best=float(eng.max()), eng_losing=int((eng < 0).sum()), roi_min=float(roi.min()), roi_sd=float(roi.std(ddof=1)))
    return out
if __name__ == "__main__":
    cuts = [s for s in seas_all if "2014-15" <= s <= "2023-24"] + ["none"]; jobs = []
    for cut, frac, hl in itertools.product(cuts, (1 / 3, 1 / 2, 2 / 3, 1.0), (None, 8, 4, 2, -4)):
        for seed in range(1 if frac >= 1 else 8): jobs.append((cut, frac, hl, seed, seed < 2))
    print("tunings to run:", len(jobs), flush=True)
    with mp.Pool(6) as pool_: res = pool_.map(run, jobs, chunksize=8)
    R = pd.DataFrame(res); R.to_csv("data/d288/sweep.csv", index=False); pd.set_option("display.width", 220)
    q = lambda s: f"{s.mean():.1f} [{s.min():.1f} to {s.max():.1f}; middle 90% {s.quantile(.05):.1f} to {s.quantile(.95):.1f}]"
    print(f"\nALL {len(R)} TUNINGS, spread rule gap 2+, 14 seasons out of sample: cover {q(R.cover)} | units {q(R.units)} | bets {R.bets.mean():.0f}")
    print(f"   share above the 52.4% break-even: {100 * (R.cover > 52.38).mean():.0f}% | above 55%: {100 * (R.cover > 55).mean():.0f}% | above 57%: {100 * (R.cover > 57).mean():.0f}%")
    print(f"   forward holdout cover (seasons from the cutoff on): {q(R.hold_cover.dropna())}"); print(f"   largest single season's share of the spread profit: {q(100 * R.best_season_share.dropna())}")
    E = R.dropna(subset=["eng_median"]); print(f"ENGINE ({len(E)} tunings): median season {q(E.eng_median)} | worst season {q(E.eng_worst)} | best {q(E.eng_best)} | tunings with a losing season {100 * (E.eng_losing > 0).mean():.0f}% | lowest per-unit return in any season {q(E.roi_min)}")
    print(f"FLAT, both rules: worst season {q(R.flat_worst)} units | losing seasons: {R.flat_losing.value_counts().sort_index().to_dict()}")
    for dim in ("cutoff", "fraction", "weighting"):
        print(f"\nby {dim}:"); print(R.groupby(dim, sort=False).agg(tunings=("cover", "size"), cover=("cover", "mean"), cover_lo=("cover", "min"), cover_hi=("cover", "max"), holdout_cover=("hold_cover", "mean"), holdout_bets=("hold_bets", "mean"), units=("units", "mean"), eng_median=("eng_median", "mean"), eng_worst=("eng_worst", "mean"), flat_worst=("flat_worst", "mean")).round(1).to_string())
    for name, col, fmt in (("cover", "cover", "{:.1f}"), ("holdout", "hold_cover", "{:.1f}")):
        M = R.pivot_table(index="weighting", columns="cutoff", values=col, aggfunc="mean", sort=False); fig, ax = plt.subplots(figsize=(10.5, 3.3)); im = ax.imshow(M.to_numpy(), cmap="Blues", vmin=52.4, vmax=59, aspect="auto")
        for i in range(M.shape[0]):
            for j in range(M.shape[1]):
                v = M.iat[i, j]
                if v == v: ax.text(j, i, fmt.format(v), ha="center", va="center", fontsize=8.5, color="white" if v > 56.6 else "#0b0b0b")
        ax.set_xticks(range(M.shape[1])); ax.set_xticklabels([c if c == "none" else c[2:] for c in M.columns], fontsize=8.5); ax.set_yticks(range(M.shape[0])); ax.set_yticklabels(M.index, fontsize=8.5); ax.set_xlabel("Tuning seasons drawn from before this season", fontsize=9)
        for sp in ax.spines.values(): sp.set_visible(False)
        ax.tick_params(length=0); ax.set_title({"cover": "Spread rule cover %, all 14 seasons out of sample, by cutoff and season weighting (break-even 52.4)", "holdout": "Spread rule cover % on the forward holdout only (seasons from the cutoff on)"}[name], loc="left", fontsize=10, fontweight="bold"); fig.tight_layout(); fig.savefig(f"data/d288/sweep_{name}.png", dpi=150); plt.close(fig)
    fig, ax = plt.subplots(figsize=(8.6, 3.2)); ax.hist(R.cover, bins=np.arange(52, 60.01, 0.25), color="#2a78d6"); ax.axvline(52.38, color="#52514e", linewidth=1); ax.text(52.45, ax.get_ylim()[1] * 0.92, "break-even 52.4%", fontsize=8.5, color="#52514e"); ax.axvline(58.0, color="#eb6834", linewidth=1.5); ax.text(58.05, ax.get_ylim()[1] * 0.92, "as designed 58.0%", fontsize=8.5, color="#eb6834")
    for sp in ("top", "right", "left"): ax.spines[sp].set_visible(False)
    ax.tick_params(length=0); ax.set_xlabel("Spread rule cover %, 14 seasons out of sample"); ax.set_ylabel("Tunings"); ax.set_title(f"{len(R):,} ways of choosing the tuning seasons", loc="left", fontsize=10, fontweight="bold"); fig.tight_layout(); fig.savefig("data/d288/sweep_hist.png", dpi=150); plt.close(fig)
    print("\nwrote data/d288/sweep.csv, sweep_cover.png, sweep_holdout.png, sweep_hist.png")
