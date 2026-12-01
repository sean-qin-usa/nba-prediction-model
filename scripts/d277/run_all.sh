#!/bin/bash
# D277: rerun every backtest table behind the public pages on the repaired opening lines.
# Run from the repo root after: build_nba_open_close.py, build_odds_open.py, d277/patch_frames.py,
# d204_offset_frame.py, d277/gate.py, d266/totals_gate.py <snapshot db>. Output: data/d277_logs/<name>.txt
cd "$(dirname "$0")/../.." || exit 1
S=data/session_inputs; L=data/d277_logs; ROOT=$PWD
run() { # name, command...; retries while the live database is locked by a cron job
  local name=$1; shift
  for i in 1 2 3 4 5 6 7 8; do
    "$@" > "$L/$name.txt" 2>&1; rc=$?
    grep -q "Could not set lock" "$L/$name.txt" || break; sleep 20
  done
  echo "$name: exit $rc, $(wc -l < "$L/$name.txt") lines"
}
run month_type        python3 scripts/d277/d272_month_type.py
run explanations      python3 scripts/d277/d272_explanations.py
run overlean_allstar  python3 scripts/d277/d272_overlean_allstar.py
run gap4              python3 scripts/d277/d272_gap4.py
run gap_buckets       python3 scripts/d277/d273_gap_buckets.py
run line_moved        python3 scripts/d277/d270_line_moved.py
run opener_anchored   python3 scripts/d277/d271_opener_anchored_roi.py
run kelly_sim         python3 scripts/d277/d271_kelly_sim.py
run roi_levers        python3 scripts/d266/roi_levers.py $S
run totals_holdout    python3 scripts/d266/totals_holdout.py $S/replay/snap5.duckdb
run optimal_heldout   python3 scripts/d273/optimal_heldout.py $S
run full_engine       python3 scripts/d273/full_engine.py $S
run d275_build        python3 scripts/d275/build.py $S
( cd $S/why && run_in() { local n=$1; shift; "$@" > "$ROOT/$L/$n.txt" 2>&1; echo "$n: exit $?, $(wc -l < "$ROOT/$L/$n.txt") lines"; }; run_in d275_an python3 "$ROOT/scripts/d275/an.py"; run_in d275_stake python3 "$ROOT/scripts/d275/stake.py" )
run d275_periods      python3 scripts/d275/periods.py $S
run d275_deadline     python3 scripts/d275/deadline_holdout.py
run d275_teams        python3 scripts/d275/teams.py $S
