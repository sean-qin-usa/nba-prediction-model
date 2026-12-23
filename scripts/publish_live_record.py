#!/usr/bin/env python3
"""Refresh the live paper-view record on the public pages from the database.

Rewrites two places in ../nba-prediction-model and nothing else:
  docs/SEASON_2026_27.md   the section "## Live paper views, from November 16"
  README.md                the figures in the "Paper results" section (its prose is left alone)
Commit and push are left to the caller. Read-only on the database.   usage: scripts/publish_live_record.py
"""
import re, sys, time, datetime as dt
from pathlib import Path
import duckdb
ROOT = Path(__file__).resolve().parent.parent; PUB = ROOT.parent / "nba-prediction-model"
NICK = dict(ATL="Hawks", BOS="Celtics", BKN="Nets", CHA="Hornets", CHI="Bulls", CLE="Cavaliers", DAL="Mavericks", DEN="Nuggets", DET="Pistons", GSW="Warriors", HOU="Rockets", IND="Pacers", LAC="Clippers",
            LAL="Lakers", MEM="Grizzlies", MIA="Heat", MIL="Bucks", MIN="Timberwolves", NOP="Pelicans", NYK="Knicks", OKC="Thunder", ORL="Magic", PHI="76ers", PHX="Suns", POR="Trail Blazers", SAC="Kings",
            SAS="Spurs", TOR="Raptors", UTA="Jazz", WAS="Wizards")
for _ in range(12):
    try: c = duckdb.connect(str(ROOT / "data" / "nba.duckdb"), read_only=True); break
    except Exception: time.sleep(10)
else: sys.exit("database locked")
q = lambda s: c.execute(s).fetchall()
md = lambda d: f"{d.month}-{d.day:02d}"
sg = lambda x, n=2: f"{x:+.{n}f}".replace("+-", "-")
def rec(rows): w = sum(1 for r in rows if r == 1); return f"{w}-{sum(1 for r in rows if r == 0)}"
def cells(w, n, units, clv):                      # Record | Win rate | Units | Units per bet | vs close
    return f"{w}-{n - w} | {100 * w / n:.1f}% | {sg(units)} | {sg(units / n)} | {clv}" if n else "0-0 | n/a | +0.00 | n/a | n/a"
def vs_close(x): return f"{abs(x):.1f} points {'ahead of' if x >= 0 else 'behind'} the close on average"
games, last = q("select count(*), max(game_date) from nba_games where game_id like '00226%' and is_home and wl is not null")[0]
# ---- totals
T = q("""select game_date, away, home, side, line, total_actual, outcome, pnl_units, close_line, clv_pts from totals_paper where bucket='T2' order by game_date, home""")
tdone = [r for r in T if r[6] is not None]; tpend = [r for r in T if r[6] is None and r[5] is None]
t_units = sum(r[7] or 0 for r in tdone); t_clv = [r[9] for r in tdone if r[9] is not None]; t_clv = sum(t_clv) / len(t_clv) if t_clv else 0.0
n_all, n_diff, mean_diff = q("select count(*), sum(((abs(pred)>=2) <> (abs(pred_refit)>=2))::int), avg(abs(pred-pred_refit)) from totals_paper where lead_hours>=12 and pred_refit is not null")[0]
trow = lambda r: f"| {md(r[0])} | {r[1]} at {r[2]} | {r[3].capitalize()} {r[4]:g} | {r[5]} | {'Won' if r[6] == 1 else 'Lost'} | {sg(r[7])} | {r[8]:g} |"
# ---- spread
S = q("""select game_date, away, home, side, taken_margin, margin_actual, outcome, pnl_units, m_close, clv_pts, book, coalesce(arm, 'design') from early_paper where bucket='E5' order by game_date, home""")
def line(side, home, away, m): team, v = (home, -m) if side == "home" else (away, m); return f"{NICK.get(team, team)} {'+' if v > 0 else ''}{v:.1f}"
def num(side, m): v = -m if side == "home" else m; return f"{'+' if v > 0 else ''}{v:.1f}"
def final(home, away, m): return f"{NICK.get(home, home)} by {m}" if m > 0 else f"{NICK.get(away, away)} by {-m}"
sdone = [r for r in S if r[6] is not None]; spend = [r for r in S if r[6] is None and r[5] is None]
s_units = sum(r[7] or 0 for r in sdone); s_clv = [r[9] for r in sdone if r[9] is not None]; s_clv = sum(s_clv) / len(s_clv) if s_clv else 0.0
srow = lambda r: f"| {md(r[0])} | {r[1]} at {r[2]} | {line(r[3], r[2], r[1], r[4])} | {final(r[2], r[1], r[5])} | {'Won' if r[6] == 1 else 'Lost'} | {sg(r[7])} | {num(r[3], r[8]) if r[8] is not None else 'n/a'} |"
swf = [r for r in sdone if r[11] == "wf"]; swf_clv = [r[9] for r in swf if r[9] is not None]
since = (f" Since the change the record is {rec([r[6] for r in swf])}, and {vs_close(sum(swf_clv) / len(swf_clv))}." if swf_clv else " No bet booked since the change has settled yet.")
shadow = dict((b, v) for b, v in q("select bucket, avg(clv_pts) from early_paper where bucket in ('E3','E0') and clv_pts is not null group by 1"))
ml = q("select count(*), sum(outcome), sum(pnl_units), count(distinct game_date||home), avg(1.0/price_decimal) from bet_paper where game_date>='2026-10-20' and stake_units>0 and outcome is not null")[0]
through = f"{last:%B} {last.day}"
pend = []
if tpend: pend.append("totals: " + ", ".join(f"{r[1]} at {r[2]} {r[3]} {r[4]:g} ({md(r[0])})" for r in tpend))
if spend: pend.append("spread: " + ", ".join(f"{line(r[3], r[2], r[1], r[4])}, {r[1]} at {r[2]} ({md(r[0])})" for r in spend))
refit = "so far it has made the same bets" if not n_diff else f"it has differed on {int(n_diff)} of {n_all} games"
sec = f"""## Live paper views, from November 16

These are the first bets logged as they happened, at the line and price on screen at least 12 hours before tip. Both views are judged on points of line captured against the close, at 60 totals bets and 40 spread bets, and neither threshold will change before then. The tables run through the games of {through}, after {games} games this season.

The totals view bets when the model is 2 or more points from the total on screen.

| Date | Game | Bet | Final total | Result | Units | Close |
|---|---|---|---|---|---|---|
{chr(10).join(trow(r) for r in tdone)}

That is {rec([r[6] for r in tdone])} for {sg(t_units)} units, and {vs_close(t_clv)}. A second arm logs the same model with its coefficients refitted on the repaired 2024-25 opening lines (see the [engine page](ENGINE.md#a-repair-to-the-2024-25-opening-lines)); its predictions differ by {mean_diff:.2f} points on average, and {refit}.

The day-before spread view bets when the market-blind model is 5 or more points from the line. From December 11 the model's pieces are combined with the walk-forward weights the backtest uses, so that the live bets and the headline backtest come from the same model; the bets before that date combined the pieces with their original weights.{since} Two corrections were made on December 18. The view had logged a bet on the NBA Cup final of December 11, which is not a regular-season game and so lies outside the games the rule and its backtest are defined on; that row is voided and counted nowhere (the bet would have won), and the view now prices regular-season games only. A fault in the report loader had also been hiding the next day's injury report on about a quarter of evenings, so 37 of the first 200 games were priced without a report that had been published; repricing those evenings with the report moves the model by half a point on average and changes none of the booked bets, which stay as logged.

| Date | Game | Bet | Final margin | Result | Units | Close |
|---|---|---|---|---|---|---|
{chr(10).join(srow(r) for r in sdone)}

That is {rec([r[6] for r in sdone])} for {sg(s_units)} units, and {vs_close(s_clv)}. Games logged without a stake have beaten the close by {shadow.get('E3', 0):.2f} points at a 3 to 5 point gap and {shadow.get('E0', 0):.2f} below that. Counting the November 5 to 15 replay below, the spread rule is {2 + sum(1 for r in sdone if r[6] == 1)}-{4 + sum(1 for r in sdone if r[6] == 0)} on games it was not chosen on. Samples this small say nothing about either rule yet.{(' Bets still open: ' + '; '.join(pend) + '.') if pend else ''}

"""
p = PUB / "docs" / "SEASON_2026_27.md"; s = p.read_text(); a = s.index("## Live paper views, from November 16"); b = s.index("## Earlier weeks, replayed"); p.write_text(s[:a] + sec + s[b:])
def row(name, w, n, units, clv):
    return f"| {name} | {w}-{n - w} | {100 * w / n:.1f}% | {sg(units)} | {sg(units / n)} | {clv} |" if n else f"| {name} | 0-0 | n/a | +0.00 | n/a | n/a |"
tw, tn = sum(1 for r in tdone if r[6] == 1), sum(1 for r in tdone if r[6] in (0, 1)); sw, sn = sum(1 for r in sdone if r[6] == 1), sum(1 for r in sdone if r[6] in (0, 1))
# README: the "Paper results" section is hand-written prose; only its figures are replaced.
U = lambda x, n=2: sg(x, n).replace("-", "\u2212")
def rrow(name, w, n, units, clv): return f"| {name} | {w}\u2013{n - w} | {U(units)} | {clv} |"
p = PUB / "README.md"; s = p.read_text(); a = s.index("## Paper results through"); b = s.index("## Further reading"); blk = s[a:b]
ml_wr, ml_be = 100 * ml[1] / ml[0], 100 * ml[4]
ml_sentence = (f"The moneyline picks favor heavy favorites, so even a {ml_wr:.1f}% win rate is close to their {ml_be:.1f}% break-even rate." if ml_wr >= ml_be
               else f"The moneyline picks favor heavy favorites, and their {ml_wr:.1f}% win rate is {'just under' if ml_be - ml_wr < 1 else 'below'} their {ml_be:.1f}% break-even rate.")
for pat, rep in [(r"## Paper results through [^\n]*", f"## Paper results through {through}, {last.year}"),
                 (r"\| Day-before spread \|[^\n]*", rrow("Day-before spread", sw, sn, s_units, U(s_clv, 1))),
                 (r"\| Total \|[^\n]*", rrow("Total", tw, tn, t_units, U(t_clv, 1))),
                 (r"\| Moneyline \|[^\n]*", rrow("Moneyline", int(ml[1]), int(ml[0]), ml[2], "\u2014")),
                 (r"The moneyline picks favor heavy favorites,[^.]*\.\d%[^.]*\.\d% break-even rate\.", ml_sentence)]:
    blk, k = re.subn(pat, lambda m, rep=rep: rep, blk, count=1)
    if k != 1: sys.exit(f"README layout changed: nothing matches {pat!r}")
p.write_text(s[:a] + blk + s[b:])
p = PUB / "docs" / "SEASON_2026_27.md"; p.write_text(re.sub(r"\[Paper picks through [^\]]*\]", f"[Paper picks through {through}]", p.read_text(), count=1))
print(f"through {through} ({games} games) | totals {rec([r[6] for r in tdone])} {sg(t_units)}u clv {sg(t_clv, 2)} | spread {rec([r[6] for r in sdone])} {sg(s_units)}u clv {sg(s_clv, 2)} | moneyline {int(ml[1])}-{int(ml[0] - ml[1])} {sg(ml[2], 1)}u | open: {'; '.join(pend) or 'none'}")
