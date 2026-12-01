"""D283: are the recent seasons' engine returns suspicious? (1) skill per season without compounding;
(2) the spread rule in the single-book seasons graded at second-source openers; (3) availability held equal."""
import numpy as np, pandas as pd
pd.set_option("display.width", 220)
E = pd.read_csv("data/d274_full_engine.csv"); print("ENGINE per season:"); print(E.assign(ret=(100 * E.ret).round(0), roi=(100 * E.roi).round(1), cover=(100 * E.cover).round(1), dd=(100 * E.dd).round(0)).to_string(index=False))
A = pd.read_csv("data/session_inputs/replay/d266_preds.csv", dtype={"game_id": str}).rename(columns={"v1": "pred"}); A["game_id"] = A.game_id.str.zfill(10)
U = pd.read_csv("data/odds_unified.csv.gz", dtype={"game_id": str}); U["game_id"] = U.game_id.astype(str).str.zfill(10)
S2 = pd.read_csv("data/d278_second_openers.csv"); A = A.merge(U[["game_id", "u_open", "feed_src"]], on="game_id", how="left").merge(S2[["game_date", "home", "away", "an_open_spread"]], on=["game_date", "home", "away"], how="left")
A["an_open_margin"] = -A.an_open_spread; A["tr_open_margin"] = np.where(A.feed_src == "tr_book1", A.u_open, np.nan)
print("\nSPREAD rule (corrected gap 2+), flat stakes, by season: at the frame opener, then the SAME bets graded at a second opener")
rows = []
for s, d in A.groupby("season"):
    b = d[(d.pred.abs() >= 2) & (d.res != 0)]; w = np.sign(b.pred) * b.res > 0; r = dict(season=s, bets=len(b), cover=100 * w.mean(), units=float(np.where(w, .909, -1).sum()), line_value=float((np.sign(b.pred) * b.move).mean()))
    for nm, col in (("AN", "an_open_margin"), ("TR", "tr_open_margin")):
        x = b[b[col].notna()]; rr = x.margin_actual - x[col]; x = x[rr != 0]; rr = rr[rr != 0]
        r[f"n_{nm}"] = len(x); r[f"cover_{nm}"] = 100 * (np.sign(x.pred) * rr > 0).mean() if len(x) else np.nan; r[f"frame_on_same_{nm}"] = 100 * (np.sign(x.pred) * x.res > 0).mean() if len(x) else np.nan
        r[f"gap_{nm}"] = float((x[col] - x.open_margin).abs().mean()) if len(x) else np.nan
    rows.append(r)
R = pd.DataFrame(rows); print(R.round(2).to_string(index=False))
for lab, m in (("2012-13..2022-23", R.season < "2023-24"), ("2023-24..2025-26", R.season >= "2023-24")):
    x = R[m]; print(f"{lab}: bets/season {x.bets.mean():.0f} | cover {np.average(x.cover, weights=x.bets):.1f}% | units/season {x.units.mean():+.1f}")
print("\nopener source and books at the open, by season (from odds_open):")
o = pd.read_csv("data/derived/odds_open.csv"); print(o[o.season >= "2020-21"].groupby("season").source.agg(lambda s: s.value_counts().index[0]).to_dict())
for s in ("2023-24", "2024-25", "2025-26"):
    m = pd.read_csv(f"data/raw/sbr_ext/nba_open_close_{s}.csv"); m = m[m.season_type == "regular-season"]; print(f"   {s}: books behind the opening spread, mean {m.espn_n_books_open.mean():.1f}; opener is a half-point number in {100 * ((m.open_spread * 2) % 2 == 1).mean():.0f}% of games; mean |open - close| {((m.open_spread - m.close_spread).abs()).mean():.2f}")
